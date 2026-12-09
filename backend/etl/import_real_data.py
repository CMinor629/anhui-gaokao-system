"""安徽省 2024-2025 真实招生专业组批量导入工具（支持 CSV / JSON / XLSX，幂等 Upsert）。

用法示例：
  python -m etl.import_real_data --file data/anhui_real_2024_2025.csv --dry-run
  python -m etl.import_real_data --file data/anhui_real_2024_2025.csv --sync-history
  python -m etl.import_real_data --file data/anhui_real_2024_2025.json --sync-history --purge-mock
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import AdmissionGroup, FavoriteGroup, School, VolunteerPlanItem, utc_now

VALID_SUBJECTS = {"物理", "历史"}
VALID_BATCHES = {"本科批", "本科提前批", "专项计划", "高职专科提前批", "高职专科批"}


def _split_list(val: Any) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    text = str(val).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass
    for sep in ("|", "；", ";", "、", ","):
        if sep in text:
            return [x.strip() for x in text.split(sep) if x.strip()]
    return [text]


def _parse_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    if val is None or str(val).strip() == "":
        return default
    return str(val).strip().lower() in {"1", "true", "yes", "y", "是"}


def _parse_int(val: Any, default: int = 0) -> int:
    if val is None or str(val).strip() == "":
        return default
    return int(float(str(val).strip()))


def _infer_req_type(req: str) -> str:
    cleaned = (req or "").strip()
    if not cleaned or cleaned in ("不限", "无要求", "不提科目要求"):
        return "none"
    if "/" in cleaned or "或" in cleaned:
        return "or"
    return "and"


def _parse_majors(raw: Any, min_score: int, min_rank: int, tuition_min: int) -> list[dict]:
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str) and raw.strip():
        s = raw.strip()
        if s.startswith("["):
            try:
                items = json.loads(s)
            except json.JSONDecodeError:
                items = [{"name": n} for n in _split_list(s)]
        else:
            items = [{"name": n} for n in _split_list(s)]
    else:
        items = []

    result: list[dict] = []
    for idx, m in enumerate(items):
        if isinstance(m, str):
            name = m.strip()
            m_obj: dict[str, Any] = {"name": name}
        elif isinstance(m, dict):
            name = str(m.get("name") or m.get("major_name") or "").strip()
            m_obj = m
        else:
            continue
        if not name:
            continue
        tuition = _parse_int(m_obj.get("tuition"), tuition_min or 5000)
        result.append(
            {
                "name": name,
                "tuition": tuition,
                "plan_count": _parse_int(m_obj.get("plan_count"), max(4, 20 - idx * 2)),
                "min_score": _parse_int(m_obj.get("min_score"), min_score),
                "min_rank": _parse_int(m_obj.get("min_rank"), min_rank),
                "is_hot": _parse_bool(m_obj.get("is_hot"), idx < 2),
                "only_volunteers": _parse_bool(
                    m_obj.get("only_volunteers"),
                    "只招有专业志愿" in str(m_obj.get("remark") or ""),
                ),
                "remark": str(m_obj.get("remark") or ""),
            }
        )
    return result


def load_records(file_path: Path) -> list[dict[str, Any]]:
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        data = json.loads(file_path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for key in ("admission_groups", "groups", "records", "data"):
                if isinstance(data.get(key), list):
                    return data[key]
            raise ValueError("JSON 顶层对象未找到 admission_groups/groups/records/data 数组")
        if not isinstance(data, list):
            raise ValueError("JSON 必须为数组或包含数组字段的对象")
        return data

    if suffix == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    if suffix == ".xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(h or "").strip() for h in rows[0]]
        records = []
        for row in rows[1:]:
            if not any(v is not None and str(v).strip() != "" for v in row):
                continue
            records.append({headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]})
        return records

    raise ValueError(f"不支持的文件格式: {suffix}（仅支持 .csv / .json / .xlsx）")


def validate_record(row: dict[str, Any], line_no: int) -> tuple[dict[str, Any] | None, str | None]:
    try:
        year = _parse_int(row.get("year"))
        if year < 2024 or year > 2030:
            return None, f"第 {line_no} 行: year={year} 超出安徽新高考有效范围 [2024, 2030]"

        first_subject = str(row.get("first_subject") or row.get("track") or "").strip()
        if first_subject not in VALID_SUBJECTS:
            return None, f"第 {line_no} 行: first_subject='{first_subject}' 必须为 物理 或 历史"

        school_code = str(row.get("school_code") or "").strip()
        school_name = str(row.get("school_name") or "").strip()
        group_code = str(row.get("group_code") or "").strip()
        if not school_code or not school_name or not group_code:
            return None, f"第 {line_no} 行: school_code/school_name/group_code 不能为空"

        batch = str(row.get("batch") or row.get("batch_type") or "本科批").strip()
        if batch not in VALID_BATCHES:
            return None, f"第 {line_no} 行: batch='{batch}' 不在支持批次 {sorted(VALID_BATCHES)} 内"

        min_score = _parse_int(row.get("min_score"))
        min_rank = _parse_int(row.get("min_rank"))
        if min_score <= 0 or min_score > 750 or min_rank <= 0:
            return None, f"第 {line_no} 行: min_score={min_score}, min_rank={min_rank} 非法"

        sub_type = str(row.get("batch_sub_type") or "").strip() or None
        if sub_type == "普通类":
            sub_type = None

        reselect_req = str(row.get("reselect_req") or row.get("subject_req") or "不限").strip()
        reselect_req_type = str(row.get("reselect_req_type") or "").strip() or _infer_req_type(reselect_req)
        tuition_min = _parse_int(row.get("tuition_min") or row.get("tuition"), 0)
        tuition_max = _parse_int(row.get("tuition_max"), tuition_min)
        majors = _parse_majors(row.get("majors") or row.get("majors_json"), min_score, min_rank, tuition_min)
        if majors and tuition_min == 0:
            tuitions = [m["tuition"] for m in majors if m.get("tuition") is not None]
            if tuitions:
                tuition_min = min(tuitions)
                tuition_max = max(tuitions)

        normalized = {
            "year": year,
            "first_subject": first_subject,
            "school_code": school_code,
            "school_name": school_name,
            "campus": str(row.get("campus") or "主校区").strip(),
            "province": str(row.get("province") or "安徽").strip(),
            "city": str(row.get("city") or "合肥").strip(),
            "nature": str(row.get("nature") or "公办").strip(),
            "batch": batch,
            "batch_sub_type": sub_type,
            "allow_obey_adjustment": _parse_bool(row.get("allow_obey_adjustment"), True),
            "group_code": group_code,
            "reselect_req": reselect_req,
            "reselect_req_type": reselect_req_type,
            "major_rule": str(row.get("major_rule") or row.get("major_alloc_rule") or "分数优先").strip(),
            "min_score": min_score,
            "min_rank": min_rank,
            "plan_count": _parse_int(row.get("plan_count"), max(10, sum(m["plan_count"] for m in majors) or 20)),
            "school_tags_json": _split_list(row.get("school_tags") or row.get("tags")),
            "majors_json": majors,
            "risk_tags_json": _split_list(row.get("risk_tags")),
            "single_subject_reqs_json": row.get("single_subject_reqs_json") if isinstance(row.get("single_subject_reqs_json"), list) else [],
            "foreign_language_limit": str(row.get("foreign_language_limit") or "不限").strip(),
            "physical_exam_reqs_json": [
                {"item": x, "desc": x} for x in _split_list(row.get("physical_exam_reqs"))
            ],
            "need_political_review": _parse_bool(row.get("need_political_review"), False),
            "tuition_min": tuition_min,
            "tuition_max": max(tuition_min, tuition_max),
            "advisor_note": str(row.get("advisor_note") or row.get("note") or "").strip(),
            "data_source": str(row.get("data_source") or f"安徽省教育招生考试院（{year}官方投档线）").strip(),
        }
        return normalized, None
    except Exception as exc:
        return None, f"第 {line_no} 行解析异常: {exc}"


def sync_history_ranks(db: Session) -> int:
    """将跨年真实投档线自动汇总到各年份记录的 history_ranks_json。
    优先按 (school_code, group_code, first_subject) 精确匹配；
    若省内跨年院校/专业组代号变更（如安徽 2024 -> 2025），回退按
    (school_name, first_subject, batch, reselect_req) 结合专业重叠度与位次最近邻匹配。
    """
    groups = list(db.scalars(select(AdmissionGroup).where(AdmissionGroup.is_mock.is_(False))))
    exact_buckets: dict[tuple[str, str, str], list[AdmissionGroup]] = defaultdict(list)
    semantic_buckets: dict[tuple[str, str, str, str], dict[int, list[AdmissionGroup]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for g in groups:
        exact_buckets[(g.school_code, g.group_code, g.first_subject)].append(g)
        semantic_buckets[(g.school_name, g.first_subject, g.batch, g.reselect_req)][g.year].append(g)

    def _major_names(g: AdmissionGroup) -> set[str]:
        return {str(m.get("name", "")) for m in (g.majors_json or []) if m.get("name")}

    updated = 0
    for g in groups:
        exact_peers = exact_buckets[(g.school_code, g.group_code, g.first_subject)]
        by_year: dict[int, AdmissionGroup] = {p.year: p for p in exact_peers}

        # 对缺少的其他年份，按 (school_name, first_subject, batch, reselect_req) 语义回退
        sem_years = semantic_buckets[(g.school_name, g.first_subject, g.batch, g.reselect_req)]
        g_majors = _major_names(g)
        for yr, candidates in sem_years.items():
            if yr in by_year or not candidates:
                continue
            if len(candidates) == 1:
                by_year[yr] = candidates[0]
            else:
                best = max(
                    candidates,
                    key=lambda c: (
                        len(g_majors & _major_names(c)) if g_majors else 0,
                        -abs(c.min_rank - g.min_rank),
                    ),
                )
                by_year[yr] = best

        timeline = [
            {"year": yr, "min_score": peer.min_score, "min_rank": peer.min_rank}
            for yr, peer in sorted(by_year.items())
        ]
        if g.history_ranks_json != timeline:
            g.history_ranks_json = timeline
            updated += 1
    return updated


def purge_unused_mock_groups(db: Session) -> dict[str, int]:
    """安全清理未被志愿方案或收藏引用的 is_mock=1 仿真专业组，避免破坏外键完整性。"""
    referenced_ids = set(db.scalars(select(VolunteerPlanItem.group_id).distinct())) | set(
        db.scalars(select(FavoriteGroup.group_id).distinct())
    )
    mock_ids = list(db.scalars(select(AdmissionGroup.id).where(AdmissionGroup.is_mock.is_(True))))
    deletable = [gid for gid in mock_ids if gid not in referenced_ids]
    skipped = len(mock_ids) - len(deletable)
    if deletable:
        db.execute(delete(AdmissionGroup).where(AdmissionGroup.id.in_(deletable)))
    return {"purged": len(deletable), "skipped_referenced": skipped}


def import_real_file(
    file_path: Path,
    db: Session | None = None,
    *,
    dry_run: bool = False,
    sync_history: bool = True,
    purge_mock: bool = False,
) -> dict[str, Any]:
    raw_rows = load_records(file_path)
    valid_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for idx, row in enumerate(raw_rows, start=2):
        norm, err = validate_record(row, idx)
        if err:
            errors.append(err)
        elif norm:
            valid_rows.append(norm)

    if dry_run or errors:
        return {
            "dry_run": dry_run,
            "total_rows": len(raw_rows),
            "valid_rows": len(valid_rows),
            "error_count": len(errors),
            "errors": errors[:20],
            "inserted": 0,
            "updated": 0,
            "history_synced": 0,
            "purge_result": None,
        }

    owns_session = db is None
    if owns_session:
        init_db()
        db = SessionLocal()

    try:
        inserted = 0
        updated = 0
        now = utc_now()
        school_cache: dict[str, School] = {
            s.school_code: s for s in db.scalars(select(School))
        }

        for item in valid_rows:
            sc = item["school_code"]
            school = school_cache.get(sc)
            if school is None:
                school = School(
                    school_code=sc,
                    school_name=item["school_name"],
                    province=item["province"],
                    city=item["city"],
                    nature=item["nature"],
                    tags_json=item["school_tags_json"],
                    is_double_first_class="双一流" in item["school_tags_json"],
                    is_mock=False,
                )
                db.add(school)
                db.flush()
                school_cache[sc] = school
            else:
                school.school_name = item["school_name"]
                school.province = item["province"]
                school.city = item["city"]
                if item["school_tags_json"]:
                    school.tags_json = item["school_tags_json"]
                school.is_mock = False

            existing = db.scalar(
                select(AdmissionGroup).where(
                    AdmissionGroup.year == item["year"],
                    AdmissionGroup.first_subject == item["first_subject"],
                    AdmissionGroup.school_code == sc,
                    AdmissionGroup.group_code == item["group_code"],
                )
            )
            if existing is None:
                db.add(
                    AdmissionGroup(
                        year=item["year"],
                        first_subject=item["first_subject"],
                        school_id=school.id,
                        school_code=sc,
                        school_name=item["school_name"],
                        campus=item["campus"],
                        batch=item["batch"],
                        batch_sub_type=item["batch_sub_type"],
                        allow_obey_adjustment=item["allow_obey_adjustment"],
                        group_code=item["group_code"],
                        reselect_req=item["reselect_req"],
                        reselect_req_type=item["reselect_req_type"],
                        major_rule=item["major_rule"],
                        min_score=item["min_score"],
                        min_rank=item["min_rank"],
                        plan_count=item["plan_count"],
                        city=item["city"],
                        province=item["province"],
                        school_tags_json=item["school_tags_json"],
                        majors_json=item["majors_json"],
                        risk_tags_json=item["risk_tags_json"],
                        single_subject_reqs_json=item["single_subject_reqs_json"],
                        foreign_language_limit=item["foreign_language_limit"],
                        physical_exam_reqs_json=item["physical_exam_reqs_json"],
                        need_political_review=item["need_political_review"],
                        tuition_min=item["tuition_min"],
                        tuition_max=item["tuition_max"],
                        advisor_note=item["advisor_note"],
                        history_ranks_json=[
                            {"year": item["year"], "min_score": item["min_score"], "min_rank": item["min_rank"]}
                        ],
                        data_source=item["data_source"],
                        data_updated_at=now,
                        is_mock=False,
                    )
                )
                inserted += 1
            else:
                existing.school_id = school.id
                existing.school_name = item["school_name"]
                existing.campus = item["campus"]
                existing.batch = item["batch"]
                existing.batch_sub_type = item["batch_sub_type"]
                existing.allow_obey_adjustment = item["allow_obey_adjustment"]
                existing.reselect_req = item["reselect_req"]
                existing.reselect_req_type = item["reselect_req_type"]
                existing.major_rule = item["major_rule"]
                existing.min_score = item["min_score"]
                existing.min_rank = item["min_rank"]
                existing.plan_count = item["plan_count"]
                existing.city = item["city"]
                existing.province = item["province"]
                if item["school_tags_json"]:
                    existing.school_tags_json = item["school_tags_json"]
                if item["majors_json"]:
                    existing.majors_json = item["majors_json"]
                existing.risk_tags_json = item["risk_tags_json"]
                existing.single_subject_reqs_json = item["single_subject_reqs_json"]
                existing.foreign_language_limit = item["foreign_language_limit"]
                existing.physical_exam_reqs_json = item["physical_exam_reqs_json"]
                existing.need_political_review = item["need_political_review"]
                existing.tuition_min = item["tuition_min"]
                existing.tuition_max = item["tuition_max"]
                existing.advisor_note = item["advisor_note"]
                existing.data_source = item["data_source"]
                existing.data_updated_at = now
                existing.is_mock = False
                updated += 1

        db.flush()
        history_synced = sync_history_ranks(db) if sync_history else 0
        purge_result = purge_unused_mock_groups(db) if purge_mock else None
        if owns_session:
            db.commit()

        return {
            "dry_run": False,
            "total_rows": len(raw_rows),
            "valid_rows": len(valid_rows),
            "error_count": 0,
            "errors": [],
            "inserted": inserted,
            "updated": updated,
            "history_synced": history_synced,
            "purge_result": purge_result,
        }
    finally:
        if owns_session:
            db.close()


def main():
    parser = argparse.ArgumentParser(description="批量导入安徽省 2024-2025 真实投档线数据")
    parser.add_argument("--file", required=True, help="CSV / JSON / XLSX 文件路径")
    parser.add_argument("--dry-run", action="store_true", help="仅校验字段，不写入数据库")
    parser.add_argument("--no-sync-history", action="store_true", help="跳过跨年 history_ranks_json 自动联动")
    parser.add_argument("--purge-mock", action="store_true", help="导入后清理未被方案/收藏引用的仿真数据")
    args = parser.parse_args()

    result = import_real_file(
        Path(args.file),
        dry_run=args.dry_run,
        sync_history=not args.no_sync_history,
        purge_mock=args.purge_mock,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["error_count"] > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
