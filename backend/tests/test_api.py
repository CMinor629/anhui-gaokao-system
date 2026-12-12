from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app import database
from app.config import settings
from app.main import app
from app.models import AdmissionGroup, Base, ScoreRank, User
from app.services import ai_service, auth_service
from app.services.plan_service import plan_limit
from app.services.recommend_service import gradient, tie_break_key


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = database.create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(settings, "qwen_api_key", "")
    Base.metadata.create_all(engine)
    with factory.begin() as db:
        db.add(User(
            id=1, username="student", nickname="测试考生", first_subject="物理",
            score=600, rank=100, reselect_subjects_json=["化学", "生物"],
        ))
        for subject in ("物理", "历史"):
            for score, rank in [(400, 50000), (590, 140), (595, 120), (600, 100), (605, 80), (610, 60), (700, 1)]:
                db.add(ScoreRank(year=2025, first_subject=subject, score=score, rank=rank))
        for idx in range(1, 53):
            req = {3: "化学", 4: "化学+生物"}.get(idx, "不限")
            majors = [{"name": "软件工程", "tuition": 6000}]
            if idx == 1:
                majors = [{"name": "软件工程", "tuition": 42000}, {"name": "计算机科学与技术", "tuition": 42000}]
            elif idx == 2:
                majors = [{"name": "计算机科学与技术", "tuition": 5500}, {"name": "自动化", "tuition": 5500}]
            elif idx == 3:
                majors = [{"name": "临床医学", "tuition": 6000}, {"name": "药学", "tuition": 6000}]
            db.add(AdmissionGroup(
                id=idx, year=2025, first_subject="历史" if idx == 5 else "物理",
                school_name=f"院校{idx}", school_code=f"SC{idx:03d}", group_code="101",
                reselect_req=req, min_rank={1: 103, 2: 80, 3: 120, 4: 170}.get(idx, 110),
                min_score=600, plan_count=10 + idx, city="合肥" if idx <= 5 else "南京",
                province="安徽" if idx <= 5 else "江苏",
                school_tags_json=["211"] if idx <= 4 else ["双非"],
                majors_json=majors,
                risk_tags_json=["中外合办"] if idx == 1 else (["色盲色弱受限"] if idx == 3 else []),
                history_ranks_json=[
                    {"year": 2023, "min_score": 598, "min_rank": 105},
                    {"year": 2024, "min_score": 600, "min_rank": 102},
                    {"year": 2025, "min_score": 602, "min_rank": 100},
                ],
            ))
    with TestClient(app, headers={"Authorization": f"Bearer {auth_service.create_token(1)}"}) as c:
        yield c
    engine.dispose()


def create(client, name="测试方案", headers=None, user_id=1):
    payload = {"plan_name": name}
    r = client.post("/api/plans", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return f"/api/plans/{r.json()['id']}"


def add(client, path, gid, headers=None):
    r = client.post(path + "/items", json={"group_id": gid}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["items"]


def test_grade_boundaries():
    expected = [
        (39, "难冲击", "难冲"), (40, "高冲击", "冲"), (64, "高冲击", "冲"),
        (65, "低冲击", "冲"), (84, "低冲击", "冲"), (85, "低稳妥", "稳"),
        (99, "低稳妥", "稳"), (100, "高稳妥", "稳"), (114, "高稳妥", "稳"),
        (115, "低保底", "保"), (134, "低保底", "保"), (135, "高保底", "保"),
        (165, "高保底", "保"), (166, "超保底", "超保"),
    ]
    for rank, tag, macro in expected:
        assert gradient(rank, 100) == (rank / 100, tag, macro)
    assert gradient(396, 1000) == (0.40, "高冲击", "冲")
    assert gradient(1, 0) == (1, "高稳妥", "稳")


def test_auth_register_login_and_isolation(client):
    reg = client.post("/api/auth/register", json={
        "username": "parent_zhang",
        "password": "password123",
        "nickname": "张同学家长",
        "first_subject": "物理",
        "reselect_subjects": ["化学", "生物"],
        "score": 600,
    })
    assert reg.status_code == 201, reg.text
    data = reg.json()
    token = data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert data["user"]["username"] == "parent_zhang"
    assert data["user"]["rank"] == 100

    # Duplicate username blocked
    dup = client.post("/api/auth/register", json={
        "username": "parent_zhang", "password": "password123",
        "first_subject": "物理", "reselect_subjects": ["化学", "生物"], "score": 600,
    })
    assert dup.status_code == 409

    # Login works and wrong password rejected
    assert client.post("/api/auth/login", json={"username": "parent_zhang", "password": "wrong"}).status_code == 401
    login = client.post("/api/auth/login", json={"username": "parent_zhang", "password": "password123"})
    assert login.status_code == 200 and login.json()["user"]["nickname"] == "张同学家长"

    # Me & Profile update
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["username"] == "parent_zhang"
    upd = client.post("/api/auth/me/profile", headers=headers, json={
        "first_subject": "物理",
        "reselect_subjects": ["化学", "地理"],
        "score": 605,
        "budget_max": 10000,
        "health_limits": ["色盲色弱受限"],
        "preferred_region": "安徽省内",
    })
    assert upd.status_code == 200
    assert upd.json()["budget_max"] == 10000 and upd.json()["health_limits"] == ["色盲色弱受限"]

    # Isolation: user 1's plan cannot be read by parent_zhang
    user1_plan = create(client, "用户1方案")
    assert client.get(user1_plan, headers=headers).status_code == 403

    # Demo login
    demo = client.post("/api/auth/demo")
    assert demo.status_code == 200 and demo.json()["access_token"]


def test_recommend_filters_and_compare(client):
    query = dict(
        first_subject="物理", reselect_subjects=["生物", "地理"], rank=100,
        city="合肥", school_tag="211", keyword="软件", sort_by="min_rank",
    )
    result = client.post("/api/recommend", json=query).json()
    assert [g["id"] for g in result["items"]] == [1]  # only group 1 has 软件工程 in 1..2

    # Test fit sort & 5-bucket counts
    fit_res = client.post("/api/recommend", json=dict(
        first_subject="物理", reselect_subjects=["化学", "生物"], rank=100,
        region="安徽省内", sort_by="fit",
    )).json()
    assert fit_res["items"][0]["id"] == 1  # factor 1.03 is closest to 1.0
    assert set(fit_res["gradient_counts"].keys()) == {"难冲", "冲", "稳", "保", "超保"}
    assert sum(fit_res["gradient_counts"].values()) == fit_res["total"]

    # Test max_tuition, exclude_keyword, exclude_risk_tags
    filtered = client.post("/api/recommend", json=dict(
        first_subject="物理", reselect_subjects=["化学", "生物"], rank=100,
        region="安徽省内", max_tuition=10000, exclude_risk_tags=["色盲色弱受限"],
    )).json()
    returned_ids = {g["id"] for g in filtered["items"]}
    assert 1 not in returned_ids  # 42000 > 10000
    assert 3 not in returned_ids  # 色盲色弱受限
    assert 2 in returned_ids

    # Dynamic filters endpoint
    opts = client.get("/api/filters", params={"year": 2025, "first_subject": "物理"}).json()
    assert "安徽" in opts["provinces"] and "合肥" in opts["cities"] and "双非" in opts["school_tags"]

    # Compare
    groups = client.post("/api/groups/compare", json={"group_ids": [3, 1]}).json()
    assert groups == [client.get(f"/api/groups/{i}").json() for i in (3, 1)]
    assert client.post("/api/groups/compare", json={"group_ids": [1, 1]}).status_code == 422


def test_majors_schools_and_score_range(client):
    cat = client.get("/api/majors/categories", params={"year": 2025, "first_subject": "物理"}).json()
    assert len(cat["categories"]) >= 2
    assert any(m["name"] == "计算机科学与技术" for m in cat["hot_majors"])

    ms = client.post("/api/majors/groups", json={
        "major_name": "计算机科学与技术",
        "first_subject": "物理",
        "reselect_subjects": ["化学", "生物"],
        "rank": 100,
    }).json()
    assert ms["total"] == 2 and ms["eligible_count"] == 2
    assert ms["items"][0]["other_majors"]

    schools = client.get("/api/schools", params={"year": 2025, "province": "安徽"}).json()
    assert len(schools) == 5
    detail = client.get("/api/schools/SC001", params={"year": 2025}).json()
    assert detail["school_name"] == "院校1" and len(detail["groups"]) == 1

    sr = client.get("/api/score-rank/range", params={
        "year": 2025, "first_subject": "物理", "score": 600, "span": 10,
    }).json()
    assert sr["rank"] == 100 and len(sr["simulations"]) == 5


def test_profile_and_rank(client):
    path = create(client)
    add(client, path, 3)
    params = {"year": 2025, "first_subject": "物理"}
    for score, rank in [(400, 50000), (600, 100), (700, 1)]:
        assert client.get("/api/score-to-rank", params=dict(params, score=score)).json() == {
            "score": score, "rank": rank}
    # P3-1: 超出分档表范围不再静默截断，返回 422
    assert client.get("/api/score-to-rank", params=dict(params, score=350)).status_code == 422
    assert client.get("/api/score-to-rank", params=dict(params, score=730)).status_code == 422
    assert client.get("/api/score-to-rank", params=dict(params, score=600, year=2024)).status_code == 404
    body = dict(first_subject="历史", reselect_subjects=["地理", "生物"], score=700)
    r = client.put("/api/users/1/profile", json=body)
    assert r.status_code == 200 and r.json()["rank"] == 1
    assert r.json() == client.get("/api/users/1").json()
    assert client.get(path).json()["items"][0]["safety_factor"] == 120
    assert "subject_mismatch" in {w["type"] for w in client.post(path + "/risk-check").json()["warnings"]}
    assert client.post(path + "/items", json={"group_id": 2}).status_code == 422
    assert client.put("/api/users/1/profile", json=dict(body, reselect_subjects=["地理"] * 2)).status_code == 422


def test_plan_lifecycle_auto_sort_fill_majors_export_and_favorites(client):
    a, b = create(client), create(client, "另一个方案")
    assert len(client.get("/api/plans?user_id=1").json()) == 2
    add(client, a, 1)  # min_rank 103
    first, second = add(client, a, 2)  # min_rank 80
    other = add(client, b, 1)[0]
    assert client.post(a + "/items", json={"group_id": 1}).status_code == 409
    assert client.put(a + "/reorder", json={"item_ids": [other["id"], first["id"]]}).status_code == 422
    assert client.delete(a + f"/items/{other['id']}").status_code == 404

    # Auto sort fixes inversion (group 2 rank 80 before group 1 rank 103)
    sorted_plan = client.post(a + "/auto-sort").json()
    assert [i["group_id"] for i in sorted_plan["items"]] == [2, 1]

    # Update item majors & obey_adjustment
    item1_id = sorted_plan["items"][1]["id"]
    bad = client.post(a + f"/items/{item1_id}/majors", json={
        "selected_majors": ["不存在的专业"], "obey_adjustment": False,
    })
    assert bad.status_code == 422
    ok = client.post(a + f"/items/{item1_id}/majors", json={
        "selected_majors": ["计算机科学与技术", "软件工程"], "obey_adjustment": False,
    }).json()
    updated = next(i for i in ok["items"] if i["id"] == item1_id)
    assert updated["selected_majors"] == ["计算机科学与技术", "软件工程"] and updated["obey_adjustment"] is False

    # POST comment compatibility
    client.post(a + f"/items/{item1_id}/comment", json={"advisor_comment": "核对学费"}).raise_for_status()
    assert client.get(a).json()["items"][1]["advisor_comment"] == "核对学费"

    # Excel export
    exp = client.get(a + "/export")
    assert exp.status_code == 200
    wb = load_workbook(BytesIO(exp.content))
    ws = wb.active
    assert ws.cell(1, 1).value == "志愿序号"
    assert ws.max_row == 3

    # Auto fill
    filled = client.post(b + "/auto-fill", json={
        "strategy": "balanced", "target_count": 10, "replace_existing": True,
    }).json()
    assert len(filled["items"]) == 10
    ranks = [i["group"]["min_rank"] for i in filled["items"]]
    assert ranks == sorted(ranks)

    # Favorites toggle
    fav1 = client.post("/api/favorites/toggle", json={"user_id": 1, "group_id": 2}).json()
    assert fav1["favorited"] is True and fav1["group_ids"] == [2]
    assert len(client.get("/api/favorites?user_id=1").json()) == 1
    fav2 = client.post("/api/favorites/toggle", json={"user_id": 1, "group_id": 2}).json()
    assert fav2["favorited"] is False and fav2["group_ids"] == []

    # Rename & delete
    assert client.patch(a, json={"plan_name": "新方案"}).json()["plan_name"] == "新方案"
    assert client.delete(a).status_code == 204
    assert client.get(a).status_code == 404


def test_capacity_and_concurrent_add(client):
    path = create(client)
    for group_id in range(6, 50):
        add(client, path, group_id)
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(lambda i: client.post(path + "/items", json={"group_id": i}).status_code, [50, 51]))
    assert sorted(outcomes) == [201, 409]
    assert len(client.get(path).json()["items"]) == 45
    assert client.post(path + "/risk-check").json()["summary"]["remaining_count"] == 0


def test_eight_risk_rules_and_mock_report(client):
    # Update user with budget and health limit
    client.put("/api/users/1/profile", json={
        "first_subject": "物理",
        "reselect_subjects": ["化学", "生物"],
        "score": 600,
        "budget_max": 10000,
        "health_limits": ["色盲色弱受限"],
    }).raise_for_status()

    path = create(client)
    items = add(client, path, 1)  # 42000 tuition, 中外合办, min_rank 103
    add(client, path, 2)  # min_rank 80 (inversion!)
    add(client, path, 3)  # 色盲色弱受限 (health conflict!)
    client.post(path + f"/items/{items[0]['id']}/majors", json={
        "selected_majors": ["软件工程"], "obey_adjustment": False,
    }).raise_for_status()

    report = client.post(path + "/risk-check").json()
    warning_types = {w["type"] for w in report["warnings"]}
    assert {
        "order_inversion", "risk_tags", "gradient_gap", "quantity",
        "disobey_adjustment", "health_conflict", "tuition_over_budget",
    }.issubset(warning_types)

    answer = client.post(path + "/ai-diagnose").json()
    assert answer["mode"] == "mock"
    assert all(s in answer["report"] for s in ("整体策略评价", "主要风险点", "调整建议", "服从专业调剂"))
    assert client.get(path).json()["ai_report"] == answer["report"]
    add(client, path, 4)
    assert client.get(path).json()["ai_report"] is None


def test_qwen_context_and_failure(client, monkeypatch):
    import json
    from unittest.mock import MagicMock

    path = create(client)
    add(client, path, 1)
    sdk = MagicMock()
    monkeypatch.setattr(settings, "qwen_api_key", "test")
    monkeypatch.setattr(ai_service, "OpenAI", sdk)
    call = sdk.return_value.__enter__.return_value.chat.completions.create
    call.return_value.choices = [SimpleNamespace(message=SimpleNamespace(content="整体策略评价\n主要风险点\n调整建议"))]
    answer = client.post(path + "/ai-diagnose").json()
    assert answer["mode"] == "qwen" and client.get(path).json()["ai_report"] == answer["report"]
    context = json.loads(call.call_args.kwargs["messages"][1]["content"])
    assert context["items"][0]["group"] == client.get("/api/groups/1").json()
    assert context["profile"]["score"] == 600 and context["risk_check"]["summary"]["filled_count"] == 1
    call.side_effect = TimeoutError("模拟网络超时")
    answer = client.post(path + "/ai-diagnose").json()
    assert answer["mode"] == "mock" and client.get(path).json()["ai_report"] == answer["report"]


def test_sqlite_legacy_migration(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    eng = database.create_database_engine(f"sqlite:///{legacy_db.as_posix()}")
    with eng.begin() as conn:
        conn.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(100) UNIQUE, "
            "openid VARCHAR(128), role VARCHAR(16), first_subject VARCHAR(8), "
            "reselect_subjects_json JSON, score INTEGER, rank INTEGER, created_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE volunteer_plan_items (id INTEGER PRIMARY KEY, plan_id INTEGER, "
            "group_id INTEGER, order_no INTEGER, safety_factor FLOAT, gradient_tag VARCHAR(32), "
            "advisor_comment TEXT)"
        ))
    database.init_db(eng)
    with eng.begin() as conn:
        user_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)"))}
        item_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(volunteer_plan_items)"))}
    assert {"password_hash", "budget_max", "health_limits_json", "preferred_region"}.issubset(user_cols)
    assert {"selected_majors_json", "obey_adjustment"}.issubset(item_cols)
    eng.dispose()


def test_health_and_cors(client):
    h = client.get("/api/health")
    assert h.json() == {"status": "ok"}
    assert h.headers.get("x-request-id")

    # 白名单域名允许跨域，非白名单域名拒绝
    ok_r = client.options("/api/recommend", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert ok_r.status_code == 200
    assert ok_r.headers["access-control-allow-origin"] == "http://localhost:5173"

    bad_r = client.options("/api/recommend", headers={
        "Origin": "https://evil.example.org",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert "access-control-allow-origin" not in bad_r.headers


def test_p0_security_versioned_limits_and_tie_break(client):
    # 1. 匿名请求敏感接口一律 401（禁止用 user_id 冒充）
    with TestClient(app) as anon:
        assert anon.get("/api/plans?user_id=1").status_code == 401
        assert anon.post("/api/plans", json={"user_id": 1, "plan_name": "越权"}).status_code == 401
        assert anon.get("/api/favorites?user_id=1").status_code == 401
        assert anon.get("/api/users/1").status_code == 401

    # 2. 分年份批次上限：2024 公安非平行 1 个 vs 2025 公安平行 20 个
    p_police = SimpleNamespace(batch_type="本科提前批", batch_sub_type="公安")
    assert plan_limit(p_police, year=2024) == 1
    assert plan_limit(p_police, year=2025) == 20

    # 3. 安徽官方 5 级同分排序：语数之和优先于单科最高
    k_a = tie_break_key(600, {"语文": 115, "数学": 135, "外语": 120, "物理": 80, "化学": 80, "生物": 70}, "物理", ["化学", "生物"])
    k_b = tie_break_key(600, {"语文": 100, "数学": 145, "外语": 130, "物理": 85, "化学": 75, "生物": 65}, "物理", ["化学", "生物"])
    assert k_a > k_b  # 语数之和 250 > 245



def test_batch_filter_options_and_multiselect(client):
    with database.SessionLocal.begin() as db:
        for i in (1, 2, 3, 6):
            group = db.get(AdmissionGroup, i)
            group.school_tags_json = [*group.school_tags_json, "民办" if i == 1 else "公办"]
        group = db.get(AdmissionGroup, 7)
        group.batch = "本科提前批"
        group.batch_sub_type = "公安"
    subject = dict(first_subject="物理", reselect_subjects=["生物", "地理"])
    params = dict(**subject, batch_type="本科批")
    opts = client.get("/api/filters", params=params).json()
    assert opts["cities_by_province"]["安徽"] == ["合肥"]
    assert "临床医学" not in opts["popular_majors"]
    assert "公安" not in opts["admission_modes"]
    assert set(opts["admission_modes"]) == {"普通招生", "中外合作办学"}
    early = client.get("/api/filters", params={**subject, "batch_type": "本科提前批"}).json()
    assert early["admission_modes"] == ["公安"]
    assert early["cities_by_province"] == {"江苏": ["南京"]}

    query = dict(**params, rank=100, major_names=["软件工程", "自动化"],
                 school_levels=["211", "双非"], school_types=["公办"],
                 locations=[{"province": "安徽"}, {"province": "江苏", "city": "南京"}],
                 admission_modes=["普通招生"], page_size=1)
    result = client.post("/api/recommend", json=query).json()
    assert result["total"] == sum(result["gradient_counts"].values()) == 2
    ids = {result["items"][0]["id"], client.post("/api/recommend", json={**query, "page": 2}).json()["items"][0]["id"]}
    assert ids == {2, 6}
    query.update(school_types=["民办"], admission_modes=["中外合作办学"])
    assert client.post("/api/recommend", json=query).json()["items"][0]["id"] == 1
    query.update(locations=[{"province": "江苏", "city": "合肥"}])
    assert client.post("/api/recommend", json=query).json()["total"] == 0


def test_batch_separation(client):
    with database.SessionLocal.begin() as db:
        db.get(AdmissionGroup, 2).batch = "高职专科批"
    regular = create(client)
    assert client.post(regular + "/items", json={"group_id": 2}).status_code == 422
    plan = client.post("/api/plans", json={"plan_name": "专科", "batch_type": "高职专科批"}).json()
    vocational = f"/api/plans/{plan['id']}"
    assert client.post(vocational + "/items", json={"group_id": 1}).status_code == 422
    assert add(client, vocational, 2)[0]["group_id"] == 2
    assert not client.get(regular).json()["items"]
