from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import database
from .api.routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="安徽 3+1+2 高考志愿填报与规划师协同系统", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


class Health(BaseModel):
    status: str


@app.get("/api/health", response_model=Health)
def health():
    return {"status": "ok"}
