from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PositiveInt, field_validator


def distinct(values: list):
    if len(values) != len(set(values)):
        raise ValueError("列表中不能有重复值")
    return values


PROBABILITY_DISCLAIMER = "录取概率为基于历史数据的估算，仅供排序参考，不构成录取承诺。"
SIMULATION_DISCLAIMER = "本投档模拟基于历史录取数据与概率模型推演，仅供志愿排序与风险排查参考，不构成任何录取承诺。"

Subject = Literal["物理", "历史"]
Elective = Literal["化学", "生物", "思想政治", "地理"]
Electives = Annotated[list[Elective], Field(min_length=2, max_length=2), AfterValidator(distinct)]
Macro = Literal["难冲", "冲", "稳", "保", "超保"]
Region = Literal["", "安徽省内", "长三角"]
SortBy = Literal["fit", "min_rank", "plan_count"]
Strategy = Literal["balanced", "school_first", "major_first", "in_province", "postgrad_civil", "value_first"]
Score = Annotated[int, Field(ge=0, le=750)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(Request):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=64)
    nickname: str = Field(default="", max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    first_subject: Subject = "物理"
    reselect_subjects: Electives = ["化学", "生物"]
    score: Score = 600
    year: PositiveInt = 2025


class LoginRequest(Request):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=64)


class Profile(Request):
    first_subject: Subject
    reselect_subjects: Electives
    score: Score
    year: PositiveInt = 2025
    nickname: str | None = Field(default=None, max_length=64)
    budget_max: int | None = Field(default=None, ge=0, le=500000)
    health_limits: list[str] = Field(default_factory=list)
    single_subject_scores: dict[str, int] = Field(default_factory=dict)
    foreign_language: str = Field(default="英语", max_length=16)
    preferred_region: Region = ""


class Student(Output):
    id: int
    username: str
    nickname: str = ""
    phone: str | None = None
    role: str
    first_subject: Subject
    reselect_subjects: Electives = Field(validation_alias="reselect_subjects_json")
    score: int
    rank: int
    year: int = 2025
    budget_max: int | None = None
    health_limits: list[str] = Field(default_factory=list, validation_alias="health_limits_json")
    single_subject_scores: dict[str, int] = Field(
        default_factory=dict, validation_alias="single_subject_scores_json"
    )
    foreign_language: str = "英语"
    preferred_region: str = ""


class AuthResponse(Output):
    access_token: str
    token_type: str = "bearer"
    user: Student


class RankResult(Output):
    score: int
    rank: int


class ScoreRangePoint(Output):
    score: int
    rank: int
    is_current: bool = False


class ScoreSimulation(Output):
    delta: int
    score: int
    rank: int
    gradient_counts: dict[str, int]


class ScoreRankRangeResponse(Output):
    year: int
    first_subject: Subject
    score: int
    rank: int
    min_score: int
    max_score: int
    is_clamped: bool = False
    points: list[ScoreRangePoint]
    simulations: list[ScoreSimulation]


class BatchLineOut(Output):
    year: int
    first_subject: Subject
    batch_name: str
    score: int
    online_count: int
    source: str
    is_mock: bool = True


class EquivalentRankResponse(Output):
    source_rank: int
    equivalent_rank: int | None = None
    source_score: int | None = None
    equivalent_score: int | None = None
    comparable: bool
    reason: str = ""


class Location(Request):
    province: str = Field(min_length=1, max_length=64)
    city: str = Field(default="", max_length=64)


class FilterOptions(Output):
    cities_by_province: dict[str, list[str]]
    hot_cities: list[Location]
    majors_by_category: dict[str, list[str]]
    popular_majors: list[str]
    admission_modes: list[str]
    school_types: list[str]
    school_levels: list[str]
    provinces: list[str]
    cities: list[str]
    school_tags: list[str]
    risk_tags: list[str]


class Recommendation(Request):
    year: PositiveInt = 2025
    first_subject: Subject
    reselect_subjects: Electives
    rank: PositiveInt
    batch_type: str = ""
    batch_sub_type: str = ""
    macro_gradient: Literal["全部", "冲", "稳", "保", "难冲", "超保"] = "全部"
    region: Region = ""
    province: str = ""
    city: str = ""
    school_tag: str = ""
    locations: list[Location] = Field(default_factory=list)
    major_names: list[str] = Field(default_factory=list)
    admission_modes: list[str] = Field(default_factory=list)
    school_types: list[str] = Field(default_factory=list)
    school_levels: list[str] = Field(default_factory=list)
    keyword: str = ""
    exclude_keyword: str = ""
    max_tuition: int | None = Field(default=None, ge=0)
    exclude_risk_tags: list[str] = Field(default_factory=list)
    sort_by: SortBy = "fit"
    page: PositiveInt = 1
    page_size: Annotated[int, Field(ge=1, le=200)] = 20


class Major(Output):
    name: str
    tuition: int
    code: str | None = None
    category: str | None = None
    major_class: str | None = None
    plan_count: int | None = None
    min_score: int | None = None
    min_rank: int | None = None
    is_hot: bool = False
    only_volunteers: bool = False
    remark: str = ""


class HistoryRank(Output):
    year: int
    min_score: int
    min_rank: int
    plan_count: int | None = None
    comparable: bool = True
    exam_mode: str = "新高考3+1+2"


class Group(Output):
    id: int
    year: int
    first_subject: Subject
    school_id: int | None = None
    school_code: str
    school_name: str
    campus: str = "主校区"
    batch: str = "本科批"
    batch_sub_type: str | None = None
    allow_obey_adjustment: bool = True
    group_code: str
    reselect_req: str
    reselect_req_type: str = "none"
    major_rule: str = "分数优先"
    min_score: int
    min_rank: int
    plan_count: int
    city: str
    province: str
    school_tags_json: list[str]
    majors_json: list[Major]
    risk_tags_json: list[str]
    single_subject_reqs_json: list[dict] = Field(default_factory=list)
    foreign_language_limit: str = "不限"
    physical_exam_reqs_json: list[dict] = Field(default_factory=list)
    need_political_review: bool = False
    tuition_min: int = 0
    tuition_max: int = 0
    advisor_note: str
    history_ranks_json: list[HistoryRank]
    data_source: str = "安徽省教育招生考试院（仿真）"
    data_updated_at: str | None = None
    is_mock: bool = True

    @field_validator("data_updated_at", mode="before")
    @classmethod
    def _serialize_updated_at(cls, v):
        if isinstance(v, datetime):
            return v.isoformat()
        return v


class RiskWarning(Output):
    level: Literal["high", "medium", "info"]
    type: str
    message: str
    affected_orders: list[int]


class RankedGroup(Group):
    admission_modes: list[str] = Field(default_factory=list)
    safety_factor: float
    normalized_factor: float = 1.0
    equivalent_score_gap: float = 0.0
    admission_probability: float = 50.0
    gradient_tag: str
    macro_gradient: Macro


class Recommendations(Output):
    total: int
    items: list[RankedGroup]
    gradient_counts: dict[str, int]
    batch_warnings: list[RiskWarning] = Field(default_factory=list)
    disclaimer: str = PROBABILITY_DISCLAIMER


class MajorChanceRequest(Request):
    rank: PositiveInt
    first_subject: Subject
    selected_majors: list[str] = Field(default_factory=list)
    year: PositiveInt = 2025


class MajorChanceItem(Output):
    name: str
    min_score: int
    min_rank: int
    admit_probability: float
    score_gap: int


class MajorChanceResponse(Output):
    group_admit_probability: float
    majors: list[MajorChanceItem]
    adjustment_risk: Literal["low", "medium", "high"]
    worst_case_major: str
    suggestion: str
    disclaimer: str = PROBABILITY_DISCLAIMER


class MajorSummary(Output):
    name: str
    category: str
    group_count: int
    school_count: int
    min_score: int
    max_score: int
    min_rank: int
    max_rank: int
    min_tuition: int
    max_tuition: int
    reselect_reqs: list[str]


class MajorCategory(Output):
    category: str
    description: str
    major_count: int
    majors: list[MajorSummary]


class MajorCatalogResponse(Output):
    hot_majors: list[MajorSummary]
    categories: list[MajorCategory]


class MajorSchoolsQuery(Request):
    major_name: str = Field(min_length=1, max_length=128)
    year: PositiveInt = 2025
    first_subject: Subject
    reselect_subjects: Electives
    rank: PositiveInt
    only_eligible: bool = False
    region: Region = ""
    macro_gradient: Literal["全部", "冲", "稳", "保", "难冲", "超保"] = "全部"
    max_tuition: int | None = Field(default=None, ge=0)
    exclude_risk_tags: list[str] = Field(default_factory=list)
    sort_by: SortBy = "fit"


class MajorGroupMatch(RankedGroup):
    eligible: bool
    matched_tuition: int
    other_majors: list[str]


class MajorSchoolsResponse(Output):
    major_name: str
    category: str
    total: int
    eligible_count: int
    items: list[MajorGroupMatch]
    disclaimer: str = PROBABILITY_DISCLAIMER


class SchoolSummary(Output):
    school_code: str
    school_name: str
    province: str
    city: str
    school_tags: list[str]
    group_count: int
    total_plan_count: int
    min_score: int
    min_rank: int
    subjects: list[str]
    risk_tags: list[str]


class SchoolDetail(SchoolSummary):
    groups: list[Group]


class Compare(Request):
    group_ids: Annotated[list[PositiveInt], Field(min_length=2, max_length=3), AfterValidator(distinct)]


class PlanName(Request):
    plan_name: str = Field(min_length=1, max_length=128)


BatchType = Literal["本科批", "本科提前批", "专项计划", "高职专科提前批", "高职专科批"]


class NewPlan(PlanName):
    user_id: PositiveInt | None = None
    batch_type: BatchType = "本科批"
    batch_sub_type: str | None = Field(default=None, max_length=32)


class AddItem(Request):
    group_id: PositiveInt
    selected_majors: Annotated[list[str], Field(max_length=6), AfterValidator(distinct)] | None = None
    obey_adjustment: bool | None = None
    advisor_comment: str | None = Field(default=None, max_length=4000)


class Reorder(Request):
    item_ids: Annotated[list[PositiveInt], AfterValidator(distinct)]


class UpdateItemMajors(Request):
    selected_majors: Annotated[list[str], Field(max_length=6), AfterValidator(distinct)] = Field(default_factory=list)
    obey_adjustment: bool = True


class AutoFillRequest(Request):
    strategy: Strategy = "balanced"
    target_count: Annotated[int, Field(ge=1, le=45)] = 20
    replace_existing: bool = False
    year: PositiveInt | None = None
    keyword: str = ""
    exclude_keyword: str = ""
    exclude_risk_tags: list[str] = Field(default_factory=list)


class Comment(Request):
    advisor_comment: str | None = Field(max_length=4000)


class FavoriteToggle(Request):
    group_id: PositiveInt
    user_id: PositiveInt | None = None


class FavoriteToggleResult(Output):
    favorited: bool
    group_ids: list[int]


class Plan(Output):
    id: int
    user_id: int
    plan_name: str
    batch_type: str = "本科批"
    batch_sub_type: str | None = None
    batch_limit: int = 45
    status: str
    updated_at: datetime
    ai_report: str | None


class Item(Output):
    id: int
    plan_id: int
    group_id: int
    order_no: int
    safety_factor: float
    gradient_tag: str
    selected_majors: list[str] = Field(default_factory=list, validation_alias="selected_majors_json")
    obey_adjustment: bool = True
    advisor_comment: str | None
    group: Group


class PlanDetail(Plan):
    items: list[Item]


class RiskSummary(Output):
    filled_count: int
    remaining_count: int
    gradient_counts: dict[str, int]


class RiskCategoryBreakdown(Output):
    label: str
    deducted: float
    cap: int


class RiskResult(Output):
    health_score: int
    score_level: str = "结构合理"
    inversion_count: int = 0
    suggested_order: list[int] = Field(default_factory=list)
    category_breakdown: dict[str, RiskCategoryBreakdown] = Field(default_factory=dict)
    top_3_issues: list[RiskWarning] = Field(default_factory=list)
    summary: RiskSummary
    warnings: list[RiskWarning]
    disclaimer: str = PROBABILITY_DISCLAIMER


class SimulateStudent(Output):
    score: int
    rank: int
    first_subject: str


class SimulateBatchLine(Output):
    score: int
    passed: bool


class SimulateTraceItem(Output):
    order_no: int
    school_name: str
    campus: str = "主校区"
    group_code: str
    min_rank: int
    state: Literal["投档成功", "位次不足", "选科不符", "计划已满", "跳过"]
    admit_probability: float
    reason: str


class ProjectedGroup(Output):
    order_no: int
    school_name: str
    group_code: str


class MajorAllocation(Output):
    method: Literal["分数优先", "志愿优先"]
    allocated_major: str | None
    is_adjusted: bool
    adjusted_to: str | None
    user_top_choice_hit: bool
    return_to_batch_risk: float


class SimulateResult(Output):
    student: SimulateStudent
    batch_line: SimulateBatchLine
    trace: list[SimulateTraceItem]
    projected_group: ProjectedGroup | None
    major_allocation: MajorAllocation | None
    outcome: Literal["本科批录取", "退档-等待征集志愿", "滑档-本批次落空", "未达本科批控制线"]
    outcome_probability: dict[str, float]
    bottleneck_order_no: int | None
    wasted_slots: list[int]
    suggestions: list[str]
    disclaimer: str = SIMULATION_DISCLAIMER


class Diagnosis(Output):
    mode: Literal["mock", "qwen"]
    report: str


class AssistantGenerateRequest(Request):
    prompt: str = Field(default="", max_length=2000)
    batch_type: BatchType | None = None
    batch_sub_type: str | None = Field(default=None, max_length=32)
    strategy: Strategy | None = None
    target_count: Annotated[int, Field(ge=1, le=45)] | None = None
    preferred_provinces: list[str] = Field(default_factory=list)
    preferred_majors: list[str] = Field(default_factory=list)
    avoid_keywords: list[str] = Field(default_factory=list)
    max_tuition: int | None = Field(default=None, ge=0, le=500000)
    avoid_high_tuition: bool = False
    avoid_private: bool = False
    plan_name: str | None = Field(default=None, max_length=128)


class AssistantDraftItem(Output):
    order_no: int
    group_id: int
    school_name: str
    campus: str = "主校区"
    group_code: str
    batch: str = "本科批"
    batch_sub_type: str | None = None
    city: str = ""
    province: str = ""
    min_score: int
    min_rank: int
    safety_factor: float
    gradient_tag: str
    macro_gradient: str
    major_rule: str = "分数优先"
    selected_majors: list[str] = Field(default_factory=list)
    obey_adjustment: bool = True
    allow_obey_adjustment: bool = True
    tuition_min: int = 0
    tuition_max: int = 0
    risk_tags: list[str] = Field(default_factory=list)
    data_source: str = ""
    reason: str = ""


class AssistantSimulationSummary(Output):
    outcome: str
    admit_probability: float
    projected_label: str | None = None
    allocated_major: str | None = None


class PolicyChunk(Output):
    chunk_id: str
    category: str = ""
    title: str
    source_file: str = ""
    content: str
    score: float = 0.0


class PolicySearchResponse(Output):
    query: str
    total_chunks: int
    items: list[PolicyChunk]


class BindStudentRequest(Request):
    student_username: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=256)


class AdvisorStudentItem(Output):
    student_id: int
    username: str
    nickname: str = ""
    phone: str | None = None
    first_subject: str
    reselect_subjects_json: list[str] = Field(default_factory=list)
    score: int
    rank: int
    year: int = 2025
    plan_count: int = 0
    note: str = ""


class AssistantGenerateResponse(Output):
    mode: Literal["deterministic", "qwen"]
    reply: str
    parsed_constraints: dict = Field(default_factory=dict)
    batch_type: str
    batch_sub_type: str | None = None
    batch_limit: int
    strategy: str
    strategy_label: str
    suggested_plan_name: str
    gradient_counts: dict[str, int]
    draft_items: list[AssistantDraftItem]
    simulation_summary: AssistantSimulationSummary | None = None
    risk_warnings: list[RiskWarning] = Field(default_factory=list)
    policy_references: list[PolicyChunk] = Field(default_factory=list)
    health_score: int = 100
    follow_up_suggestions: list[str] = Field(default_factory=list)
    disclaimer: str = SIMULATION_DISCLAIMER


class AssistantApplyRequest(Request):
    plan_id: PositiveInt | None = None
    create_new: bool = True
    plan_name: str = Field(default="", max_length=128)
    batch_type: BatchType = "本科批"
    batch_sub_type: str | None = Field(default=None, max_length=32)
    replace_existing: bool = True
    items: list[AddItem] = Field(min_length=1, max_length=45)

