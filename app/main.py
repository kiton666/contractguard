"""ContractGuard FastAPI 入口。

启动：
    python app/main.py            # 默认 auto：有 BGE 索引则加载 BGE + CE
    python app/main.py --hash     # 零模型降级模式，启动即用
    uvicorn app.main:app --port 8000
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.service import ContractGuardService  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    contract_ids: list[str] = Field(default_factory=list)


class PdfAskRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    question: str = Field(min_length=1, max_length=300)


RATE_LIMITS = {
    "/api/ask": 120,
    "/api/pdf/upload": 8,
    "/api/pdf/ask": 120,
}


def create_app(mode: str | None = None) -> FastAPI:
    resolved_mode = mode or os.environ.get("CONTRACTGUARD_MODE", "auto")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = ContractGuardService(mode=resolved_mode)
        yield

    app = FastAPI(
        title="ContractGuard API",
        version="0.1.0",
        description="合同条款审查 RAG：检索、抽取式回答、条款引用与拒答。",
        lifespan=lifespan,
    )

    # 公网 Demo 的最低限度保护：按客户端 IP + 路径做每分钟滑动窗口限流。
    # 单机内存实现，重启即清零；多实例部署时应换成平台网关或 Redis。
    buckets: dict[tuple[str, str], deque] = defaultdict(deque)
    bucket_lock = threading.Lock()

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        path = request.url.path
        if request.method == "POST" and path in RATE_LIMITS:
            client = request.client.host if request.client else "unknown"
            key = (client, path)
            now = time.monotonic()
            with bucket_lock:
                queue = buckets[key]
                while queue and now - queue[0] > 60:
                    queue.popleft()
                if len(queue) >= RATE_LIMITS[path]:
                    return JSONResponse(
                        {"detail": "请求过于频繁，请稍后再试。"}, status_code=429
                    )
                queue.append(now)
        return await call_next(request)

    def get_service(request: Request) -> ContractGuardService:
        return request.app.state.service

    @app.get("/api/health")
    def health(service: ContractGuardService = Depends(get_service)):
        return service.health()

    @app.get("/api/contracts")
    def contracts(service: ContractGuardService = Depends(get_service)):
        return {"contracts": service.list_contracts()}

    @app.get("/api/examples")
    def examples(
        contract_id: str,
        service: ContractGuardService = Depends(get_service),
    ):
        if contract_id not in service.contract_ids:
            raise HTTPException(status_code=404, detail=f"未知合同：{contract_id}")
        return {"examples": service.examples(contract_id)}

    @app.post("/api/ask")
    def ask(payload: AskRequest, service: ContractGuardService = Depends(get_service)):
        try:
            return service.ask(payload.question, payload.contract_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/pdf/upload")
    async def upload_pdf(
        file: UploadFile = File(...),
        service: ContractGuardService = Depends(get_service),
    ):
        if not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="只支持 PDF 文件。")
        data = await file.read()
        try:
            return service.create_pdf_session(file.filename or "upload.pdf", data)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/pdf/ask")
    def ask_pdf(
        payload: PdfAskRequest,
        service: ContractGuardService = Depends(get_service),
    ):
        try:
            return service.ask_pdf(payload.session_id, payload.question)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/pdf/{session_id}", status_code=204)
    def delete_pdf(
        session_id: str,
        service: ContractGuardService = Depends(get_service),
    ):
        service.delete_pdf_session(session_id)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="启动 ContractGuard 本地服务")
    parser.add_argument("--hash", action="store_true", help="不加载 BGE / CE，使用 hash 检索")
    parser.add_argument(
        "--host", default=os.environ.get("HOST", "127.0.0.1"), help="监听地址"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="端口，默认读取 PORT 或 8000",
    )
    args = parser.parse_args()

    uvicorn.run(
        create_app(mode="hash" if args.hash else os.environ.get("CONTRACTGUARD_MODE", "auto")),
        host=args.host,
        port=args.port,
    )
