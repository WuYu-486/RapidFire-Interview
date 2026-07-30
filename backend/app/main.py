"""FastAPI 入口 — 挂载路由，初始化数据库"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.models.db import init_db
from app.api.sessions import router as sessions_router
from app.api.answers import router as answers_router
from app.api.stream import router as stream_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化数据库"""
    logger.info("Initializing database...")
    await init_db()
    logger.info(f"Database ready: {settings.db_abs_path}")
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="迅问 RapidFire Interview API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS（开发阶段允许所有来源）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """兜底异常处理：始终返回 JSON，避免前端 JSON.parse 崩溃"""
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"code": 5000, "message": f"服务内部错误: {type(exc).__name__}", "data": None},
    )


# 挂载路由
app.include_router(sessions_router)
app.include_router(answers_router)
app.include_router(stream_router)


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "rapidfire-interview"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
