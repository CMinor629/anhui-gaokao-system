import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.database import create_database_engine, init_db
from app.models import AdmissionGroup, School
from etl.import_real_data import import_real_file


def _make_memory_db():
    eng = create_database_engine("sqlite:///:memory:")
    init_db(eng)
    return sessionmaker(bind=eng)()


def test_import_real_csv_syncs_2024_2025_history_and_purges_mock(tmp_path: Path):
    db_session = _make_memory_db()
    try:
        # 预置 1 条仿真数据，验证 purge_mock 可安全清理
        db_session.add(
            AdmissionGroup(
                year=2025,
                first_subject="物理",
                school_code="MOCK01",
                school_name="仿真测试大学",
                group_code="001",
                reselect_req="不限",
                min_score=500,
                min_rank=100000,
                plan_count=20,
                city="合肥",
                province="安徽",
                school_tags_json=[],
                majors_json=[],
                risk_tags_json=[],
                history_ranks_json=[],
                is_mock=True,
            )
        )
        db_session.commit()

        csv_path = tmp_path / "anhui_real.csv"
        csv_path.write_text(
            "\n".join(
                [
                    "year,first_subject,batch,batch_sub_type,school_code,school_name,group_code,province,city,nature,reselect_req,min_score,min_rank,plan_count,tuition_min,tuition_max,major_rule,allow_obey_adjustment,foreign_language_limit,need_political_review,school_tags,risk_tags,physical_exam_reqs,majors,advisor_note,data_source",
                    "2024,物理,本科批,,10359,合肥工业大学,999,安徽,合肥,公办,化学,615,17800,120,5500,5500,分数优先,true,不限,false,211|双一流,,,计算机科学与技术|软件工程,2024真线,安徽省教育招生考试院（2024官方投档线）",
                    "2025,物理,本科批,,10359,合肥工业大学,999,安徽,合肥,公办,化学,618,17200,125,5500,5500,分数优先,true,不限,false,211|双一流,,,计算机科学与技术|软件工程,2025真线,安徽省教育招生考试院（2025官方投档线）",
                ]
            ),
            encoding="utf-8",
        )

        # 先 dry-run 校验
        dry = import_real_file(csv_path, db=db_session, dry_run=True)
        assert dry["error_count"] == 0
        assert dry["valid_rows"] == 2
        assert dry["inserted"] == 0

        # 正式导入 + 跨年历史联动 + 清理未引用 mock
        res = import_real_file(csv_path, db=db_session, sync_history=True, purge_mock=True)
        assert res["error_count"] == 0
        assert res["inserted"] == 2
        assert res["history_synced"] == 2
        assert res["purge_result"]["purged"] == 1

        g2025 = db_session.scalar(
            select(AdmissionGroup).where(
                AdmissionGroup.year == 2025,
                AdmissionGroup.school_code == "10359",
                AdmissionGroup.group_code == "999",
            )
        )
        assert g2025 is not None
        assert g2025.is_mock is False
        assert g2025.school_id is not None
        assert g2025.history_ranks_json == [
            {"year": 2024, "min_score": 615, "min_rank": 17800},
            {"year": 2025, "min_score": 618, "min_rank": 17200},
        ]

        school = db_session.scalar(select(School).where(School.school_code == "10359"))
        assert school is not None
        assert school.is_mock is False

        # 幂等重跑
        res2 = import_real_file(csv_path, db=db_session, sync_history=True, purge_mock=False)
        assert res2["inserted"] == 0
        assert res2["updated"] == 2
    finally:
        db_session.close()


def test_import_real_json_rejects_invalid_rows(tmp_path: Path):
    db_session = _make_memory_db()
    try:
        bad_json = tmp_path / "bad.json"
        bad_json.write_text(
            json.dumps([{"year": 2020, "first_subject": "理科", "school_code": "", "min_score": 900}]),
            encoding="utf-8",
        )
        res = import_real_file(bad_json, db=db_session)
        assert res["error_count"] == 1
        assert res["inserted"] == 0
    finally:
        db_session.close()
