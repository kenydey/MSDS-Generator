# -*- coding: utf-8 -*-
"""从 ECHA CHEM 公开注册卷宗抓取 DNEL（经口/经皮/吸入）。

用法：
    python scripts/fetch_echa_dnel.py
    python scripts/fetch_echa_dnel.py --limit 10
    python scripts/fetch_echa_dnel.py --cas 67-64-1,108-88-3

抓取公开页面并解析，不打印/保存任何密钥；只保存 DNEL 数值、来源和卷宗标识。
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "chemical_database" / "dnel_echa_2026.json"
BASE = "https://chem.echa.europa.eu"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# 以用户 OEL 对照表中的常见工业物质为首批目标。
TARGETS = [
    ("71-43-2", "苯", "Benzene"),
    ("108-88-3", "甲苯", "Toluene"),
    ("1330-20-7", "二甲苯", "Xylene"),
    ("100-41-4", "乙苯", "Ethylbenzene"),
    ("100-42-5", "苯乙烯", "Styrene"),
    ("67-64-1", "丙酮", "Acetone"),
    ("78-93-3", "丁酮", "Methyl ethyl ketone"),
    ("108-10-1", "甲基异丁基甲酮", "Methyl isobutyl ketone"),
    ("141-78-6", "乙酸乙酯", "Ethyl acetate"),
    ("123-86-4", "乙酸正丁酯", "n-Butyl acetate"),
    ("67-56-1", "甲醇", "Methanol"),
    ("64-17-5", "乙醇", "Ethanol"),
    ("67-63-0", "异丙醇", "Isopropanol"),
    ("71-36-3", "正丁醇", "n-Butanol"),
    ("111-76-2", "乙二醇单丁醚", "2-Butoxyethanol"),
    ("107-98-2", "丙二醇甲醚", "1-Methoxy-2-propanol"),
    ("108-65-6", "丙二醇甲醚醋酸酯", "Propylene glycol monomethyl ether acetate"),
    ("75-09-2", "二氯甲烷", "Dichloromethane"),
    ("68-12-2", "N,N-二甲基甲酰胺", "N,N-Dimethylformamide"),
    ("50-00-0", "甲醛", "Formaldehyde"),
    ("80-62-6", "甲基丙烯酸甲酯", "Methyl methacrylate"),
    ("140-88-5", "丙烯酸乙酯", "Ethyl acrylate"),
    ("141-32-2", "丙烯酸正丁酯", "n-Butyl acrylate"),
    ("822-06-0", "六亚甲基二异氰酸酯", "Hexamethylene diisocyanate"),
    ("584-84-9", "甲苯二异氰酸酯", "Toluene-2,4-diisocyanate"),
    ("13463-67-7", "二氧化钛", "Titanium dioxide"),
    ("1333-86-4", "炭黑", "Carbon black"),
    ("14808-60-7", "结晶型二氧化硅", "Quartz"),
    ("14807-96-6", "滑石粉", "Talc"),
    ("471-34-1", "碳酸钙", "Calcium carbonate"),
]


def _session() -> requests.Session:
    urllib3.disable_warnings()
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Connection": "close"})
    return s


def _get(session: requests.Session, url: str, **kwargs) -> requests.Response:
    last = None
    for attempt in range(4):
        try:
            r = session.get(url, timeout=60, verify=False, **kwargs)
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r
            last = f"HTTP {r.status_code}"
        except Exception as exc:
            last = str(exc)
        if attempt + 1 < 4:
            time.sleep(2 + attempt * 2)
    raise RuntimeError(f"ECHA 请求失败 {url}: {last}")


def _find_substance(session: requests.Session, cas: str, name: str) -> Optional[Dict[str, Any]]:
    r = _get(session, f"{BASE}/api-substance/v1/substance",
             params={"searchText": cas or name, "pageIndex": 1, "pageSize": 10})
    for item in (r.json().get("items") or []):
        sub = item.get("substanceIndex") or {}
        if str(sub.get("rmlCas") or "") == cas or str(sub.get("rmlName") or "").lower() == name.lower():
            return sub
    return None


def _find_dossier(session: requests.Session, rml_id: str) -> Optional[Dict[str, Any]]:
    r = _get(session, f"{BASE}/api-dossier-list/v2/dossier", params={
        "rmlId": rml_id, "legislation": "REACH", "registrationStatuses": "Active",
        "submissionType": "REACH_ALL", "pageIndex": 1, "pageSize": 100,
    })
    items = r.json().get("items") or []
    candidates = []
    for item in items:
        info = item.get("reachAllDossierInfo") or {}
        if "Article 10" not in str(info.get("dossierSubtype") or ""):
            continue
        score = 0
        if "full" in str(info.get("dossierSubtype") or "").lower():
            score += 10
        if "Lead" in str(info.get("registrationRole") or ""):
            score += 3
        candidates.append((score, item))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def _parse_route(label: str) -> Optional[tuple]:
    low = label.lower()
    if "hazard via" not in low:
        return None
    if "workers" in low:
        population = "worker"
    elif "general population" in low:
        population = "general population"
    else:
        population = ""
    if "dermal" in low:
        route = "dermal"
    elif "oral" in low:
        route = "oral"
    elif "inhalation" in low:
        route = "inhalation"
    else:
        return None
    return population, route


def parse_dnel_html(html: str) -> List[Dict[str, str]]:
    """从 ECHA 卷宗 Toxicological information Summary 文档解析 DNEL 值。"""
    soup = BeautifulSoup(html, "html.parser")
    out: List[Dict[str, str]] = []
    for h3 in soup.find_all("h3"):
        parsed = _parse_route(h3.get_text(" ", strip=True))
        if not parsed:
            continue
        population, route = parsed
        section = h3.find_next_sibling("section")
        if section is None:
            continue
        # 读取 Systemic effects / Local effects 以及 Long/Short term
        for sub in section.find_all("section", class_=True):
            if not any("Study" in c or "Exposure" in c for c in (sub.get("class") or [])):
                continue
            heading = sub.find("h3")
            duration = heading.get_text(" ", strip=True) if heading else ""
            fields = {}
            for field in sub.find_all("div", class_="das-field"):
                label_el = field.find("div", class_="das-field_label")
                value_el = field.find("div", class_="das-field_value")
                if not label_el or not value_el:
                    continue
                fields[label_el.get_text(" ", strip=True)] = value_el.get_text(" ", strip=True)
            conclusion = fields.get("Hazard assessment conclusion", "")
            if "DNEL" not in conclusion.upper():
                continue
            quantity = None
            for field in sub.find_all("div", class_="das-field_quantity"):
                label_el = field.find("div", class_="das-field_label")
                if not label_el or label_el.get_text(" ", strip=True) != "Value":
                    continue
                v = field.select_one(".value")
                u = field.select_one(".unit")
                if v and v.get_text(" ", strip=True):
                    quantity = (v.get_text(" ", strip=True), u.get_text(" ", strip=True) if u else "")
                    break
            if not quantity:
                continue
            effect = "local" if "local effects" in sub.get_text(" ", strip=True).lower() else "systemic"
            out.append({
                "route": route, "population": population, "duration": duration,
                "effect": effect, "value": quantity[0], "unit": quantity[1],
                "conclusion": conclusion,
            })
    return out


def _find_summary_doc(html: str) -> Optional[tuple]:
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        if "Toxicological information" in text and "Summary" in text:
            return text, a["href"]
    return None


def fetch_substance(session: requests.Session, cas: str, cn: str, en: str) -> List[Dict[str, str]]:
    sub = _find_substance(session, cas, en)
    if not sub:
        return []
    rml_id = str(sub.get("rmlId") or "")
    dossier = _find_dossier(session, rml_id)
    if not dossier:
        return []
    asset = str(dossier.get("dataDomainEntitySurrogateId") or "")
    if not asset:
        return []
    reg_no = str(dossier.get("registrationNumber") or "")
    updated = str(dossier.get("lastUpdatedDate") or "")
    index_url = f"{BASE}/html-pages-v2/{asset}/index.html"
    index = _get(session, index_url).text
    found = _find_summary_doc(index)
    rows: List[Dict[str, str]] = []
    if found:
        doc_url = f"{BASE}/html-pages-v2/{asset}/documents/{found[1]}.html"
        doc_html = _get(session, doc_url).text
        parsed = parse_dnel_html(doc_html)
        for row in parsed:
            rows.append({
                "Name": str(sub.get("rmlName") or en), "Chinese": cn,
                "CAS": cas, "EC": str(sub.get("rmlEc") or ""),
                **row,
                "source": "ECHA CHEM REACH registration dossier",
                "registration_number": reg_no,
                "dossier": asset,
                "last_updated": updated,
                "source_url": f"{BASE}/{rml_id}/overview",
                "dossier_url": doc_url,
            })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cas", default="", help="逗号分隔的 CAS 列表；默认使用内置常见物质清单")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    targets = TARGETS
    if args.cas:
        wanted = [x.strip() for x in args.cas.split(",") if x.strip()]
        targets = [t for t in TARGETS if t[0] in wanted] or [(c, "", "") for c in wanted]
    if args.limit:
        targets = targets[:args.limit]
    session = _session()
    all_rows: List[Dict[str, str]] = []
    summary = []
    for cas, cn, en in targets:
        try:
            rows = fetch_substance(session, cas, cn, en)
            all_rows.extend(rows)
            summary.append({"cas": cas, "name": cn or en, "rows": len(rows)})
            print(f"{cas} {en}: {len(rows)} DNEL rows", flush=True)
        except Exception as exc:
            summary.append({"cas": cas, "name": cn or en, "error": str(exc)})
            print(f"{cas} {en}: ERROR {exc}", flush=True)
        time.sleep(1)
    payload = {
        "source": "ECHA CHEM — REACH registration dossiers (Toxicological information Summary DN(M)ELs)",
        "url": "https://chem.echa.europa.eu/",
        "version": "fetched 2026-12",
        "note": "公开卷宗页面解析；保留注册号/卷宗/来源链接；使用前按现行 ECHA 数据核对。",
        "rows": all_rows,
        "summary": summary,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {len(all_rows)} rows -> {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
