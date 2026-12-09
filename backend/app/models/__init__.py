from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ScoreRank(Base):
    __tablename__ = "score_rank"
    __table_args__ = (
        Index("ix_score_rank_year_subject_score", "year", "first_subject", "score", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    first_subject: Mapped[str] = mapped_column(String(8))
    score: Mapped[int]
    count: Mapped[int] = mapped_column(default=0)
    rank: Mapped[int]


class BatchLine(Base):
    __tablename__ = "batch_line"
    __table_args__ = (
        Index("uq_batch_line_year_subject_batch", "year", "first_subject", "batch_name", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    first_subject: Mapped[str] = mapped_column(String(8))
    batch_name: Mapped[str] = mapped_column(String(32))
    score: Mapped[int]
    online_count: Mapped[int]
    source: Mapped[str] = mapped_column(String(128), default="安徽省教育招生考试院（仿真）")
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class School(Base):
    __tablename__ = "schools"

    id: Mapped[int] = mapped_column(primary_key=True)
    school_code: Mapped[str] = mapped_column(String(32), unique=True)
    school_name: Mapped[str] = mapped_column(String(128))
    province: Mapped[str] = mapped_column(String(64))
    city: Mapped[str] = mapped_column(String(64))
    nature: Mapped[str] = mapped_column(String(32), default="公办")
    tags_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_double_first_class: Mapped[bool] = mapped_column(Boolean, default=False)
    ranking_hint: Mapped[int] = mapped_column(default=500)
    official_website: Mapped[str] = mapped_column(String(256), default="")
    admission_phone: Mapped[str] = mapped_column(String(64), default="")
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class MajorDict(Base):
    __tablename__ = "major_dict"

    id: Mapped[int] = mapped_column(primary_key=True)
    major_code: Mapped[str] = mapped_column(String(16), unique=True)
    major_name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str] = mapped_column(String(32))
    major_class: Mapped[str] = mapped_column(String(64))
    degree: Mapped[str] = mapped_column(String(32), default="工学学士")
    duration: Mapped[int] = mapped_column(default=4)
    default_reselect_req: Mapped[str] = mapped_column(String(32), default="不限")
    default_reselect_req_type: Mapped[str] = mapped_column(String(16), default="none")
    physical_exam_standard_json: Mapped[list[dict]] = mapped_column(JSON, default=list)
    employment_rate_hint: Mapped[float] = mapped_column(Float, default=0.90)
    postgrad_rate_hint: Mapped[float] = mapped_column(Float, default=0.25)
    salary_hint: Mapped[int] = mapped_column(default=9500)
    career_direction: Mapped[str] = mapped_column(String(256), default="")
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class AdmissionGroup(Base):
    __tablename__ = "admission_groups"
    __table_args__ = (
        Index("ix_admission_groups_year_subject_rank", "year", "first_subject", "min_rank"),
        Index("ix_admission_groups_year_subject_batch_rank", "year", "first_subject", "batch", "min_rank"),
        Index("ix_admission_groups_school_id", "school_id"),
        Index(
            "uq_admission_groups_code",
            "year", "first_subject", "school_code", "group_code",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    first_subject: Mapped[str] = mapped_column(String(8))
    school_id: Mapped[int | None] = mapped_column(ForeignKey("schools.id"), default=None)
    school_code: Mapped[str] = mapped_column(String(32))
    school_name: Mapped[str] = mapped_column(String(128))
    campus: Mapped[str] = mapped_column(String(64), default="主校区")
    batch: Mapped[str] = mapped_column(String(32), default="本科批")
    batch_sub_type: Mapped[str | None] = mapped_column(String(32), default=None)
    allow_obey_adjustment: Mapped[bool] = mapped_column(Boolean, default=True)
    group_code: Mapped[str] = mapped_column(String(32))
    reselect_req: Mapped[str] = mapped_column(String(32))
    reselect_req_type: Mapped[str] = mapped_column(String(16), default="none")
    major_rule: Mapped[str] = mapped_column(String(16), default="分数优先")
    min_score: Mapped[int]
    min_rank: Mapped[int]
    plan_count: Mapped[int]
    city: Mapped[str] = mapped_column(String(64))
    province: Mapped[str] = mapped_column(String(64))
    school_tags_json: Mapped[list[str]] = mapped_column(JSON)
    majors_json: Mapped[list[dict]] = mapped_column(JSON)
    risk_tags_json: Mapped[list[str]] = mapped_column(JSON)
    single_subject_reqs_json: Mapped[list[dict]] = mapped_column(JSON, default=list)
    foreign_language_limit: Mapped[str] = mapped_column(String(32), default="不限")
    physical_exam_reqs_json: Mapped[list[dict]] = mapped_column(JSON, default=list)
    need_political_review: Mapped[bool] = mapped_column(Boolean, default=False)
    tuition_min: Mapped[int] = mapped_column(default=0)
    tuition_max: Mapped[int] = mapped_column(default=0)
    advisor_note: Mapped[str] = mapped_column(String(500), default="")
    history_ranks_json: Mapped[list[dict]] = mapped_column(JSON)
    data_source: Mapped[str] = mapped_column(String(128), default="安徽省教育招生考试院（仿真）")
    data_updated_at: Mapped[datetime] = mapped_column(default=utc_now)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(256), default="")
    phone: Mapped[str | None] = mapped_column(String(32), default=None)
    nickname: Mapped[str] = mapped_column(String(64), default="")
    openid: Mapped[str | None] = mapped_column(String(128), default=None)
    role: Mapped[str] = mapped_column(String(16), default="student")
    first_subject: Mapped[str] = mapped_column(String(8))
    reselect_subjects_json: Mapped[list[str]] = mapped_column(JSON)
    score: Mapped[int]
    rank: Mapped[int]
    year: Mapped[int] = mapped_column(default=2025)
    budget_max: Mapped[int | None] = mapped_column(default=None)
    health_limits_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    single_subject_scores_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    foreign_language: Mapped[str] = mapped_column(String(16), default="英语")
    preferred_region: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class VolunteerPlan(Base):
    __tablename__ = "volunteer_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    plan_name: Mapped[str] = mapped_column(String(128))
    batch_type: Mapped[str] = mapped_column(String(32), default="本科批")
    batch_sub_type: Mapped[str | None] = mapped_column(String(32), default=None)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    ai_report: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class VolunteerPlanItem(Base):
    __tablename__ = "volunteer_plan_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("volunteer_plans.id"))
    group_id: Mapped[int] = mapped_column(ForeignKey("admission_groups.id"))
    order_no: Mapped[int]
    safety_factor: Mapped[float]
    gradient_tag: Mapped[str] = mapped_column(String(32))
    selected_majors_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    obey_adjustment: Mapped[bool] = mapped_column(Boolean, default=True)
    advisor_comment: Mapped[str | None] = mapped_column(Text, default=None)


class FavoriteGroup(Base):
    __tablename__ = "favorite_groups"
    __table_args__ = (
        Index("uq_favorite_user_group", "user_id", "group_id", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    group_id: Mapped[int] = mapped_column(ForeignKey("admission_groups.id"))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class AdvisorStudentBinding(Base):
    __tablename__ = "advisor_student_bindings"
    __table_args__ = (
        Index("uq_advisor_student", "advisor_id", "student_id", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    advisor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
