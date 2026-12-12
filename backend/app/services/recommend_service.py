import math
import re
import statistics

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdmissionGroup, BatchLine, ScoreRank
from app.schemas.business import (
    PROBABILITY_DISCLAIMER,
    EquivalentRankResponse,
    Group,
    MajorChanceItem,
    MajorChanceRequest,
    MajorChanceResponse,
    Recommendation,
    RiskWarning,
)

YANGTZE_PROVINCES = {"安徽", "江苏", "浙江", "上海"}
MACRO_BUCKETS = ("难冲", "冲", "稳", "保", "超保")

# 密度归一化基准：以 25 分等效分差为 1 个标准单位（初始设计为 10，经物理 480/540/600/660 四点对照校准后调至 25，
# 使 ±3.75 分对应稳档、-3.75~-15 分对应冲档、+3.75~+16.25 分对应保档，且不改动 PRD 六档阈值）
NORMALIZE_BASE = 25.0
# 局部密度采样半窗：考生分数上下各 3 分（共 6 分跨度）
DENSITY_HALF_WINDOW = 3
# 压线段判定宽度：本科线上 0–15 分
PRESS_LINE_MARGIN = 15

DISCLAIMER = PROBABILITY_DISCLAIMER

NONE_REQ_VARIANTS = {"", "不限", "不限选考科目", "无要求", "不提科目要求"}
SUBJECT_ALIASES = {
    "化学": "化学",
    "生物": "生物",
    "生物学": "生物",
    "思想政治": "思想政治",
    "政治": "思想政治",
    "地理": "地理",
}


def _norm_subject(token: str) -> str:
    cleaned = token.strip()
    return SUBJECT_ALIASES.get(cleaned, cleaned)


def tie_break_key(
    total_score: int,
    single_subject_scores: dict[str, int] | None,
    first_subject: str,
    reselect_subjects: list[str] | None = None,
) -> tuple[int, int, int, int, int, int]:
    """安徽省 3+1+2 普通类官方投档同分排序比较键（从高到低）：
    1. 高考文化课总分（含政策加分）
    2. 语文 + 数学两科之和
    3. 语文或数学单科最高成绩
    4. 外语单科成绩
    5. 首选科目（物理或历史）单科成绩
    6. 再选科目（2科中）单科最高成绩
    说明：一分一段表中的真实省排位已内置该规则；此函数用于单科成绩齐全时的同分精确比较与 AI 解读校验。
    """
    scores = single_subject_scores or {}
    chinese = int(scores.get("语文", 0) or 0)
    math_s = int(scores.get("数学", 0) or 0)
    foreign = int(scores.get("外语", scores.get("英语", 0)) or 0)
    first_s = int(scores.get(first_subject, 0) or 0)
    reselect_list = reselect_subjects or ["化学", "生物", "思想政治", "地理"]
    reselect_max = max((int(scores.get(sub, 0) or 0) for sub in reselect_list), default=0)
    return (
        int(total_score),
        chinese + math_s,
        max(chinese, math_s),
        foreign,
        first_s,
        reselect_max,
    )


def score_bounds(db: Session, year: int, first_subject: str) -> tuple[int, int]:
    min_score, max_score = db.execute(
        select(func.min(ScoreRank.score), func.max(ScoreRank.score)).where(
            ScoreRank.year == year, ScoreRank.first_subject == first_subject
        )
    ).one()
    if min_score is None or max_score is None:
        raise HTTPException(404, "该年份、首选科目暂无一分一段数据")
    return int(min_score), int(max_score)


def score_to_rank(db: Session, year: int, first_subject: str, score: int) -> int:
    min_score, max_score = score_bounds(db, year, first_subject)
    if score < min_score or score > max_score:
        raise HTTPException(
            422,
            f"分数 {score} 超出 {year} 年{first_subject}类分档表范围 [{min_score}, {max_score}]，请核对输入",
        )
    rank = db.scalar(
        select(ScoreRank.rank).where(
            ScoreRank.year == year,
            ScoreRank.first_subject == first_subject,
            ScoreRank.score == score,
        )
    )
    if rank is None:
        raise HTTPException(404, "该年份、首选科目和分数暂无位次数据")
    return int(rank)


def rank_to_score(db: Session, year: int, first_subject: str, rank: int) -> int | None:
    """在一分一段表中反查最接近给定位次的分数。"""
    rows = list(
        db.execute(
            select(ScoreRank.score, ScoreRank.rank)
            .where(ScoreRank.year == year, ScoreRank.first_subject == first_subject)
            .order_by(ScoreRank.score.desc())
        ).all()
    )
    if not rows:
        return None
    best_score, _ = min(rows, key=lambda r: (abs(int(r[1]) - rank), -int(r[0])))
    return int(best_score)


def local_density(
    db: Session, year: int, first_subject: str, user_rank: int
) -> tuple[float | None, int | None]:
    """计算考生所处分数段上下各 3 分的局部密度（人/分）。"""
    rows = list(
        db.execute(
            select(ScoreRank.score, ScoreRank.rank, ScoreRank.count)
            .where(ScoreRank.year == year, ScoreRank.first_subject == first_subject)
            .order_by(ScoreRank.score.desc())
        ).all()
    )
    if not rows:
        return None, None
    best_score = int(min(rows, key=lambda r: (abs(int(r[1]) - user_rank), -int(r[0])))[0])
    min_s = int(rows[-1][0])
    max_s = int(rows[0][0])
    lo = max(min_s, best_score - DENSITY_HALF_WINDOW)
    hi = min(max_s, best_score + DENSITY_HALF_WINDOW)
    window_counts = [int(r[2] or 0) for r in rows if lo <= int(r[0]) <= hi]
    total_count = sum(window_counts)
    if total_count <= 0 or not window_counts:
        return None, best_score
    return total_count / float(len(window_counts)), best_score


def eligible(group, first_subject: str, reselect_subjects) -> bool:
    """选科匹配：支持 none / and / or 三种逻辑与常见字符串变体。"""
    if group.first_subject != first_subject:
        return False

    raw_req = (getattr(group, "reselect_req", "") or "").strip()
    req_type = (getattr(group, "reselect_req_type", "") or "").strip().lower()

    if raw_req in NONE_REQ_VARIANTS:
        return True

    user_set = {_norm_subject(s) for s in (reselect_subjects or []) if s}

    if req_type not in ("and", "or"):
        if "/" in raw_req or "或" in raw_req:
            req_type = "or"
        else:
            req_type = "and"

    if req_type == "or":
        tokens = [_norm_subject(t) for t in re.split(r"[/、,，\s]+|或", raw_req) if t.strip()]
        if not tokens:
            return True
        return any(t in user_set for t in tokens)

    tokens = [_norm_subject(t) for t in re.split(r"[+＋、,，\s]+|和|且", raw_req) if t.strip()]
    if not tokens:
        return True
    return set(tokens).issubset(user_set)


def classify_factor(factor: float) -> tuple[str, str]:
    """按 PRD 六梯度边界映射（<1 越难考，>1 越易考）：
    <0.40 难冲击(难冲) | <0.65 高冲击(冲) | <0.85 低冲击(冲)
    <1.00 低稳妥(稳)   | <1.15 高稳妥(稳) | <1.35 低保底(保)
    <=1.65 高保底(保)  | >1.65 超保底(超保)
    """
    for threshold, tag, macro in (
        (0.40, "难冲击", "难冲"),
        (0.65, "高冲击", "冲"),
        (0.85, "低冲击", "冲"),
        (1.00, "低稳妥", "稳"),
        (1.15, "高稳妥", "稳"),
        (1.35, "低保底", "保"),
    ):
        if factor < threshold:
            return tag, macro
    if factor <= 1.65:
        return "高保底", "保"
    return "超保底", "超保"


def gradient(min_rank: int, user_rank: int) -> tuple[float, str, str]:
    """原位次比值算法（保留兼容与单测）。"""
    factor = round(min_rank / max(user_rank, 1), 2)
    tag, macro = classify_factor(factor)
    return factor, tag, macro


def density_aware_factor(
    db: Session,
    year: int,
    first_subject: str,
    min_rank: int,
    user_rank: int,
    density_info: tuple[float | None, int | None] | None = None,
) -> tuple[float, float, float, str, str]:
    """位次密度归一化安全系数。
    返回 (safety_factor, normalized_factor, equivalent_score_gap, gradient_tag, macro_gradient)。
    """
    safety_factor = round(min_rank / max(user_rank, 1), 2)
    density, _ = density_info if density_info is not None else local_density(db, year, first_subject, user_rank)
    if density is not None and density > 0:
        equivalent_score_gap = round((min_rank - user_rank) / density, 2)
        normalized_factor = round(1.0 + equivalent_score_gap / NORMALIZE_BASE, 2)
    else:
        equivalent_score_gap = 0.0
        normalized_factor = safety_factor
    tag, macro = classify_factor(normalized_factor)
    return safety_factor, normalized_factor, equivalent_score_gap, tag, macro


def _get(obj, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def admission_probability(
    group,
    normalized_factor: float,
    density: float | None = None,
) -> float:
    """估算录取概率（1.0–99.0），基于四因子加权：
    - normalized_factor 主因子（权重 0.50）
    - 历史可比位次波动率（权重 0.20）
    - 招生计划同比变化（权重 0.15）
    - 考生分数段拥挤度（权重 0.15）
    """
    # 1. normalized_factor sigmoid (0-100)
    factor_score = 100.0 / (1.0 + math.exp(-4.2 * (normalized_factor - 1.0)))

    # 2. 历史位次波动率（仅使用 comparable=True 的新高考年份）
    history = [
        h for h in (getattr(group, "history_ranks_json", None) or [])
        if _get(h, "comparable", True) and _get(h, "min_rank")
    ]
    if len(history) >= 2:
        ranks = [float(_get(h, "min_rank")) for h in history]
        mean_r = statistics.mean(ranks)
        std_r = statistics.pstdev(ranks)
        cv = std_r / max(mean_r, 1.0)
        # 波动率越高，确定性越低（向中间或下调收敛）
        volatility_score = max(10.0, min(90.0, 80.0 - cv * 220.0))
    else:
        volatility_score = 55.0

    # 3. 招生计划同比变化
    plan_hist = [h for h in history if _get(h, "plan_count")]
    if len(plan_hist) >= 2:
        plan_hist_sorted = sorted(plan_hist, key=lambda h: int(_get(h, "year", 0)))
        prev_plan = max(int(_get(plan_hist_sorted[-2], "plan_count")), 1)
        curr_plan = int(_get(plan_hist_sorted[-1], "plan_count"))
        plan_delta = (curr_plan - prev_plan) / prev_plan
        plan_score = max(10.0, min(90.0, 50.0 + plan_delta * 60.0))
    else:
        plan_score = 50.0

    # 4. 考生分数段拥挤度（每分人数越多，同分竞争越激烈，概率略下调）
    if density is not None and density > 0:
        crowd_score = max(15.0, min(90.0, 85.0 - density / 30.0))
    else:
        crowd_score = 55.0

    prob = (
        0.50 * factor_score
        + 0.20 * volatility_score
        + 0.15 * plan_score
        + 0.15 * crowd_score
    )
    return round(max(1.0, min(99.0, prob)), 1)


def equivalent_rank(
    db: Session,
    target_year: int,
    first_subject: str,
    source_year: int,
    source_rank: int,
) -> EquivalentRankResponse:
    """跨年等效位次换算：排除 2023 及以前老高考不可比年份。"""
    if source_year <= 2023 or target_year <= 2023:
        return EquivalentRankResponse(
            source_rank=source_rank,
            equivalent_rank=None,
            source_score=None,
            equivalent_score=None,
            comparable=False,
            reason="2023年及以前为安徽老高考文理分科口径，与2024年起新高考3+1+2位次不可直接换算",
        )

    src_score = rank_to_score(db, source_year, first_subject, source_rank)
    if src_score is None:
        return EquivalentRankResponse(
            source_rank=source_rank,
            equivalent_rank=None,
            source_score=None,
            equivalent_score=None,
            comparable=False,
            reason=f"缺少 {source_year} 年{first_subject}类一分一段数据",
        )

    try:
        t_min, t_max = score_bounds(db, target_year, first_subject)
    except HTTPException:
        return EquivalentRankResponse(
            source_rank=source_rank,
            equivalent_rank=None,
            source_score=src_score,
            equivalent_score=None,
            comparable=False,
            reason=f"缺少 {target_year} 年{first_subject}类一分一段数据",
        )

    bounded_score = min(max(src_score, t_min), t_max)
    eq_rank = score_to_rank(db, target_year, first_subject, bounded_score)
    eq_score = rank_to_score(db, target_year, first_subject, source_rank)
    return EquivalentRankResponse(
        source_rank=source_rank,
        equivalent_rank=eq_rank,
        source_score=src_score,
        equivalent_score=eq_score,
        comparable=True,
        reason=f"按 {source_year} 年位次反查得 {src_score} 分，正查 {target_year} 年同分位次为 {eq_rank}",
    )


def get_batch_lines(db: Session, year: int, first_subject: str) -> list[BatchLine]:
    rows = list(
        db.scalars(
            select(BatchLine)
            .where(BatchLine.year == year, BatchLine.first_subject == first_subject)
            .order_by(BatchLine.score.desc())
        )
    )
    if not rows:
        raise HTTPException(404, f"暂无 {year} 年{first_subject}类批次线数据")
    return rows


def evaluate_batch_line(
    db: Session,
    year: int,
    first_subject: str,
    score: int | None = None,
    rank: int | None = None,
) -> tuple[list[RiskWarning], bool]:
    """校验考生分数与批次线关系，返回 (warnings, passed_undergrad)。"""
    rows = list(
        db.scalars(
            select(BatchLine).where(
                BatchLine.year == year, BatchLine.first_subject == first_subject
            )
        )
    )
    if not rows:
        return [], True

    by_name = {r.batch_name: r for r in rows}
    undergrad = by_name.get("本科批")
    special = by_name.get("特殊类型招生控制线")
    if undergrad is None:
        return [], True

    user_score = score
    if user_score is None and rank is not None:
        user_score = rank_to_score(db, year, first_subject, rank)
    if user_score is None:
        return [], True

    warnings: list[RiskWarning] = []
    if user_score < undergrad.score:
        warnings.append(
            RiskWarning(
                level="high",
                type="below_batch_line",
                message=f"未达本科批控制线（{undergrad.score} 分），本科批志愿无效，请关注高职专科批。",
                affected_orders=[],
            )
        )
        return warnings, False

    if user_score - undergrad.score <= PRESS_LINE_MARGIN:
        warnings.append(
            RiskWarning(
                level="high",
                type="press_batch_line",
                message=(
                    f"压线考生滑档风险极高（仅超本科线 {user_score - undergrad.score} 分），"
                    "建议保底志愿占比不低于 50%，并密切关注征集志愿。"
                ),
                affected_orders=[],
            )
        )
    elif special is not None and user_score < special.score:
        warnings.append(
            RiskWarning(
                level="info",
                type="below_special_line",
                message=f"已过本科批控制线（{undergrad.score} 分），未达特殊类型招生控制线（{special.score} 分），强基/高校专项等特殊类型受限。",
                affected_orders=[],
            )
        )

    return warnings, True


def major_chance(db: Session, group: AdmissionGroup, req: MajorChanceRequest) -> MajorChanceResponse:
    """计算进档概率及所选各专业的专业级录取概率与调剂风险。"""
    density_info = local_density(db, req.year, req.first_subject, req.rank)
    density, user_score = density_info
    _, group_norm, _, _, _ = density_aware_factor(
        db, req.year, req.first_subject, group.min_rank, req.rank, density_info=density_info
    )
    group_prob = admission_probability(group, group_norm, density)

    all_majors = list(group.majors_json or [])
    if not all_majors:
        raise HTTPException(404, "该专业组暂无专业明细数据")

    # 组内录取分最低的专业作为调剂兜底去向
    worst_major_obj = min(all_majors, key=lambda m: (int(_get(m, "min_score") or group.min_score), -int(_get(m, "min_rank") or group.min_rank)))
    worst_case_major = str(_get(worst_major_obj, "name", ""))

    if req.selected_majors:
        by_name = {str(_get(m, "name", "")): m for m in all_majors}
        chosen_objs = [by_name[name] for name in req.selected_majors if name in by_name]
        if not chosen_objs:
            raise HTTPException(422, "所选专业均不属于该专业组")
    else:
        chosen_objs = all_majors[:6]

    effective_user_score = user_score if user_score is not None else group.min_score
    major_items: list[MajorChanceItem] = []
    for m in chosen_objs:
        m_score = int(_get(m, "min_score") or group.min_score)
        m_rank = int(_get(m, "min_rank") or group.min_rank)
        _, m_norm, _, _, _ = density_aware_factor(
            db, req.year, req.first_subject, m_rank, req.rank, density_info=density_info
        )
        m_prob = admission_probability(group, m_norm, density)
        major_items.append(
            MajorChanceItem(
                name=str(_get(m, "name", "")),
                min_score=m_score,
                min_rank=m_rank,
                admit_probability=m_prob,
                score_gap=effective_user_score - m_score,
            )
        )

    low_40_all = all(item.admit_probability < 40.0 for item in major_items)
    under_50_cnt = sum(1 for item in major_items if item.admit_probability < 50.0)
    if low_40_all:
        risk_level = "high"
        suggestion = (
            f"所选专业录取概率均低于 40%，进档后极易被调剂至组内低分专业「{worst_case_major}」；"
            "建议替换 2–3 个组内中低分专业或谨慎评估是否服从调剂。"
        )
    elif under_50_cnt >= 2:
        risk_level = "medium"
        suggestion = (
            f"有 {under_50_cnt} 个所选专业录取概率低于 50%，存在一定调剂风险（最可能调剂至「{worst_case_major}」），"
            "建议在后序专业志愿中保留 1–2 个组内保底专业。"
        )
    else:
        risk_level = "low"
        suggestion = "所选专业梯度相对合理，进档后被调剂风险较低，建议仍勾选服从调剂以防退档。"

    return MajorChanceResponse(
        group_admit_probability=group_prob,
        majors=major_items,
        adjustment_risk=risk_level,
        worst_case_major=worst_case_major,
        suggestion=suggestion,
        disclaimer=DISCLAIMER,
    )


def split_terms(raw: str) -> list[str]:
    return [part.casefold() for part in re.split(r"[\s,，、;；]+", raw.strip()) if part]


def match_region(province: str, region: str) -> bool:
    if not region:
        return True
    if region == "安徽省内":
        return province == "安徽"
    if region == "长三角":
        return province in YANGTZE_PROVINCES
    return True


def max_group_tuition(group) -> int:
    tuitions = [int(major.get("tuition", 0)) for major in (group.majors_json or [])]
    return max(tuitions) if tuitions else 0


def sort_ranked_items(rows: list[tuple], sort_by: str):
    # row tuple: (group, safety_factor, normalized_factor, eq_gap, prob, tag, macro)
    if sort_by == "min_rank":
        return sorted(rows, key=lambda r: (r[0].min_rank, r[0].id))
    if sort_by == "plan_count":
        return sorted(rows, key=lambda r: (-r[0].plan_count, abs(r[2] - 1.0), r[0].min_rank, r[0].id))
    return sorted(rows, key=lambda r: (abs(r[2] - 1.0), r[0].min_rank, r[0].id))


SCHOOL_TYPES = ("公办", "民办", "独立学院", "中外合作办学", "内地与港澳台地区合作办学", "境外高校独立办学")
SCHOOL_LEVELS = ("985", "211", "双一流", "C9", "国重点", "省重点", "省属重点", "双非",
                 "双高计划", "示范高职", "骨干高职", "保研资格", "乡村振兴人才培养优质校")


def school_types(group) -> set[str]:
    tags = set(group.school_tags_json or [])
    if "公办专科" in tags:
        tags.add("公办")
    return tags.intersection(SCHOOL_TYPES)


def admission_modes(group) -> list[str]:
    # Only use declared subtypes and cooperation labels. Tuition alone is ambiguous.
    modes = [group.batch_sub_type] if group.batch_sub_type else []
    tags = set(group.school_tags_json or []) | set(group.risk_tags_json or [])
    if tags & {"中外合作", "中外合办", "中外合作办学"}:
        modes.append("中外合作办学")
    if "内地与港澳台地区合作办学" in tags:
        modes.append("内地与港澳台地区合作办学")
    return modes or ["普通招生"]


def recommend(db: Session, query: Recommendation):
    statement = select(AdmissionGroup).where(
        AdmissionGroup.year == query.year, AdmissionGroup.first_subject == query.first_subject
    )
    if query.batch_type:
        statement = statement.where(AdmissionGroup.batch == query.batch_type)
    if query.batch_sub_type:
        statement = statement.where(AdmissionGroup.batch_sub_type == query.batch_sub_type)
    if query.province:
        statement = statement.where(AdmissionGroup.province == query.province)
    if query.city:
        statement = statement.where(AdmissionGroup.city == query.city)

    density_info = local_density(db, query.year, query.first_subject, query.rank)
    density, user_score = density_info
    batch_warnings, _ = evaluate_batch_line(
        db, query.year, query.first_subject, score=user_score, rank=query.rank
    )

    counts = dict.fromkeys(MACRO_BUCKETS, 0)
    keyword = query.keyword.casefold()
    exclude_terms = split_terms(query.exclude_keyword)
    excluded_risks = set(query.exclude_risk_tags)
    matched: list[tuple] = []
    provinces = {loc.province for loc in query.locations if not loc.city}
    cities = {(loc.province, loc.city) for loc in query.locations if loc.city}
    majors = set(query.major_names)
    modes = set(query.admission_modes)
    types = set(query.school_types)
    levels = set(query.school_levels)

    for group in db.scalars(statement):
        if not eligible(group, query.first_subject, query.reselect_subjects):
            continue
        if not match_region(group.province, query.region):
            continue
        if query.locations and group.province not in provinces and (group.province, group.city) not in cities:
            continue
        if types and types.isdisjoint(school_types(group)):
            continue
        if levels and levels.isdisjoint(group.school_tags_json):
            continue
        if modes and modes.isdisjoint(admission_modes(group)):
            continue
        if majors and not any(major["name"] in majors for major in group.majors_json):
            continue
        if query.school_tag and query.school_tag not in group.school_tags_json:
            continue
        if query.max_tuition is not None and max_group_tuition(group) > query.max_tuition:
            continue
        if excluded_risks and excluded_risks.intersection(group.risk_tags_json):
            continue
        names = [group.school_name, *(major["name"] for major in group.majors_json)]
        if keyword and not any(keyword in name.casefold() for name in names):
            continue
        if exclude_terms and any(term in name.casefold() for term in exclude_terms for name in names):
            continue

        safety_factor, norm_factor, eq_gap, tag, macro = density_aware_factor(
            db, query.year, query.first_subject, group.min_rank, query.rank, density_info=density_info
        )
        prob = admission_probability(group, norm_factor, density)
        counts[macro] += 1
        if query.macro_gradient not in ("全部", macro):
            continue
        matched.append((group, safety_factor, norm_factor, eq_gap, prob, tag, macro))

    ordered = sort_ranked_items(matched, query.sort_by)
    total = len(ordered)
    offset = (query.page - 1) * query.page_size
    page_rows = ordered[offset:offset + query.page_size]
    items = [
        dict(
            Group.model_validate(group).model_dump(),
            admission_modes=admission_modes(group),
            safety_factor=safety_factor,
            normalized_factor=norm_factor,
            equivalent_score_gap=eq_gap,
            admission_probability=prob,
            gradient_tag=tag,
            macro_gradient=macro,
        )
        for group, safety_factor, norm_factor, eq_gap, prob, tag, macro in page_rows
    ]
    return {
        "total": total,
        "items": items,
        "gradient_counts": counts,
        "batch_warnings": [w.model_dump() for w in batch_warnings],
        "disclaimer": DISCLAIMER,
    }
