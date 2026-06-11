"""
FastAPI 应用
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from .routes import router


def create_app() -> FastAPI:
    app = FastAPI(
        title="SQL-Onto-Agent",
        description="基于本体与国产大模型的智能 SQL 优化与诊断助手",
        version="1.0.0",
        docs_url="/api/docs",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API 路由
    app.include_router(router, prefix="/api")

    # 静态文件
    web_dir = Path(__file__).parent.parent / "web"
    if web_dir.exists():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")

    return app


app = create_app()
