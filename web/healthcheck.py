# -*- coding: utf-8 -*-
"""容器 HEALTHCHECK：兼容 HTTP 和内置 HTTPS 两种模式。"""

from __future__ import annotations

import os
import ssl
import sys
import urllib.request


def main() -> int:
    scheme = "https" if os.environ.get("MSDS_SSL_CERTFILE") else "http"
    port = os.environ.get("MSDS_PORT", "18443")
    url = f"{scheme}://127.0.0.1:{port}/healthz"
    context = ssl._create_unverified_context() if scheme == "https" else None
    try:
        with urllib.request.urlopen(url, context=context, timeout=4) as resp:
            return 0 if resp.status == 200 else 1
    except Exception as exc:
        print(f"healthcheck failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
