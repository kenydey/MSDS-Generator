# -*- coding: utf-8 -*-
"""版本化服务器 API：供 Windows 客户端/命令行远程访问，不直接暴露数据库。"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from web import db, normalized, service


router = APIRouter(prefix="/api/v1", tags=["client-api"])

PRODUCT_TEXT_FIELDS = (
    "company", "name", "name_en", "version", "revision_date",
    "address", "phone", "email", "emergency_phone", "product_code", "transport_mode",
)
PRODUCT_JSON_FIELDS = (
    ("ingredients", "ingredients_json", []),
    ("physical_props", "physical_props_json", []),
    ("physical_test_data", "physical_test_data_json", {}),
    ("sections", "sections_json", {}),
)


class LoginBody(BaseModel):
    username: str
    password: str
    days: int = 30


class ProductBody(BaseModel):
    revision: Optional[int] = None
    company: str = ""
    name: str = ""
    name_en: str = ""
    version: str = "1.0"
    revision_date: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    emergency_phone: str = ""
    product_code: str = ""
    transport_mode: str = "road"
    ingredients: List[Dict[str, Any]] = []
    physical_props: List[Dict[str, Any]] = []
    physical_test_data: Dict[str, Any] = {}
    sections: Dict[str, Any] = {}


class DocumentBody(BaseModel):
    content: Any = None
    revision: Optional[int] = None


def api_user(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
) -> Any:
    token = x_api_token or ""
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    user = db.get_user_by_api_token(token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="API token 无效或已过期，请重新登录")
    return user


def _product_public(product: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": product.get("id"), "owner_id": product.get("owner_id"),
        "revision": product.get("revision"),
        "updated_at": product.get("updated_at"),
        "status": product.get("status"),
        "reviewed_by": product.get("reviewed_by"),
        "reviewed_at": product.get("reviewed_at"),
        "reviewed_fingerprint": product.get("reviewed_fingerprint"),
        **{k: product.get(k, "") for k in PRODUCT_TEXT_FIELDS},
        "ingredients": product.get("ingredients") or [],
        "physical_props": product.get("physical_props") or [],
        "physical_test_data": product.get("physical_test_data") or {},
        "sections": product.get("sections") or {},
    }


def _product_fields(payload: ProductBody) -> Dict[str, str]:
    fields = {k: str(getattr(payload, k) or "") for k in PRODUCT_TEXT_FIELDS}
    fields["version"] = fields["version"] or "1.0"
    for attr, db_key, default in PRODUCT_JSON_FIELDS:
        value = getattr(payload, attr)
        if value is None:
            value = default
        fields[db_key] = json.dumps(value, ensure_ascii=False, default=str)
    return fields


@router.post("/auth/login")
def api_login(body: LoginBody):
    user = db.get_user_by_username(body.username)
    if user is None or not db.verify_password(body.password, str(user["password_hash"])):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    days = max(1, min(int(body.days or 30), 90))
    token = db.create_api_token(int(user["id"]), days=days)
    return {
        "token": token, "token_type": "bearer", "expires_in_days": days,
        "user": {"id": user["id"], "username": user["username"], "role": user["role"]},
    }


@router.post("/auth/logout", status_code=204)
def api_logout(request: Request, x_api_token: Optional[str] = Header(default=None, alias="X-API-Token")):
    token = x_api_token or request.headers.get("Authorization", "")[7:].strip()
    if token:
        db.revoke_api_token(token)


@router.get("/me")
def api_me(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    actor = api_user(request, x_api_token)
    return {"id": actor["id"], "username": actor["username"], "role": actor["role"]}


@router.get("/products")
def api_products(request: Request, x_api_token: Optional[str] = Header(default=None, alias="X-API-Token")):
    user = api_user(request, x_api_token)
    return [_product_public(db.product_to_dict(row)) for row in db.list_products(user)]


@router.post("/products", status_code=201)
def api_product_create(
    body: ProductBody, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能创建产品")
    if not body.name.strip():
        raise HTTPException(status_code=422, detail="产品名称不能为空")
    fields = _product_fields(body)
    pid = db.create_product(int(user["id"]), **fields)
    product = db.product_to_dict(db.get_product(pid))
    return _product_public(product)


@router.get("/products/{product_id}")
def api_product_get(
    product_id: int, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        raise HTTPException(status_code=404, detail="产品不存在")
    return _product_public(db.product_to_dict(row))


@router.put("/products/{product_id}")
def api_product_update(
    product_id: int, body: ProductBody, request: Request,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能修改产品")
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        raise HTTPException(status_code=404, detail="产品不存在")
    current_revision = int(row["revision"])
    expected = None
    if if_match:
        expected = int(str(if_match).strip('"')) if str(if_match).strip('"').isdigit() else -1
    elif body.revision is not None:
        expected = int(body.revision)
    if expected is None:
        raise HTTPException(status_code=428, detail="缺少 revision / If-Match，请先 GET 获取当前版本再 PUT")
    if expected != current_revision:
        raise HTTPException(
            status_code=409,
            detail={"message": "服务器版本已变化，请重新拉取后合并", "current_revision": current_revision},
        )
    fields = _product_fields(body)
    fields.update(status="draft", reviewed_by="", reviewed_at="", reviewed_fingerprint="")
    db.save_product(product_id, **fields)
    product = db.product_to_dict(db.get_product(product_id))
    return _product_public(product)


@router.delete("/products/{product_id}", status_code=204)
def api_product_delete(
    product_id: int, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能删除产品")
    row = db.get_product(product_id)
    if row is None or not db.can_access_product(user, row):
        raise HTTPException(status_code=404, detail="产品不存在")
    db.delete_product(product_id)


@router.get("/documents")
def api_documents(
    request: Request, x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    return [dict(r) for r in db.list_documents(int(user["id"]))]


_DOC_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,160}$")


@router.get("/documents/{name}")
def api_document_get(
    name: str, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    if not _DOC_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="文档名只允许字母数字 . _ -")
    user = api_user(request, x_api_token)
    if normalized.normalized_storage_enabled() and name in normalized.VERSION_TABLES:
        content = normalized.read_version_document(int(user["id"]), name)
        row = db.get_document(int(user["id"]), name)
        return {
            "name": name, "revision": int(row["revision"]) if row else 0,
            "updated_at": row["updated_at"] if row else "",
            "content": content, "storage": "normalized",
        }
    row = db.get_document(int(user["id"]), name)
    if row is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    return {
        "name": row["name"], "revision": row["revision"],
        "updated_at": row["updated_at"],
        "content": json.loads(row["content_json"] or "null"),
    }


@router.put("/documents/{name}")
def api_document_put(
    name: str, body: DocumentBody, request: Request,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    if not _DOC_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="文档名只允许字母数字 . _ -")
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能修改文档")
    expected = None
    if if_match is not None:
        if not str(if_match).strip('"').isdigit():
            raise HTTPException(status_code=400, detail="If-Match 必须是数字 revision")
        expected = int(str(if_match).strip('"'))
    elif body.revision is not None:
        expected = int(body.revision)
    row = db.get_document(int(user["id"]), name)
    current = int(row["revision"]) if row else 0
    if expected is None:
        raise HTTPException(status_code=428, detail="缺少 revision / If-Match；首次创建请传 0")
    if normalized.normalized_storage_enabled() and name in normalized.VERSION_TABLES:
        if expected != current:
            raise HTTPException(status_code=409, detail={"message": "文档冲突", "current_revision": current})
        try:
            normalized.write_version_document(int(user["id"]), name, body.content)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        ok, new_rev = db.save_document_if_revision(
            int(user["id"]), name, json.dumps(body.content, ensure_ascii=False, default=str), expected,
        )
        if not ok:
            raise HTTPException(status_code=409, detail={"message": "文档冲突", "current_revision": new_rev})
    else:
        ok, new_rev = db.save_document_if_revision(
            int(user["id"]), name, json.dumps(body.content, ensure_ascii=False, default=str), expected,
        )
        if not ok:
            raise HTTPException(status_code=409, detail={"message": "文档冲突", "current_revision": new_rev})
        normalized.on_document_changed(int(user["id"]), name)
    return {"name": name, "revision": new_rev}


@router.get("/normalized/{kind}")
def api_normalized_versions(
    kind: str, request: Request, limit: int = 500,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    try:
        rows = normalized.list_normalized_versions(int(user["id"]), kind, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "storage_mode": normalized.storage_mode(),
        "dual_write_enabled": normalized.dual_write_enabled(),
        "kind": kind, "items": rows,
    }


@router.get("/normalized-status")
def api_normalized_status(
    request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    return {
        "storage_mode": normalized.storage_mode(),
        "dual_write_enabled": normalized.dual_write_enabled(),
        "counts": normalized.normalized_counts(int(user["id"])),
    }


def _files_dir(user_id: int) -> Path:
    path = db.data_dir() / "users" / str(int(user_id)) / "files"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_file_name(name: str) -> str:
    base = Path(name or "").name.strip()
    if not base or base in (".", ".."):
        raise HTTPException(status_code=400, detail="无效文件名")
    return base


@router.get("/files")
def api_files(
    request: Request, x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    folder = _files_dir(int(user["id"]))
    return [
        {"name": p.name, "size": p.stat().st_size}
        for p in sorted(folder.iterdir(), key=lambda x: x.name)
        if p.is_file() and not p.is_symlink()
    ]


@router.post("/files", status_code=201)
async def api_file_upload(
    request: Request, file: UploadFile = File(...),
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能上传文件")
    name = _safe_file_name(file.filename or "")
    limit_mb = int(os.environ.get("MSDS_MAX_UPLOAD_MB", "50"))
    data = await file.read()
    if len(data) > limit_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件超过 {limit_mb} MB 限制")
    folder = _files_dir(int(user["id"]))
    target = folder / name
    if target.is_symlink():
        raise HTTPException(status_code=400, detail="不允许覆盖符号链接")
    target.write_bytes(data)
    normalized.register_file_asset(int(user["id"]), name, target)
    return {"name": name, "size": len(data)}


@router.get("/files/{name}")
def api_file_download(
    name: str, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    safe = _safe_file_name(name)
    folder = _files_dir(int(user["id"]))
    target = (folder / safe).resolve()
    if folder.resolve() not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(str(target), filename=safe)


@router.delete("/files/{name}", status_code=204)
def api_file_delete(
    name: str, request: Request,
    x_api_token: Optional[str] = Header(default=None, alias="X-API-Token"),
):
    user = api_user(request, x_api_token)
    if str(user["role"]) == "viewer":
        raise HTTPException(status_code=403, detail="只读用户不能删除文件")
    safe = _safe_file_name(name)
    folder = _files_dir(int(user["id"]))
    target = (folder / safe).resolve()
    if folder.resolve() not in target.parents or not target.is_file() or target.is_symlink():
        raise HTTPException(status_code=404, detail="文件不存在")
    target.unlink()
    normalized.remove_file_asset(int(user["id"]), safe)
