from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import User
from app.services import auth_service, policy_rag_service


def test_policy_rag_retrieves_grounded_anhui_policies():
    stats = policy_rag_service.kb_stats()
    assert stats["doc_count"] >= 15
    assert stats["chunk_count"] >= 100

    with TestClient(app) as client:
        r1 = client.get("/api/policies/search", params={"q": "公安院校体检视力要求", "top_k": 3})
        assert r1.status_code == 200
        data1 = r1.json()
        assert len(data1["items"]) >= 1
        assert any("公安" in item["title"] or "公安" in item["content"] for item in data1["items"])

        r2 = client.get("/api/policies/search", params={"q": "农村订单定向免费医学生服务协议", "top_k": 3})
        assert r2.status_code == 200
        data2 = r2.json()
        assert len(data2["items"]) >= 1
        assert any("医学生" in item["title"] or "定向" in item["content"] for item in data2["items"])


def test_advisor_multi_student_rbac_and_plan_collaboration():
    with TestClient(app) as client:
        # 1. 创建考生与志愿师账号
        s_resp = client.post(
            "/api/auth/register",
            json={
                "username": "stu_rbac_test",
                "password": "password123",
                "nickname": "测试考生A",
                "first_subject": "物理",
                "reselect_subjects": ["化学", "生物"],
                "score": 610,
                "year": 2025,
            },
        )
        if s_resp.status_code == 409:
            s_resp = client.post("/api/auth/login", json={"username": "stu_rbac_test", "password": "password123"})
        assert s_resp.status_code in (200, 201)
        stu_token = s_resp.json()["access_token"]
        stu_id = s_resp.json()["user"]["id"]
        stu_headers = {"Authorization": f"Bearer {stu_token}"}

        a_resp = client.post(
            "/api/auth/register",
            json={
                "username": "advisor_rbac_test",
                "password": "password123",
                "nickname": "王老师",
                "first_subject": "物理",
                "reselect_subjects": ["化学", "生物"],
                "score": 600,
                "year": 2025,
            },
        )
        if a_resp.status_code == 409:
            a_resp = client.post("/api/auth/login", json={"username": "advisor_rbac_test", "password": "password123"})
        assert a_resp.status_code in (200, 201)
        adv_token = a_resp.json()["access_token"]
        adv_id = a_resp.json()["user"]["id"]
        adv_headers = {"Authorization": f"Bearer {adv_token}"}

        # 提升为志愿师角色
        with SessionLocal() as db:
            adv = db.get(User, adv_id)
            adv.role = "advisor"
            db.commit()

        # 2. 考生新建一份志愿方案
        p_resp = client.post(
            "/api/plans",
            headers=stu_headers,
            json={"plan_name": "协同测试方案", "batch_type": "本科批"},
        )
        assert p_resp.status_code == 201
        plan_id = p_resp.json()["id"]

        # 3. 绑定考生 -> 志愿师可查看考生列表、方案列表、方案详情与导出
        bind_resp = client.post(
            "/api/advisor/students",
            headers=adv_headers,
            json={"student_username": "stu_rbac_test", "note": "重点冲985"},
        )
        assert bind_resp.status_code == 201
        assert bind_resp.json()["student_id"] == stu_id

        stus_resp = client.get("/api/advisor/students", headers=adv_headers)
        assert stus_resp.status_code == 200
        assert any(s["student_id"] == stu_id for s in stus_resp.json())

        splans_resp = client.get(f"/api/advisor/students/{stu_id}/plans", headers=adv_headers)
        assert splans_resp.status_code == 200
        assert any(p["id"] == plan_id for p in splans_resp.json())

        detail_resp = client.get(f"/api/plans/{plan_id}", headers=adv_headers)
        assert detail_resp.status_code == 200
        assert detail_resp.json()["plan_name"] == "协同测试方案"

        # 4. 普通考生角色不可访问志愿师接口（403）
        deny_resp = client.get("/api/advisor/students", headers=stu_headers)
        assert deny_resp.status_code == 403
