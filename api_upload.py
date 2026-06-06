# -*- coding: utf-8 -*-
"""可选：FastAPI 上传接口，供文件管理 / Web 前端调用"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# 将 ghostscript/bin 加入 PATH，供 Camelot 使用
project_root = Path(__file__).resolve().parent
ghostscript_bin = project_root / "ghostscript" / "bin"
if ghostscript_bin.exists():
    path_var = os.environ.get("PATH", "")
    gs_path = str(ghostscript_bin)
    if gs_path not in path_var:
        os.environ["PATH"] = gs_path + os.pathsep + path_var

# 可选依赖
try:
    from fastapi import FastAPI, File, UploadFile, HTTPException
    from fastapi.responses import JSONResponse
except ImportError:
    FastAPI = File = UploadFile = HTTPException = JSONResponse = None

from src.file_manager import (
    SUPPORTED_EXTENSIONS_READABLE,
    parse_uploaded_file,
    is_supported,
)

if FastAPI is None:
    app = None

    def create_app():
        raise RuntimeError("请先安装: pip install fastapi uvicorn python-multipart")

else:

    def create_app() -> "FastAPI":
        app = FastAPI(title="MSDS 文件上传解析", version="0.1.0")

        @app.get("/")
        def root():
            return {
                "message": "MSDS 文件上传解析 API",
                "supported": SUPPORTED_EXTENSIONS_READABLE,
                "upload": "POST /upload",
            }

        @app.post("/upload")
        async def upload(file: UploadFile = File(...)):
            suffix = Path(file.filename or "").suffix.lower()
            if not is_supported(file.filename or ""):
                raise HTTPException(
                    400,
                    f"不支持该格式，仅支持：{SUPPORTED_EXTENSIONS_READABLE}",
                )
            try:
                with tempfile.NamedTemporaryFile(
                    delete=False,
                    suffix=suffix,
                ) as tmp:
                    content = await file.read()
                    tmp.write(content)
                    tmp_path = tmp.name
            except Exception as e:
                raise HTTPException(500, f"保存上传文件失败: {e}")

            try:
                result = parse_uploaded_file(Path(tmp_path))
                return JSONResponse(result)
            finally:
                Path(tmp_path).unlink(missing_ok=True)

        return app

    app = create_app()


if __name__ == "__main__":
    if app is None:
        raise RuntimeError("请先安装: pip install fastapi uvicorn python-multipart")
    import uvicorn
    uvicorn.run("api_upload:app", host="0.0.0.0", port=8000, reload=False)
