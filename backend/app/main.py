import json
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import database
from .api.routes import router
from .config import settings

logging.basicConfig(level=logging.INFO, format="%(message)s")
access_logger = logging.getLogger("anhui_gaokao.access")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_runtime_security()
    database.init_db()
    yield


app = FastAPI(
    title="安徽 3+1+2 高考志愿填报与规划师协同系统",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Content-Disposition"],
)


@app.middleware("http")
async def request_trace_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = req_id
    access_logger.info(
        json.dumps(
            {
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "elapsed_ms": elapsed_ms,
            },
            ensure_ascii=False,
        )
    )
    return response


app.include_router(router)


class Health(BaseModel):
    status: str


@app.get("/api/health", response_model=Health)
def health():
    return {"status": "ok"}
