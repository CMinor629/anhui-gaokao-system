"""P2 核心算法单元测试：选科 AND/OR、密度归一化、等效位次、批次线、概率边界、专业级概率、分档越界校验。"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import database
from app.config import settings
from app.main import app
from app.models import AdmissionGroup, Base, BatchLine, ScoreRank, User
from app.services import recommend_service as rs


def _make_group(**kwargs):
    defaults = {
        "first_subject": "物理",
        "reselect_req": "不限",
        "reselect_req_type": "none",
        "min_rank": 10000,
        "min_score": 600,
        "plan_count": 50,
        "history_ranks_json": [
            {"year": 2024, "min_score": 598, "min_rank": 10200, "plan_count": 45, "comparable": True, "exam_mode": "新高考3+1+2"},
            {"year": 2025, "min_score": 600, "min_rank": 10000, "plan_count": 50, "comparable": True, "exam_mode": "新高考3+1+2"},
        ],
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


@pytest.fixture
def algo_client(tmp_path, monkeypatch):
    engine = database.create_database_engine(f"sqlite:///{(tmp_path / 'algo.db').as_posix()}")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(settings, "qwen_api_key", "")
    Base.metadata.create_all(engine)

    with factory.begin() as db:
        # 构造 2024 和 2025 两年物理类一分一段表（400–700，平滑钟形密度曲线）
        import math
        for year, shift in ((2025, 0), (2024, -4)):
            cum = 0
            for score in range(700, 399, -1):
                cnt = max(10, int(1800 * math.exp(-((score - 475) / 115.0) ** 2)) + shift * 5)
                cum += cnt
                db.add(ScoreRank(year=year, first_subject="物理", score=score, count=cnt, rank=cum))

        # 批次线
        db.add_all([
            BatchLine(year=2025, first_subject="物理", batch_name="特殊类型招生控制线", score=514, online_count=108000, source="仿真", is_mock=True),
            BatchLine(year=2025, first_subject="物理", batch_name="本科批", score=461, online_count=191416, source="仿真", is_mock=True),
            BatchLine(year=2025, first_subject="物理", batch_name="高职专科批", score=200, online_count=310000, source="仿真", is_mock=True),
            BatchLine(year=2024, first_subject="物理", batch_name="本科批", score=465, online_count=188000, source="仿真", is_mock=True),
        ])

        # 考生 1：正常过线考生（540 分）
        r540 = rs.score_to_rank(db, 2025, "物理", 540)
        db.add(User(
            id=1, username="stu540", nickname="540考生", first_subject="物理",
            reselect_subjects_json=["化学", "生物"], score=540, rank=r540, year=2025,
        ))
        # 考生 2：低于本科线考生（450 分）
        r450 = rs.score_to_rank(db, 2025, "物理", 450)
        db.add(User(
            id=2, username="stu450", nickname="450线下考生", first_subject="物理",
            reselect_subjects_json=["化学", "生物"], score=450, rank=r450, year=2025,
        ))

        # 构造带专业级分差的专业组（组最低分 540，前 6 个热门专业分 562–575，冷门专业 540）
        hot_majors = [
            {"code": "080901", "name": "计算机科学与技术", "tuition": 5500, "plan_count": 10, "min_score": 575, "min_rank": rs.score_to_rank(db, 2025, "物理", 575), "is_hot": True},
            {"code": "080902", "name": "软件工程", "tuition": 5500, "plan_count": 10, "min_score": 572, "min_rank": rs.score_to_rank(db, 2025, "物理", 572), "is_hot": True},
            {"code": "080717", "name": "人工智能", "tuition": 5500, "plan_count": 8, "min_score": 570, "min_rank": rs.score_to_rank(db, 2025, "物理", 570), "is_hot": True},
            {"code": "080701", "name": "电子信息工程", "tuition": 5500, "plan_count": 12, "min_score": 568, "min_rank": rs.score_to_rank(db, 2025, "物理", 568), "is_hot": True},
            {"code": "080801", "name": "自动化", "tuition": 5500, "plan_count": 10, "min_score": 565, "min_rank": rs.score_to_rank(db, 2025, "物理", 565), "is_hot": True},
            {"code": "080601", "name": "电气工程及其自动化", "tuition": 5500, "plan_count": 10, "min_score": 562, "min_rank": rs.score_to_rank(db, 2025, "物理", 562), "is_hot": True},
            {"code": "080401", "name": "材料科学与工程", "tuition": 5000, "plan_count": 15, "min_score": 540, "min_rank": r540, "is_hot": False},
        ]
        db.add(AdmissionGroup(
            id=101, year=2025, first_subject="物理", school_code="10359", school_name="测试工大",
            group_code="101", reselect_req="化学", reselect_req_type="and",
            min_score=540, min_rank=r540, plan_count=75, city="合肥", province="安徽",
            school_tags_json=["211"], majors_json=hot_majors, risk_tags_json=[],
            history_ranks_json=[
                {"year": 2024, "min_score": 538, "min_rank": r540 + 500, "plan_count": 70, "comparable": True, "exam_mode": "新高考3+1+2"},
                {"year": 2025, "min_score": 540, "min_rank": r540, "plan_count": 75, "comparable": True, "exam_mode": "新高考3+1+2"},
            ],
        ))
        # 2024 年专业组用于验证 auto_fill 按 profile.year 筛选（P0-8）
        r540_2024 = rs.score_to_rank(db, 2024, "物理", 540)
        db.add(AdmissionGroup(
            id=201, year=2024, first_subject="物理", school_code="10357", school_name="2024专属测试校",
            group_code="201", reselect_req="不限", reselect_req_type="none",
            min_score=540, min_rank=r540_2024, plan_count=50, city="合肥", province="安徽",
            school_tags_json=["省属重点"],
            majors_json=[{"name": "数学与应用数学", "tuition": 5000, "min_score": 540, "min_rank": r540_2024}],
            risk_tags_json=[],
            history_ranks_json=[{"year": 2024, "min_score": 540, "min_rank": r540_2024, "plan_count": 50, "comparable": True, "exam_mode": "新高考3+1+2"}],
        ))

    with TestClient(app) as c:
        yield c, factory
    engine.dispose()


def test_eligible_and_or_none_and_variants():
    # none 及变体
    for raw in ("不限", "不限选考科目", "无要求", "不提科目要求", "  不限  "):
        assert rs.eligible(_make_group(reselect_req=raw, reselect_req_type="none"), "物理", ["思想政治", "地理"])
    assert rs.eligible(_make_group(reselect_req="不限选考科目", reselect_req_type=""), "物理", ["思想政治", "地理"])

    # and 全命中 vs 部分命中
    g_and = _make_group(reselect_req="化学+生物", reselect_req_type="and")
    assert rs.eligible(g_and, "物理", ["化学", "生物"]) is True
    assert rs.eligible(g_and, "物理", ["化学", "地理"]) is False
    # 生物学别名兼容
    assert rs.eligible(_make_group(reselect_req="化学+生物学", reselect_req_type="and"), "物理", ["化学", "生物"]) is True

    # or 命中一个 vs 全不命中
    g_or_slash = _make_group(reselect_req="化学/生物", reselect_req_type="or")
    g_or_cn = _make_group(reselect_req="化学或生物", reselect_req_type="or")
    assert rs.eligible(g_or_slash, "物理", ["化学", "地理"]) is True
    assert rs.eligible(g_or_cn, "物理", ["思想政治", "生物"]) is True
    assert rs.eligible(g_or_slash, "物理", ["思想政治", "地理"]) is False
    assert rs.eligible(g_or_cn, "物理", ["思想政治", "地理"]) is False

    # 首选科目不符直接拒绝
    assert rs.eligible(_make_group(first_subject="历史"), "物理", ["化学", "生物"]) is False


def test_density_aware_factor_four_score_points(algo_client):
    _, factory = algo_client
    with factory() as db:
        snapshots = {}
        for user_score in (480, 540, 600, 660):
            u_rank = rs.score_to_rank(db, 2025, "物理", user_score)
            # 目标院校比考生高 5 分
            target_rank = rs.score_to_rank(db, 2025, "物理", user_score + 5)
            old_f, old_tag, old_macro = rs.gradient(target_rank, u_rank)
            sf, nf, eq_gap, new_tag, new_macro = rs.density_aware_factor(
                db, 2025, "物理", target_rank, u_rank
            )
            snapshots[user_score] = (old_f, old_tag, nf, eq_gap, new_tag, new_macro)
            assert sf == old_f
            # 比考生高 5 分时，等效分差应稳定在 -5 左右，normalized_factor 约 0.80（低冲击）
            assert -5.5 <= eq_gap <= -4.0
            assert 0.76 <= nf <= 0.84
            assert new_macro == "冲"
        # 480 分段旧算法会把高 5 分误判为“稳”(old_f >= 0.90)，新算法一致判为“冲”
        assert snapshots[480][0] >= 0.90
        assert snapshots[480][5] == "冲"


def test_equivalent_rank_comparable_and_2023_rejected(algo_client):
    client, _ = algo_client
    # 2023 年老高考不可比 -> equivalent_rank is None
    r_old = client.get("/api/equivalent-rank", params={
        "source_year": 2023, "target_year": 2025, "first_subject": "物理", "rank": 10000,
    })
    assert r_old.status_code == 200
    d_old = r_old.json()
    assert d_old["comparable"] is False and d_old["equivalent_rank"] is None

    # 2024 -> 2025 可比换算
    r_ok = client.get("/api/equivalent-rank", params={
        "source_year": 2024, "target_year": 2025, "first_subject": "物理", "rank": 20000,
    })
    assert r_ok.status_code == 200
    d_ok = r_ok.json()
    assert d_ok["comparable"] is True
    assert d_ok["equivalent_rank"] is not None and d_ok["source_score"] is not None


def test_batch_line_warnings_and_auto_fill_block_and_year(algo_client):
    client, _ = algo_client
    # GET /api/batch-line
    bl = client.get("/api/batch-line", params={"year": 2025, "first_subject": "物理"})
    assert bl.status_code == 200 and len(bl.json()) == 3

    # 低于本科线考生（user 2, 450分）：recommend 返回 high 警告，auto_fill 被阻止，risk-check 含 high 警告
    rank450 = client.get("/api/score-to-rank", params={"year": 2025, "first_subject": "物理", "score": 450}).json()["rank"]
    rec = client.post("/api/recommend", json={
        "year": 2025, "first_subject": "物理", "reselect_subjects": ["化学", "生物"], "rank": rank450,
    }).json()
    assert any(w["type"] == "below_batch_line" and w["level"] == "high" for w in rec["batch_warnings"])
    assert rec["disclaimer"] == rs.DISCLAIMER

    from app.services import auth_service
    h1 = {"Authorization": f"Bearer {auth_service.create_token(1)}"}
    h2 = {"Authorization": f"Bearer {auth_service.create_token(2)}"}

    plan2 = client.post("/api/plans", headers=h2, json={"plan_name": "线下方案"}).json()
    rc = client.post(f"/api/plans/{plan2['id']}/risk-check", headers=h2).json()
    assert any(w["type"] == "below_batch_line" and w["level"] == "high" for w in rc["warnings"])

    af_block = client.post(f"/api/plans/{plan2['id']}/auto-fill", headers=h2, json={"target_count": 5})
    assert af_block.status_code == 422

    # 验证 P0-8：将 user 1 切换到 2024 年后，auto_fill 应使用 2024 年专业组（id=201）
    upd = client.put("/api/users/1/profile", headers=h1, json={
        "year": 2024, "first_subject": "物理", "reselect_subjects": ["化学", "生物"], "score": 540,
    })
    assert upd.status_code == 200 and upd.json()["year"] == 2024
    plan1 = client.post("/api/plans", headers=h1, json={"plan_name": "2024方案"}).json()
    filled = client.post(f"/api/plans/{plan1['id']}/auto-fill", headers=h1, json={"target_count": 5})
    assert filled.status_code == 200
    assert [i["group_id"] for i in filled.json()["items"]] == [201]


def test_admission_probability_never_zero_or_hundred():
    g = _make_group()
    for nf in (-10.0, 0.0, 0.2, 0.85, 1.0, 1.15, 2.5, 50.0):
        for dens in (None, 10.0, 500.0, 3000.0):
            p = rs.admission_probability(g, nf, dens)
            assert 1.0 <= p <= 99.0


def test_major_chance_all_hot_majors_high_adjustment_risk(algo_client):
    client, _ = algo_client
    rank540 = client.get("/api/score-to-rank", params={"year": 2025, "first_subject": "物理", "score": 540}).json()["rank"]
    hot_6 = [
        "计算机科学与技术", "软件工程", "人工智能",
        "电子信息工程", "自动化", "电气工程及其自动化",
    ]
    res = client.post("/api/groups/101/major-chance", json={
        "rank": rank540, "first_subject": "物理", "selected_majors": hot_6, "year": 2025,
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["adjustment_risk"] == "high"
    assert body["worst_case_major"] == "材料科学与工程"
    assert body["disclaimer"] == rs.DISCLAIMER
    assert all(1.0 <= m["admit_probability"] <= 99.0 for m in body["majors"])


def test_score_to_rank_out_of_bounds_422_and_range_clamped(algo_client):
    client, _ = algo_client
    r750 = client.get("/api/score-to-rank", params={"year": 2025, "first_subject": "物理", "score": 750})
    assert r750.status_code == 422
    r200 = client.get("/api/score-to-rank", params={"year": 2025, "first_subject": "物理", "score": 200})
    assert r200.status_code == 422

    # score-rank/range 保留 clamp 并标注 is_clamped=True
    sr = client.get("/api/score-rank/range", params={"year": 2025, "first_subject": "物理", "score": 750})
    assert sr.status_code == 200 and sr.json()["is_clamped"] is True
