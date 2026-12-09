"""导入安徽省 2026 年官方一分一段表（score_rank_2026.json）与 2026 年全量招生计划专业组（安徽-2026-专家版数据.xlsx）。"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import AdmissionGroup, School, ScoreRank, utc_now
from etl.import_anhui_database import (
    DEFAULT_DB_DIR,
    _clean_group_code,
    _clean_str,
    _normalize_batch,
    _normalize_major_rule,
    _parse_int,
    _parse_reselect,
    _parse_track,
)
from etl.import_real_data import sync_history_ranks

SCORE_RANK_2026_PATH = Path(__file__).resolve().parents[1] / "data" / "score_rank_2026.json"


def _rank_to_score_lookup(sr_rows: list[dict]) -> dict[str, list[tuple[int, int]]]:
    by_track: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for r in sr_rows:
        by_track[r["first_subject"]].append((int(r["rank"]), int(r["score"])))
    for k in by_track:
        by_track[k].sort()
    return by_track


def _estimate_score_from_rank(rank_table: list[tuple[int, int]], target_rank: int) -> int:
    if not rank_table or target_rank <= 0:
        return 0
    best = min(rank_table, key=lambda pair: abs(pair[0] - target_rank))
    return best[1]


def import_2026_all(db_dir: Path = DEFAULT_DB_DIR) -> dict[str, Any]:
    expert_path = db_dir / "安徽-2026-专家版数据.xlsx"
    if not expert_path.exists():
        raise FileNotFoundError(f"未找到 {expert_path}")
    if not SCORE_RANK_2026_PATH.exists():
        raise FileNotFoundError(f"未找到 {SCORE_RANK_2026_PATH}")

    sr_data = json.loads(SCORE_RANK_2026_PATH.read_text(encoding="utf-8"))
    rank_lookup = _rank_to_score_lookup(sr_data)

    init_db()
    db = SessionLocal()
    try:
        # 1. 导入 2026 一分一段表
        existing_sr = {
            (r.first_subject, r.score): r
            for r in db.scalars(select(ScoreRank).where(ScoreRank.year == 2026))
        }
        sr_upserted = 0
        for row in sr_data:
            key = (row["first_subject"], int(row["score"]))
            obj = existing_sr.get(key)
            if obj is None:
                db.add(
                    ScoreRank(
                        year=2026,
                        first_subject=row["first_subject"],
                        score=int(row["score"]),
                        count=int(row["count"]),
                        rank=int(row["rank"]),
                    )
                )
            else:
                obj.count = int(row["count"])
                obj.rank = int(row["rank"])
            sr_upserted += 1
        db.flush()

        # 2. 聚合 2026 专家版 46,092 行专业计划 -> 专业组
        wb = openpyxl.load_workbook(expert_path, read_only=True, data_only=True)
        ws = wb["Sheet1"]
        it = ws.iter_rows(values_only=True)
        next(it, None)
        next(it, None)

        groups_agg: dict[tuple[str, str, str | None, str, str], dict[str, Any]] = {}
        for r in it:
            if len(r) < 77:
                continue
            year = _parse_int(r[1], 0)
            if year != 2026:
                continue
            track = _parse_track(r[4])
            if not track:
                continue
            raw_batch = _clean_str(r[3])
            plan_cat = _clean_str(r[5])
            nb = _normalize_batch(raw_batch, plan_cat, plan_cat)
            if nb is None:
                continue
            batch, batch_sub_type = nb

            school_code = _clean_str(r[6])
            school_name = _clean_str(r[7])
            group_code = _clean_group_code(r[9])
            if not school_code or not school_name:
                continue

            gkey = (track, batch, batch_sub_type, school_code, group_code)
            if gkey not in groups_agg:
                province = _clean_str(r[58]) or "安徽"
                city = _clean_str(r[59]) or province
                tags_raw = _clean_str(r[61])
                tags = [t.strip() for t in re.split(r"[/|、,，\s]+", tags_raw) if t.strip()]
                nature = _clean_str(r[66]) or "公办"
                if nature and nature not in tags:
                    tags.append(nature)

                baoyan = _clean_str(r[68])
                master_cnt = _parse_int(r[71], 0)
                phd_cnt = _parse_int(r[73], 0)
                transfer = _clean_str(r[70])
                notes = []
                if baoyan and baoyan not in ("/", "-"):
                    notes.append(f"保研率 {baoyan}")
                if master_cnt or phd_cnt:
                    notes.append(f"硕士点{master_cnt}/博士点{phd_cnt}")
                if transfer and transfer not in ("/", "-"):
                    notes.append(f"转专业：{transfer[:60]}")

                est_rank = _parse_int(r[26], 0)
                last_group_score = _parse_int(r[29], 0)
                last_group_rank = _parse_int(r[30], 0)
                eff_rank = est_rank or last_group_rank
                eff_score = _estimate_score_from_rank(rank_lookup.get(track, []), eff_rank) if eff_rank > 0 else last_group_score
                if eff_score <= 0:
                    eff_score = last_group_score

                reselect_req, reselect_req_type = _parse_reselect(r[16])
                groups_agg[gkey] = {
                    "year": 2026,
                    "track": track,
                    "batch": batch,
                    "batch_sub_type": batch_sub_type,
                    "school_code": school_code,
                    "school_name": school_name,
                    "group_code": group_code,
                    "province": province,
                    "city": city,
                    "nature": nature,
                    "tags": tags,
                    "ranking_hint": _parse_int(r[69], 500) or 500,
                    "official_website": _clean_str(r[76])[:250],
                    "major_rule": _normalize_major_rule(_clean_str(r[75])),
                    "reselect_req": reselect_req,
                    "reselect_req_type": reselect_req_type,
                    "min_rank": eff_rank,
                    "min_score": eff_score,
                    "plan_count": _parse_int(r[21], 0),
                    "advisor_note": " | ".join(notes)[:480],
                    "majors": [],
                    "seen_majors": set(),
                }

            g = groups_agg[gkey]
            major_name = _clean_str(r[13]) or _clean_str(r[12])
            if major_name and major_name not in g["seen_majors"]:
                g["seen_majors"].add(major_name)
                remark = _clean_str(r[14])
                m_plan = _parse_int(r[17], 0) or 2
                m_tuition = _parse_int(r[19], 0)
                m_score = _parse_int(r[32], 0) or _parse_int(r[41], 0) or g["min_score"]
                m_rank = _parse_int(r[33], 0) or _parse_int(r[42], 0) or g["min_rank"]
                g["majors"].append(
                    {
                        "name": major_name,
                        "tuition": m_tuition,
                        "plan_count": m_plan,
                        "min_score": m_score,
                        "min_rank": m_rank,
                        "is_hot": len(g["majors"]) < 2,
                        "only_volunteers": "只招有专业志愿" in remark,
                        "remark": remark[:160],
                    }
                )
        wb.close()

        # 3. 写入 schools 与 2026 admission_groups
        school_cache: dict[str, School] = {s.school_code: s for s in db.scalars(select(School))}
        existing_2026: dict[tuple[str, str, str], AdmissionGroup] = {
            (g.first_subject, g.school_code, g.group_code): g
            for g in db.scalars(select(AdmissionGroup).where(AdmissionGroup.year == 2026))
        }
        used_keys: set[tuple[str, str, str]] = set()
        inserted = 0
        updated = 0
        skipped = 0
        now = utc_now()

        for g in groups_agg.values():
            if g["min_rank"] <= 0 or g["min_score"] <= 0:
                skipped += 1
                continue

            track = g["track"]
            sc = g["school_code"]
            base_gc = g["group_code"]
            gc = base_gc
            ukey = (track, sc, gc)
            if ukey in used_keys:
                suffix = g["batch_sub_type"] or g["batch"]
                gc = f"{base_gc}-{suffix}"
                ukey = (track, sc, gc)
                seq = 2
                while ukey in used_keys:
                    gc = f"{base_gc}-{suffix}{seq}"
                    ukey = (track, sc, gc)
                    seq += 1
            used_keys.add(ukey)

            school = school_cache.get(sc)
            if school is None:
                school = School(
                    school_code=sc,
                    school_name=g["school_name"],
                    province=g["province"],
                    city=g["city"],
                    nature=g["nature"],
                    tags_json=g["tags"],
                    is_double_first_class="双一流" in g["tags"] or "985" in g["tags"] or "211" in g["tags"],
                    ranking_hint=g["ranking_hint"],
                    official_website=g["official_website"],
                    is_mock=False,
                )
                db.add(school)
                db.flush()
                school_cache[sc] = school

            majors = g["majors"]
            tuitions = [m["tuition"] for m in majors if m.get("tuition", 0) > 0]
            tuition_min = min(tuitions) if tuitions else 0
            tuition_max = max(tuitions) if tuitions else 0
            plan_count = g["plan_count"] or sum(m["plan_count"] for m in majors) or 5
            allow_obey = g["batch_sub_type"] not in ("免费医学定向", "农技推广人才定向")
            need_political = g["batch_sub_type"] in ("军事", "公安", "司法及应急消防", "定向培养军士", "司法")

            remarks_concat = " ".join(m.get("remark", "") for m in majors)
            risk_tags = []
            if "中外合作" in remarks_concat:
                risk_tags.append("中外合作")
            if g["nature"] == "民办" or tuition_max >= 18000:
                risk_tags.append("高学费/民办")
            if not allow_obey:
                risk_tags.append("不设专业服从")
            if need_political:
                risk_tags.append("须政审体检")
            if g["major_rule"] != "分数优先":
                risk_tags.append(g["major_rule"])

            phys_reqs = [
                {"item": kw, "desc": f"{kw}受限"}
                for kw in ("色盲", "色弱", "单色", "视力", "身高")
                if kw in remarks_concat
            ]
            foreign_limit = "仅限英语" if ("限英语" in remarks_concat or "只招英语" in remarks_concat) else "不限"

            existing = existing_2026.get(ukey)
            if existing is None:
                db.add(
                    AdmissionGroup(
                        year=2026,
                        first_subject=track,
                        school_id=school.id,
                        school_code=sc,
                        school_name=g["school_name"],
                        campus="主校区",
                        batch=g["batch"],
                        batch_sub_type=g["batch_sub_type"],
                        allow_obey_adjustment=allow_obey,
                        group_code=gc,
                        reselect_req=g["reselect_req"],
                        reselect_req_type=g["reselect_req_type"],
                        major_rule=g["major_rule"],
                        min_score=g["min_score"],
                        min_rank=g["min_rank"],
                        plan_count=plan_count,
                        city=g["city"],
                        province=g["province"],
                        school_tags_json=g["tags"],
                        majors_json=majors,
                        risk_tags_json=risk_tags,
                        single_subject_reqs_json=[],
                        foreign_language_limit=foreign_limit,
                        physical_exam_reqs_json=phys_reqs,
                        need_political_review=need_political,
                        tuition_min=tuition_min,
                        tuition_max=tuition_max,
                        advisor_note=g["advisor_note"],
                        history_ranks_json=[{"year": 2026, "min_score": g["min_score"], "min_rank": g["min_rank"]}],
                        data_source="安徽省2026年招生计划与预估位次（专家版）",
                        data_updated_at=now,
                        is_mock=False,
                    )
                )
                inserted += 1
            else:
                existing.min_score = g["min_score"]
                existing.min_rank = g["min_rank"]
                existing.plan_count = plan_count
                existing.majors_json = majors
                existing.risk_tags_json = risk_tags
                existing.physical_exam_reqs_json = phys_reqs
                existing.tuition_min = tuition_min
                existing.tuition_max = tuition_max
                existing.advisor_note = g["advisor_note"]
                existing.data_updated_at = now
                existing.is_mock = False
                updated += 1

        db.flush()
        history_synced = sync_history_ranks(db)
        db.commit()
        return {
            "score_rank_2026_upserted": sr_upserted,
            "groups_2026_inserted": inserted,
            "groups_2026_updated": updated,
            "groups_2026_skipped_no_rank": skipped,
            "history_synced_all_years": history_synced,
        }
    finally:
        db.close()


if __name__ == "__main__":
    print(json.dumps(import_2026_all(), ensure_ascii=False, indent=2))
