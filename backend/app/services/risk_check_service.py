import math
from collections import Counter, defaultdict

from app.schemas.business import (
    PROBABILITY_DISCLAIMER,
    MajorChanceRequest,
    RiskCategoryBreakdown,
    RiskResult,
    RiskSummary,
    RiskWarning,
)
from app.services.plan_service import LIMIT, plan_limit
from app.services.recommend_service import (
    MACRO_BUCKETS,
    density_aware_factor,
    eligible,
    evaluate_batch_line,
    gradient,
    local_density,
    major_chance,
)

CATEGORY_CONFIG = {
    "structure": {
        "label": "结构类",
        "cap": 40,
        "types": {"gradient_gap", "extreme_structure", "order_inversion", "below_batch_line", "press_batch_line"},
    },
    "rejection": {
        "label": "退档类",
        "cap": 45,
        "types": {
            "disobey_adjustment",
            "adjustment_trap",
            "early_batch_conflict",
            "major_level_gap",
            "single_subject_conflict",
            "foreign_language_conflict",
            "health_conflict",
            "subject_mismatch",
        },
    },
    "advisory": {
        "label": "提示类",
        "cap": 15,
        "types": {
            "risk_tags",
            "tuition_over_budget",
            "campus_confusion",
            "plan_volatility",
            "big_small_year",
            "tuition_jump",
        },
    },
}

TYPE_TO_CATEGORY = {
    wtype: cat for cat, cfg in CATEGORY_CONFIG.items() for wtype in cfg["types"]
}
LEVEL_BASE = {"high": 12.0, "medium": 4.0, "info": 0.0}
LEVEL_RANK = {"high": 0, "medium": 1, "info": 2}
CATEGORY_RANK = {"rejection": 0, "structure": 1, "advisory": 2}


def _get(obj, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _foreign_language_conflict(student_lang: str, group_limit: str) -> bool:
    limit = (group_limit or "").strip()
    if not limit or limit in ("不限", "无限制", "不限外语语种"):
        return False
    lang = (student_lang or "英语").strip()
    if not lang:
        return False
    # 常见写法："限英语" / "仅英语" / "英语/日语" / "限英语、俄语"
    cleaned = limit.replace("仅限", "").replace("仅", "").replace("限", "")
    return lang not in cleaned


def _score_level(score: int) -> str:
    if score >= 85:
        return "结构合理"
    if score >= 70:
        return "基本可用，有优化空间"
    if score >= 50:
        return "存在明显风险，建议调整"
    return "高风险，强烈建议重做"


def check(plan, student, db=None) -> RiskResult:
    warnings: list[RiskWarning] = []
    counts = dict.fromkeys(MACRO_BUCKETS, 0)
    health_limits = set(getattr(student, "health_limits", None) or [])
    single_scores: dict[str, int] = dict(getattr(student, "single_subject_scores", None) or {})
    student_lang = getattr(student, "foreign_language", "英语") or "英语"
    student_year = getattr(student, "year", 2025) or 2025
    density_info = (
        local_density(db, student_year, student.first_subject, student.rank)
        if db is not None
        else None
    )

    def warn(level: str, kind: str, message: str, orders: list[int]):
        warnings.append(RiskWarning(level=level, type=kind, message=message, affected_orders=orders))

    if db is not None:
        batch_warnings, _ = evaluate_batch_line(
            db, student_year, student.first_subject, score=student.score, rank=student.rank
        )
        warnings.extend(batch_warnings)

    # 1. 整体单调性检查（升级 order_inversion 为 high + inversion_count + suggested_order）
    items = list(plan.items)
    sorted_items = sorted(items, key=lambda it: (it.group.min_rank, it.order_no, it.id))
    suggested_order = [it.id for it in sorted_items]

    inversion_count = 0
    inverted_orders: set[int] = set()
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i].group.min_rank > items[j].group.min_rank:
                inversion_count += 1
                inverted_orders.add(items[i].order_no)
                inverted_orders.add(items[j].order_no)

    if inversion_count > 0:
        ordered_nums = sorted(inverted_orders)
        warn(
            "high",
            "order_inversion",
            f"志愿顺序存在 {inversion_count} 处倒挂（涉及第 {'、'.join(map(str, ordered_nums))} 志愿），平行志愿下可能导致高分低录或滑档，建议按最低位次从严到宽调整顺序。",
            ordered_nums,
        )

    # 收集跨志愿维度统计：学费跨度 & 院校校区混淆
    all_tuitions: list[tuple[int, int]] = []
    school_campuses: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))

    for item in items:
        group = item.group
        if db is not None:
            _, _, _, _, macro = density_aware_factor(
                db, student_year, student.first_subject, group.min_rank, student.rank, density_info=density_info
            )
        else:
            _, _, macro = gradient(group.min_rank, student.rank)
        counts[macro] += 1

        campus = getattr(group, "campus", "主校区") or "主校区"
        school_campuses[group.school_name][campus].append(item.order_no)

        if group.risk_tags_json:
            tags = "、".join(group.risk_tags_json)
            warn(
                "medium",
                "risk_tags",
                f"{group.school_name}标注「{tags}」，请核对学费、校区与体检要求。",
                [item.order_no],
            )

        if not eligible(group, student.first_subject, student.reselect_subjects):
            warn("high", "subject_mismatch", "该志愿与更新后的考生选科不匹配。", [item.order_no])

        # 2. P0-2 修复：disobey_adjustment 全档位检查 + allow_obey_adjustment + major_chance 精细化
        allow_obey = getattr(group, "allow_obey_adjustment", True)
        if allow_obey is False:
            warn(
                "info",
                "no_obey_option",
                f"第 {item.order_no} 志愿（{group.school_name}）该专业组不设专业服从志愿，录取即锁定专业。",
                [item.order_no],
            )
        elif not item.obey_adjustment:
            adj_risk = "high"
            if db is not None and group.majors_json:
                try:
                    sel = list(getattr(item, "selected_majors", None) or [])
                    mc = major_chance(
                        db,
                        group,
                        MajorChanceRequest(
                            year=student_year,
                            first_subject=student.first_subject,
                            rank=student.rank,
                            selected_majors=sel,
                        ),
                    )
                    adj_risk = mc.adjustment_risk
                except Exception:
                    adj_risk = "high"

            if adj_risk == "low":
                warn(
                    "medium",
                    "disobey_adjustment",
                    f"第 {item.order_no} 志愿（{group.school_name}）所选专业录取概率较高，退档风险相对可控，但仍建议勾选服从调剂。",
                    [item.order_no],
                )
            elif macro in ("保", "超保"):
                warn(
                    "high",
                    "disobey_adjustment",
                    f"第 {item.order_no} 志愿（{group.school_name}）未勾选服从调剂。该志愿为保底志愿，一旦退档将直接导致本科批落空，只能等待征集志愿。",
                    [item.order_no],
                )
            elif macro in ("冲", "难冲"):
                warn(
                    "high",
                    "disobey_adjustment",
                    f"第 {item.order_no} 志愿（{group.school_name}）未勾选服从调剂。冲档本已低概率，投档成功后退档将浪费全部后续志愿。",
                    [item.order_no],
                )
            else:
                warn(
                    "high",
                    "disobey_adjustment",
                    f"第 {item.order_no} 志愿（{group.school_name}）未勾选服从调剂，稳档平行志愿下存在退档滑档高风险。",
                    [item.order_no],
                )

        # 3. 组内专业级差 > 25 分且所选全为高分专业 -> major_level_gap (high)
        majors = list(group.majors_json or [])
        sel_names = list(getattr(item, "selected_majors", None) or [])
        sel_set = set(sel_names)

        # 3.1 安徽官方规则四第 3、4 条：即使勾选服从调剂，若组内未选专业标注"只招有专业志愿考生"
        # 或兜底专业存在体检受限，调剂失败仍可能导致退档
        if allow_obey and item.obey_adjustment and majors:
            unselected = [m for m in majors if str(_get(m, "name", "")) not in sel_set]
            only_vol_unselected = [
                str(_get(m, "name", ""))
                for m in unselected
                if bool(_get(m, "only_volunteers", False))
                or ("只招有专业志愿" in str(_get(m, "remark", "")))
            ]
            if only_vol_unselected:
                warn(
                    "high",
                    "adjustment_trap",
                    f"第 {item.order_no} 志愿（{group.school_name}）即使勾选服从调剂，组内未选专业「{'、'.join(only_vol_unselected)}」标注只招有专业志愿考生、不接受调剂，若未录满恰好为该类专业仍可能退档。",
                    [item.order_no],
                )
            elif unselected and health_limits:
                worst_unselected = min(
                    unselected,
                    key=lambda m: (int(_get(m, "min_score") or group.min_score), -int(_get(m, "min_rank") or group.min_rank)),
                )
                worst_name = str(_get(worst_unselected, "name", ""))
                phys_hit = [
                    str(_get(pr, "label", "") or _get(pr, "code", ""))
                    for pr in (getattr(group, "physical_exam_reqs_json", None) or [])
                    if (
                        str(_get(pr, "code", "")) in health_limits
                        or str(_get(pr, "label", "")) in health_limits
                    )
                    and (not _get(pr, "majors", None) or worst_name in _get(pr, "majors", []))
                ]
                if phys_hit:
                    warn(
                        "high",
                        "adjustment_trap",
                        f"第 {item.order_no} 志愿（{group.school_name}）即使勾选服从调剂，组内兜底专业「{worst_name}」与考生体检限制「{'、'.join(phys_hit)}」冲突，调剂失败仍可能导致退档。",
                        [item.order_no],
                    )

        major_scores = [int(_get(m, "min_score")) for m in majors if _get(m, "min_score")]
        if len(major_scores) >= 2:
            min_ms, max_ms = min(major_scores), max(major_scores)
            gap = max_ms - min_ms
            if gap > 25:
                by_name = {str(_get(m, "name", "")): m for m in majors}
                chosen = [by_name[n] for n in sel_names if n in by_name] if sel_names else []
                if chosen and all(
                    int(_get(m, "min_score") or min_ms) >= min_ms + gap * 0.6 for m in chosen
                ):
                    warn(
                        "high",
                        "major_level_gap",
                        f"第 {item.order_no} 志愿（{group.school_name}）组内专业级差达 {gap} 分，且所选均为高分专业，进档后极可能被调剂至组内冷门专业。",
                        [item.order_no],
                    )

        # 4. 外语语种限制冲突 (P1-9)
        fl_limit = getattr(group, "foreign_language_limit", "不限") or "不限"
        if _foreign_language_conflict(student_lang, fl_limit):
            warn(
                "high",
                "foreign_language_conflict",
                f"第 {item.order_no} 志愿（{group.school_name}）外语语种限制为「{fl_limit}」，与考生外语语种「{student_lang}」冲突。",
                [item.order_no],
            )

        # 5. 单科成绩要求冲突
        ss_reqs = list(getattr(group, "single_subject_reqs_json", None) or [])
        if ss_reqs:
            missing_subjs = []
            for req in ss_reqs:
                subj = str(_get(req, "subject", "")).strip()
                min_s = int(_get(req, "min_score", 0) or 0)
                if not subj or min_s <= 0:
                    continue
                if subj not in single_scores:
                    missing_subjs.append(f"{subj}≥{min_s}")
                elif single_scores[subj] < min_s:
                    warn(
                        "high",
                        "single_subject_conflict",
                        f"第 {item.order_no} 志愿（{group.school_name}）要求{subj}不低于 {min_s} 分，考生成绩（{single_scores[subj]} 分）未达标。",
                        [item.order_no],
                    )
            if missing_subjs:
                warn(
                    "info",
                    "single_subject_conflict",
                    f"第 {item.order_no} 志愿（{group.school_name}）存在单科成绩要求（{'、'.join(missing_subjs)}），请补充单科成绩以校验限制条件。",
                    [item.order_no],
                )

        # 6. 体检限制冲突
        conflict = health_limits.intersection(group.risk_tags_json or [])
        phys_reqs = list(getattr(group, "physical_exam_reqs_json", None) or [])
        for pr in phys_reqs:
            label = str(_get(pr, "label", ""))
            code = str(_get(pr, "code", ""))
            if code in health_limits or label in health_limits:
                conflict.add(label or code)
        if conflict:
            warn(
                "high",
                "health_conflict",
                f"第 {item.order_no} 志愿（{group.school_name}）与考生体检限制「{'、'.join(sorted(conflict))}」冲突。",
                [item.order_no],
            )

        # 7. 学费超预算 + 收集学费跨度
        for m in majors:
            fee = int(_get(m, "tuition", 0) or 0)
            if fee > 0:
                all_tuitions.append((fee, item.order_no))
        if student.budget_max is not None:
            over = [m for m in majors if int(_get(m, "tuition", 0) or 0) > student.budget_max]
            if over:
                max_fee = max(int(_get(m, "tuition", 0) or 0) for m in over)
                warn(
                    "medium",
                    "tuition_over_budget",
                    f"第 {item.order_no} 志愿（{group.school_name}）含学费 {max_fee} 元/年专业，超出预算 {student.budget_max} 元/年。",
                    [item.order_no],
                )

        # 8. 招生计划大幅变动 (>50%) & 大小年风险 (年际位次波动 >15%)
        history = [
            h for h in (getattr(group, "history_ranks_json", None) or [])
            if _get(h, "comparable", True)
        ]
        history_sorted = sorted(history, key=lambda h: int(_get(h, "year", 0)))
        plan_hist = [int(_get(h, "plan_count")) for h in history_sorted if _get(h, "plan_count")]
        if len(plan_hist) >= 2 and plan_hist[-2] > 0:
            delta_ratio = abs(plan_hist[-1] - plan_hist[-2]) / plan_hist[-2]
            if delta_ratio > 0.50:
                warn(
                    "medium",
                    "plan_volatility",
                    f"第 {item.order_no} 志愿（{group.school_name}）招生计划同比变动达 {round(delta_ratio * 100)}%，历史位次参考价值下降。",
                    [item.order_no],
                )

        rank_hist = [int(_get(h, "min_rank")) for h in history_sorted if _get(h, "min_rank")]
        if len(rank_hist) >= 2:
            max_swing = max(
                abs(rank_hist[k] - rank_hist[k - 1]) / max(rank_hist[k - 1], 1)
                for k in range(1, len(rank_hist))
            )
            if max_swing > 0.15:
                warn(
                    "medium",
                    "big_small_year",
                    f"第 {item.order_no} 志愿（{group.school_name}）近两年可比位次波动达 {round(max_swing * 100)}%，存在明显大小年风险。",
                    [item.order_no],
                )

    # 9. 学费跨度 > 3 倍 (tuition_jump)
    if all_tuitions:
        min_fee, min_order = min(all_tuitions, key=lambda x: x[0])
        max_fee, max_order = max(all_tuitions, key=lambda x: x[0])
        if min_fee > 0 and max_fee / min_fee > 3.0:
            warn(
                "medium",
                "tuition_jump",
                f"方案中学费跨度超过 3 倍（最低 {min_fee} 元/年，最高 {max_fee} 元/年），请仔细核对家庭预算承受能力。",
                sorted({min_order, max_order}),
            )

    # 10. 同校异地/多校区混淆 (campus_confusion)
    for school_name, campus_map in school_campuses.items():
        if len(campus_map) >= 2:
            campuses = sorted(campus_map.keys())
            orders = sorted({o for os_list in campus_map.values() for o in os_list})
            warn(
                "medium",
                "campus_confusion",
                f"方案中同时包含{school_name}不同校区（{'、'.join(campuses)}），注意两个校区办学地点不同，毕业证与培养资源存在差异。",
                orders,
            )

    # 10.1 提前批各类互斥检查（规则二）
    early_subs = {
        (getattr(it.group, "batch_sub_type", None) or "").strip()
        for it in items
        if (getattr(it.group, "batch", "") or "") in ("本科提前批", "高职专科提前批")
        and (getattr(it.group, "batch_sub_type", None) or "").strip()
    }
    if len(early_subs) >= 2:
        warn(
            "high",
            "early_batch_conflict",
            f"提前批各类互斥：方案同时混报了「{'、'.join(sorted(early_subs))}」，按安徽规则提前批只能选报其中一类。",
            [
                it.order_no
                for it in items
                if (getattr(it.group, "batch_sub_type", None) or "").strip() in early_subs
            ],
        )

    missing = [f"{macro}档仅 {counts[macro]} 个" for macro in ("稳", "保") if counts[macro] < 2]
    if missing:
        warn("high", "gradient_gap", "、".join(missing) + "，建议各补足至至少 2 个。", [])

    filled = len(items)
    limit = plan_limit(plan)
    if filled >= 4 and (counts["难冲"] + counts["超保"]) / filled > 0.5:
        warn(
            "medium",
            "extreme_structure",
            f"难冲（{counts['难冲']}）与超保（{counts['超保']}）占比超过 50%，有效冲稳保梯队偏少。",
            [],
        )

    warn("info", "quantity", f"已填 {filled}/{limit} 个志愿，还可填 {max(0, limit - filled)} 个。", [])

    # 11. P1-8 新健康分模型：分类上限 + sqrt(N) 亚线性扣分
    type_level_counts: Counter[tuple[str, str]] = Counter(
        (w.type, w.level) for w in warnings if w.level in ("high", "medium")
    )
    cat_raw: dict[str, float] = {cat: 0.0 for cat in CATEGORY_CONFIG}
    for (wtype, level), cnt in type_level_counts.items():
        cat = TYPE_TO_CATEGORY.get(wtype, "advisory")
        cat_raw[cat] += LEVEL_BASE[level] * math.sqrt(cnt)

    category_breakdown: dict[str, RiskCategoryBreakdown] = {}
    total_deducted = 0.0
    for cat, cfg in CATEGORY_CONFIG.items():
        deducted = round(min(float(cfg["cap"]), cat_raw[cat]), 1)
        total_deducted += deducted
        category_breakdown[cat] = RiskCategoryBreakdown(
            label=cfg["label"],
            deducted=deducted,
            cap=cfg["cap"],
        )

    health_score = max(0, min(100, int(round(100.0 - total_deducted))))
    score_level = _score_level(health_score)

    if health_score < 60:
        warn(
            "info",
            "no_gather_plan",
            f"当前方案健康分偏低（{health_score} 分），建议尽快优化结构并关注安徽省本科批征集志愿时间。",
            [],
        )

    # 选出按影响排序的前 3 个核心问题（供前端首屏展示）
    actionable = [w for w in warnings if w.level in ("high", "medium")]
    actionable.sort(
        key=lambda w: (
            LEVEL_RANK[w.level],
            CATEGORY_RANK.get(TYPE_TO_CATEGORY.get(w.type, "advisory"), 2),
        )
    )
    top_3_issues = actionable[:3]

    return RiskResult(
        health_score=health_score,
        score_level=score_level,
        inversion_count=inversion_count,
        suggested_order=suggested_order,
        category_breakdown=category_breakdown,
        top_3_issues=top_3_issues,
        summary=RiskSummary(filled_count=filled, remaining_count=max(0, limit - filled), gradient_counts=counts),
        warnings=warnings,
        disclaimer=PROBABILITY_DISCLAIMER,
    )
