from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BatchLine
from app.schemas.business import (
    SIMULATION_DISCLAIMER,
    MajorAllocation,
    ProjectedGroup,
    SimulateBatchLine,
    SimulateResult,
    SimulateStudent,
    SimulateTraceItem,
)
from app.services.recommend_service import (
    admission_probability,
    density_aware_factor,
    eligible,
    local_density,
)


def _get(obj, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _simulate_major_allocation(item, student) -> tuple[MajorAllocation, bool, list[str]]:
    """在已投出的专业组内按 major_rule 模拟专业分配。
    返回 (MajorAllocation, is_returned_to_batch, extra_suggestions)。
    """
    group = item.group
    all_majors = list(getattr(group, "majors_json", None) or [])
    extra_suggestions: list[str] = []

    method = "志愿优先" if getattr(group, "major_rule", "分数优先") == "志愿优先" else "分数优先"
    selected_names = list(getattr(item, "selected_majors", None) or getattr(item, "selected_majors_json", None) or [])
    if not selected_names and all_majors:
        selected_names = [str(_get(m, "name", "")) for m in all_majors[:6]]
        extra_suggestions.append(
            f"第 {item.order_no} 志愿（{group.school_name}）未手动勾选组内专业，模拟已按默认前 {len(selected_names)} 个专业推演，建议进入志愿表手动排序。"
        )

    if not all_majors:
        return (
            MajorAllocation(
                method=method,
                allocated_major=None,
                is_adjusted=False,
                adjusted_to=None,
                user_top_choice_hit=False,
                return_to_batch_risk=5.0,
            ),
            False,
            extra_suggestions,
        )

    by_name = {str(_get(m, "name", "")): m for m in all_majors}
    chosen_objs = [by_name[name] for name in selected_names if name in by_name]
    if not chosen_objs:
        chosen_objs = all_majors[:6]

    worst_major_obj = min(
        all_majors,
        key=lambda m: (
            int(_get(m, "min_score") or group.min_score),
            -int(_get(m, "min_rank") or group.min_rank),
        ),
    )
    worst_major_name = str(_get(worst_major_obj, "name", ""))

    allocated_major: str | None = None
    user_top_choice_hit = False

    if method == "分数优先":
        # 按用户勾选顺序检查可达专业（考生位次 <= 专业最低位次）
        for idx, m in enumerate(chosen_objs):
            m_rank = int(_get(m, "min_rank") or group.min_rank)
            if student.rank <= m_rank:
                allocated_major = str(_get(m, "name", ""))
                user_top_choice_hit = idx == 0
                break
    else:
        # 志愿优先：第一专业志愿按原位次判定；后序志愿因可能已被第一志愿考生录满，需更高位次余量（0.90 系数）
        for idx, m in enumerate(chosen_objs):
            m_rank = int(_get(m, "min_rank") or group.min_rank)
            effective_rank = m_rank if idx == 0 else int(m_rank * 0.90)
            if student.rank <= effective_rank:
                allocated_major = str(_get(m, "name", ""))
                user_top_choice_hit = idx == 0
                break

    if allocated_major is not None:
        ret_risk = 0.5 if user_top_choice_hit else 1.5
        if not item.obey_adjustment and getattr(group, "allow_obey_adjustment", True):
            ret_risk = 5.0
        return (
            MajorAllocation(
                method=method,
                allocated_major=allocated_major,
                is_adjusted=False,
                adjusted_to=None,
                user_top_choice_hit=user_top_choice_hit,
                return_to_batch_risk=ret_risk,
            ),
            False,
            extra_suggestions,
        )

    # 所选专业均不可达：判定是否服从调剂
    allow_obey = getattr(group, "allow_obey_adjustment", True)
    if not allow_obey:
        # 不设专业服从志愿（如免费医学定向/农技推广），进档即锁定组内专业
        fallback_name = str(_get(chosen_objs[0], "name", worst_major_name))
        return (
            MajorAllocation(
                method=method,
                allocated_major=fallback_name,
                is_adjusted=False,
                adjusted_to=None,
                user_top_choice_hit=True,
                return_to_batch_risk=1.0,
            ),
            False,
            extra_suggestions,
        )

    if item.obey_adjustment:
        # 规则四第 4 条：标注"只招有专业志愿考生"的专业不接受调剂
        adjustable = [
            m
            for m in all_majors
            if not (
                bool(_get(m, "only_volunteers", False))
                or ("只招有专业志愿" in str(_get(m, "remark", "")))
            )
        ]
        if not adjustable:
            extra_suggestions.append(
                f"第 {item.order_no} 志愿（{group.school_name}）即使勾选服从调剂，组内剩余专业均标注「只招有专业志愿考生」不接受调剂，仍可能发生退档。"
            )
            return (
                MajorAllocation(
                    method=method,
                    allocated_major=None,
                    is_adjusted=False,
                    adjusted_to=None,
                    user_top_choice_hit=False,
                    return_to_batch_risk=75.0,
                ),
                True,
                extra_suggestions,
            )
        adj_target = min(
            adjustable,
            key=lambda m: (
                int(_get(m, "min_score") or group.min_score),
                -int(_get(m, "min_rank") or group.min_rank),
            ),
        )
        adj_name = str(_get(adj_target, "name", worst_major_name))
        extra_suggestions.append(
            f"模拟进档第 {item.order_no} 志愿（{group.school_name}）后，所选专业位次偏高，可能被调剂至组内低分专业「{adj_name}」，建议调整组内专业梯度。"
        )
        return (
            MajorAllocation(
                method=method,
                allocated_major=adj_name,
                is_adjusted=True,
                adjusted_to=adj_name,
                user_top_choice_hit=False,
                return_to_batch_risk=2.0,
            ),
            False,
            extra_suggestions,
        )

    # 不服从调剂且所选专业均不可达 -> 模拟退档
    extra_suggestions.append(
        f"第 {item.order_no} 志愿（{group.school_name}）模拟进档后所选专业均未达线且未勾选服从调剂，存在极高退档风险；一旦退档将直接结束本批次，只能等待征集志愿。"
    )
    return (
        MajorAllocation(
            method=method,
            allocated_major=None,
            is_adjusted=False,
            adjusted_to=None,
            user_top_choice_hit=False,
            return_to_batch_risk=85.0,
        ),
        True,
        extra_suggestions,
    )


def simulate(plan, student, db: Session) -> SimulateResult:
    """安徽平行志愿投档模拟：分数优先、遵循志愿、一轮投档。"""
    student_year = getattr(student, "year", 2025) or 2025
    student_out = SimulateStudent(
        score=student.score,
        rank=student.rank,
        first_subject=student.first_subject,
    )

    # 1. 校验本科批控制线
    undergrad = db.scalar(
        select(BatchLine).where(
            BatchLine.year == student_year,
            BatchLine.first_subject == student.first_subject,
            BatchLine.batch_name == "本科批",
        )
    )
    if undergrad is not None:
        batch_score = int(undergrad.score)
        passed = student.score >= batch_score
    else:
        batch_score = 0
        passed = True

    batch_out = SimulateBatchLine(score=batch_score, passed=passed)

    if not passed:
        return SimulateResult(
            student=student_out,
            batch_line=batch_out,
            trace=[],
            projected_group=None,
            major_allocation=None,
            outcome="未达本科批控制线",
            outcome_probability={"录取": 0.0, "退档": 0.0, "滑档": 100.0},
            bottleneck_order_no=None,
            wasted_slots=[],
            suggestions=[
                f"当前分数（{student.score} 分）未达 {student_year} 年{student.first_subject}类本科批控制线（{batch_score} 分），本科批志愿无法投档。",
                "建议重点关注高职专科批院校专业组，或提前了解单招、征集降分等升学路径。",
            ],
            disclaimer=SIMULATION_DISCLAIMER,
        )

    density_info = local_density(db, student_year, student.first_subject, student.rank)
    density = density_info[0]

    trace: list[SimulateTraceItem] = []
    projected_item = None
    first_shortfall_order: int | None = None
    wasted_slots: list[int] = []
    suggestions: list[str] = []

    cum_prob = 0.0
    max_item_prob = 0.0

    for item in plan.items:
        group = item.group
        campus = getattr(group, "campus", "主校区") or "主校区"

        if projected_item is not None:
            wasted_slots.append(item.order_no)
            trace.append(
                SimulateTraceItem(
                    order_no=item.order_no,
                    school_name=group.school_name,
                    campus=campus,
                    group_code=group.group_code,
                    min_rank=group.min_rank,
                    state="跳过",
                    admit_probability=0.0,
                    reason=f"前序第 {projected_item.order_no} 志愿预计已投档，平行志愿一轮投档下本志愿不会被检索",
                )
            )
            continue

        if not eligible(group, student.first_subject, student.reselect_subjects):
            trace.append(
                SimulateTraceItem(
                    order_no=item.order_no,
                    school_name=group.school_name,
                    campus=campus,
                    group_code=group.group_code,
                    min_rank=group.min_rank,
                    state="选科不符",
                    admit_probability=0.0,
                    reason=f"选科要求「{group.first_subject}/{group.reselect_req}」与考生选科不符，检索跳过",
                )
            )
            continue

        _, norm_factor, eq_gap, tag, _ = density_aware_factor(
            db, student_year, student.first_subject, group.min_rank, student.rank, density_info=density_info
        )
        prob = admission_probability(group, norm_factor, density)
        max_item_prob = max(max_item_prob, prob)

        # 关联平行志愿累积概率：位次差距过大的难冲/高冲组（norm_factor < 0.70）不靠独立乘积虚增累积概率
        if norm_factor < 0.70:
            marginal_p = 0.0
        elif norm_factor < 0.85:
            marginal_p = max(0.0, (prob - 35.0) / 100.0) * 0.35
        else:
            marginal_p = prob / 100.0

        cum_prob = 1.0 - (1.0 - cum_prob) * (1.0 - marginal_p)

        if cum_prob > 0.50:
            projected_item = item
            gap_desc = f"等效分差 {eq_gap:+.1f} 分"
            trace.append(
                SimulateTraceItem(
                    order_no=item.order_no,
                    school_name=group.school_name,
                    campus=campus,
                    group_code=group.group_code,
                    min_rank=group.min_rank,
                    state="投档成功",
                    admit_probability=prob,
                    reason=f"模拟累积投档概率达 {round(cum_prob * 100, 1)}%（{tag}，{gap_desc}），预计在此组投出档案",
                )
            )
        else:
            if first_shortfall_order is None:
                first_shortfall_order = item.order_no
            trace.append(
                SimulateTraceItem(
                    order_no=item.order_no,
                    school_name=group.school_name,
                    campus=campus,
                    group_code=group.group_code,
                    min_rank=group.min_rank,
                    state="位次不足",
                    admit_probability=prob,
                    reason=f"考生位次 {student.rank} 相对组最低位次 {group.min_rank} 偏紧（{tag}，单组估算概率 {prob}%），继续检索下一志愿",
                )
            )

    if projected_item is None:
        admit_p = round(min(30.0, max(1.0, max_item_prob * 0.4)), 1) if plan.items else 0.0
        ret_p = 1.0 if plan.items else 0.0
        slip_p = round(max(0.0, 100.0 - admit_p - ret_p), 1)
        suggestions.extend([
            "当前方案所有志愿在模拟中均位次不足，存在极高滑档风险，请立即补充保底与超保底志愿（建议至少 5–8 个）。",
            "如本批次不慎滑档，请密切关注安徽省教育招生考试院公布的本科批征集志愿时间与缺额计划。",
        ])
        return SimulateResult(
            student=student_out,
            batch_line=batch_out,
            trace=trace,
            projected_group=None,
            major_allocation=None,
            outcome="滑档-本批次落空",
            outcome_probability={"录取": admit_p, "退档": ret_p, "滑档": slip_p},
            bottleneck_order_no=first_shortfall_order,
            wasted_slots=[],
            suggestions=suggestions,
            disclaimer=SIMULATION_DISCLAIMER,
        )

    major_alloc, returned, extra_suggestions = _simulate_major_allocation(projected_item, student)
    suggestions.extend(extra_suggestions)

    if wasted_slots:
        suggestions.append(
            f"本次模拟在第 {projected_item.order_no} 志愿预计投出，其后 {len(wasted_slots)} 个志愿（第 {wasted_slots[0]}–{wasted_slots[-1]} 志愿）在本次推演中不会被检索，但仍建议保留作为分数波动兜底。"
        )

    proj_admit_p = round(min(99.0, max(50.1, cum_prob * 100.0)), 1)
    slip_p = round(max(1.0, 100.0 - proj_admit_p), 1)

    if returned:
        outcome = "退档-等待征集志愿"
        ret_p = round(min(100.0 - slip_p, max(50.0, major_alloc.return_to_batch_risk * (proj_admit_p / 100.0))), 1)
        final_admit_p = round(max(0.0, 100.0 - slip_p - ret_p), 1)
        suggestions.append("建议将该志愿调整为「服从专业调剂」，或在组内补充 2–3 个中低分专业以降低退档风险。")
    else:
        outcome = "本科批录取"
        ret_p = round(min(major_alloc.return_to_batch_risk, 100.0 - slip_p), 1)
        final_admit_p = round(max(0.0, 100.0 - slip_p - ret_p), 1)

    return SimulateResult(
        student=student_out,
        batch_line=batch_out,
        trace=trace,
        projected_group=ProjectedGroup(
            order_no=projected_item.order_no,
            school_name=projected_item.group.school_name,
            group_code=projected_item.group.group_code,
        ),
        major_allocation=major_alloc,
        outcome=outcome,
        outcome_probability={"录取": final_admit_p, "退档": ret_p, "滑档": slip_p},
        bottleneck_order_no=projected_item.order_no,
        wasted_slots=wasted_slots,
        suggestions=suggestions,
        disclaimer=SIMULATION_DISCLAIMER,
    )
