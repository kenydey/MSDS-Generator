# -*- coding: utf-8 -*-
"""
API 密钥管理：从项目根 .env 加载，提供 CAS Common Chemistry 与 EPA CTX 的 Key 读取。
不硬编码 Key，仅通过 get_cas_api_key / get_ctx_api_key 供适配器使用。
"""

from pathlib import Path
import os

# 项目根目录（src 的上一级）
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_PATH = _PROJECT_ROOT / ".env"

# 启动时加载 .env
try:
    from dotenv import load_dotenv
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH, override=False)
except ImportError:
    # 无 python-dotenv 时手写解析
    if _ENV_PATH.exists():
        try:
            with open(_ENV_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        k, _, v = line.partition("=")
                        k, v = k.strip(), v.strip().strip('"').strip("'")
                        if k:
                            os.environ.setdefault(k, v)
        except Exception:
            pass


def get_cas_api_key() -> str | None:
    """CAS Common Chemistry API Key；未配置返回 None。"""
    v = os.getenv("CAS_COMMON_CHEMISTRY_API_KEY")
    return (v or "").strip() or None


def get_ctx_api_key() -> str | None:
    """EPA CTX API Key；未配置返回 None。"""
    v = os.getenv("EPA_CTX_API_KEY") or os.getenv("CTX_API_KEY")
    return (v or "").strip() or None


def is_offline_mode() -> bool:
    """是否离线模式：仅依赖本地化学品名录，不请求 CAS/EPA/PubChem/ECHA。"""
    v = os.getenv("MSDS_OFFLINE_MODE", "").strip().lower()
    return v in ("1", "true", "yes", "on")


def get_env_path() -> Path:
    """返回 .env 文件路径，供 API 管理保存时使用。"""
    return _ENV_PATH
