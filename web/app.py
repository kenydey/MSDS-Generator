# -*- coding: utf-8 -*-
"""MSDS Generator 在线版 FastAPI 应用。

默认对外端口 18443，避让服务器已有 SSH/HTTP/HTTPS/Odoo 等服务端口。
"""

from __future__ import annotations

import json
import os
import secrets
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote, unquote

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from web import db, service
from web.api import router as client_api_router
from web.session_runtime import SessionRuntimeError, get_session_manager


APP_DIR = Path(__file__).resolve().parent
COOKIE_NAME = "msds_session"
ALLOWED_ROLES = ("admin", "editor", "reviewer", "viewer")
WRITE_ROLES = ("admin", "editor", "reviewer")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    async def watch_session_files():
        # 轻量后台监听：每 5 秒扫描活跃桌面会话的 user_files/exports 并校准文件资产。
        # 不依赖用户保持文件页打开，桌面程序直接保存/删除导出文件也能被发现。
        while True:
            try:
                await asyncio.sleep(5)
                if _sessions_enabled():
                    manager = get_session_manager()
                    for uid in manager.active_user_ids():
                        await run_in_threadpool(manager.sync_file_assets, uid)
            except asyncio.CancelledError:
                break
            except Exception:
                pass
    watcher = asyncio.create_task(watch_session_files())
    try:
        yield
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


app = FastAPI(title="MSDS Generator 在线版", version="0.1.0", lifespan=lifespan)
app.include_router(client_api_router)
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def _redirect(path: str, msg: str = "") -> RedirectResponse:
    if msg:
        sep = "&" if "?" in path else "?"
        path = f"{path}{sep}msg={quote(msg)}"
    return RedirectResponse(path, status_code=303)


def _session_context(request: Request):
    token = request.cookies.get(COOKIE_NAME, "")
    session = db.get_session(token) if token else None
    user = db.get_user(int(session["user_id"])) if session else None
    return session, user, token


def _require_user(request: Request):
    session, user, token = _session_context(request)
    if not user:
        return None, None, None
    return session, user, token


def _login_redirect(request: Request) -> RedirectResponse:
    return _redirect("/login", "请先登录")


def _csrf_ok(session: Any, form: Any) -> bool:
    if session is None:
        return False
    value = str(form.get("csrf_token") or "")
    return bool(value) and bool(session["csrf_token"]) and value == str(session["csrf_token"])


def _render(request: Request, name: str, context: Dict[str, Any], status_code: int = 200):
    ctx = {"request": request, "msg": unquote(request.query_params.get("msg", ""))}
    ctx.update(context)
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


def _load_product_or_404(product_id: int):
    row = db.get_product(product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    return db.product_to_dict(row)


def _can_edit(user: Any) -> bool:
    return str(user["role"]) in WRITE_ROLES


def _sessions_enabled() -> bool:
    return os.environ.get("MSDS_SESSION_ENABLED", "0") == "1"


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    try:
        db.get_user(1)
        return {"status": "ready", "data_dir": str(db.data_dir())}
    except Exception as exc:
        return JSONResponse({"status": "not_ready", "error": str(exc)}, status_code=503)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return _render(request, "login.html", {"user": None})


@app.post("/login")
async def login_submit(request: Request):
    form = await request.form()
    username = str(form.get("username") or "").strip()
    password = str(form.get("password") or "")
    row = db.get_user_by_username(username)
    if row is None or not db.verify_password(password, str(row["password_hash"])):
        return _redirect("/login", "用户名或密码错误")
    sess = db.create_session(int(row["id"]))
    target = "/workspace" if _sessions_enabled() else "/"
    resp = _redirect(target, "登录成功")
    resp.set_cookie(
        COOKIE_NAME, sess["token"], httponly=True, samesite="lax",
        secure=(request.url.scheme == "https" or os.environ.get("MSDS_COOKIE_SECURE") == "1"),
        max_age=7 * 86400, path="/",
    )
    return resp


@app.post("/logout")
async def logout_submit(request: Request):
    session, user, token = _require_user(request)
    form = await request.form()
    if session is not None and _csrf_ok(session, form):
        db.delete_session(token)
    resp = _redirect("/login", "已退出")
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if _sessions_enabled():
        return _redirect("/workspace")
    rows = db.list_products(user)
    return _render(request, "dashboard.html", {
        "user": user, "csrf_token": session["csrf_token"],
        "products": [db.product_to_dict(r) for r in rows],
    })


@app.get("/workspace", response_class=HTMLResponse)
async def workspace(request: Request):
    """原版 PySide6 桌面工作区：按用户启动独立 Linux 图形会话。"""
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _sessions_enabled():
        return _render(request, "workspace.html", {
            "user": user, "csrf_token": session["csrf_token"],
            "runtime_token": "", "runtime_url": "",
            "error": "桌面工作区尚未启用。请在一键部署环境中设置 MSDS_SESSION_ENABLED=1 并构建 msds-session 镜像。",
        })
    try:
        runtime = await run_in_threadpool(
            get_session_manager().ensure_session, int(user["id"]), str(user["username"]),
        )
    except SessionRuntimeError as exc:
        return _render(request, "workspace.html", {
            "user": user, "csrf_token": session["csrf_token"],
            "runtime_token": "", "runtime_url": "", "error": str(exc),
        }, status_code=503)
    return _render(request, "workspace.html", {
        "user": user, "csrf_token": session["csrf_token"],
        "runtime_token": runtime.token,
        "runtime_url": f"/session/{runtime.token}/vnc.html?autoconnect=true&resize=scale&reconnect=true&path=/session/{runtime.token}/websockify",
        "error": "",
    })


@app.post("/workspace/stop")
async def workspace_stop(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    await run_in_threadpool(get_session_manager().stop_user, int(user["id"]))
    return _redirect("/workspace", "桌面会话已关闭，业务数据保留")


def _workspace_files_dir(user_id: int) -> Path:
    folder = db.data_dir() / "users" / str(int(user_id)) / "files"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _safe_browser_file_name(name: str) -> str:
    base = Path(name or "").name.strip()
    if not base or base in (".", ".."):
        raise HTTPException(status_code=400, detail="无效文件名")
    return base


@app.get("/workspace/files", response_class=HTMLResponse)
def workspace_files_page(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    folder = _workspace_files_dir(int(user["id"]))
    files = [
        {"name": p.name, "size": p.stat().st_size}
        for p in sorted(folder.iterdir(), key=lambda x: x.name)
        if p.is_file() and not p.is_symlink()
    ]
    try:
        rt = get_session_manager().get_for_user(int(user["id"]))
        if rt is not None:
            known = {f["name"] for f in files}
            session_files = get_session_manager().list_session_files(int(user["id"]))
            from web import normalized
            normalized.sync_session_file_assets(int(user["id"]), session_files)
            for f in session_files:
                if f["name"] not in known:
                    files.append(f)
    except Exception:
        pass
    return _render(request, "workspace_files.html", {
        "user": user, "csrf_token": session["csrf_token"], "files": files,
    })


@app.post("/workspace/files")
async def workspace_file_upload(
    request: Request, file: UploadFile = File(...), csrf_token: str = Form(""),
):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not session or not csrf_token or csrf_token != str(session["csrf_token"]):
        return HTMLResponse("无效请求", status_code=403)
    if str(user["role"]) == "viewer":
        return HTMLResponse("只读用户不能上传文件", status_code=403)
    name = _safe_browser_file_name(file.filename or "")
    limit_mb = int(os.environ.get("MSDS_MAX_UPLOAD_MB", "50"))
    data = await file.read()
    if len(data) > limit_mb * 1024 * 1024:
        return _redirect("/workspace/files", f"文件超过 {limit_mb} MB 限制")
    target = _workspace_files_dir(int(user["id"])) / name
    if target.is_symlink():
        return _redirect("/workspace/files", "不允许覆盖符号链接")
    target.write_bytes(data)
    try:
        from web import normalized
        normalized.register_file_asset(int(user["id"]), name, target)
    except Exception:
        pass
    try:
        # 若用户已打开桌面会话，同时把上传文件推入工作区 user_files
        pushed = await run_in_threadpool(
            get_session_manager().upload_to_session, int(user["id"]), name, data,
        )
        if pushed:
            from web import normalized
            normalized.register_session_file_asset(
                int(user["id"]), name, f"/data/workspace/user_files/{name}", data,
            )
    except Exception:
        pass
    return _redirect("/workspace/files", f"已上传 {name}")


@app.get("/workspace/files/{name}")
def workspace_file_download(request: Request, name: str):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    safe = _safe_browser_file_name(name)
    folder = _workspace_files_dir(int(user["id"]))
    target = (folder / safe).resolve()
    if folder.resolve() in target.parents and target.is_file():
        return FileResponse(str(target), filename=safe)
    # 回退到桌面会话工作区 user_files/exports（同用户内）
    try:
        manager = get_session_manager()
        runtime = manager.get_for_user(int(user["id"]))
        if runtime is not None:
            for f in manager.list_session_files(int(user["id"])):
                if f["name"] == safe:
                    content = manager.get_session_file(int(user["id"]), f["source"])
                    if content is not None:
                        return Response(content, headers={
                            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe)}",
                            "X-Content-Type-Options": "nosniff",
                        })
    except Exception:
        pass
    raise HTTPException(status_code=404, detail="文件不存在")


@app.post("/workspace/files/delete")
async def workspace_file_delete(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    if str(user["role"]) == "viewer":
        return HTMLResponse("只读用户不能删除文件", status_code=403)
    safe = _safe_browser_file_name(str(form.get("name") or ""))
    folder = _workspace_files_dir(int(user["id"]))
    target = (folder / safe).resolve()
    if folder.resolve() in target.parents and target.is_file() and not target.is_symlink():
        target.unlink()
        try:
            from web import normalized
            normalized.remove_file_asset(int(user["id"]), safe)
        except Exception:
            pass
    try:
        deleted = await run_in_threadpool(
            get_session_manager().delete_session_file, int(user["id"]), safe,
        )
        if deleted:
            from web import normalized
            normalized.remove_file_asset(int(user["id"]), safe, "session")
    except Exception:
        pass
    return _redirect("/workspace/files", f"已删除 {safe}")


@app.get("/session/{runtime_token}/{path:path}")
async def session_http_proxy(request: Request, runtime_token: str, path: str):
    session, user, token = _require_user(request)
    if not user:
        return HTMLResponse("请先登录", status_code=401)
    runtime = get_session_manager().get_by_token(runtime_token)
    if runtime is None or runtime.user_id != int(user["id"]):
        return HTMLResponse("会话不存在或已过期，请返回工作区重新打开", status_code=403)
    target = f"http://{runtime.container_name}:6080/{path}"
    if request.url.query:
        target += "?" + request.url.query
    try:
        import httpx
        headers = {
            k: v for k, v in request.headers.items()
            if k.lower() not in ("host", "cookie", "authorization", "origin", "referer", "content-length")
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(request.method, target, headers=headers)
        out_headers = {
            k: v for k, v in resp.headers.items()
            if k.lower() not in ("content-encoding", "transfer-encoding", "connection", "content-length", "set-cookie")
        }
        return Response(resp.content, status_code=resp.status_code, headers=out_headers)
    except Exception as exc:
        return HTMLResponse(f"桌面会话代理失败：{exc}", status_code=502)


@app.websocket("/session/{runtime_token}/websockify")
async def session_websocket_proxy(websocket: WebSocket, runtime_token: str):
    """把登录会话的 WebSocket 转发到该用户 noVNC/websockify。"""
    cookie = websocket.cookies.get(COOKIE_NAME, "")
    auth = db.get_session(cookie) if cookie else None
    user = db.get_user(int(auth["user_id"])) if auth else None
    if not user:
        await websocket.close(code=4401)
        return
    runtime = get_session_manager().get_by_token(runtime_token)
    if runtime is None or runtime.user_id != int(user["id"]):
        await websocket.close(code=4403)
        return
    subprotocols = list(websocket.scope.get("subprotocols") or [])
    if not subprotocols:
        subprotocols = ["binary"]
    try:
        import websockets
        target = f"ws://{runtime.container_name}:6080/websockify"
        async with websockets.connect(target, subprotocols=subprotocols, max_size=None, open_timeout=10) as upstream:
            await websocket.accept(subprotocol=upstream.subprotocol)

            async def client_to_upstream():
                while True:
                    message = await websocket.receive()
                    if message["type"] == "websocket.disconnect":
                        break
                    if message.get("text") is not None:
                        await upstream.send(message["text"])
                    elif message.get("bytes") is not None:
                        await upstream.send(message["bytes"])

            async def upstream_to_client():
                async for message in upstream:
                    if isinstance(message, bytes):
                        await websocket.send_bytes(message)
                    else:
                        await websocket.send_text(message)

            t1 = asyncio.create_task(client_to_upstream())
            t2 = asyncio.create_task(upstream_to_client())
            done, pending = await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                try:
                    task.result()
                except (WebSocketDisconnect, asyncio.CancelledError, Exception):
                    pass
            try:
                await websocket.close()
            except Exception:
                pass
    except WebSocketDisconnect:
        return
    except Exception as exc:
        try:
            await websocket.accept()
            await websocket.close(code=1011, reason=str(exc)[:120])
        except Exception:
            pass


@app.post("/products/create")
async def product_create(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    form = await request.form()
    if not _csrf_ok(session, form) or not _can_edit(user):
        return HTMLResponse("无效请求或没有编辑权限", status_code=403)
    name = str(form.get("name") or "").strip() or "未命名产品"
    fields = {
        "company": str(form.get("company") or "").strip(),
        "name": name,
        "name_en": str(form.get("name_en") or "").strip(),
        "version": str(form.get("version") or "1.0").strip() or "1.0",
        "revision_date": datetime.now().strftime("%Y-%m-%d"),
        "ingredients_json": "[]", "physical_props_json": "[]",
        "physical_test_data_json": "{}", "sections_json": "{}", "retrieval_json": "{}",
    }
    pid = db.create_product(int(user["id"]), **fields)
    return _redirect(f"/products/{pid}", "已创建产品")


@app.get("/products/{product_id}", response_class=HTMLResponse)
def product_page(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    row = db.get_product(product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    product = db.product_to_dict(row)
    if not db.can_access_product(user, row):
        return HTMLResponse("没有权限访问该产品", status_code=403)
    sections = product.get("sections") or {}
    section_rows: List[Dict[str, Any]] = []
    for i in range(1, 17):
        key = f"section{i}"
        rows = sections.get(key) or []
        section_rows.append({"num": i, "key": key, "rows": rows})
    return _render(request, "product.html", {
        "user": user, "csrf_token": session["csrf_token"],
        "product": product, "section_rows": section_rows,
        "physical_json": json.dumps(product.get("physical_test_data") or {}, ensure_ascii=False, indent=2),
        "sections_json": json.dumps(sections, ensure_ascii=False, indent=2),
        "retrieval": product.get("retrieval") or {},
        "reviewed": bool(product.get("reviewed_fingerprint")),
    })


def _parse_ingredients(form: Any) -> List[Dict[str, Any]]:
    cns = form.getlist("ing_cn")
    ens = form.getlist("ing_en")
    cass = form.getlist("ing_cas")
    concs = form.getlist("ing_conc")
    hazards = form.getlist("ing_hazard")
    rows: List[Dict[str, Any]] = []
    for i in range(max(len(cns), len(ens), len(cass), len(concs))):
        cn = str(cns[i] if i < len(cns) else "").strip()
        en = str(ens[i] if i < len(ens) else "").strip()
        cas = str(cass[i] if i < len(cass) else "").strip()
        conc = str(concs[i] if i < len(concs) else "").strip()
        haz = str(hazards[i] if i < len(hazards) else "").strip()
        if not (cn or en or cas or conc):
            continue
        rows.append({
            "chinese_name": cn, "english_name": en, "cas_number": cas,
            "concentration": conc, "hazard_status": haz or "未知",
        })
    return rows


def _parse_props(form: Any) -> List[Dict[str, str]]:
    labels = form.getlist("prop_label")
    values = form.getlist("prop_value")
    out = []
    for i in range(max(len(labels), len(values))):
        label = str(labels[i] if i < len(labels) else "").strip()
        value = str(values[i] if i < len(values) else "").strip()
        if label or value:
            out.append({"label": label, "value": value})
    return out


@app.post("/products/{product_id}/save")
async def product_save(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _can_edit(user):
        return HTMLResponse("没有编辑权限", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    if not db.can_access_product(user, row):
        return HTMLResponse("没有权限", status_code=403)
    old = db.product_to_dict(row)
    ingredients = _parse_ingredients(form)
    props = _parse_props(form)
    try:
        physical_test_data = json.loads(str(form.get("physical_test_data_json") or "{}"))
        if not isinstance(physical_test_data, dict):
            raise ValueError("必须是 JSON 对象")
    except Exception as exc:
        return _redirect(f"/products/{product_id}", f"混合物试验数据 JSON 无效：{exc}")
    fields = {
        "company": str(form.get("company") or "").strip(),
        "name": str(form.get("name") or "").strip(),
        "name_en": str(form.get("name_en") or "").strip(),
        "version": str(form.get("version") or "1.0").strip() or "1.0",
        "revision_date": str(form.get("revision_date") or "").strip(),
        "address": str(form.get("address") or "").strip(),
        "phone": str(form.get("phone") or "").strip(),
        "email": str(form.get("email") or "").strip(),
        "emergency_phone": str(form.get("emergency_phone") or "").strip(),
        "product_code": str(form.get("product_code") or "").strip(),
        "transport_mode": str(form.get("transport_mode") or "road"),
        "ingredients_json": json.dumps(ingredients, ensure_ascii=False),
        "physical_props_json": json.dumps(props, ensure_ascii=False),
        "physical_test_data_json": json.dumps(physical_test_data, ensure_ascii=False),
    }
    candidate = {**old, **fields}
    # 字段名转换为 service 使用的结构，便于指纹比较
    candidate["ingredients"] = ingredients
    candidate["physical_props"] = props
    candidate["physical_test_data"] = physical_test_data
    candidate["sections"] = old.get("sections") or {}
    for key in ("company", "name", "name_en", "version", "revision_date"):
        candidate[key] = fields[key]
    fingerprint = service.product_fingerprint(candidate)
    if product_fingerprint_changed(old, candidate):
        fields.update(status="draft", reviewed_by="", reviewed_at="", reviewed_fingerprint="")
    db.save_product(product_id, **fields)
    return _redirect(f"/products/{product_id}", "已保存")


def product_fingerprint_changed(old: Dict[str, Any], new: Dict[str, Any]) -> bool:
    return service.product_fingerprint(old) != service.product_fingerprint(new)


@app.post("/products/{product_id}/retrieve")
async def product_retrieve(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _can_edit(user):
        return HTMLResponse("没有编辑权限", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        raise HTTPException(status_code=404, detail="产品不存在")
    product = db.product_to_dict(row)
    if not product.get("ingredients"):
        return _redirect(f"/products/{product_id}", "请先填写并保存成分表")
    use_cache = str(form.get("use_cache") or "") != "0"
    try:
        result = await run_in_threadpool(service.retrieve_and_evaluate, product, use_cache)
    except Exception as exc:
        return _redirect(f"/products/{product_id}", f"自动检索失败：{exc}")
    if result.get("error"):
        return _redirect(f"/products/{product_id}", str(result["error"]))
    db.save_product(
        product_id, retrieval_json=json.dumps(result, ensure_ascii=False),
        status="draft", reviewed_by="", reviewed_at="", reviewed_fingerprint="",
    )
    return _redirect(f"/products/{product_id}", "自动检索与评估完成，请查看结果并执行自动填写")


@app.post("/products/{product_id}/fill")
async def product_fill(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _can_edit(user):
        return HTMLResponse("没有编辑权限", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        raise HTTPException(status_code=404, detail="产品不存在")
    product = db.product_to_dict(row)
    retrieval = product.get("retrieval") or {}
    if not retrieval or retrieval.get("error"):
        return _redirect(f"/products/{product_id}", "请先完成自动检索")
    try:
        sections = await run_in_threadpool(service.fill_all_sections, product, retrieval)
    except Exception as exc:
        return _redirect(f"/products/{product_id}", f"自动填写失败：{exc}")
    db.save_product(
        product_id,
        sections_json=json.dumps(sections, ensure_ascii=False),
        status="draft", reviewed_by="", reviewed_at="", reviewed_fingerprint="",
    )
    return _redirect(f"/products/{product_id}", "已自动填写全部 16 个部分，请核对并审核签核")


@app.post("/products/{product_id}/sections")
async def product_sections_save(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _can_edit(user):
        return HTMLResponse("没有编辑权限", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        return HTMLResponse("没有权限", status_code=403)
    try:
        sections = json.loads(str(form.get("sections_json") or "{}"))
        if not isinstance(sections, dict):
            raise ValueError("section JSON 必须是对象")
    except Exception as exc:
        return _redirect(f"/products/{product_id}", f"章节 JSON 无效：{exc}")
    db.save_product(
        product_id, sections_json=json.dumps(sections, ensure_ascii=False),
        status="draft", reviewed_by="", reviewed_at="", reviewed_fingerprint="",
    )
    return _redirect(f"/products/{product_id}", "已保存章节修改，审核签核已失效")


@app.post("/products/{product_id}/review")
async def product_review(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if str(user["role"]) not in ("admin", "reviewer"):
        return HTMLResponse("只有审核员或管理员可以审核签核", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        return HTMLResponse("没有权限", status_code=403)
    product = db.product_to_dict(row)
    if not product.get("sections"):
        return _redirect(f"/products/{product_id}", "请先执行自动填写或编辑章节后再审核")
    db.save_product(
        product_id, status="approved", reviewed_by=str(user["username"]),
        reviewed_at=datetime.now().isoformat(timespec="seconds"),
        reviewed_fingerprint=service.product_fingerprint(product),
    )
    return _redirect(f"/products/{product_id}", "审核签核已记录")


@app.get("/products/{product_id}/export/{fmt}")
async def product_export(request: Request, product_id: int, fmt: str):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    row = db.get_product(product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    if not db.can_access_product(user, row):
        return HTMLResponse("没有权限", status_code=403)
    product = db.product_to_dict(row)
    if fmt not in ("docx", "pdf"):
        raise HTTPException(status_code=400, detail="仅支持 docx/pdf")
    if not product.get("sections"):
        return HTMLResponse("请先执行自动填写；当前没有 MSDS 章节内容", status_code=400)
    if not product.get("reviewed_fingerprint") or product.get("reviewed_fingerprint") != service.product_fingerprint(product):
        return HTMLResponse("当前 MSDS 尚未审核签核，或签核后内容已变化；请先审核后再导出。", status_code=409)
    try:
        path = await run_in_threadpool(service.export_product, product, fmt, db.data_dir() / "exports")
    except Exception as exc:
        return HTMLResponse(f"导出失败：{exc}", status_code=500)
    return FileResponse(str(path), filename=Path(path).name)


@app.post("/products/{product_id}/delete")
async def product_delete(request: Request, product_id: int):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if not _can_edit(user):
        return HTMLResponse("没有编辑权限", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    row = db.get_product(product_id)
    if row is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    if not db.can_access_product(user, row):
        return HTMLResponse("没有权限", status_code=403)
    db.delete_product(product_id)
    return _redirect("/", "已删除产品")


@app.get("/admin/users", response_class=HTMLResponse)
def admin_users(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    if str(user["role"]) != "admin":
        return HTMLResponse("仅管理员可管理用户", status_code=403)
    return _render(request, "admin_users.html", {
        "user": user, "csrf_token": session["csrf_token"], "users": db.list_users(),
    })


@app.post("/admin/users/create")
async def admin_users_create(request: Request):
    session, user, token = _require_user(request)
    if not user or str(user["role"]) != "admin":
        return HTMLResponse("仅管理员可管理用户", status_code=403)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    username = str(form.get("username") or "").strip()
    password = str(form.get("password") or "")
    role = str(form.get("role") or "editor")
    if len(password) < 8:
        return _redirect("/admin/users", "密码至少 8 位")
    uid = db.create_user(username, password, role=role)
    if uid is None:
        return _redirect("/admin/users", "用户名已存在或参数无效")
    return _redirect("/admin/users", f"已创建用户 {username}")


@app.get("/account/password", response_class=HTMLResponse)
def account_password_page(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    return _render(request, "account_password.html", {
        "user": user, "csrf_token": session["csrf_token"],
    })


@app.post("/account/password")
async def account_password_submit(request: Request):
    session, user, token = _require_user(request)
    if not user:
        return _login_redirect(request)
    form = await request.form()
    if not _csrf_ok(session, form):
        return HTMLResponse("无效请求", status_code=403)
    old_password = str(form.get("old_password") or "")
    new_password = str(form.get("new_password") or "")
    if not db.verify_password(old_password, str(user["password_hash"])):
        return _redirect("/account/password", "原密码不正确")
    if len(new_password) < 8:
        return _redirect("/account/password", "新密码至少需要 8 位")
    if new_password != str(form.get("confirm_password") or ""):
        return _redirect("/account/password", "两次输入的新密码不一致")
    if not db.update_password(int(user["id"]), new_password):
        return _redirect("/account/password", "修改密码失败")
    # 保留当前会话，注销该用户其他会话
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id=? AND token<>?", (int(user["id"]), token))
        conn.commit()
    return _redirect("/", "密码已修改")


# 静态资源仅使用内联样式；此挂载方便后续扩展。
_static_dir = APP_DIR / "static"
if _static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("MSDS_PORT", "18443"))
    ssl_cert = os.environ.get("MSDS_SSL_CERTFILE", "").strip()
    ssl_key = os.environ.get("MSDS_SSL_KEYFILE", "").strip()
    kwargs: Dict[str, Any] = {}
    if ssl_cert and ssl_key:
        kwargs.update(ssl_certfile=ssl_cert, ssl_keyfile=ssl_key)
    uvicorn.run(app, host=os.environ.get("MSDS_HOST", "0.0.0.0"), port=port, **kwargs)
