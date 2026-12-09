"""校验数据库 P1 数据完整性、分数段分布、五档覆盖与规则一致性。"""
from collections import Counter

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import (
    AdmissionGroup,
    BatchLine,
    MajorDict,
    School,
    ScoreRank,
    User,
    VolunteerPlan,
    VolunteerPlanItem,
)
from app.services.recommend_service import gradient


def main() -> None:
    with SessionLocal() as db:
        counts = {
            "score_rank": db.scalar(select(func.count(ScoreRank.id))),
            "batch_line": db.scalar(select(func.count(BatchLine.id))),
            "schools": db.scalar(select(func.count(School.id))),
            "major_dict": db.scalar(select(func.count(MajorDict.id))),
            "admission_groups": db.scalar(select(func.count(AdmissionGroup.id))),
            "users": db.scalar(select(func.count(User.id))),
            "volunteer_plans": db.scalar(select(func.count(VolunteerPlan.id))),
            "volunteer_plan_items": db.scalar(select(func.count(VolunteerPlanItem.id))),
        }
        for name, total in counts.items():
            print(f"{name}: {total}")

        # 1. score_rank: rank == cumulative count & monotonic
        for year in (2024, 2025):
            for subj in ("物理", "历史"):
                rows = list(
                    db.scalars(
                        select(ScoreRank)
                        .where(ScoreRank.year == year, ScoreRank.first_subject == subj)
                        .order_by(ScoreRank.score.desc())
                    )
                )
                assert rows, f"缺少 {year} {subj} 一分一段数据"
                cum = 0
                prev_rank = 0
                for r in rows:
                    cum += r.count
                    assert r.rank == cum, f"{year} {subj} {r.score} 分 rank={r.rank} != cum={cum}"
                    assert r.rank >= prev_rank, f"{year} {subj} {r.score} 分 rank 未单调递增"
                    prev_rank = r.rank
        print("[PASS] score_rank 累加与单调性校验通过")

        # 2. batch_line anchors
        bl_phy = db.scalar(
            select(BatchLine.score).where(
                BatchLine.year == 2025, BatchLine.first_subject == "物理", BatchLine.batch_name == "本科批"
            )
        )
        bl_his = db.scalar(
            select(BatchLine.score).where(
                BatchLine.year == 2025, BatchLine.first_subject == "历史", BatchLine.batch_name == "本科批"
            )
        )
        assert bl_phy == 461, f"2025物理本科线应为461，实际 {bl_phy}"
        assert bl_his == 477, f"2025历史本科线应为477，实际 {bl_his}"
        print("[PASS] batch_line 2025 锚点校验通过 (物理=461, 历史=477)")

        # 3. admission_groups <-> major_dict & min_score/tuition consistency
        valid_major_codes = set(db.scalars(select(MajorDict.major_code)))
        groups = list(db.scalars(select(AdmissionGroup)))
        assert len(groups) >= 320, f"专业组总数不足 320：{len(groups)}"

        identical_spread_count = 0
        early_groups = []
        for g in groups:
            assert g.majors_json, f"专业组 {g.id} majors_json 为空"
            m_scores = [m["min_score"] for m in g.majors_json]
            m_tuitions = [m["tuition"] for m in g.majors_json]
            assert g.min_score == min(m_scores), f"组 {g.id} min_score={g.min_score} != min(majors)={min(m_scores)}"
            assert g.tuition_min == min(m_tuitions) and g.tuition_max == max(m_tuitions), f"组 {g.id} 学费聚合不一致"
            if len(set(m_scores)) == 1:
                identical_spread_count += 1
            for m in g.majors_json:
                assert m["code"] in valid_major_codes, f"专业代码 {m['code']} 不在 major_dict 中"
            for h in g.history_ranks_json:
                if h["year"] <= 2023:
                    assert h.get("comparable") is False, f"组 {g.id} 2023年未标注 comparable=False"
            if g.batch == "本科提前批":
                early_groups.append(g)
                assert g.batch_sub_type, f"提前批组 {g.id} 缺少 batch_sub_type"
                if g.batch_sub_type in ("免费医学定向", "农技推广定向"):
                    assert g.allow_obey_adjustment is False, f"定向组 {g.id} allow_obey_adjustment 应为 False"
        assert identical_spread_count == 0, f"存在 {identical_spread_count} 个组内专业分完全相同"
        assert len(early_groups) == 40, f"提前批专业组应为 40 组，实际 {len(early_groups)}"
        print(f"[PASS] admission_groups 专业级分、学费聚合、major_dict关联、提前批(40组)校验通过")

        # 4. Physics score band distribution assertions
        phy_ug = [g for g in groups if g.first_subject == "物理" and g.batch == "本科批"]
        bands = [
            (680, 700, 12), (650, 679, 20), (620, 649, 28),
            (580, 619, 36), (540, 579, 44), (500, 539, 52), (461, 499, 60),
        ]
        print("物理类本科批分数段分布:")
        for lo, hi, req_min in bands:
            cnt = sum(1 for g in phy_ug if lo <= g.min_score <= hi)
            print(f"  {lo}-{hi}: {cnt} 组 (要求 >={req_min})")
            assert cnt >= req_min, f"物理 {lo}-{hi} 分段仅 {cnt} 组，低于要求 {req_min}"
        print("[PASS] 物理类七大分数段分布校验通过")

        # 5. Sampling points: every macro bucket >= 8 candidates
        rank_lookup = {
            (r.first_subject, r.score): r.rank
            for r in db.scalars(select(ScoreRank).where(ScoreRank.year == 2025))
        }
        samples = [
            ("物理", [470, 500, 540, 580, 620, 660, 690]),
            ("历史", [485, 510, 545, 585, 620, 650]),
        ]
        for subj, scores in samples:
            subj_groups = [g for g in groups if g.first_subject == subj]
            for s in scores:
                u_rank = rank_lookup[(subj, s)]
                bucket_counts = Counter(gradient(g.min_rank, u_rank)[2] for g in subj_groups)
                for bucket in ("难冲", "冲", "稳", "保", "超保"):
                    assert bucket_counts[bucket] >= 8, (
                        f"{subj} {s}分(位次{u_rank}) {bucket}档仅 {bucket_counts[bucket]} 组 (<8): {dict(bucket_counts)}"
                    )
        print("[PASS] 物理/历史全抽样点五档梯度(每档>=8组)校验通过")

        # 6. HFUT Hefei vs Xuancheng campus check
        hfut_hf = [g.min_score for g in groups if g.school_code == "10359" and g.first_subject == "物理"]
        hfut_xc = [g.min_score for g in groups if g.school_code == "10359XC" and g.first_subject == "物理"]
        assert hfut_hf and hfut_xc, "缺少合肥工业大学合肥/宣城校区专业组"
        diff = max(hfut_hf) - max(hfut_xc)
        assert 15 <= diff <= 25, f"合工大合肥({max(hfut_hf)})与宣城({max(hfut_xc)})分差 {diff} 不在 15-25 区间"
        print(f"[PASS] 合工大合肥校区({max(hfut_hf)}) vs 宣城校区({max(hfut_xc)}) 分差={diff} 分校验通过")


if __name__ == "__main__":
    main()
