from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from etl.import_verified_dataset import import_verified_dataset


def _auth_headers(client: TestClient) -> dict[str, str]:
    import uuid
    uname = f"ai_test_{uuid.uuid4().hex[:8]}"
    res = client.post(
        "/api/auth/register",
        json={
            "username": uname,
            "password": "password123",
            "nickname": "AI测试考生",
            "first_subject": "物理",
            "reselect_subjects": ["化学", "生物"],
            "score": 605,
            "year": 2025,
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_verified_dataset_and_official_batch_lines():
    with SessionLocal() as db:
        summary = import_verified_dataset(db)
        db.commit()
    assert summary["updated_batch_lines"] == 12
    assert summary["upserted_groups"] >= 25

    with TestClient(app) as client:
        phys = client.get("/api/batch-line", params={"year": 2025, "first_subject": "物理"})
        assert phys.status_code == 200
        by_name = {row["batch_name"]: row for row in phys.json()}
        assert by_name["本科批"]["score"] == 461
        assert by_name["特殊类型招生控制线"]["score"] == 514
        assert by_name["本科批"]["is_mock"] is False

        hist = client.get("/api/batch-line", params={"year": 2025, "first_subject": "历史"})
        assert hist.status_code == 200
        h_by_name = {row["batch_name"]: row for row in hist.json()}
        assert h_by_name["本科批"]["score"] == 477
        assert h_by_name["特殊类型招生控制线"]["score"] == 515


def test_assistant_generate_and_apply_multi_batch():
    with SessionLocal() as db:
        import_verified_dataset(db)
        db.commit()

    with TestClient(app) as client:
        headers = _auth_headers(client)

        # 1. 普通本科批自然语言生成
        gen = client.post(
            "/api/ai/assistant/generate",
            headers=headers,
            json={
                "prompt": "长三角计算机和电子信息，保专业优先，学费不超过1万，不要中外合作",
                "target_count": 10,
            },
        )
        assert gen.status_code == 200
        body = gen.json()
        assert body["batch_type"] == "本科批"
        assert body["batch_limit"] == 45
        assert body["strategy"] == "major_first"
        assert len(body["draft_items"]) >= 1
        assert body["parsed_constraints"]["max_tuition"] == 10000
        assert "安徽" in body["parsed_constraints"]["preferred_provinces"]

        # 2. 本科提前批·免费医学定向（锁定不设专业服从）
        med = client.post(
            "/api/ai/assistant/generate",
            headers=headers,
            json={
                "prompt": "帮我看看本科提前批免费医学定向",
                "batch_type": "本科提前批",
                "batch_sub_type": "免费医学定向",
            },
        )
        assert med.status_code == 200
        med_body = med.json()
        assert med_body["batch_type"] == "本科提前批"
        assert med_body["batch_sub_type"] == "免费医学定向"
        assert med_body["batch_limit"] == 20
        assert len(med_body["draft_items"]) >= 1
        assert med_body["draft_items"][0]["allow_obey_adjustment"] is False
        assert med_body["draft_items"][0]["obey_adjustment"] is False

        # 3. 专项计划·高校专项（非平行志愿上限 1）
        gx = client.post(
            "/api/ai/assistant/generate",
            headers=headers,
            json={
                "prompt": "帮我看看高校专项",
                "batch_type": "专项计划",
                "batch_sub_type": "高校专项",
            },
        )
        assert gx.status_code == 200
        assert gx.json()["batch_limit"] == 1
        assert len(gx.json()["draft_items"]) <= 1

        # 4. 一键落库新建志愿方案
        apply_items = [
            {
                "group_id": d["group_id"],
                "selected_majors": d["selected_majors"],
                "obey_adjustment": d["obey_adjustment"],
                "advisor_comment": d["reason"],
            }
            for d in body["draft_items"][:5]
        ]
        applied = client.post(
            "/api/ai/assistant/apply",
            headers=headers,
            json={
                "create_new": True,
                "plan_name": "AI测试落库方案",
                "batch_type": "本科批",
                "items": apply_items,
            },
        )
        assert applied.status_code == 201
        saved = applied.json()
        assert saved["plan_name"] == "AI测试落库方案"
        assert len(saved["items"]) == len(apply_items)
        # 清理测试新建方案，保持演示账号干净
        client.delete(f"/api/plans/{saved['id']}", headers=headers)
