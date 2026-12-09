"""校验并导入符合专业组契约的 Excel 工作簿。"""
import argparse
from pathlib import Path
from typing import Annotated, Literal

import pandas as pd
from pydantic import BaseModel, Field, Json, StringConstraints, ValidationError, field_validator
from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import AdmissionGroup, ScoreRank, User, VolunteerPlan
from etl.load_data import merge_rows

SAMPLE_PATH = Path(__file__).with_name("sample_anhui_2025.xlsx")
KEY_FIELDS = ("year", "first_subject", "school_code", "group_code")
SUBJECTS = {"化学", "生物", "思想政治", "地理"}
DEMO_USERNAME = "demo_student"


class Major(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    tuition: int = Field(ge=0)


class HistoryRank(BaseModel):
    year: int = Field(ge=1900, le=9999)
    min_score: int = Field(ge=0, le=750)
    min_rank: int = Field(gt=0)


class GroupRow(BaseModel):
    year: int = Field(ge=1900, le=9999)
    first_subject: Literal["物理", "历史"]
    school_code: str = Field(min_length=1, max_length=32)
    school_name: str = Field(min_length=1, max_length=128)
    group_code: str = Field(min_length=1, max_length=32)
    reselect_req: str = Field(max_length=32)
    min_score: int = Field(ge=0, le=750)
    min_rank: int = Field(gt=0)
    plan_count: int = Field(ge=0)
    city: str = Field(min_length=1, max_length=64)
    province: str = Field(min_length=1, max_length=64)
    school_tags_json: Json[list[str]] = Field(default="[]", validate_default=True)
    majors_json: Json[list[Major]] = Field(min_length=1)
    risk_tags_json: Json[list[str]] = Field(default="[]", validate_default=True)
    advisor_note: str = Field(default="", max_length=500)
    history_ranks_json: Json[list[HistoryRank]] = Field(default="[]", validate_default=True)

    @field_validator("reselect_req")
    @classmethod
    def validate_reselect(cls, value: str) -> str:
        if value == "不限":
            return value
        subjects = [subject.strip() for subject in value.replace("＋", "+").split("+")]
        if not 1 <= len(subjects) <= 2 or len(subjects) != len(set(subjects)):
            raise ValueError("须为「不限」或用 + 连接的 1–2 门不同再选科目")
        if not set(subjects) <= SUBJECTS:
            raise ValueError("再选科目须为化学、生物、思想政治或地理")
        return "+".join(subjects)

    @field_validator("history_ranks_json")
    @classmethod
    def validate_history(cls, values: list[HistoryRank]) -> list[HistoryRank]:
        if len({record.year for record in values}) != len(values):
            raise ValueError("历史年份不能重复")
        return sorted(values, key=lambda record: record.year)


def read_groups(path: Path) -> list[dict]:
    frame = pd.read_excel(
        path, engine="openpyxl", dtype={"school_code": str, "group_code": str},
        keep_default_na=False,
    )
    frame.columns = [str(column).strip() for column in frame.columns]
    required = {name for name, field in GroupRow.model_fields.items() if field.is_required()}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Excel 缺少必填列：{', '.join(sorted(missing))}")

    rows = []
    seen = set()
    for line, record in enumerate(frame.to_dict(orient="records"), start=2):
        cleaned = {}
        for name, value in record.items():
            if isinstance(value, str):
                value = value.strip()
            if value != "" and not pd.isna(value):
                cleaned[name] = value
        if not cleaned:
            continue
        try:
            group = GroupRow.model_validate(cleaned).model_dump()
        except ValidationError as exc:
            errors = [
                f"{'.'.join(map(str, error['loc']))}：{error['msg']}"
                for error in exc.errors()
            ]
            raise ValueError(f"Excel 第 {line} 行：{'；'.join(errors)}") from exc
        key = tuple(group[field] for field in KEY_FIELDS)
        if key in seen:
            raise ValueError(f"Excel 第 {line} 行：专业组标识重复 {key}")
        seen.add(key)
        rows.append(group)
    if not rows:
        raise ValueError("Excel 没有可导入的专业组")
    return rows


def seed_demo(session) -> None:
    user = session.get(User, 1)
    if user is not None and user.username != DEMO_USERNAME:
        raise ValueError("用户 ID 1 已被其他账号使用，导入现有数据库时请加 --no-demo")
    if user is None:
        rank = session.scalar(
            select(ScoreRank.rank).where(
                ScoreRank.year == 2025, ScoreRank.first_subject == "物理", ScoreRank.score == 600,
            )
        )
        if rank is None:
            raise ValueError("请先运行 etl.generate_mock_data 生成默认用户所需的一分一段数据")
        user = User(
            id=1, username=DEMO_USERNAME, role="student", first_subject="物理",
            reselect_subjects_json=["化学", "生物"], score=600, rank=rank,
        )
        session.add(user)
        session.flush()

    plan_id = session.scalar(select(VolunteerPlan.id).where(VolunteerPlan.user_id == 1).limit(1))
    if plan_id is None:
        session.add(VolunteerPlan(user_id=1, plan_name="默认志愿方案", status="draft"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=SAMPLE_PATH, help="专业组 Excel 路径")
    parser.add_argument("--no-demo", action="store_true", help="仅导入专业组")
    args = parser.parse_args()

    try:
        rows = read_groups(args.path)
        init_db()
        with SessionLocal.begin() as session:
            merge_rows(session, AdmissionGroup, rows, KEY_FIELDS)
            if not args.no_demo:
                seed_demo(session)
    except (FileNotFoundError, ValueError) as exc:
        parser.exit(2, f"导入失败：{exc}\n")
    print(f"专业组：{len(rows)} 条已写入数据库")
    if not args.no_demo:
        print("默认测试用户与志愿方案已就绪")


if __name__ == "__main__":
    main()
