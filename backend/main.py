"""
獬豸项目 - FastAPI应用入口 (V0.8)
端口：8777
"""

import os
import sys
import signal
import asyncio
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from database import init_db
from api.projects import router as projects_router
from api.websocket import router as websocket_router
from ai_providers.env_detector import CLIEnvironmentDetector

# 自动检测Claude Code需要的git-bash路径（Windows）
if sys.platform == "win32":
    bash_paths = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Users\{}\AppData\Local\Microsoft\WindowsApps\bash.exe".format(os.getenv("USERNAME", "")),
        r"C:\Program Files (x86)\Git\bin\bash.exe",
    ]
    for bash_path in bash_paths:
        if os.path.exists(bash_path):
            os.environ.setdefault('CLAUDE_CODE_GIT_BASH_PATH', bash_path)
            break

app = FastAPI(
    title="獬豸 (Project Xiezhi)",
    description="基于多智能体协作需求扩展推演与开发文档生成系统",
    version="0.8.0"
)

# CORS配置 - 仅允许本地开发地址，生产环境通过环境变量CORS_ORIGINS配置
ALLOWED_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# 注册路由
app.include_router(projects_router)
app.include_router(websocket_router)

@app.on_event("startup")
async def startup_event():
    """应用启动时初始化数据库"""
    init_db()

    # 检测CLI环境
    cli_status = CLIEnvironmentDetector.detect_all()
    print("\n" + "=" * 50)
    print("🦄 獬豸 (Project Xiezhi) v0.8.0")
    print("=" * 50)
    print("\n📋 CLI环境检测:")
    for name, status in cli_status.items():
        if status.available:
            print(f"  ✅ {name}: 可用")
        else:
            print(f"  ❌ {name}: 不可用")

    print("\n" + "=" * 50)
    print(f"🚀 服务已启动: http://localhost:8777")
    print(f"📚 API文档: http://localhost:8777/docs")
    print(f"🌐 前端地址: http://localhost:3000")
    print("=" * 50 + "\n")

@app.get("/")
async def root():
    return {
        "name": "獬豸 (Project Xiezhi)",
        "version": "0.8.0",
        "description": "基于多智能体协作需求扩展推演与开发文档生成系统",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/api/cli-status")
async def get_cli_status():
    """获取CLI工具状态"""
    status = CLIEnvironmentDetector.detect_all()
    return {
        name: {"available": s.available}
        for name, s in status.items()
    }

def run_server():
    """运行服务器（保持常驻）"""
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=8777,
        log_level="info",
        access_log=True
    )
    server = uvicorn.Server(config)

    # 处理优雅退出
    def handle_exit(signum, frame):
        print("\n收到退出信号，正在关闭服务...")
        server.should_exit = True

    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    # 运行服务器（阻塞）
    server.run()

if __name__ == "__main__":
    run_server()
