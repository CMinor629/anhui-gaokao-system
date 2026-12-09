from io import BytesIO

from fastapi import HTTPException
from openpyxl import Workbook
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AdmissionGroup, FavoriteGroup, User, VolunteerPlan, VolunteerPlanItem, utc_now
from app.schemas.business import (
    AutoFillRequest,
    FavoriteToggleResult,
    Group,
    Item,
    Plan,
    PlanDetail,
    UpdateItemMajors,
)
from app.services.recommend_service import (
    density_aware_factor,
    eligible,
    evaluate_batch_line,
    local_density,
    match_region,
    max_group_tuition,
    score_to_rank,
    split_terms,
)

LIMIT = 45

# 安徽省普通类分年份批次规则表（解决 2024 公安司法合并非平行 1 组 vs 2025 公安拆分平行 20 组等政策差异）
BATCH_NON_PARALLEL_BY_YEAR: dict[int, dict[str, set[str]]] = {
    2024: {
        "本科提前批": {"公安", "公安司法", "司法", "司法（含司法国家专项）", "司法及应急消防", "应急消防", "其他类", "其他类（含综合评价）"},
        "高职专科提前批": {"司法", "其他类", "其他类（含综合评价）"},
        "专项计划": {"高校专项"},
    },
    2025: {
        "本科提前批": {"司法", "司法（含司法国家专项）", "司法及应急消防", "应急消防", "其他类", "其他类（含综合评价）"},
        "高职专科提前批": {"司法", "其他类", "其他类（含综合评价）"},
        "专项计划": {"高校专项"},
    },
}


def plan_limit(plan, year: int = 2025) -> int:
    """按安徽官方分年份普通类批次规则返回该方案志愿上限（45 / 20 / 1）。"""
    btype = getattr(plan, "batch_type", "本科批") or "本科批"
    sub = (getattr(plan, "batch_sub_type", None) or "").strip()
    policy_year = year if year in BATCH_NON_PARALLEL_BY_YEAR else max(BATCH_NON_PARALLEL_BY_YEAR)
    non_parallel = BATCH_NON_PARALLEL_BY_YEAR[policy_year].get(btype, set())
    if btype in ("本科提前批", "高职专科提前批", "专项计划"):
        return 1 if sub in non_parallel else 20
    return LIMIT


STRATEGY_RATIOS: dict[str, tuple[float, float, float]] = {
    "balanced": (0.25, 0.45, 0.30),
    "school_first": (0.40, 0.40, 0.20),
    "major_first": (0.20, 0.50, 0.30),
    "in_province": (0.25, 0.45, 0.30),
    "postgrad_civil": (0.25, 0.45, 0.30),
    "value_first": (0.20, 0.45, 0.35),
}


def require(db, model, identifier, lock=False):
    record = db.get(model, identifier, with_for_update=True if lock else None)
    if record is None:
        raise HTTPException(404, "记录不存在")
    return record


def list_plans(db, user_id):
    require(db, User, user_id)
    return db.scalars(
        select(VolunteerPlan)
        .where(VolunteerPlan.user_id == user_id)
        .order_by(VolunteerPlan.updated_at.desc(), VolunteerPlan.id)
    ).all()


def rows(db, plan_id):
    return db.execute(
        select(VolunteerPlanItem, AdmissionGroup)
        .join(AdmissionGroup, VolunteerPlanItem.group_id == AdmissionGroup.id)
        .where(VolunteerPlanItem.plan_id == plan_id)
        .order_by(VolunteerPlanItem.order_no, VolunteerPlanItem.id)
    ).all()


def detail(db, plan):
    items = [
        Item(
            id=item.id,
            plan_id=item.plan_id,
            group_id=item.group_id,
            order_no=item.order_no,
            safety_factor=item.safety_factor,
            gradient_tag=item.gradient_tag,
            selected_majors_json=list(item.selected_majors_json or []),
            obey_adjustment=bool(item.obey_adjustment),
            advisor_comment=item.advisor_comment,
            group=Group.model_validate(group),
        )
        for item, group in rows(db, plan.id)
    ]
    plan_data = Plan.model_validate(plan).model_dump()
    plan_data["batch_limit"] = plan_limit(plan)
    return PlanDetail(**plan_data, items=items)


def invalidate(plan):
    plan.updated_at = utc_now()
    plan.ai_report = None


def update_profile(db, user_id, profile):
    user = require(db, User, user_id, lock=True)
    user.rank = score_to_rank(db, profile.year, profile.first_subject, profile.score)
    user.score = profile.score
    user.year = profile.year
    user.first_subject = profile.first_subject
    user.reselect_subjects_json = list(profile.reselect_subjects)
    if profile.nickname is not None:
        user.nickname = profile.nickname
    user.budget_max = profile.budget_max
    user.health_limits_json = list(profile.health_limits)
    user.single_subject_scores_json = dict(profile.single_subject_scores or {})
    user.foreign_language = profile.foreign_language
    user.preferred_region = profile.preferred_region

    density_info = local_density(db, user.year, user.first_subject, user.rank)
    plans = db.scalars(
        select(VolunteerPlan)
        .where(VolunteerPlan.user_id == user_id)
        .order_by(VolunteerPlan.id)
        .with_for_update()
    ).all()
    for plan in plans:
        for item, group in rows(db, plan.id):
            sf, _, _, tag, _ = density_aware_factor(
                db, user.year, user.first_subject, group.min_rank, user.rank, density_info=density_info
            )
            item.safety_factor, item.gradient_tag = sf, tag
        invalidate(plan)
    return user


def default_selected_majors(group: AdmissionGroup) -> list[str]:
    return [major["name"] for major in (group.majors_json or [])[:6]]


def add_item(
    db: Session,
    plan,
    group_id,
    selected_majors: list[str] | None = None,
    obey_adjustment: bool | None = None,
    advisor_comment: str | None = None,
):
    group = require(db, AdmissionGroup, group_id)
    user = require(db, User, plan.user_id)
    current = rows(db, plan.id)
    if any(item.group_id == group_id for item, _ in current):
        raise HTTPException(409, "该专业组已在本方案中")
    limit = plan_limit(plan)
    if len(current) >= limit:
        raise HTTPException(409, f"志愿数量已达 {limit} 个上限")
    if not eligible(group, user.first_subject, user.reselect_subjects_json):
        raise HTTPException(422, "当前选科不符合该专业组要求")
    # 安徽官方规则二：提前批各类互斥，填了军事就不能再填公安等其他类别
    if getattr(plan, "batch_type", "本科批") in ("本科提前批", "高职专科提前批"):
        new_sub = (getattr(group, "batch_sub_type", None) or "").strip()
        if new_sub:
            plan_sub = (getattr(plan, "batch_sub_type", None) or "").strip()
            if plan_sub and plan_sub != new_sub:
                raise HTTPException(
                    422,
                    f"安徽提前批各类互斥：本方案批次为「{plan_sub}」，不能混报「{new_sub}」",
                )
            existing_subs = {
                (getattr(g, "batch_sub_type", None) or "").strip()
                for _, g in current
                if (getattr(g, "batch_sub_type", None) or "").strip()
            }
            if existing_subs and new_sub not in existing_subs:
                raise HTTPException(
                    422,
                    f"安徽提前批各类互斥：本方案已包含「{'、'.join(sorted(existing_subs))}」，不能再混报「{new_sub}」",
                )
    if selected_majors is not None:
        valid_names = {major["name"] for major in (group.majors_json or [])}
        invalid = [name for name in selected_majors if name not in valid_names]
        if invalid:
            raise HTTPException(422, f"以下专业不属于该专业组：{', '.join(invalid)}")
        chosen_majors = list(selected_majors)
    else:
        chosen_majors = default_selected_majors(group)

    factor, _, _, tag, _ = density_aware_factor(
        db, group.year, user.first_subject, group.min_rank, user.rank
    )
    if getattr(group, "allow_obey_adjustment", True) is False:
        final_obey = False
    elif obey_adjustment is not None:
        final_obey = bool(obey_adjustment)
    else:
        final_obey = True
    db.add(
        VolunteerPlanItem(
            plan_id=plan.id,
            group_id=group.id,
            order_no=len(current) + 1,
            safety_factor=factor,
            gradient_tag=tag,
            selected_majors_json=chosen_majors,
            obey_adjustment=final_obey,
            advisor_comment=advisor_comment,
        )
    )
    invalidate(plan)
    return detail(db, plan)


def reorder(db, plan, ids):
    items = {item.id: item for item, _ in rows(db, plan.id)}
    if set(ids) != items.keys() or len(ids) != len(items):
        raise HTTPException(422, "item_ids 须完整包含本方案每个条目一次")
    for order, identifier in enumerate(ids, 1):
        items[identifier].order_no = order
    invalidate(plan)
    return detail(db, plan)


def auto_sort(db: Session, plan) -> PlanDetail:
    current = rows(db, plan.id)
    ordered = sorted(current, key=lambda pair: (pair[1].min_rank, pair[1].id, pair[0].id))
    for order, (item, _group) in enumerate(ordered, 1):
        item.order_no = order
    invalidate(plan)
    return detail(db, plan)


def update_item_majors(db: Session, plan, item_id: int, body: UpdateItemMajors) -> PlanDetail:
    item = find_item(db, plan, item_id)
    group = require(db, AdmissionGroup, item.group_id)
    valid_names = {major["name"] for major in (group.majors_json or [])}
    invalid = [name for name in body.selected_majors if name not in valid_names]
    if invalid:
        raise HTTPException(422, f"以下专业不属于该专业组：{', '.join(invalid)}")
    item.selected_majors_json = list(body.selected_majors)
    # 若该组不设专业服从志愿（如免费医学定向），强制为 False
    if getattr(group, "allow_obey_adjustment", True) is False:
        item.obey_adjustment = False
    else:
        item.obey_adjustment = body.obey_adjustment
    invalidate(plan)
    return detail(db, plan)


def auto_fill(db: Session, plan, body: AutoFillRequest) -> PlanDetail:
    user = require(db, User, plan.user_id)
    target_year = body.year if body.year is not None else (user.year or 2025)
    plan_batch = getattr(plan, "batch_type", "本科批") or "本科批"
    plan_sub = (getattr(plan, "batch_sub_type", None) or "").strip()
    is_vocational = plan_batch in ("高职专科批", "高职专科提前批")
    if not is_vocational:
        _, passed_undergrad = evaluate_batch_line(
            db, target_year, user.first_subject, score=user.score, rank=user.rank
        )
        if not passed_undergrad:
            raise HTTPException(
                422,
                "未达本科批控制线，本科批志愿无效，已阻止自动填充本科批方案，请关注高职专科批。",
            )

    if body.replace_existing:
        db.execute(delete(VolunteerPlanItem).where(VolunteerPlanItem.plan_id == plan.id))
        db.flush()

    current = rows(db, plan.id)
    existing_ids = {item.group_id for item, _ in current}
    limit = plan_limit(plan)
    slots = min(body.target_count, limit - len(current))
    if slots <= 0:
        return detail(db, plan)

    excluded_risks = set(body.exclude_risk_tags) | set(user.health_limits_json or [])
    keyword = body.keyword.strip().casefold()
    exclude_terms = split_terms(body.exclude_keyword)

    stmt = select(AdmissionGroup).where(
        AdmissionGroup.year == target_year,
        AdmissionGroup.first_subject == user.first_subject,
        AdmissionGroup.batch == plan_batch,
    )
    if plan_sub:
        stmt = stmt.where(AdmissionGroup.batch_sub_type == plan_sub)
    density_info = local_density(db, target_year, user.first_subject, user.rank)
    buckets: dict[str, list[tuple[AdmissionGroup, float, float, str, int]]] = {
        "冲": [], "稳": [], "保": [], "超保": [], "难冲": []
    }
    for group in db.scalars(stmt):
        if group.id in existing_ids:
            continue
        if not eligible(group, user.first_subject, user.reselect_subjects_json):
            continue
        if user.budget_max is not None and max_group_tuition(group) > user.budget_max:
            continue
        if body.strategy == "value_first" and max_group_tuition(group) > 10000:
            continue
        if excluded_risks and excluded_risks.intersection(group.risk_tags_json or []):
            continue
        if body.strategy == "in_province" and group.province != "安徽":
            continue
        if user.preferred_region and body.strategy != "in_province":
            if not match_region(group.province, user.preferred_region):
                continue
        names = [group.school_name, *(m["name"] for m in (group.majors_json or []))]
        if exclude_terms and any(t in n.casefold() for t in exclude_terms for n in names):
            continue
        kw_hit = 1 if (keyword and any(keyword in n.casefold() for n in names)) else 0
        if keyword and not kw_hit:
            continue
        sf, nf, _, tag, macro = density_aware_factor(
            db, target_year, user.first_subject, group.min_rank, user.rank, density_info=density_info
        )
        buckets[macro].append((group, sf, nf, tag, kw_hit))

    for macro, items in buckets.items():
        items.sort(key=lambda x: (-x[4], abs(x[2] - 1.0), x[0].min_rank, x[0].id))

    rush_r, steady_r, safe_r = STRATEGY_RATIOS[body.strategy]
    quotas = {
        "冲": max(1, round(slots * rush_r)),
        "稳": max(1, round(slots * steady_r)),
        "保": max(1, round(slots * safe_r)),
    }
    chosen: list[tuple[AdmissionGroup, float, str]] = []
    chosen_ids: set[int] = set()

    for macro in ("冲", "稳", "保"):
        for group, sf, _nf, tag, _ in buckets[macro][:quotas[macro]]:
            if len(chosen) >= slots:
                break
            chosen.append((group, sf, tag))
            chosen_ids.add(group.id)

    if len(chosen) < slots:
        for macro in ("稳", "保", "冲", "超保", "难冲"):
            for group, sf, _nf, tag, _ in buckets[macro]:
                if len(chosen) >= slots:
                    break
                if group.id not in chosen_ids:
                    chosen.append((group, sf, tag))
                    chosen_ids.add(group.id)

    for group, factor, tag in chosen:
        db.add(
            VolunteerPlanItem(
                plan_id=plan.id,
                group_id=group.id,
                order_no=len(current) + 1,
                safety_factor=factor,
                gradient_tag=tag,
                selected_majors_json=default_selected_majors(group),
                obey_adjustment=bool(getattr(group, "allow_obey_adjustment", True)),
            )
        )
    db.flush()
    return auto_sort(db, plan)


def find_item(db, plan, item_id):
    item = require(db, VolunteerPlanItem, item_id)
    if item.plan_id != plan.id:
        raise HTTPException(404, "本方案中没有该条目")
    return item


def remove_item(db, plan, item_id):
    db.delete(find_item(db, plan, item_id))
    ids = [item.id for item, _ in rows(db, plan.id)]
    return reorder(db, plan, ids)


def export_plan_excel(db: Session, plan) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "安徽志愿模拟填报草表"
    batch_label = getattr(plan, "batch_type", "本科批") or "本科批"
    if getattr(plan, "batch_sub_type", None):
        batch_label = f"{batch_label}·{plan.batch_sub_type}"
    headers = [
        "志愿序号", "所属批次", "院校代码", "院校名称", "校区", "专业组代码",
        "选科要求", "专业录取规则",
        "专业1", "专业2", "专业3", "专业4", "专业5", "专业6",
        "是否服从调剂", "梯度", "安全系数", "2025最低分", "2025最低位次",
        "学费范围(元/年)", "风险标签", "规划师批注",
    ]
    ws.append(headers)
    ws.freeze_panes = "A2"
    for item, group in rows(db, plan.id):
        majors = list(item.selected_majors_json or []) or default_selected_majors(group)
        padded = (majors + [""] * 6)[:6]
        fees = [int(m.get("tuition", 0)) for m in (group.majors_json or [])]
        fee_text = f"{min(fees)}-{max(fees)}" if fees else ""
        if getattr(group, "allow_obey_adjustment", True) is False:
            obey_text = "不设服从"
        else:
            obey_text = "服从" if item.obey_adjustment else "不服从"
        ws.append([
            item.order_no,
            batch_label,
            group.school_code,
            group.school_name,
            getattr(group, "campus", "主校区") or "主校区",
            group.group_code,
            f"{group.first_subject}/{group.reselect_req}",
            getattr(group, "major_rule", "分数优先") or "分数优先",
            *padded,
            obey_text,
            item.gradient_tag,
            item.safety_factor,
            group.min_score,
            group.min_rank,
            fee_text,
            "、".join(group.risk_tags_json or []),
            item.advisor_comment or "",
        ])
    widths = {
        "A": 10, "B": 16, "C": 12, "D": 20, "E": 12, "F": 12,
        "G": 14, "H": 14,
        "I": 18, "J": 18, "K": 18, "L": 18, "M": 18, "N": 18,
        "O": 14, "P": 10, "Q": 10, "R": 12, "S": 14, "T": 16, "U": 18, "V": 26,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def list_favorites(db: Session, user_id: int) -> list[Group]:
    require(db, User, user_id)
    groups = db.scalars(
        select(AdmissionGroup)
        .join(FavoriteGroup, FavoriteGroup.group_id == AdmissionGroup.id)
        .where(FavoriteGroup.user_id == user_id)
        .order_by(FavoriteGroup.created_at.desc(), FavoriteGroup.id.desc())
    ).all()
    return [Group.model_validate(g) for g in groups]


def toggle_favorite(db: Session, user_id: int, group_id: int) -> FavoriteToggleResult:
    require(db, User, user_id)
    require(db, AdmissionGroup, group_id)
    existing = db.scalar(
        select(FavoriteGroup).where(
            FavoriteGroup.user_id == user_id,
            FavoriteGroup.group_id == group_id,
        )
    )
    if existing is not None:
        db.delete(existing)
        favorited = False
    else:
        db.add(FavoriteGroup(user_id=user_id, group_id=group_id))
        favorited = True
    db.flush()
    ids = list(
        db.scalars(
            select(FavoriteGroup.group_id)
            .where(FavoriteGroup.user_id == user_id)
            .order_by(FavoriteGroup.created_at.desc(), FavoriteGroup.id.desc())
        )
    )
    return FavoriteToggleResult(favorited=favorited, group_ids=ids)
