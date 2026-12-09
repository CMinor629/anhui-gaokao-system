from io import BytesIO
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app import database
from app.models import AdmissionGroup, User, VolunteerPlan, VolunteerPlanItem
from app.schemas import business as schema
from app.services import (
    ai_service,
    auth_service,
    catalog_service,
    plan_service as plans,
    recommend_service,
    risk_check_service,
    simulate_service,
)

router = APIRouter(prefix="/api")


def session():
    with database.SessionLocal() as db:
        yield db


def begin_write(db):
    # SQLite lacks SELECT FOR UPDATE. Reserve its writer before checking order and capacity.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def write_session():
    with database.SessionLocal.begin() as db:
        begin_write(db)
        yield db


Read = Annotated[Session, Depends(session)]
Write = Annotated[Session, Depends(write_session, scope="function")]


def optional_user_id(authorization: Annotated[str | None, Header()] = None) -> int | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(401, "无效的认证头")
    return auth_service.decode_token(parts[1].strip())


def required_user_id(user_id: Annotated[int | None, Depends(optional_user_id)]) -> int:
    if user_id is None:
        raise HTTPException(401, "请先登录账号")
    return user_id


OptUser = Annotated[int | None, Depends(optional_user_id)]
ReqUser = Annotated[int, Depends(required_user_id)]


def check_plan_owner(plan: VolunteerPlan, auth_uid: int | None):
    if auth_uid is not None and plan.user_id != auth_uid:
        raise HTTPException(403, "无权操作其他用户的志愿方案")


# ---------- Auth ----------
@router.post("/auth/register", response_model=schema.AuthResponse, status_code=201)
def register(body: schema.RegisterRequest, db: Write):
    return auth_service.register(db, body)


@router.post("/auth/login", response_model=schema.AuthResponse)
def login(body: schema.LoginRequest, db: Read):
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


# ---------- Users (legacy compatible) ----------
@router.get("/users/{user_id}", response_model=schema.Student)
def user_profile(user_id: int, db: Read, auth_uid: OptUser = None):
    if auth_uid is not None and auth_uid != user_id:
        raise HTTPException(403, "无权访问其他用户档案")
    return plans.require(db, User, user_id)


@router.put("/users/{user_id}/profile", response_model=schema.Student)
@router.post("/users/{user_id}/profile", response_model=schema.Student)
def update_profile(user_id: int, profile: schema.Profile, db: Write, auth_uid: OptUser = None):
    if auth_uid is not None and auth_uid != user_id:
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
def filter_options(db: Read, year: int = 2025, first_subject: schema.Subject | None = None):
    return catalog_service.filter_options(db, year, first_subject)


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


# ---------- Favorites ----------
@router.get("/favorites", response_model=list[schema.Group])
def list_favorites(db: Read, user_id: int | None = None, auth_uid: OptUser = None):
    target_uid = auth_uid if auth_uid is not None else user_id
    if target_uid is None:
        raise HTTPException(401, "请先登录账号")
    return plans.list_favorites(db, target_uid)


@router.post("/favorites/toggle", response_model=schema.FavoriteToggleResult)
def toggle_favorite(body: schema.FavoriteToggle, db: Write, auth_uid: OptUser = None):
    target_uid = auth_uid if auth_uid is not None else body.user_id
    if target_uid is None:
        raise HTTPException(401, "请先登录账号")
    return plans.toggle_favorite(db, target_uid, body.group_id)


# ---------- Plans ----------
@router.get("/plans", response_model=list[schema.Plan])
def list_plans(db: Read, user_id: int | None = None, auth_uid: OptUser = None):
    target_uid = auth_uid if auth_uid is not None else user_id
    if target_uid is None:
        raise HTTPException(401, "请先登录账号")
    return plans.list_plans(db, target_uid)


@router.post("/plans", response_model=schema.PlanDetail, status_code=201)
def create_plan(body: schema.NewPlan, db: Write, auth_uid: OptUser = None):
    target_uid = auth_uid if auth_uid is not None else body.user_id
    if target_uid is None:
        raise HTTPException(401, "请先登录账号")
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
def plan_detail(plan_id: int, db: Read, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
    return plans.detail(db, plan)


@router.post("/plans/{plan_id}/rename", response_model=schema.PlanDetail)
@router.patch("/plans/{plan_id}", response_model=schema.PlanDetail)
def rename_plan(plan_id: int, body: schema.PlanName, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    plan.plan_name = body.plan_name
    plans.invalidate(plan)
    db.flush()
    return plans.detail(db, plan)


@router.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: int, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    db.execute(delete(VolunteerPlanItem).where(VolunteerPlanItem.plan_id == plan_id))
    db.delete(plan)
    return Response(status_code=204)


@router.post("/plans/{plan_id}/items", response_model=schema.PlanDetail, status_code=201)
def add_item(plan_id: int, body: schema.AddItem, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.add_item(
        db,
        plan,
        body.group_id,
        selected_majors=body.selected_majors,
        obey_adjustment=body.obey_adjustment,
        advisor_comment=body.advisor_comment,
    )


@router.put("/plans/{plan_id}/reorder", response_model=schema.PlanDetail)
def reorder(plan_id: int, body: schema.Reorder, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.reorder(db, plan, body.item_ids)


@router.post("/plans/{plan_id}/auto-sort", response_model=schema.PlanDetail)
def auto_sort(plan_id: int, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.auto_sort(db, plan)


@router.post("/plans/{plan_id}/auto-fill", response_model=schema.PlanDetail)
def auto_fill(plan_id: int, body: schema.AutoFillRequest, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.auto_fill(db, plan, body)


@router.delete("/plans/{plan_id}/items/{item_id}", response_model=schema.PlanDetail)
def delete_item(plan_id: int, item_id: int, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.remove_item(db, plan, item_id)


@router.post("/plans/{plan_id}/items/{item_id}/majors", response_model=schema.PlanDetail)
def update_item_majors(
    plan_id: int,
    item_id: int,
    body: schema.UpdateItemMajors,
    db: Write,
    auth_uid: OptUser = None,
):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    return plans.update_item_majors(db, plan, item_id, body)


@router.post("/plans/{plan_id}/items/{item_id}/comment", response_model=schema.PlanDetail)
@router.patch("/plans/{plan_id}/items/{item_id}/comment", response_model=schema.PlanDetail)
def comment(plan_id: int, item_id: int, body: schema.Comment, db: Write, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
    check_plan_owner(plan, auth_uid)
    plans.find_item(db, plan, item_id).advisor_comment = body.advisor_comment
    plans.invalidate(plan)
    return plans.detail(db, plan)


@router.get("/plans/{plan_id}/export")
def export_plan(plan_id: int, db: Read, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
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
def risk_check(plan_id: int, db: Read, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
    return risk_check_service.check(*snapshot(db, plan), db=db)


@router.post("/plans/{plan_id}/simulate", response_model=schema.SimulateResult)
def simulate_plan(plan_id: int, db: Read, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
    return simulate_service.simulate(*snapshot(db, plan), db=db)


@router.post("/plans/{plan_id}/ai-diagnose", response_model=schema.Diagnosis)
def diagnose(plan_id: int, db: Read, auth_uid: OptUser = None):
    plan = plans.require(db, VolunteerPlan, plan_id)
    check_plan_owner(plan, auth_uid)
    initial = snapshot(db, plan)
    db.rollback()
    result = ai_service.diagnose(*initial)
    with db.begin():
        begin_write(db)
        plan = plans.require(db, VolunteerPlan, plan_id, lock=True)
        check_plan_owner(plan, auth_uid)
        if snapshot(db, plan) != initial:
            raise HTTPException(409, "生成报告期间方案或档案有更新，请重新诊断")
        plan.ai_report = result.report
    return result
