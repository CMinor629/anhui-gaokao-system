"""安徽省 2024-2025 全量真实招生数据联合清洗与入库脚本。

融合数据源（默认读取 C:/Users/chenjia/Desktop/志愿填报系统/DATABASE）：
1. 2、安徽高考录取数据22-25【持续更新】/22-25年全国高校在安徽的院校录取分数.xlsx（专业组投档线主表）
2. 2、安徽高考录取数据22-25【持续更新】/22-25年全国高校在安徽的招生计划.xlsx（真实专业列表、学费、计划数、备注）
3. 2、安徽高考录取数据22-25【持续更新】/22-25年全国高校在安徽的专业录取分数.xlsx（真实专业级最低分/位次）
4. 安徽-2026-专家版数据.xlsx（城市、双一流/985/211标签、专业录取规则、保研率、硕博点、转专业政策、体检限报）
5. 2、安徽高考录取数据22-25【持续更新】/一分一段/安徽2024年的一分一段表.xlsx & 安徽2025年的一分一段表.xlsx
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from sqlalchemy import delete, select

from app.database import SessionLocal, init_db
from app.models import AdmissionGroup, FavoriteGroup, School, ScoreRank, VolunteerPlanItem, utc_now
from etl.import_real_data import purge_unused_mock_groups, sync_history_ranks

DEFAULT_DB_DIR = Path(r"C:\Users\chenjia\Desktop\志愿填报系统\DATABASE")


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _clean_group_code(raw: Any) -> str:
    s = _clean_str(raw)
    s = re.sub(r"[（）()专业组\s]", "", s)
    if not s:
        return "001"
    if s.isdigit() and len(s) < 3:
        return s.zfill(3)
    return s


def _parse_int(val: Any, default: int = 0) -> int:
    s = _clean_str(val)
    if not s or s in ("-", "/", "待定", "无"):
        return default
    m = re.search(r"\d+", s.replace(",", ""))
    return int(m.group(0)) if m else default


def _parse_track(raw: Any) -> str | None:
    s = _clean_str(raw)
    if s in ("物理类", "物理"):
        return "物理"
    if s in ("历史类", "历史"):
        return "历史"
    return None


def _parse_reselect(raw: Any) -> tuple[str, str]:
    s = _clean_str(raw)
    if not s or "不限" in s or "无要求" in s:
        return "不限", "none"
    # 提取“再选...”部分
    part = s.split("再选")[-1] if "再选" in s else s
    subjects = []
    for key, canon in (
        ("化学", "化学"),
        ("生物", "生物"),
        ("思想政治", "思想政治"),
        ("政治", "思想政治"),
        ("地理", "地理"),
    ):
        if key in part and canon not in subjects:
            subjects.append(canon)
    if not subjects:
        return "不限", "none"
    if len(subjects) == 1:
        return subjects[0], "and"
    if "或" in part or "/" in part or "任选" in part:
        return "/".join(subjects), "or"
    return "+".join(subjects), "and"


def _normalize_batch(raw_batch: str, raw_type: str, expert_plan_cat: str = "") -> tuple[str, str | None] | None:
    b = _clean_str(raw_batch)
    t = _clean_str(raw_type)
    ec = _clean_str(expert_plan_cat)
    combo = f"{b} {t} {ec}"

    if "艺术" in b or "体育" in b:
        return None
    if "国家专项" in b:
        return "专项计划", "国家专项"
    if "地方专项" in b:
        return "专项计划", "地方专项"
    if "高校专项" in b:
        return "专项计划", "高校专项"
    if b in ("本科批",):
        return "本科批", None
    if b in ("专科批", "高职(专科)批", "高职专科批"):
        return "高职专科批", None
    if b == "本科提前批":
        if "公安" in combo:
            return "本科提前批", "公安"
        if any(k in combo for k in ("军事", "军校", "通用标准", "指挥", "飞行", "航海")):
            return "本科提前批", "军事"
        if "公费师范" in combo or "乡村教师" in combo:
            return "本科提前批", "公费师范"
        if "优师" in combo:
            return "本科提前批", "优师专项"
        if "医学" in combo or "定向医" in combo:
            return "本科提前批", "免费医学定向"
        if "农技" in combo:
            return "本科提前批", "农技推广人才定向"
        if "司法" in combo or "消防" in combo:
            return "本科提前批", "司法及应急消防"
        return "本科提前批", "其他类"
    if b in ("专科提前批", "高职(专科)提前批", "高职专科提前批"):
        if any(k in combo for k in ("军士", "陆勤", "水面舰艇", "潜艇", "航空", "定向培养军士")):
            return "高职专科提前批", "定向培养军士"
        if "医学" in combo:
            return "高职专科提前批", "免费医学定向"
        if "司法" in combo:
            return "高职专科提前批", "司法"
        return "高职专科提前批", "其他类"
    return None


def _normalize_major_rule(raw_rule: str) -> str:
    s = _clean_str(raw_rule)
    if not s:
        return "分数优先"
    if "级差" in s:
        return "专业级差"
    if "专业清" in s or "志愿优先" in s or "专业优先" in s:
        return "专业清"
    return "分数优先"


def load_expert_enrichment(expert_path: Path) -> tuple[dict[str, dict], dict[tuple[str, str, str], str]]:
    """读取安徽-2026-专家版数据.xlsx，提取院校深度画像与(院校代码,专业组,科类)->计划类别映射。"""
    school_meta: dict[str, dict] = {}
    group_plan_cat: dict[tuple[str, str, str], str] = {}
    if not expert_path.exists():
        return school_meta, group_plan_cat

    wb = openpyxl.load_workbook(expert_path, read_only=True, data_only=True)
    ws = wb["Sheet1"]
    it = ws.iter_rows(values_only=True)
    next(it, None)  # title row
    next(it, None)  # header row

    for r in it:
        if len(r) < 77:
            continue
        track = _parse_track(r[4])
        school_code = _clean_str(r[6])
        school_name = _clean_str(r[7])
        group_code = _clean_group_code(r[9])
        plan_cat = _clean_str(r[5])
        if track and school_code and plan_cat:
            group_plan_cat.setdefault((school_code, group_code, track), plan_cat)

        if not school_name:
            continue
        if school_name not in school_meta:
            province = _clean_str(r[58])
            city = _clean_str(r[59])
            tags_raw = _clean_str(r[61])
            tags = [t.strip() for t in re.split(r"[/|、,，\s]+", tags_raw) if t.strip()]
            nature = _clean_str(r[66]) or "公办"
            baoyan = _clean_str(r[68])
            ranking = _parse_int(r[69], 500)
            transfer = _clean_str(r[70])
            master_cnt = _parse_int(r[71], 0)
            phd_cnt = _parse_int(r[73], 0)
            rule = _normalize_major_rule(_clean_str(r[75]))
            url = _clean_str(r[76])

            notes = []
            if baoyan and baoyan not in ("/", "-"):
                notes.append(f"保研率 {baoyan}")
            if master_cnt or phd_cnt:
                notes.append(f"硕士点{master_cnt}/博士点{phd_cnt}")
            if transfer and transfer not in ("/", "-"):
                notes.append(f"转专业：{transfer[:60]}")
            school_meta[school_name] = {
                "province": province,
                "city": city,
                "tags": tags,
                "nature": nature,
                "ranking_hint": ranking if ranking > 0 else 500,
                "major_rule": rule,
                "official_website": url[:250],
                "advisor_note": " | ".join(notes)[:480],
            }
            if school_code:
                school_meta[f"code:{school_code}"] = school_meta[school_name]

    wb.close()
    return school_meta, group_plan_cat


def load_major_scores(major_score_path: Path) -> dict[tuple[int, str, str, str, str, str], tuple[int, int]]:
    """读取专业录取分数表，返回 (year, school_code, track, batch_norm, group_code, major_name) -> (min_score, min_rank)。"""
    result: dict[tuple[int, str, str, str, str, str], tuple[int, int]] = {}
    if not major_score_path.exists():
        return result

    wb = openpyxl.load_workbook(major_score_path, read_only=True, data_only=True)
    ws = wb["Sheet1"]
    it = ws.iter_rows(values_only=True)
    next(it, None)

    for r in it:
        year = _parse_int(r[0], 0)
        if year not in (2024, 2025):
            continue
        track = _parse_track(r[3])
        if not track:
            continue
        nb = _normalize_batch(_clean_str(r[4]), "")
        if not nb:
            continue
        school_code = _clean_str(r[2])
        major_name = _clean_str(r[5])
        group_code = _clean_group_code(r[7])
        min_score = _parse_int(r[11], 0)
        min_rank = _parse_int(r[12], 0)
        if not school_code or not major_name or min_score <= 0 or min_rank <= 0:
            continue
        key = (year, school_code, track, nb[0], group_code, major_name)
        prev = result.get(key)
        if prev is None or min_score < prev[0]:
            result[key] = (min_score, min_rank)

    wb.close()
    return result


def load_enrollment_plans(
    plan_path: Path,
    major_scores: dict[tuple[int, str, str, str, str, str], tuple[int, int]],
) -> dict[tuple[int, str, str, str, str], list[dict]]:
    """读取招生计划表，聚合出每个专业组的真实专业明细列表。"""
    grouped: dict[tuple[int, str, str, str, str], list[dict]] = defaultdict(list)
    if not plan_path.exists():
        return grouped

    wb = openpyxl.load_workbook(plan_path, read_only=True, data_only=True)
    ws = wb["Sheet1"]
    it = ws.iter_rows(values_only=True)
    next(it, None)

    seen: set[tuple[int, str, str, str, str, str]] = set()
    for r in it:
        year = _parse_int(r[0], 0)
        if year not in (2024, 2025):
            continue
        track = _parse_track(r[3])
        if not track:
            continue
        nb = _normalize_batch(_clean_str(r[4]), _clean_str(r[5]))
        if not nb:
            continue
        school_code = _clean_str(r[2])
        major_name = _clean_str(r[6])
        group_code = _clean_group_code(r[8])
        if not school_code or not major_name:
            continue

        dedup_key = (year, school_code, track, nb[0], group_code, major_name)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        remark = _clean_str(r[9])
        plan_cnt = _parse_int(r[11], 0)
        tuition = _parse_int(r[13], 0)
        ms = major_scores.get(dedup_key)

        grouped[(year, school_code, track, nb[0], group_code)].append(
            {
                "name": major_name,
                "tuition": tuition,
                "plan_count": plan_cnt if plan_cnt > 0 else 4,
                "min_score": ms[0] if ms else 0,
                "min_rank": ms[1] if ms else 0,
                "is_hot": False,
                "only_volunteers": "只招有专业志愿" in remark,
                "remark": remark[:160],
            }
        )

    wb.close()
    return grouped


def import_score_ranks(db, seg_dir: Path) -> int:
    """导入 2024 & 2025 官方一分一段表。"""
    upserted = 0
    for year in (2024, 2025):
        fp = seg_dir / f"安徽{year}年的一分一段表.xlsx"
        if not fp.exists():
            continue
        wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
        ws = wb["Sheet1"]
        it = ws.iter_rows(values_only=True)
        next(it, None)

        existing_map = {
            (r.first_subject, r.score): r
            for r in db.scalars(select(ScoreRank).where(ScoreRank.year == year))
        }
        seen_in_file: set[tuple[str, int]] = set()

        for row in it:
            track = _parse_track(row[1])
            if not track:
                continue
            score_txt = _clean_str(row[4])
            cnt = _parse_int(row[5], 0)
            cum_rank = _parse_int(row[6], 0)
            if not score_txt or cum_rank <= 0:
                continue

            if "-" in score_txt:
                parts = score_txt.split("-")
                lo, hi = _parse_int(parts[0], 0), _parse_int(parts[1], 0)
                scores_to_write = list(range(lo, hi + 1)) if lo > 0 and hi >= lo else []
            else:
                s_val = _parse_int(score_txt, 0)
                scores_to_write = [s_val] if s_val > 0 else []

            for sc in scores_to_write:
                key = (track, sc)
                if key in seen_in_file:
                    continue
                seen_in_file.add(key)
                obj = existing_map.get(key)
                if obj is None:
                    db.add(ScoreRank(year=year, first_subject=track, score=sc, count=cnt, rank=cum_rank))
                    upserted += 1
                else:
                    obj.count = cnt
                    obj.rank = cum_rank
                    upserted += 1
        wb.close()
    return upserted


def run_import(db_dir: Path = DEFAULT_DB_DIR, purge_mock: bool = True) -> dict[str, Any]:
    data_dir = db_dir / "2、安徽高考录取数据22-25【持续更新】"
    group_score_path = data_dir / "22-25年全国高校在安徽的院校录取分数.xlsx"
    plan_path = data_dir / "22-25年全国高校在安徽的招生计划.xlsx"
    major_score_path = data_dir / "22-25年全国高校在安徽的专业录取分数.xlsx"
    expert_path = db_dir / "安徽-2026-专家版数据.xlsx"
    seg_dir = data_dir / "一分一段"

    print("[1/5] 读取专家版画像数据...")
    school_meta, group_plan_cat = load_expert_enrichment(expert_path)
    print(f"      已提取院校画像 {len(school_meta)} 条")

    print("[2/5] 读取 2024-2025 专业录取分数...")
    major_scores = load_major_scores(major_score_path)
    print(f"      已加载专业级真分 {len(major_scores)} 条")

    print("[3/5] 读取 2024-2025 招生计划与学费...")
    plans_by_group = load_enrollment_plans(plan_path, major_scores)
    print(f"      已聚合专业组计划 {len(plans_by_group)} 组")

    init_db()
    db = SessionLocal()
    try:
        print("[4/5] 校准 2024-2025 一分一段表...")
        sr_count = import_score_ranks(db, seg_dir)
        db.flush()

        print("[5/5] 导入 2024-2025 全量真实院校专业组...")
        wb = openpyxl.load_workbook(group_score_path, read_only=True, data_only=True)
        ws = wb["Sheet1"]
        it = ws.iter_rows(values_only=True)
        next(it, None)

        school_cache: dict[str, School] = {s.school_code: s for s in db.scalars(select(School))}
        existing_groups: dict[tuple[int, str, str, str], AdmissionGroup] = {
            (g.year, g.first_subject, g.school_code, g.group_code): g
            for g in db.scalars(select(AdmissionGroup))
        }

        used_keys: set[tuple[int, str, str, str]] = set()
        inserted = 0
        updated = 0
        skipped = 0
        now = utc_now()

        for r in it:
            year = _parse_int(r[0], 0)
            if year not in (2024, 2025):
                continue
            track = _parse_track(r[3])
            if not track:
                continue

            school_name = _clean_str(r[1])
            school_code = _clean_str(r[2])
            raw_batch = _clean_str(r[4])
            raw_ztype = _clean_str(r[5])
            base_gcode = _clean_group_code(r[6])
            min_score = _parse_int(r[9], 0)
            min_rank = _parse_int(r[10], 0)
            if not school_code or not school_name or min_score <= 0 or min_rank <= 0:
                skipped += 1
                continue

            ec = group_plan_cat.get((school_code, base_gcode, track), "")
            nb = _normalize_batch(raw_batch, raw_ztype, ec)
            if nb is None:
                skipped += 1
                continue
            batch, batch_sub_type = nb

            # 同年同校同组号若跨批次/子类型冲突，按批次后缀区分以符合唯一约束
            gcode = base_gcode
            uniq_key = (year, track, school_code, gcode)
            if uniq_key in used_keys:
                suffix = batch_sub_type or batch
                gcode = f"{base_gcode}-{suffix}"
                uniq_key = (year, track, school_code, gcode)
                seq = 2
                while uniq_key in used_keys:
                    gcode = f"{base_gcode}-{suffix}{seq}"
                    uniq_key = (year, track, school_code, gcode)
                    seq += 1
            used_keys.add(uniq_key)

            meta = school_meta.get(school_name) or school_meta.get(f"code:{school_code}") or {}
            province = _clean_str(r[12]) or meta.get("province") or "安徽"
            city = meta.get("city") or province
            nature = _clean_str(r[13]) or meta.get("nature") or "公办"
            is_985 = _clean_str(r[14]) == "是"
            is_211 = _clean_str(r[15]) == "是"

            tags = list(meta.get("tags") or [])
            if is_985 and "985" not in tags:
                tags.insert(0, "985")
            if is_211 and "211" not in tags:
                tags.append("211")
            if nature and nature not in tags:
                tags.append(nature)

            school = school_cache.get(school_code)
            if school is None:
                school = School(
                    school_code=school_code,
                    school_name=school_name,
                    province=province,
                    city=city,
                    nature=nature,
                    tags_json=tags,
                    is_double_first_class="双一流" in tags or is_985 or is_211,
                    ranking_hint=int(meta.get("ranking_hint") or 500),
                    official_website=meta.get("official_website") or "",
                    is_mock=False,
                )
                db.add(school)
                db.flush()
                school_cache[school_code] = school
            else:
                school.school_name = school_name
                school.province = province
                school.city = city
                school.nature = nature
                if tags:
                    school.tags_json = tags
                school.is_double_first_class = "双一流" in tags or is_985 or is_211
                school.is_mock = False

            reselect_req, reselect_req_type = _parse_reselect(r[7])
            major_rule = meta.get("major_rule") or "分数优先"
            allow_obey = batch_sub_type not in ("免费医学定向", "农技推广人才定向")
            need_political = batch_sub_type in ("军事", "公安", "司法及应急消防", "定向培养军士", "司法")

            majors = list(plans_by_group.get((year, school_code, track, batch, base_gcode), []))
            # 补齐缺少专业级真分的专业（回退到专业组最低分/位次）并标出前2个热门专业
            filled_majors = []
            for idx, m in enumerate(majors):
                mc = dict(m)
                if mc["min_score"] <= 0:
                    mc["min_score"] = min_score
                if mc["min_rank"] <= 0:
                    mc["min_rank"] = min_rank
                mc["is_hot"] = idx < 2
                filled_majors.append(mc)
            filled_majors.sort(key=lambda x: (-x["min_score"], x["min_rank"]))

            tuitions = [m["tuition"] for m in filled_majors if m.get("tuition", 0) > 0]
            tuition_min = min(tuitions) if tuitions else 0
            tuition_max = max(tuitions) if tuitions else 0
            plan_count = _parse_int(r[8], 0) or sum(m["plan_count"] for m in filled_majors) or 10

            risk_tags: list[str] = []
            if "中外合作" in raw_ztype or any("中外合作" in m.get("remark", "") for m in filled_majors):
                risk_tags.append("中外合作")
            if nature == "民办" or tuition_max >= 18000:
                risk_tags.append("高学费/民办")
            if not allow_obey:
                risk_tags.append("不设专业服从")
            if need_political:
                risk_tags.append("须政审体检")
            if major_rule != "分数优先":
                risk_tags.append(major_rule)

            remarks_concat = " ".join(m.get("remark", "") for m in filled_majors)
            phys_reqs = []
            for kw in ("色盲", "色弱", "单色", "视力", "身高"):
                if kw in remarks_concat:
                    phys_reqs.append({"item": kw, "desc": f"{kw}受限"})
            foreign_limit = "仅限英语" if ("限英语" in remarks_concat or "只招英语" in remarks_concat) else "不限"

            data_source = f"安徽省教育招生考试院（{year}官方投档线）"
            existing = existing_groups.get(uniq_key)
            if existing is None:
                obj = AdmissionGroup(
                    year=year,
                    first_subject=track,
                    school_id=school.id,
                    school_code=school_code,
                    school_name=school_name,
                    campus="主校区",
                    batch=batch,
                    batch_sub_type=batch_sub_type,
                    allow_obey_adjustment=allow_obey,
                    group_code=gcode,
                    reselect_req=reselect_req,
                    reselect_req_type=reselect_req_type,
                    major_rule=major_rule,
                    min_score=min_score,
                    min_rank=min_rank,
                    plan_count=plan_count,
                    city=city,
                    province=province,
                    school_tags_json=tags,
                    majors_json=filled_majors,
                    risk_tags_json=risk_tags,
                    single_subject_reqs_json=[],
                    foreign_language_limit=foreign_limit,
                    physical_exam_reqs_json=phys_reqs,
                    need_political_review=need_political,
                    tuition_min=tuition_min,
                    tuition_max=tuition_max,
                    advisor_note=meta.get("advisor_note") or "",
                    history_ranks_json=[{"year": year, "min_score": min_score, "min_rank": min_rank}],
                    data_source=data_source,
                    data_updated_at=now,
                    is_mock=False,
                )
                db.add(obj)
                existing_groups[uniq_key] = obj
                inserted += 1
            else:
                existing.school_id = school.id
                existing.school_name = school_name
                existing.batch = batch
                existing.batch_sub_type = batch_sub_type
                existing.allow_obey_adjustment = allow_obey
                existing.reselect_req = reselect_req
                existing.reselect_req_type = reselect_req_type
                existing.major_rule = major_rule
                existing.min_score = min_score
                existing.min_rank = min_rank
                existing.plan_count = plan_count
                existing.city = city
                existing.province = province
                existing.school_tags_json = tags
                if filled_majors:
                    existing.majors_json = filled_majors
                existing.risk_tags_json = risk_tags
                existing.foreign_language_limit = foreign_limit
                existing.physical_exam_reqs_json = phys_reqs
                existing.need_political_review = need_political
                existing.tuition_min = tuition_min
                existing.tuition_max = tuition_max
                if meta.get("advisor_note"):
                    existing.advisor_note = meta["advisor_note"]
                existing.data_source = data_source
                existing.data_updated_at = now
                existing.is_mock = False
                updated += 1

        wb.close()
        db.flush()

        print("正在联动 2024 → 2025 跨年真实位次走势...")
        history_synced = sync_history_ranks(db)

        purge_res = None
        if purge_mock:
            print("正在安全清理未引用的仿真专业组与仿真院校...")
            purge_res = purge_unused_mock_groups(db)
            ref_school_ids = set(db.scalars(select(AdmissionGroup.school_id).where(AdmissionGroup.school_id.is_not(None)).distinct()))
            mock_school_ids = [
                sid
                for sid in db.scalars(select(School.id).where(School.is_mock.is_(True)))
                if sid not in ref_school_ids
            ]
            if mock_school_ids:
                db.execute(delete(School).where(School.id.in_(mock_school_ids)))
            purge_res["purged_mock_schools"] = len(mock_school_ids)

        db.commit()
        return {
            "score_rank_upserted": sr_count,
            "groups_inserted": inserted,
            "groups_updated": updated,
            "groups_skipped": skipped,
            "history_synced": history_synced,
            "purge_result": purge_res,
        }
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="导入 DATABASE 目录 2024-2025 安徽全量真实高考数据")
    parser.add_argument("--db-dir", default=str(DEFAULT_DB_DIR), help="DATABASE 目录路径")
    parser.add_argument("--keep-mock", action="store_true", help="保留旧仿真数据不清理")
    args = parser.parse_args()
    summary = run_import(Path(args.db_dir), purge_mock=not args.keep_mock)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
