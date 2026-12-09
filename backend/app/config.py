import logging
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)

_DEV_FALLBACK_SECRET = "anhui-gaokao-dev-only-secret-do-not-use-in-prod"
_DEFAULT_DEV_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = "sqlite:///./anhui_gaokao.db"
    qwen_api_key: str = ""
    qwen_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_model: str = "qwen-plus"
    auth_secret: str = ""
    auth_token_days: int = 30
    cors_origins: str = _DEFAULT_DEV_ORIGINS

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in ("prod", "production")

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if self.is_production and "*" in origins:
            raise RuntimeError("生产环境禁止在 CORS_ORIGINS 中配置通配符 '*'")
        return origins

    def validate_runtime_security(self) -> None:
        secret = (self.auth_secret or "").strip()
        if self.is_production:
            if not secret or secret == _DEV_FALLBACK_SECRET or len(secret) < 16:
                raise RuntimeError(
                    "生产环境必须通过环境变量/.env 显式配置高强度 AUTH_SECRET（至少 16 字符）"
                )
        elif not secret:
            logger.warning(
                "AUTH_SECRET 未配置，当前开发环境启用固定开发密钥以保持重启后会话连续；部署生产前请务必在 .env 中设置随机 AUTH_SECRET"
            )
            self.auth_secret = _DEV_FALLBACK_SECRET


settings = Settings()
settings.validate_runtime_security()
