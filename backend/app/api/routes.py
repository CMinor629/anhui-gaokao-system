import time
from collections import defaultdict, deque
from io import BytesIO
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app import database
from app.models import (
    AdmissionGroup,
    AdvisorStudentBinding,
    User,
    VolunteerPlan,
    VolunteerPlanItem,
)
from app.schemas import business as schema
from app.services import (
    ai_service,
    auth_service,
    catalog_service,
    plan_service as plans,
    policy_rag_service,
    recommend_service,
    risk_check_service,
    simulate_service,
)

router = APIRouter(prefix="/api")

# 轻量内存滑动窗口登录限流（每 60 秒同一 IP+账号最多 15 次登录尝试）
_LOGIN_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_LOGIN_WINDOW_SEC = 60.0
_LOGIN_MAX_ATTEMPTS = 15


def _check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    bucket = _LOGIN_ATTEMPTS[key]
    while bucket and now - bucket[0] > _LOGIN_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(429, "登录尝试过于频繁，请 1 分钟后再试")
    bucket.append(now)


def session():
    with database.SessionLocal() as db:
        yield db


def begin_write(db: Session):
    """在单事务内启动写锁：SQLite 显式执行 BEGIN IMMEDIATE，避免与 SessionLocal.begin() 重复开事务。"""
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    else:
        db.begin()


def write_session():
    with database.SessionLocal() as db:
        begin_write(db)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise


Read = Annotated[Session, Depends(session)]
Write = Annotated[Session, Depends(write_session, scope="function")]


def required_user_id(authorization: Annotated[str | None, Header()] = None) -> int:
    if not authorization:
        raise HTTPException(401, "请先登录账号")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(401, "无效的认证头")
    return auth_service.decode_token(parts[1].strip())


ReqUser = Annotated[int, Depends(required_user_id)]


def check_plan_owner(plan: VolunteerPlan, user_id: int, db: Session | None = None) -> None:
    if plan.user_id == user_id:
        return
    if db is not None:
        actor = db.get(User, user_id)
        if actor and actor.role == "advisor":
            binding = db.scalar(
                select(AdvisorStudentBinding).where(
                    AdvisorStudentBinding.advisor_id == user_id,
                    AdvisorStudentBinding.student_id == plan.user_id,
                )
            )
            if binding is not None:
                return
    raise HTTPException(403, "无权操作其他用户的志愿方案")


# ---------- Auth ----------
@router.post("/auth/register", response_model=schema.AuthResponse, status_code=201)
def register(body: schema.RegisterRequest, db: Write):
    return auth_service.register(db, body)


@router.post("/auth/login", response_model=schema.AuthResponse)
def login(body: schema.LoginRequest, request: Request, db: Read):
    client_ip = request.client.host if request.client else "unknown"
    _check_login_rate_limit(f"{client_ip}:{body.username}")
    return auth_service.login(db, body)


@router.post("/auth/demo", response_model=schema.AuthResponse)
def demo_login(db: Write):
    return auth_service.demo_login(db)


@router.get("/auth/me", response_model=schema.Student)
def current_user(user_id: ReqUser, db: Read):
    return plans.require(db, User, user_id)


@router.put("/auth/me/profile", response_model=schema.Student)
@router.post("/auth/me/profile", response_model=schema.Student)
def update_my_profile(profile: schema.Profile, user_id: ReqUser, db: Write):
    return plans.update_profile(db, user_id, profile)


# ---------- Users (authenticated & strictly owner-scoped) ----------
@router.get("/users/{user_id}", response_model=schema.Student)
def user_profile(user_id: int, db: Read, auth_uid: ReqUser):
    if auth_uid != user_id:
        raise HTTPException(403, "无权访问其他用户档案")
    return plans.require(db, User, user_id)


@router.put("/users/{user_id}/profile", response_model=schema.Student)
@router.post("/users/{user_id}/profile", response_model=schema.Student)
def update_profile(user_id: int, profile: schema.Profile, db: Write, auth_uid: ReqUser):
    if auth_uid != user_id:
        raise HTTPException(403, "无权修改其他用户档案")
    return plans.update_profile(db, user_id, profile)


# ---------- Discovery: Score-Rank / Filters / Majors / Schools / Recommend ----------
@router.get("/score-to-rank", response_model=schema.RankResult)
def score_to_rank(year: int, first_subject: schema.Subject, score: schema.Score, db: Read):
    return {"score": score, "rank": recommend_service.score_to_rank(db, year, first_subject, score)}


@router.get("/batch-line", response_model=list[schema.BatchLineOut])
def batch_line(year: int, first_subject: schema.Subject, db: Read):
    return recommend_service.get_batch_lines(db, year, first_subject)


@router.get("/equivalent-rank", response_model=schema.EquivalentRankResponse)
def equivalent_rank(
    source_year: int,
    target_year: int,
    first_subject: schema.Subject,
    rank: Annotated[int, Query(ge=1)],
    db: Read,
):
    return recommend_service.equivalent_rank(db, target_year, first_subject, source_year, rank)


@router.get("/score-rank/range", response_model=schema.ScoreRankRangeResponse)
def score_rank_range(
    db: Read,
    year: int = 2025,
    first_subject: schema.Subject = "物理",
    score: schema.Score = 600,
    span: Annotated[int, Query(ge=1, le=30)] = 10,
    reselect_subjects: Annotated[list[str] | None, Query()] = None,
):
    return catalog_service.score_rank_range(db, year, first_subject, score, span, reselect_subjects)


@router.get("/filters", response_model=schema.FilterOptions)
def filter_options(
    db: Read, year: int = 2025, first_subject: schema.Subject | None = None,
    batch_type: schema.BatchType | None = None,
    reselect_subjects: Annotated[schema.Electives | None, Query()] = None,
    batch_sub_type: str = "",
):
    return catalog_service.filter_options(db, year, first_subject, batch_type, reselect_subjects, batch_sub_type)


@router.get("/majors/categories", response_model=schema.MajorCatalogResponse)
def major_categories(
    db: Read,
    year: int = 2025,
    first_subject: schema.Subject | None = None,
    keyword: str = "",
):
    return catalog_service.major_catalog(db, year, first_subject, keyword)


@router.post("/majors/groups", response_model=schema.MajorSchoolsResponse)
def major_schools(query: schema.MajorSchoolsQuery, db: Read):
    return catalog_service.major_schools(db, query)


@router.get("/schools", response_model=list[schema.SchoolSummary])
def list_schools(
    db: Read,
    year: int = 2025,
    first_subject: schema.Subject | None = None,
    province: str = "",
    school_tag: str = "",
    keyword: str = "",
):
    return catalog_service.list_schools(db, year, first_subject, province, school_tag, keyword)


@router.get("/schools/{school_code}", response_model=schema.SchoolDetail)
def school_detail(school_code: str, db: Read, year: int = 2025):
    return catalog_service.school_detail(db, school_code, year)


@router.post("/recommend", response_model=schema.Recommendations)
def recommend(query: schema.Recommendation, db: Read):
    return recommend_service.recommend(db, query)


@router.get("/groups/{group_id}", response_model=schema.Group)
def group_detail(group_id: int, db: Read):
    return plans.require(db, AdmissionGroup, group_id)


@router.post("/groups/{group_id}/major-chance", response_model=schema.MajorChanceResponse)
def group_major_chance(group_id: int, body: schema.MajorChanceRequest, db: Read):
    group = plans.require(db, AdmissionGroup, group_id)
    return recommend_service.major_chance(db, group, body)


@router.post("/groups/compare", response_model=list[schema.Group])
def compare_groups(request: schema.Compare, db: Read):
    return [plans.require(db, AdmissionGroup, group_id) for group_id in request.group_ids]


# ---------- Favorites (strictly authenticated; ignore any spoofed user_id) ----------
@router.get("/favorites", response_model=list[schema.Group])
def list_favorites(db: Read, auth_uid: ReqUser):
    return plans.list_favorites(db, auth_uid)


@router.post("/favorites/toggle", response_model=schema.FavoriteToggleResult)
def toggle_favorite(body: schema.FavoriteToggle, db: Write, auth_uid: ReqUser):
    return plans.toggle_favorite(db, auth_uid, body.group_id)


# ---------- Plans (strictly authenticated & owner-scoped) ----------
@router.get("/plans", response_model=list[schema.Plan])
def list_plans(db: Read, auth_uid: ReqUser):
    return plans.list_plans(db, auth_uid)


@router.post("/plans", response_model=schema.PlanDetail, status_code=201)
def create_plan(body: schema.NewPlan, db: Write, auth_uid: ReqUser):
    target_uid = auth_uid
    if body.user_id and body.user_id != auth_uid:
        actor = plans.require(db, User, auth_uid)
        binding = (
            db.scalar(
                select(AdvisorStudentBinding).where(
                    AdvisorStudentBinding.advisor_id == auth_uid,
                    AdvisorStudentBinding.student_id == body.user_id,
                )
            )
            if actor.role == "advisor"
            else None
        )
        if not binding:
            raise HTTPException(403, "无权为其他用户创建志愿方案")
        target_uid = body.user_id
    plans.require(db, User, target_uid, lock=True)
    plan = VolunteerPlan(
        user_id=target_uid,
        plan_name=body.plan_name,
        batch_type=body.batch_type,
        batch_sub_type=body.batch_sub_type,
    )
    db.add(plan)
    db.flush()
    return plans.detail(db, plan)


@router.get("/plans/{plan_id}", response_model=schema.PlanDetail)
def plan_detail(plan_id: int, db: Read, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid, db)
    return plans.detail(db, plan)


@router.post("/plans/{plan_id}/rename", response_model=schema.PlanDetail)
@router.patch("/plans/{plan_id}", response_model=schema.PlanDetail)
def rename_plan(plan_id: int, body: schema.PlanName, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    plan.plan_name = body.plan_name
    plans.invalidate(plan)
    db.flush()
    return plans.detail(db, plan)


@router.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: int, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    db.execute(delete(VolunteerPlanItem).where(VolunteerPlanItem.plan_id == plan_id))
    db.delete(plan)
    return Response(status_code=204)


@router.post("/plans/{plan_id}/items", response_model=schema.PlanDetail, status_code=201)
def add_item(plan_id: int, body: schema.AddItem, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    return plans.add_item(
        db,
        plan,
        body.group_id,
        selected_majors=body.selected_majors,
        obey_adjustment=body.obey_adjustment,
        advisor_comment=body.advisor_comment,
    )


@router.put("/plans/{plan_id}/reorder", response_model=schema.PlanDetail)
def reorder(plan_id: int, body: schema.Reorder, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    return plans.reorder(db, plan, body.item_ids)


@router.post("/plans/{plan_id}/auto-sort", response_model=schema.PlanDetail)
def auto_sort(plan_id: int, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    return plans.auto_sort(db, plan)


@router.post("/plans/{plan_id}/auto-fill", response_model=schema.PlanDetail)
def auto_fill(plan_id: int, body: schema.AutoFillRequest, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    return plans.auto_fill(db, plan, body)


@router.delete("/plans/{plan_id}/items/{item_id}", response_model=schema.PlanDetail)
def delete_item(plan_id: int, item_id: int, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    return plans.remove_item(db, plan, item_id)


@router.post("/plans/{plan_id}/items/{item_id}/majors", response_model=schema.PlanDetail)
def update_item_majors(
    plan_id: int,
    item_id: int,
    body: schema.UpdateItemMajors,
    db: Write,
    auth_uid: ReqUser,
):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.update_item_majors(db, plan, item_id, body)


@router.post("/plans/{plan_id}/items/{item_id}/comment", response_model=schema.PlanDetail)
@router.patch("/plans/{plan_id}/items/{item_id}/comment", response_model=schema.PlanDetail)
def comment(plan_id: int, item_id: int, body: schema.Comment, db: Write, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid, db)
    plans.find_item(db, plan, item_id).advisor_comment = body.advisor_comment
    plans.invalidate(plan)
    return plans.detail(db, plan)


@router.get("/plans/{plan_id}/export")
def export_plan(plan_id: int, db: Read, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid, db)
    content = plans.export_plan_excel(db, plan)
    filename = quote(f"{plan.plan_name}-安徽志愿草表.xlsx")
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


def snapshot(db, plan):
    student = schema.Student.model_validate(plans.require(db, User, plan.user_id))
    return plans.detail(db, plan), student


@router.post("/plans/{plan_id}/risk-check", response_model=schema.RiskResult)
def risk_check(plan_id: int, db: Read, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid, db)
    return risk_check_service.check(*snapshot(db, plan), db=db)


@router.post("/plans/{plan_id}/simulate", response_model=schema.SimulateResult)
def simulate_plan(plan_id: int, db: Read, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid, db)
    return simulate_service.simulate(*snapshot(db, plan), db=db)


@router.post("/plans/{plan_id}/ai-diagnose", response_model=schema.Diagnosis)
def diagnose(plan_id: int, db: Read, auth_uid: ReqUser):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
    initial = snapshot(db, plan)
    db.rollback()
    result = ai_service.diagnose(*initial)
    begin_write(db)
    try:
        plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
        check_plan_owner(plan, auth_uid)
        if snapshot(db, plan) != initial:
            raise HTTPException(409, "生成报告期间方案或档案有更新，请重新诊断")
        plan.ai_report = result.report
        db.commit()
    except Exception:
        db.rollback()
        raise
    return result


@router.post("/ai/assistant/generate", response_model=schema.AssistantGenerateResponse)
def assistant_generate(body: schema.AssistantGenerateRequest, user_id: ReqUser, db: Read):
    user = plans.require(db, User, user_id)
    return ai_service.generate_plan_draft(db, user, body)


@router.post("/ai/assistant/apply", response_model=schema.PlanDetail, status_code=201)
def assistant_apply(body: schema.AssistantApplyRequest, user_id: ReqUser, db: Write):
    user = plans.require(db, User, user_id)
    return ai_service.apply_plan_draft(db, user, body)


# ---------- Official Policy RAG Search ----------
@router.get("/policies/search", response_model=schema.PolicySearchResponse)
def search_policies(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    top_k: Annotated[int, Query(ge=1, le=10)] = 4,
):
    items = policy_rag_service.retrieve(q, top_k=top_k, min_score=1.0)
    stats = policy_rag_service.kb_stats()
    return schema.PolicySearchResponse(
        query=q,
        total_chunks=stats["chunk_count"],
        items=items,
    )


# ---------- Advisor Multi-Student Collaboration (RBAC) ----------
def _require_advisor(db: Session, user_id: int) -> User:
    actor = plans.require(db, User, user_id)
    if actor.role != "advisor":
        raise HTTPException(403, "仅志愿师账号可访问协同管理接口")
    return actor


@router.get("/advisor/students", response_model=list[schema.AdvisorStudentItem])
def advisor_list_students(auth_uid: ReqUser, db: Read):
    _require_advisor(db, auth_uid)
    bindings = list(
        db.scalars(
            select(AdvisorStudentBinding)
            .where(AdvisorStudentBinding.advisor_id == auth_uid)
            .order_by(AdvisorStudentBinding.id.desc())
        )
    )
    items: list[schema.AdvisorStudentItem] = []
    for b in bindings:
        stu = db.get(User, b.student_id)
        if not stu:
            continue
        p_cnt = db.scalar(
            select(func.count(VolunteerPlan.id)).where(VolunteerPlan.user_id == stu.id)
        ) or 0
        items.append(
            schema.AdvisorStudentItem(
                student_id=stu.id,
                username=stu.username,
                nickname=stu.nickname,
                phone=stu.phone,
                first_subject=stu.first_subject,
                reselect_subjects_json=list(stu.reselect_subjects_json or []),
                score=stu.score,
                rank=stu.rank,
                year=stu.year,
                plan_count=int(p_cnt),
                note=b.note,
            )
        )
    return items


@router.post("/advisor/students", response_model=schema.AdvisorStudentItem, status_code=201)
def advisor_bind_student(body: schema.BindStudentRequest, auth_uid: ReqUser, db: Write):
    _require_advisor(db, auth_uid)
    stu = db.scalar(
        select(User).where(
            (User.username == body.student_username) | (User.phone == body.student_username)
        )
    )
    if not stu:
        raise HTTPException(404, "未找到该考生账号")
    if stu.id == auth_uid:
        raise HTTPException(400, "不能绑定志愿师本人账号")
    existing = db.scalar(
        select(AdvisorStudentBinding).where(
            AdvisorStudentBinding.advisor_id == auth_uid,
            AdvisorStudentBinding.student_id == stu.id,
        )
    )
    if existing:
        existing.note = body.note or existing.note
    else:
        db.add(AdvisorStudentBinding(advisor_id=auth_uid, student_id=stu.id, note=body.note))
        db.flush()
    p_cnt = db.scalar(select(func.count(VolunteerPlan.id)).where(VolunteerPlan.user_id == stu.id)) or 0
    return schema.AdvisorStudentItem(
        student_id=stu.id,
        username=stu.username,
        nickname=stu.nickname,
        phone=stu.phone,
        first_subject=stu.first_subject,
        reselect_subjects_json=list(stu.reselect_subjects_json or []),
        score=stu.score,
        rank=stu.rank,
        year=stu.year,
        plan_count=int(p_cnt),
        note=body.note,
    )


@router.get("/advisor/students/{student_id}/plans", response_model=list[schema.Plan])
def advisor_student_plans(student_id: int, auth_uid: ReqUser, db: Read):
    _require_advisor(db, auth_uid)
    binding = db.scalar(
        select(AdvisorStudentBinding).where(
            AdvisorStudentBinding.advisor_id == auth_uid,
            AdvisorStudentBinding.student_id == student_id,
        )
    )
    if not binding:
        raise HTTPException(403, "未绑定该考生，无权查看其志愿方案")
    return plans.list_plans(db, student_id)
