import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import database
from app.config import settings
from app.main import app
from app.models import AdmissionGroup, Base, BatchLine, ScoreRank, User


@pytest.fixture
def sim_client(tmp_path, monkeypatch):
    engine = database.create_database_engine(f"sqlite:///{(tmp_path / 'sim.db').as_posix()}")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(settings, "qwen_api_key", "")
    Base.metadata.create_all(engine)

    with factory.begin() as db:
        # 2025 物理类一分一段（每分 200 人，540 分对应位次 42000）
        for score in range(400, 681):
            rank = max(1, (680 - score) * 200 + 100)
            db.add(ScoreRank(year=2025, first_subject="物理", score=score, count=200, rank=rank))

        db.add(BatchLine(year=2025, first_subject="物理", batch_name="本科批", score=461, online_count=160000))
        db.add(BatchLine(year=2025, first_subject="物理", batch_name="特殊类型招生控制线", score=514, online_count=85000))

        # 考生 1：物理类 540 分（位次 28100），化学+生物，英语
        db.add(
            User(
                id=1,
                username="sim_student",
                nickname="模拟考生",
                first_subject="物理",
                reselect_subjects_json=["化学", "生物"],
                score=540,
                rank=28100,
                year=2025,
                foreign_language="英语",
            )
        )
        # 考生 2：日语考生
        db.add(
            User(
                id=2,
                username="jp_student",
                nickname="日语考生",
                first_subject="物理",
                reselect_subjects_json=["化学", "生物"],
                score=540,
                rank=28100,
                year=2025,
                foreign_language="日语",
            )
        )
        # 考生 3：未过本科线考生（440 分）
        db.add(
            User(
                id=3,
                username="below_line_student",
                nickname="线下考生",
                first_subject="物理",
                reselect_subjects_json=["化学", "生物"],
                score=440,
                rank=48100,
                year=2025,
                foreign_language="英语",
            )
        )

        # 1..10: 顶尖/高难冲组（位次 2000..11000，全部远高于 28100）
        for idx in range(1, 11):
            db.add(
                AdmissionGroup(
                    id=idx,
                    year=2025,
                    first_subject="物理",
                    school_code=f"TOP{idx:02d}",
                    school_name=f"顶尖高校{idx}",
                    campus="主校区",
                    batch="本科批",
                    group_code="101",
                    reselect_req="化学",
                    reselect_req_type="and",
                    min_score=650 - idx * 3,
                    min_rank=idx * 1000,
                    plan_count=30,
                    city="合肥",
                    province="安徽",
                    school_tags_json=["985"],
                    majors_json=[
                        {"name": "计算机科学与技术", "tuition": 5500, "min_score": 655 - idx * 3, "min_rank": idx * 900},
                        {"name": "材料科学与工程", "tuition": 5200, "min_score": 650 - idx * 3, "min_rank": idx * 1000},
                    ],
                    risk_tags_json=[],
                    history_ranks_json=[
                        {"year": 2024, "min_score": 649 - idx * 3, "min_rank": idx * 1010, "plan_count": 30, "comparable": True},
                        {"year": 2025, "min_score": 650 - idx * 3, "min_rank": idx * 1000, "plan_count": 30, "comparable": True},
                    ],
                )
            )

        # 11..55: 45 个结构合理梯度组（涵盖冲/稳/保，其中 25 个带 risk_tags）
        # 考生位次 28100 (540分)，density=200 人/分，NORMALIZE_BASE=25:
        # 冲(norm<0.85): min_rank < 28100 - 3.75*200 = 27350
        # 稳(0.85<=norm<1.15): 27350 <= min_rank < 28850
        # 保(1.15<=norm<=1.65): 28850 <= min_rank <= 31350
        for offset in range(45):
            gid = 11 + offset
            if offset < 10:
                # 10 个冲档：min_rank 25000..26800
                m_rank = 25000 + offset * 200
            elif offset < 28:
                # 18 个稳档：min_rank 27400..28760
                m_rank = 27400 + (offset - 10) * 80
            else:
                # 17 个保档：min_rank 28900..31300
                m_rank = 28900 + (offset - 28) * 150
            m_score = max(465, 680 - (m_rank - 100) // 200)
            tags = ["异地校区"] if offset < 25 else []
            db.add(
                AdmissionGroup(
                    id=gid,
                    year=2025,
                    first_subject="物理",
                    school_code=f"SCH{gid:03d}",
                    school_name=f"省内本科{gid}",
                    campus="主校区",
                    batch="本科批",
                    group_code="101",
                    reselect_req="不限",
                    reselect_req_type="none",
                    min_score=m_score,
                    min_rank=m_rank,
                    plan_count=40,
                    city="合肥",
                    province="安徽",
                    school_tags_json=["公办"],
                    majors_json=[
                        {"name": "电子信息工程", "tuition": 5200, "min_score": m_score + 4, "min_rank": m_rank - 800},
                        {"name": "机械工程", "tuition": 5200, "min_score": m_score, "min_rank": m_rank},
                    ],
                    risk_tags_json=tags,
                    history_ranks_json=[
                        {"year": 2024, "min_score": m_score, "min_rank": m_rank + 100, "plan_count": 40, "comparable": True},
                        {"year": 2025, "min_score": m_score, "min_rank": m_rank, "plan_count": 40, "comparable": True},
                    ],
                )
            )

        # 100: 保档专业组（最低位次 30500，但热门专业位次 23000 远高于考生 28100）
        db.add(
            AdmissionGroup(
                id=100,
                year=2025,
                first_subject="物理",
                school_code="SAFE100",
                school_name="保底示例大学",
                campus="主校区",
                batch="本科批",
                group_code="102",
                reselect_req="不限",
                reselect_req_type="none",
                min_score=528,
                min_rank=30500,
                plan_count=50,
                city="芜湖",
                province="安徽",
                school_tags_json=["公办"],
                majors_json=[
                    {"name": "人工智能", "tuition": 5500, "min_score": 565, "min_rank": 23000},
                    {"name": "软件工程", "tuition": 5500, "min_score": 560, "min_rank": 24000},
                    {"name": "农学", "tuition": 4800, "min_score": 528, "min_rank": 30500},
                ],
                risk_tags_json=[],
                history_ranks_json=[
                    {"year": 2024, "min_score": 528, "min_rank": 30400, "plan_count": 50, "comparable": True},
                    {"year": 2025, "min_score": 528, "min_rank": 30500, "plan_count": 50, "comparable": True},
                ],
            )
        )

        # 101: 免费医学定向组（allow_obey_adjustment=False）
        db.add(
            AdmissionGroup(
                id=101,
                year=2025,
                first_subject="物理",
                school_code="MED101",
                school_name="安徽医科大学",
                campus="梅山路校区",
                batch="本科提前批",
                batch_sub_type="免费医学定向",
                allow_obey_adjustment=False,
                group_code="001",
                reselect_req="化学+生物",
                reselect_req_type="and",
                min_score=535,
                min_rank=29100,
                plan_count=20,
                city="合肥",
                province="安徽",
                school_tags_json=["省重点"],
                majors_json=[
                    {"name": "临床医学（农村订单定向）", "tuition": 0, "min_score": 535, "min_rank": 29100},
                ],
                risk_tags_json=["定向就业"],
                history_ranks_json=[
                    {"year": 2024, "min_score": 534, "min_rank": 29300, "plan_count": 20, "comparable": True},
                    {"year": 2025, "min_score": 535, "min_rank": 29100, "plan_count": 20, "comparable": True},
                ],
            )
        )

        # 102: 外语限制仅英语组
        db.add(
            AdmissionGroup(
                id=102,
                year=2025,
                first_subject="物理",
                school_code="ENG102",
                school_name="外语限定大学",
                campus="主校区",
                batch="本科批",
                group_code="105",
                reselect_req="不限",
                reselect_req_type="none",
                foreign_language_limit="限英语",
                min_score=538,
                min_rank=28500,
                plan_count=30,
                city="南京",
                province="江苏",
                school_tags_json=["211"],
                majors_json=[
                    {"name": "国际经济与贸易", "tuition": 5500, "min_score": 538, "min_rank": 28500},
                ],
                risk_tags_json=[],
                history_ranks_json=[
                    {"year": 2024, "min_score": 538, "min_rank": 28500, "plan_count": 30, "comparable": True},
                    {"year": 2025, "min_score": 538, "min_rank": 28500, "plan_count": 30, "comparable": True},
                ],
            )
        )

    from app.services import auth_service
    with TestClient(app, headers={"Authorization": f"Bearer {auth_service.create_token(1)}"}) as c:
        yield c
    engine.dispose()


def _create_plan(client, user_id=1, name="测试方案", **batch):
    from app.services import auth_service
    client.headers["Authorization"] = f"Bearer {auth_service.create_token(user_id)}"
    r = client.post("/api/plans", json={"plan_name": name, **batch})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _add_item(client, plan_id, group_id):
    r = client.post(f"/api/plans/{plan_id}/items", json={"group_id": group_id})
    assert r.status_code == 201, r.text
    return r.json()["items"][-1]


def test_1_all_shortfall_slips(sim_client):
    """场景1：全部志愿位次不足 -> 滑档-本批次落空"""
    pid = _create_plan(sim_client, user_id=1, name="全冲滑档方案")
    for gid in range(1, 7):
        _add_item(sim_client, pid, gid)

    r = sim_client.post(f"/api/plans/{pid}/simulate")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["outcome"] == "滑档-本批次落空"
    assert data["projected_group"] is None
    assert all(t["state"] == "位次不足" for t in data["trace"])
    assert any("保底" in s for s in data["suggestions"])
    assert any("征集志愿" in s for s in data["suggestions"])


def test_2_third_slot_projected_and_42_wasted(sim_client):
    """场景2：第 3 志愿投出，其后 42 个志愿失效 -> bottleneck_order_no == 3 且 len(wasted_slots) == 42"""
    pid = _create_plan(sim_client, user_id=1, name="第3志愿投出方案")
    # 第 1、2 志愿：难冲（位次 1000、2000，位次不足）
    _add_item(sim_client, pid, 1)
    _add_item(sim_client, pid, 2)
    # 第 3 志愿：保底（位次 30500，单组概率 > 50% 直接投出）
    _add_item(sim_client, pid, 100)
    # 第 4..45 志愿：共 42 个后续志愿
    for gid in range(11, 53):
        _add_item(sim_client, pid, gid)

    r = sim_client.post(f"/api/plans/{pid}/simulate")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["projected_group"] is not None
    assert data["projected_group"]["order_no"] == 3
    assert data["bottleneck_order_no"] == 3
    assert len(data["wasted_slots"]) == 42
    assert data["wasted_slots"][0] == 4 and data["wasted_slots"][-1] == 45
    assert data["trace"][0]["state"] == "位次不足"
    assert data["trace"][1]["state"] == "位次不足"
    assert data["trace"][2]["state"] == "投档成功"
    assert all(t["state"] == "跳过" for t in data["trace"][3:])


def test_3_safe_group_disobey_hot_majors_returns_to_batch(sim_client):
    """场景3：保档不服从调剂 + 用户全选组内最热门专业 -> outcome 含退档，且 disobey_adjustment level == high"""
    pid = _create_plan(sim_client, user_id=1, name="保档不服从退档")
    item = _add_item(sim_client, pid, 100)
    upd = sim_client.post(
        f"/api/plans/{pid}/items/{item['id']}/majors",
        json={"selected_majors": ["人工智能", "软件工程"], "obey_adjustment": False},
    )
    assert upd.status_code == 200, upd.text

    sim = sim_client.post(f"/api/plans/{pid}/simulate")
    assert sim.status_code == 200, sim.text
    sim_data = sim.json()
    assert "退档" in sim_data["outcome"]
    assert sim_data["major_allocation"] is not None
    assert sim_data["major_allocation"]["allocated_major"] is None

    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    warnings = risk.json()["warnings"]
    disobey_warns = [w for w in warnings if w["type"] == "disobey_adjustment"]
    assert disobey_warns and disobey_warns[0]["level"] == "high"
    assert "保底" in disobey_warns[0]["message"]


def test_4_25_risk_tags_healthy_45_plan_scores_ge_70(sim_client):
    """场景4：45 志愿含 25 个 risk_tags 但结构完全合理 -> 新健康分模型 >= 70"""
    pid = _create_plan(sim_client, user_id=1, name="结构合理含多标签45志愿")
    for gid in range(11, 56):
        _add_item(sim_client, pid, gid)

    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    data = risk.json()
    assert data["summary"]["filled_count"] == 45
    assert data["health_score"] >= 70
    assert data["category_breakdown"]["advisory"]["deducted"] <= 15
    assert data["score_level"] in ("结构合理", "基本可用，有优化空间")


def test_5_order_inversion_count_and_suggested_order(sim_client):
    """场景5：顺序倒挂方案 -> inversion_count 准确，suggested_order 为单调非降序"""
    pid = _create_plan(sim_client, user_id=1, name="倒挂测试方案")
    # 故意倒序添加：位次 30500 -> 28500 -> 25000 -> 1000
    i1 = _add_item(sim_client, pid, 100)  # min_rank 30500
    i2 = _add_item(sim_client, pid, 102)  # min_rank 28500
    i3 = _add_item(sim_client, pid, 11)   # min_rank 25000
    i4 = _add_item(sim_client, pid, 1)    # min_rank 1000

    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    data = risk.json()
    # 4 个完全逆序元素共有 C(4,2) = 6 处倒挂
    assert data["inversion_count"] == 6
    assert data["suggested_order"] == [i4["id"], i3["id"], i2["id"], i1["id"]]
    inv_warns = [w for w in data["warnings"] if w["type"] == "order_inversion"]
    assert inv_warns and inv_warns[0]["level"] == "high"
    assert set(inv_warns[0]["affected_orders"]) == {1, 2, 3, 4}


def test_6_no_obey_option_group_does_not_raise_high_disobey(sim_client):
    """场景6：免费医学定向组（allow_obey_adjustment=False）-> 不产生 disobey_adjustment high 警告"""
    pid = _create_plan(sim_client, user_id=1, name="免费医学定向",
                       batch_type="本科提前批", batch_sub_type="免费医学定向")
    item = _add_item(sim_client, pid, 101)
    sim_client.post(
        f"/api/plans/{pid}/items/{item['id']}/majors",
        json={"selected_majors": ["临床医学（农村订单定向）"], "obey_adjustment": False},
    )

    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    warnings = risk.json()["warnings"]
    assert not any(w["type"] == "disobey_adjustment" and w["level"] == "high" for w in warnings)
    assert any(w["type"] == "no_obey_option" and w["level"] == "info" for w in warnings)


def test_7_foreign_language_conflict_high(sim_client):
    """场景7：考生日语 + 组限英语 -> 产生 foreign_language_conflict high 警告"""
    pid = _create_plan(sim_client, user_id=2, name="日语考生方案")
    _add_item(sim_client, pid, 102)

    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    warnings = risk.json()["warnings"]
    fl_warns = [w for w in warnings if w["type"] == "foreign_language_conflict"]
    assert fl_warns and fl_warns[0]["level"] == "high"
    assert "日语" in fl_warns[0]["message"]


def test_8_below_batch_line_simulation(sim_client):
    """场景8：未达本科批控制线 -> 直接返回 未达本科批控制线"""
    pid = _create_plan(sim_client, user_id=3, name="线下考生方案")
    _add_item(sim_client, pid, 100)

    sim = sim_client.post(f"/api/plans/{pid}/simulate")
    assert sim.status_code == 200, sim.text
    data = sim.json()
    assert data["batch_line"]["passed"] is False
    assert data["outcome"] == "未达本科批控制线"
    assert data["trace"] == []


def test_9_batch_plan_limits_and_early_batch_mutex(sim_client):
    """场景9：批次志愿上限（非平行提前批上限1、并行提前批上限20）与提前批各类互斥"""
    # 1. 非平行本科提前批（司法）：上限 1
    r1 = sim_client.post(
        "/api/plans",
        json={"user_id": 1, "plan_name": "提前批司法", "batch_type": "本科提前批", "batch_sub_type": "司法"},
    )
    assert r1.status_code == 201, r1.text
    assert r1.json()["batch_limit"] == 1
    pid1 = r1.json()["id"]
    with database.SessionLocal.begin() as db:
        for gid in (11, 12):
            group = db.get(AdmissionGroup, gid)
            group.batch = "本科提前批"
            group.batch_sub_type = "司法"
    _add_item(sim_client, pid1, 11)
    r_over = sim_client.post(f"/api/plans/{pid1}/items", json={"group_id": 12})
    assert r_over.status_code == 409

    # 2. 本科提前批（军事）不允许混报免费医学定向（group 101）
    r2 = sim_client.post(
        "/api/plans",
        json={"user_id": 1, "plan_name": "提前批军事", "batch_type": "本科提前批", "batch_sub_type": "军事"},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["batch_limit"] == 20
    pid2 = r2.json()["id"]
    r_mutex = sim_client.post(f"/api/plans/{pid2}/items", json={"group_id": 101})
    assert r_mutex.status_code == 422
    assert "互斥" in r_mutex.json()["detail"]


def test_10_only_volunteers_adjustment_trap_and_excel_export(sim_client):
    """场景10：只招有专业志愿考生触发调剂陷阱 + 导出 Excel 含 6 专业独立列与批次/规则"""
    from io import BytesIO
    from openpyxl import load_workbook

    # 往 DB 插入一个带"只招有专业志愿考生"备注的专业组
    with database.SessionLocal.begin() as db:
        db.add(
            AdmissionGroup(
                id=200,
                year=2025,
                first_subject="物理",
                school_code="TRAP200",
                school_name="调剂陷阱测试大学",
                campus="主校区",
                batch="本科批",
                group_code="108",
                reselect_req="不限",
                reselect_req_type="none",
                major_rule="志愿优先",
                min_score=530,
                min_rank=30000,
                plan_count=30,
                city="合肥",
                province="安徽",
                school_tags_json=["公办"],
                majors_json=[
                    {"name": "计算机科学与技术", "tuition": 5500, "min_score": 560, "min_rank": 24000},
                    {"name": "护理学", "tuition": 5200, "min_score": 530, "min_rank": 30000, "only_volunteers": True, "remark": "只招有专业志愿考生"},
                ],
                risk_tags_json=[],
                history_ranks_json=[
                    {"year": 2024, "min_score": 530, "min_rank": 30000, "plan_count": 30, "comparable": True},
                    {"year": 2025, "min_score": 530, "min_rank": 30000, "plan_count": 30, "comparable": True},
                ],
            )
        )

    pid = _create_plan(sim_client, user_id=1, name="调剂陷阱与导出测试")
    item = _add_item(sim_client, pid, 200)
    # 仅选计算机且勾选服从调剂 -> 未选的护理学标注只招有专业志愿考生 -> 触发 adjustment_trap
    sim_client.post(
        f"/api/plans/{pid}/items/{item['id']}/majors",
        json={"selected_majors": ["计算机科学与技术"], "obey_adjustment": True},
    )
    risk = sim_client.post(f"/api/plans/{pid}/risk-check")
    assert risk.status_code == 200, risk.text
    traps = [w for w in risk.json()["warnings"] if w["type"] == "adjustment_trap"]
    assert traps and traps[0]["level"] == "high"
    assert "只招有专业志愿" in traps[0]["message"]

    exp = sim_client.get(f"/api/plans/{pid}/export")
    assert exp.status_code == 200
    wb = load_workbook(BytesIO(exp.content))
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    for col in ("所属批次", "专业录取规则", "专业1", "专业2", "专业6", "是否服从调剂", "规划师批注"):
        assert col in headers
    row2 = [cell.value for cell in ws[2]]
    assert row2[headers.index("专业录取规则")] == "志愿优先"
    assert row2[headers.index("专业1")] == "计算机科学与技术"

