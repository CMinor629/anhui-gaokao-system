import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import User, VolunteerPlan
from app.schemas.business import AuthResponse, LoginRequest, RegisterRequest, Student
from app.services.recommend_service import score_to_rank

DEMO_USERNAME = "demo_student"


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected_hex = parts
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def create_token(user_id: int) -> str:
    exp = int(time.time()) + settings.auth_token_days * 86400
    payload = _b64encode(json.dumps({"sub": user_id, "exp": exp}, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(settings.auth_secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return f"{payload}.{_b64encode(sig)}"


def decode_token(token: str) -> int:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected = hmac.new(
            settings.auth_secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64encode(expected), sig_b64):
            raise ValueError("invalid signature")
        data = json.loads(_b64decode(payload_b64).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            raise ValueError("token expired")
        return int(data["sub"])
    except Exception as exc:
        raise HTTPException(401, "登录状态已失效，请重新登录") from exc


def register(db: Session, body: RegisterRequest) -> AuthResponse:
    exists = db.scalar(select(User.id).where(User.username == body.username))
    if exists is not None:
        raise HTTPException(409, "该用户名已被注册")
    if body.phone:
        phone_exists = db.scalar(select(User.id).where(User.phone == body.phone))
        if phone_exists is not None:
            raise HTTPException(409, "该手机号已被注册")

    rank = score_to_rank(db, body.year, body.first_subject, body.score)
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        nickname=body.nickname or body.username,
        phone=body.phone or None,
        role="student",
        first_subject=body.first_subject,
        reselect_subjects_json=list(body.reselect_subjects),
        score=body.score,
        rank=rank,
        year=body.year,
        health_limits_json=[],
        foreign_language="英语",
        preferred_region="",
    )
    db.add(user)
    db.flush()
    db.add(VolunteerPlan(user_id=user.id, plan_name="默认志愿方案", status="draft"))
    db.flush()
    return AuthResponse(access_token=create_token(user.id), user=Student.model_validate(user))


def login(db: Session, body: LoginRequest) -> AuthResponse:
    user = db.scalar(
        select(User).where(or_(User.username == body.username, User.phone == body.username))
    )
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "账号或密码错误")
    return AuthResponse(access_token=create_token(user.id), user=Student.model_validate(user))


def demo_login(db: Session) -> AuthResponse:
    user = db.scalar(select(User).where(User.username == DEMO_USERNAME))
    if user is None:
        user = db.get(User, 1)
    if user is None:
        rank = score_to_rank(db, 2025, "物理", 600)
        user = User(
            username=DEMO_USERNAME,
            password_hash=hash_password("demo123456"),
            nickname="安徽体验考生",
            role="student",
            first_subject="物理",
            reselect_subjects_json=["化学", "生物"],
            score=600,
            rank=rank,
            health_limits_json=[],
            foreign_language="英语",
            preferred_region="",
        )
        db.add(user)
        db.flush()
    elif not user.nickname:
        user.nickname = "安徽体验考生"
    plan = db.scalar(select(VolunteerPlan.id).where(VolunteerPlan.user_id == user.id).limit(1))
    if plan is None:
        db.add(VolunteerPlan(user_id=user.id, plan_name="默认志愿方案", status="draft"))
        db.flush()
    return AuthResponse(access_token=create_token(user.id), user=Student.model_validate(user))
