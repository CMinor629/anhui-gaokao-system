from collections import Counter, defaultdict

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AdmissionGroup, ScoreRank
from app.schemas.business import (
    FilterOptions,
    Group,
    MajorCatalogResponse,
    MajorCategory,
    MajorGroupMatch,
    MajorSchoolsQuery,
    MajorSchoolsResponse,
    MajorSummary,
    SchoolDetail,
    SchoolSummary,
    ScoreRangePoint,
    ScoreRankRangeResponse,
    ScoreSimulation,
)
from app.services.recommend_service import (
    DISCLAIMER,
    MACRO_BUCKETS,
    SCHOOL_LEVELS,
    SCHOOL_TYPES,
    school_types,
    admission_modes,
    admission_probability,
    density_aware_factor,
    eligible,
    local_density,
    match_region,
    max_group_tuition,
    score_bounds,
    score_to_rank,
)

CATEGORY_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("工学", "计算机、电子信息、机械、自动化、材料与工程类", (
        "计算机", "软件", "电子", "机械", "车辆", "材料", "自动化", "工程", "物联网", "数据科学", "食品",
    )),
    ("理学", "数学、物理、化学、生物与统计学类", (
        "数学", "物理", "化学", "生物", "统计", "信息与计算", "环境科学",
    )),
    ("医学", "临床医学、麻醉、影像、药学与中医学类", (
        "医学", "临床", "麻醉", "药学", "中药", "针灸", "健康服务", "预防医学",
    )),
    ("经济学与管理学", "金融、经济、会计、财管与公共管理类", (
        "经济", "金融", "财政", "会计", "财务", "工商管理", "市场营销", "信息管理", "公共事业管理", "行政管理", "劳动与社会保障",
    )),
    ("法学与社会学", "法学、社会学与社会工作类", (
        "法学", "社会学", "社会工作", "马克思主义", "思想政治",
    )),
    ("文学与教育学", "汉语言、外语、历史与师范教育类", (
        "汉语言", "英语", "历史", "教育",
    )),
    ("农学", "农业资源、农林经济与环境类", (
        "农业", "农林",
    )),
]

TAG_ORDER = {"985": 0, "211": 1, "双一流": 2, "双非": 3}


def classify_major(name: str) -> str:
    for category, _desc, keywords in CATEGORY_RULES:
        if any(keyword in name for keyword in keywords):
            return category
    return "其他"


def filter_options(
    db: Session, year: int, first_subject: str | None = None, batch_type: str | None = None,
    reselect_subjects: list[str] | None = None, batch_sub_type: str = "",
) -> FilterOptions:
    stmt = select(AdmissionGroup).where(AdmissionGroup.year == year)
    if first_subject:
        stmt = stmt.where(AdmissionGroup.first_subject == first_subject)
    if batch_type:
        stmt = stmt.where(AdmissionGroup.batch == batch_type)
    if batch_sub_type:
        stmt = stmt.where(AdmissionGroup.batch_sub_type == batch_sub_type)
    places = defaultdict(Counter)
    types = set()
    modes = Counter()
    majors = Counter()
    provinces: set[str] = set()
    cities: set[str] = set()
    school_tags: set[str] = set()
    risk_tags: set[str] = set()
    city_counts: dict[str, int] = defaultdict(int)
    province_counts: dict[str, int] = defaultdict(int)
    for group in db.scalars(stmt):
        if reselect_subjects and first_subject and not eligible(group, first_subject, reselect_subjects):
            continue
        places[group.province][group.city] += 1
        types.update(school_types(group))
        modes.update(admission_modes(group))
        majors.update({m["name"] for m in group.majors_json})
        provinces.add(group.province)
        cities.add(group.city)
        province_counts[group.province] += 1
        city_counts[group.city] += 1
        school_tags.update(group.school_tags_json or [])
        risk_tags.update(group.risk_tags_json or [])

    categories = defaultdict(list)
    for name in sorted(majors, key=lambda n: (-majors[n], n)):
        categories[classify_major(name)].append(name)

    # Municipalities store districts in city. A shortcut selects the whole municipality.
    hot = Counter()
    for province, city_map in places.items():
        if province in {"北京", "上海", "天津", "重庆"}:
            hot[province, ""] = province_counts[province]
        else:
            for city, count in city_map.items():
                hot[province, city] = count
    ranked = sorted(hot, key=lambda pair: (pair != ("安徽", "合肥"), -hot[pair], pair))
    return FilterOptions(
        cities_by_province={p: sorted(cs, key=lambda c: (-cs[c], c)) for p, cs in places.items()},
        hot_cities=[{"province": p, "city": c} for p, c in ranked[:12]],
        admission_modes=sorted(modes, key=lambda k: (k != "普通招生", -modes[k], k)),
        majors_by_category=dict(categories),
        popular_majors=sorted(majors, key=lambda n: (-majors[n], n))[:12],
        school_types=[t for t in SCHOOL_TYPES if t in types],
        school_levels=[t for t in SCHOOL_LEVELS if t in school_tags],
        provinces=sorted(provinces, key=lambda p: (0 if p == "安徽" else 1, -province_counts[p], p)),
        cities=sorted(cities, key=lambda c: (0 if c == "合肥" else 1, -city_counts[c], c)),
        school_tags=sorted(school_tags, key=lambda t: (TAG_ORDER.get(t, 99), t)),
        risk_tags=sorted(risk_tags),
    )


def major_catalog(
    db: Session,
    year: int,
    first_subject: str | None = None,
    keyword: str = "",
) -> MajorCatalogResponse:
    stmt = select(AdmissionGroup).where(AdmissionGroup.year == year)
    if first_subject:
        stmt = stmt.where(AdmissionGroup.first_subject == first_subject)

    kw = keyword.strip().casefold()
    agg: dict[str, dict] = {}
    for group in db.scalars(stmt):
        for major in group.majors_json or []:
            name = major["name"]
            if kw and kw not in name.casefold():
                continue
            tuition = int(major.get("tuition", 0))
            entry = agg.get(name)
            if entry is None:
                entry = {
                    "name": name,
                    "category": classify_major(name),
                    "group_ids": set(),
                    "school_codes": set(),
                    "min_score": group.min_score,
                    "max_score": group.min_score,
                    "min_rank": group.min_rank,
                    "max_rank": group.min_rank,
                    "min_tuition": tuition,
                    "max_tuition": tuition,
                    "reselect_reqs": set(),
                }
                agg[name] = entry
            entry["group_ids"].add(group.id)
            entry["school_codes"].add(group.school_code)
            entry["min_score"] = min(entry["min_score"], group.min_score)
            entry["max_score"] = max(entry["max_score"], group.min_score)
            entry["min_rank"] = min(entry["min_rank"], group.min_rank)
            entry["max_rank"] = max(entry["max_rank"], group.min_rank)
            entry["min_tuition"] = min(entry["min_tuition"], tuition)
            entry["max_tuition"] = max(entry["max_tuition"], tuition)
            entry["reselect_reqs"].add(group.reselect_req)

    summaries: list[MajorSummary] = [
        MajorSummary(
            name=e["name"],
            category=e["category"],
            group_count=len(e["group_ids"]),
            school_count=len(e["school_codes"]),
            min_score=e["min_score"],
            max_score=e["max_score"],
            min_rank=e["min_rank"],
            max_rank=e["max_rank"],
            min_tuition=e["min_tuition"],
            max_tuition=e["max_tuition"],
            reselect_reqs=sorted(e["reselect_reqs"]),
        )
        for e in agg.values()
    ]
    summaries.sort(key=lambda s: (-s.group_count, s.min_rank, s.name))
    hot_majors = summaries[:10]

    by_cat: dict[str, list[MajorSummary]] = defaultdict(list)
    for item in summaries:
        by_cat[item.category].append(item)

    desc_map = {cat: desc for cat, desc, _ in CATEGORY_RULES}
    ordered_cats = [cat for cat, _, _ in CATEGORY_RULES if cat in by_cat]
    if "其他" in by_cat:
        ordered_cats.append("其他")

    categories = [
        MajorCategory(
            category=cat,
            description=desc_map.get(cat, "其他本科专业"),
            major_count=len(by_cat[cat]),
            majors=by_cat[cat],
        )
        for cat in ordered_cats
    ]
    return MajorCatalogResponse(hot_majors=hot_majors, categories=categories)


def major_schools(db: Session, query: MajorSchoolsQuery) -> MajorSchoolsResponse:
    stmt = select(AdmissionGroup).where(
        AdmissionGroup.year == query.year,
        AdmissionGroup.first_subject == query.first_subject,
    )
    excluded_risks = set(query.exclude_risk_tags)
    target = query.major_name.strip().casefold()
    matches: list[MajorGroupMatch] = []
    eligible_count = 0
    density_info = local_density(db, query.year, query.first_subject, query.rank)
    density = density_info[0]

    for group in db.scalars(stmt):
        majors = group.majors_json or []
        matched_major = next((m for m in majors if m["name"].casefold() == target), None)
        if matched_major is None:
            matched_major = next((m for m in majors if target in m["name"].casefold()), None)
        if matched_major is None:
            continue
        if not match_region(group.province, query.region):
            continue
        if query.max_tuition is not None and max_group_tuition(group) > query.max_tuition:
            continue
        if excluded_risks and excluded_risks.intersection(group.risk_tags_json):
            continue

        is_eligible = eligible(group, query.first_subject, query.reselect_subjects)
        if is_eligible:
            eligible_count += 1
        if query.only_eligible and not is_eligible:
            continue

        sf, nf, eq_gap, tag, macro = density_aware_factor(
            db, query.year, query.first_subject, group.min_rank, query.rank, density_info=density_info
        )
        prob = admission_probability(group, nf, density)
        if query.macro_gradient not in ("全部", macro):
            continue
        other_majors = [m["name"] for m in majors if m["name"] != matched_major["name"]]
        matches.append(
            MajorGroupMatch(
                **Group.model_validate(group).model_dump(),
                safety_factor=sf,
                normalized_factor=nf,
                equivalent_score_gap=eq_gap,
                admission_probability=prob,
                gradient_tag=tag,
                macro_gradient=macro,
                eligible=is_eligible,
                matched_tuition=int(matched_major.get("tuition", 0)),
                other_majors=other_majors,
            )
        )

    if query.sort_by == "min_rank":
        matches.sort(key=lambda m: (not m.eligible, m.min_rank, m.id))
    elif query.sort_by == "plan_count":
        matches.sort(key=lambda m: (not m.eligible, -m.plan_count, abs(m.normalized_factor - 1.0), m.id))
    else:
        matches.sort(key=lambda m: (not m.eligible, abs(m.normalized_factor - 1.0), m.min_rank, m.id))

    return MajorSchoolsResponse(
        major_name=query.major_name,
        category=classify_major(query.major_name),
        total=len(matches),
        eligible_count=eligible_count,
        items=matches,
        disclaimer=DISCLAIMER,
    )


def list_schools(
    db: Session,
    year: int,
    first_subject: str | None = None,
    province: str = "",
    school_tag: str = "",
    keyword: str = "",
) -> list[SchoolSummary]:
    stmt = select(AdmissionGroup).where(AdmissionGroup.year == year)
    if first_subject:
        stmt = stmt.where(AdmissionGroup.first_subject == first_subject)
    if province:
        stmt = stmt.where(AdmissionGroup.province == province)

    kw = keyword.strip().casefold()
    grouped: dict[str, list[AdmissionGroup]] = defaultdict(list)
    for group in db.scalars(stmt):
        if school_tag and school_tag not in group.school_tags_json:
            continue
        if kw and kw not in group.school_name.casefold() and kw not in group.city.casefold():
            continue
        grouped[group.school_code].append(group)

    results: list[SchoolSummary] = []
    for code, groups in grouped.items():
        first = groups[0]
        tags = sorted(set(first.school_tags_json or []), key=lambda t: (TAG_ORDER.get(t, 99), t))
        risks = sorted({r for g in groups for r in (g.risk_tags_json or [])})
        subjects = sorted({g.first_subject for g in groups})
        results.append(
            SchoolSummary(
                school_code=code,
                school_name=first.school_name,
                province=first.province,
                city=first.city,
                school_tags=tags,
                group_count=len(groups),
                total_plan_count=sum(g.plan_count for g in groups),
                min_score=min(g.min_score for g in groups),
                min_rank=min(g.min_rank for g in groups),
                subjects=subjects,
                risk_tags=risks,
            )
        )
    results.sort(key=lambda s: (s.min_rank, s.school_code))
    return results


def school_detail(db: Session, school_code: str, year: int) -> SchoolDetail:
    groups = list(
        db.scalars(
            select(AdmissionGroup)
            .where(AdmissionGroup.year == year, AdmissionGroup.school_code == school_code)
            .order_by(AdmissionGroup.first_subject, AdmissionGroup.min_rank, AdmissionGroup.group_code)
        )
    )
    if not groups:
        raise HTTPException(404, "未找到该院校数据")
    first = groups[0]
    tags = sorted(set(first.school_tags_json or []), key=lambda t: (TAG_ORDER.get(t, 99), t))
    risks = sorted({r for g in groups for r in (g.risk_tags_json or [])})
    subjects = sorted({g.first_subject for g in groups})
    return SchoolDetail(
        school_code=school_code,
        school_name=first.school_name,
        province=first.province,
        city=first.city,
        school_tags=tags,
        group_count=len(groups),
        total_plan_count=sum(g.plan_count for g in groups),
        min_score=min(g.min_score for g in groups),
        min_rank=min(g.min_rank for g in groups),
        subjects=subjects,
        risk_tags=risks,
        groups=[Group.model_validate(g) for g in groups],
    )


def score_rank_range(
    db: Session,
    year: int,
    first_subject: str,
    score: int,
    span: int = 10,
    reselect_subjects: list[str] | None = None,
) -> ScoreRankRangeResponse:
    min_score, max_score = score_bounds(db, year, first_subject)
    is_clamped = score < min_score or score > max_score
    clamped = min(max(score, min_score), max_score)
    current_rank = score_to_rank(db, year, first_subject, clamped)
    low = max(min_score, clamped - span)
    high = min(max_score, clamped + span)

    rows = list(
        db.scalars(
            select(ScoreRank)
            .where(
                ScoreRank.year == year,
                ScoreRank.first_subject == first_subject,
                ScoreRank.score >= low,
                ScoreRank.score <= high,
            )
            .order_by(ScoreRank.score.desc())
        )
    )
    points = [
        ScoreRangePoint(score=r.score, rank=r.rank, is_current=(r.score == clamped))
        for r in rows
    ]

    groups = list(
        db.scalars(
            select(AdmissionGroup).where(
                AdmissionGroup.year == year,
                AdmissionGroup.first_subject == first_subject,
            )
        )
    )
    if reselect_subjects:
        groups = [g for g in groups if eligible(g, first_subject, reselect_subjects)]

    simulations: list[ScoreSimulation] = []
    for delta in (-10, -5, 0, 5, 10):
        sim_score = min(max(clamped + delta, min_score), max_score)
        sim_rank = score_to_rank(db, year, first_subject, sim_score)
        sim_density = local_density(db, year, first_subject, sim_rank)
        counts = dict.fromkeys(MACRO_BUCKETS, 0)
        for group in groups:
            _, _, _, _, macro = density_aware_factor(
                db, year, first_subject, group.min_rank, sim_rank, density_info=sim_density
            )
            counts[macro] += 1
        simulations.append(
            ScoreSimulation(delta=delta, score=sim_score, rank=sim_rank, gradient_counts=counts)
        )

    return ScoreRankRangeResponse(
        year=year,
        first_subject=first_subject,
        score=clamped,
        rank=current_rank,
        min_score=min_score,
        max_score=max_score,
        is_clamped=is_clamped,
        points=points,
        simulations=simulations,
    )
