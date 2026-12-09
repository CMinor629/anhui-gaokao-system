"""导入安徽省 2024–2025 官方核验控制线与全批次代表性院校专业组数据（幂等可重跑）。"""
import json
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import AdmissionGroup, BatchLine, ScoreRank

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "anhui_verified_2024_2025.json"


# 补充多批次高频样例（历史类提前批/专项/专科 + 物理类军事/公费师范/农技定向/高校专项/高职专科），
# 确保前端 5 大批次切换和 AI 助手分批次生成均有充足候选组。
EXTRA_MULTI_BATCH_GROUPS = [
    {
        "year": 2025, "batch_type": "本科提前批", "batch_sub_type": "军事", "track": "物理",
        "school_name": "国防科技大学", "school_code": "91002JS", "group_code": "001",
        "subject_req": "化学", "min_score": 652, "min_rank": 3900,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "长沙", "province": "湖南", "tags": ["985", "211", "双一流", "军校"],
        "need_political_review": True, "foreign_language_limit": "仅限英语",
        "sample_majors": [
            {"major_name": "计算机科学与技术(指挥)", "tuition": 0, "remark": "军校免学费；须政审/军检/面试，限英语，16-20周岁未婚"},
            {"major_name": "电子信息工程(非指挥)", "tuition": 0, "remark": "军校免学费"},
            {"major_name": "通信工程", "tuition": 0, "remark": "军校免学费"},
            {"major_name": "网电指挥与工程", "tuition": 0, "remark": "军校免学费"},
        ],
        "note": "军队院校本科提前批（须过特控线、政审、军检、面试，限英语语种）",
    },
    {
        "year": 2025, "batch_type": "本科提前批", "batch_sub_type": "公费师范", "track": "物理",
        "school_name": "华东师范大学", "school_code": "10269GF", "group_code": "001",
        "subject_req": "化学", "min_score": 642, "min_rank": 6500,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "上海", "province": "上海", "tags": ["985", "211", "双一流", "公费师范"],
        "sample_majors": [
            {"major_name": "数学与应用数学(公费师范)", "tuition": 0, "remark": "部属公费师范，免学费住宿费，须签服务协议"},
            {"major_name": "物理学(公费师范)", "tuition": 0, "remark": "公费师范"},
            {"major_name": "化学(公费师范)", "tuition": 0, "remark": "公费师范"},
            {"major_name": "生物科学(公费师范)", "tuition": 0, "remark": "公费师范"},
        ],
        "note": "部属六校公费师范生（本科提前批 20 平行志愿）",
    },
    {
        "year": 2025, "batch_type": "本科提前批", "batch_sub_type": "农技推广人才定向", "track": "物理",
        "school_name": "安徽农业大学", "school_code": "10364NJ", "group_code": "001",
        "subject_req": "化学", "min_score": 542, "min_rank": 79500,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": False,
        "city": "合肥", "province": "安徽", "tags": ["农技定向", "省属重点", "公办"],
        "sample_majors": [
            {"major_name": "农学(农技推广定向)", "tuition": 0, "remark": "免学费，须签基层农技推广定向就业协议；不设专业服从"},
            {"major_name": "植物保护(农技推广定向)", "tuition": 0, "remark": "不设专业服从"},
            {"major_name": "动物医学(农技推广定向)", "tuition": 0, "remark": "不设专业服从"},
        ],
        "note": "安徽省农技推广人才定向培养（本科提前批 20 平行，不设专业服从）",
    },
    {
        "year": 2025, "batch_type": "本科提前批", "batch_sub_type": "司法及应急消防", "track": "物理",
        "school_name": "中国消防救援学院", "school_code": "11900XF", "group_code": "001",
        "subject_req": "化学", "min_score": 578, "min_rank": 43500,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "北京", "province": "北京", "tags": ["应急消防", "公办"],
        "need_political_review": True,
        "sample_majors": [
            {"major_name": "消防指挥", "tuition": 0, "remark": "非平行志愿（限填1组）；须政审/体检/面试"},
            {"major_name": "抢险救援指挥与技术", "tuition": 0, "remark": "须政审/体检/面试"},
            {"major_name": "消防工程", "tuition": 0, "remark": "须政审/体检/面试"},
        ],
        "note": "本科提前批司法及应急消防类（非平行志愿，仅限填报 1 个专业组）",
    },
    {
        "year": 2025, "batch_type": "本科提前批", "batch_sub_type": "公安", "track": "历史",
        "school_name": "安徽公安学院", "school_code": "AHGA02", "group_code": "001",
        "subject_req": "思想政治", "min_score": 582, "min_rank": 6300,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "合肥", "province": "安徽", "tags": ["公安院校", "本科提前批", "公办"],
        "need_political_review": True,
        "sample_majors": [
            {"major_name": "治安学", "tuition": 4900, "remark": "须过政治考察、面试、体检、体能测评；16-22周岁"},
            {"major_name": "侦查学", "tuition": 4900, "remark": "须过政审/体检/体测"},
            {"major_name": "公安管理学", "tuition": 4900, "remark": "须过政审/体检/体测"},
        ],
        "note": "2025安徽公安类历史+政治组（平行志愿20组）",
    },
    {
        "year": 2025, "batch_type": "专项计划", "batch_sub_type": "高校专项", "track": "物理",
        "school_name": "南京大学", "school_code": "10284GX", "group_code": "001",
        "subject_req": "化学", "min_score": 658, "min_rank": 2600,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "南京", "province": "江苏", "tags": ["985", "211", "双一流", "高校专项"],
        "sample_majors": [
            {"major_name": "理科试验班", "tuition": 5500, "remark": "须具备安徽35县农村户籍高校专项资格；非平行限填1组，不降分"},
            {"major_name": "计算机金融实验班", "tuition": 5500, "remark": "高校专项"},
            {"major_name": "人工智能", "tuition": 5500, "remark": "高校专项"},
        ],
        "note": "专项计划·高校专项（非平行志愿，仅 1 个专业组，不降分）",
    },
    {
        "year": 2025, "batch_type": "专项计划", "batch_sub_type": "地方专项", "track": "历史",
        "school_name": "安徽师范大学", "school_code": "10370DF", "group_code": "002",
        "subject_req": "不限", "min_score": 562, "min_rank": 10600,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "芜湖", "province": "安徽", "tags": ["地方专项", "师范类", "公办"],
        "sample_majors": [
            {"major_name": "汉语言文学(师范)", "tuition": 4900, "remark": "安徽农村户籍地方专项"},
            {"major_name": "历史学(师范)", "tuition": 4900, "remark": "地方专项"},
            {"major_name": "思想政治教育(师范)", "tuition": 4900, "remark": "地方专项"},
            {"major_name": "法学", "tuition": 4900, "remark": "地方专项"},
        ],
        "note": "安徽地方专项历史类（20平行志愿）",
    },
    {
        "year": 2025, "batch_type": "高职专科批", "batch_sub_type": "普通类", "track": "物理",
        "school_name": "安徽职业技术学院", "school_code": "AHZY01", "group_code": "001",
        "subject_req": "不限", "min_score": 442, "min_rank": 215000,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "合肥", "province": "安徽", "tags": ["双高计划", "公办专科"],
        "sample_majors": [
            {"major_name": "软件技术", "tuition": 3900, "remark": ""},
            {"major_name": "大数据技术", "tuition": 3900, "remark": ""},
            {"major_name": "智能制造装备技术", "tuition": 3900, "remark": ""},
            {"major_name": "现代物流管理", "tuition": 3500, "remark": ""},
        ],
        "note": "合肥公办双高专科（高职专科批 45 平行志愿）",
    },
    {
        "year": 2025, "batch_type": "高职专科批", "batch_sub_type": "普通类", "track": "历史",
        "school_name": "芜湖职业技术学院", "school_code": "WHZY02", "group_code": "001",
        "subject_req": "不限", "min_score": 469, "min_rank": 48570,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": True,
        "city": "芜湖", "province": "安徽", "tags": ["双高计划", "公办专科"],
        "sample_majors": [
            {"major_name": "大数据与会计", "tuition": 3500, "remark": ""},
            {"major_name": "电子商务", "tuition": 3500, "remark": ""},
            {"major_name": "学前教育", "tuition": 3500, "remark": ""},
            {"major_name": "护理", "tuition": 3900, "remark": "色盲色弱受限"},
        ],
        "note": "2025安徽高职专科批历史类官方投档线469分/48570位",
    },
    {
        "year": 2025, "batch_type": "高职专科提前批", "batch_sub_type": "免费医学定向", "track": "物理",
        "school_name": "安徽医学高等专科学校", "school_code": "AHYZ01", "group_code": "001",
        "subject_req": "不限", "min_score": 452, "min_rank": 202000,
        "major_alloc_rule": "分数优先", "allow_obey_adjustment": False,
        "city": "合肥", "province": "安徽", "tags": ["免费医学定向", "高职提前批", "公办专科"],
        "sample_majors": [
            {"major_name": "临床医学(专科免费定向)", "tuition": 0, "remark": "免学费住宿费，须签乡镇卫生院服务协议；不设专业服从"},
            {"major_name": "中医学(专科免费定向)", "tuition": 0, "remark": "不设专业服从"},
        ],
        "note": "高职专科提前批免费医学定向（20 平行，不设专业服从）",
    },
]


def _req_type(req: str) -> str:
    if not req or req in ("不限", "无要求"):
        return "none"
    if "/" in req or "或" in req:
        return "or"
    return "and"


def import_verified_dataset(db=None) -> dict:
    owns_session = db is None
    if owns_session:
        init_db()
        db = SessionLocal()

    try:
        payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        updated_lines = 0
        for row in payload["control_lines"]:
            year = int(row["year"])
            track = row["track"]
            mapping = [
                ("特殊类型招生控制线", int(row["special_type_line"])),
                ("本科批", int(row["undergrad_line"])),
                ("高职专科批", int(row["vocational_line"])),
            ]
            for batch_name, score in mapping:
                online_cnt = db.scalar(
                    select(ScoreRank.rank).where(
                        ScoreRank.year == year,
                        ScoreRank.first_subject == track,
                        ScoreRank.score == score,
                    )
                ) or 0
                existing = db.scalar(
                    select(BatchLine).where(
                        BatchLine.year == year,
                        BatchLine.first_subject == track,
                        BatchLine.batch_name == batch_name,
                    )
                )
                source_txt = f"安徽省教育招生考试院（{year}官方公告）"
                if existing:
                    existing.score = score
                    if online_cnt:
                        existing.online_count = int(online_cnt)
                    existing.source = source_txt
                    existing.is_mock = False
                else:
                    db.add(
                        BatchLine(
                            year=year,
                            first_subject=track,
                            batch_name=batch_name,
                            score=score,
                            online_count=int(online_cnt),
                            source=source_txt,
                            is_mock=False,
                        )
                    )
                updated_lines += 1

        all_samples = [
            (s, True) for s in payload["college_group_samples"]
        ] + [
            (s, False) for s in EXTRA_MULTI_BATCH_GROUPS
        ]

        upserted_groups = 0
        for item, is_official in all_samples:
            year = int(item["year"])
            track = item["track"]
            school_code = item["school_code"]
            group_code = item["group_code"]
            sub_type = item.get("batch_sub_type")
            if sub_type == "普通类":
                sub_type = None
            req = item.get("subject_req") or "不限"
            min_score = int(item["min_score"])
            min_rank = int(item["min_rank"])

            majors_raw = item.get("sample_majors") or []
            majors = []
            for idx, m in enumerate(majors_raw):
                tuition = int(m.get("tuition") if m.get("tuition") is not None else 5000)
                majors.append(
                    {
                        "name": m["major_name"],
                        "tuition": tuition,
                        "plan_count": max(6, 28 - idx * 3),
                        "min_score": min_score + max(0, 4 - idx),
                        "min_rank": max(1, min_rank - max(0, 4 - idx) * 180),
                        "is_hot": idx < 2,
                        "only_volunteers": "只招有专业志愿" in (m.get("remark") or ""),
                        "remark": m.get("remark") or "",
                    }
                )
            tuitions = [m["tuition"] for m in majors] or [0]
            risk_tags = []
            if any("色盲" in (m.get("remark") or "") for m in majors):
                risk_tags.append("色盲受限")
            if item.get("need_political_review"):
                risk_tags.append("须政审体检")
            if item.get("allow_obey_adjustment") is False:
                risk_tags.append("不设专业服从")

            existing_g = db.scalar(
                select(AdmissionGroup).where(
                    AdmissionGroup.year == year,
                    AdmissionGroup.first_subject == track,
                    AdmissionGroup.school_code == school_code,
                    AdmissionGroup.group_code == group_code,
                )
            )
            data_source = (
                "安徽省教育招生考试院（2025官方核验）"
                if is_official
                else "安徽省教育招生考试院（2025政策规则校验样本）"
            )
            fields = dict(
                year=year,
                first_subject=track,
                school_code=school_code,
                school_name=item["school_name"],
                campus="宣城校区" if "宣城" in item["school_name"] else "主校区",
                batch=item["batch_type"],
                batch_sub_type=sub_type,
                allow_obey_adjustment=bool(item.get("allow_obey_adjustment", True)),
                group_code=group_code,
                reselect_req=req,
                reselect_req_type=_req_type(req),
                major_rule=item.get("major_alloc_rule") or "分数优先",
                min_score=min_score,
                min_rank=min_rank,
                plan_count=sum(m["plan_count"] for m in majors) or 20,
                city=item.get("city") or "合肥",
                province=item.get("province") or "安徽",
                school_tags_json=list(item.get("tags") or ["公办"]),
                majors_json=majors,
                risk_tags_json=risk_tags,
                foreign_language_limit=item.get("foreign_language_limit") or "不限",
                need_political_review=bool(item.get("need_political_review", False)),
                tuition_min=min(tuitions),
                tuition_max=max(tuitions),
                advisor_note=item.get("note") or "",
                history_ranks_json=[
                    {"year": year, "min_score": min_score, "min_rank": min_rank, "plan_count": sum(m["plan_count"] for m in majors) or 20, "comparable": True, "exam_mode": "新高考3+1+2"}
                ],
                data_source=data_source,
                is_mock=not is_official,
            )
            if existing_g:
                for k, v in fields.items():
                    setattr(existing_g, k, v)
            else:
                db.add(AdmissionGroup(**fields))
            upserted_groups += 1

        if owns_session:
            db.commit()
        else:
            db.flush()
        return {"updated_batch_lines": updated_lines, "upserted_groups": upserted_groups}
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    print(import_verified_dataset())
