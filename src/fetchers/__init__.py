# -*- coding: utf-8 -*-
"""数据源适配器：CAS Common Chemistry、EPA CTX 等。"""

try:
    from src.fetchers.cas_auth import CasAuthenticator
except ImportError:
    CasAuthenticator = None
try:
    from src.fetchers.epa_ctx import fetch_epa_hazard_by_cas, merge_epa_into_merged
except ImportError:
    fetch_epa_hazard_by_cas = merge_epa_into_merged = None

__all__ = ["CasAuthenticator", "fetch_epa_hazard_by_cas", "merge_epa_into_merged"]
