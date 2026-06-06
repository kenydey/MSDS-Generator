# -*- coding: utf-8 -*-
"""更新 hpstatements 文件：从官方源下载最新数据并合并到当前文件"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set
from urllib.request import urlopen
from urllib.error import URLError

# 项目根目录
_ROOT_DIR = Path(__file__).parent.parent
HPSTATEMENTS_DIR = _ROOT_DIR / "hpstatements"
ZH_FILE = HPSTATEMENTS_DIR / "hpstatements-zh.json"
EN_FILE = HPSTATEMENTS_DIR / "hpstatements-en.json"

# 官方数据源 URL
ZH_URL = "https://mhchem.github.io/hpstatements/clp/hpstatements-zh-latest.json"
EN_URL = "https://mhchem.github.io/hpstatements/clp/hpstatements-en-latest.json"


def download_json(url: str) -> Dict[str, Any]:
    """从 URL 下载 JSON 数据"""
    try:
        print(f"正在下载: {url}")
        with urlopen(url, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        print(f"下载成功，包含 {len(data.get('codes', []))} 个代码")
        return data
    except URLError as e:
        print(f"下载失败: {e}")
        return {}
    except json.JSONDecodeError as e:
        print(f"JSON 解析失败: {e}")
        return {}


def load_json(filepath: Path) -> Dict[str, Any]:
    """加载本地 JSON 文件"""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"文件不存在: {filepath}")
        return {}
    except json.JSONDecodeError as e:
        print(f"JSON 解析失败 {filepath}: {e}")
        return {}


def extract_codes_from_statements(statements: Dict[str, str], lang: str) -> Set[str]:
    """从 statements 对象中提取所有代码"""
    codes = set()
    prefix = f"latest/{lang}/"
    for key in statements.keys():
        if key.startswith(prefix):
            code = key[len(prefix):]
            codes.add(code)
    return codes


def merge_statements(current: Dict[str, Any], latest: Dict[str, Any]) -> Dict[str, Any]:
    """合并当前文件和最新数据，优先保留当前文件（可能有自定义），补充缺失"""
    merged = current.copy()
    
    # 保留元数据
    if "_apiVersion" not in merged:
        merged["_apiVersion"] = latest.get("_apiVersion", 2)
    if "_contentVersion" not in merged:
        merged["_contentVersion"] = latest.get("_contentVersion", "")
    if "_licenseLong" not in merged:
        merged["_licenseLong"] = latest.get("_licenseLong", "")
    if "_licenseShort" not in merged:
        merged["_licenseShort"] = latest.get("_licenseShort", "")
    if "_source" not in merged:
        merged["_source"] = latest.get("_source", "")
    if "_url" not in merged:
        merged["_url"] = latest.get("_url", "")
    
    # 合并 codes 数组
    current_codes = set(merged.get("codes", []))
    latest_codes = set(latest.get("codes", []))
    merged["codes"] = sorted(list(current_codes | latest_codes))
    
    # 合并 statements 对象
    if "statements" not in merged:
        merged["statements"] = {}
    current_statements = merged["statements"]
    latest_statements = latest.get("statements", {})
    
    # 优先保留当前文件的 statements，补充缺失的
    for key, value in latest_statements.items():
        if key not in current_statements:
            current_statements[key] = value
    
    merged["statements"] = current_statements
    
    # 确保 documentVersions 和 languages
    if "documentVersions" not in merged:
        merged["documentVersions"] = latest.get("documentVersions", ["latest"])
    if "languages" not in merged:
        merged["languages"] = latest.get("languages", [])
    
    return merged


def validate_completeness(data: Dict[str, Any], lang: str) -> List[str]:
    """验证完整性：检查 codes 数组和 statements 对象是否一致"""
    issues = []
    codes_set = set(data.get("codes", []))
    statements = data.get("statements", {})
    
    # 从 statements 中提取所有代码
    prefix = f"latest/{lang}/"
    statements_codes = set()
    for key in statements.keys():
        if key.startswith(prefix):
            code = key[len(prefix):]
            statements_codes.add(code)
    
    # 检查 codes 数组中的代码是否都有对应的 statements
    missing_statements = codes_set - statements_codes
    if missing_statements:
        issues.append(f"codes 数组中有 {len(missing_statements)} 个代码缺少 statements: {sorted(missing_statements)[:10]}...")
    
    # 检查 statements 中的代码是否都在 codes 数组中
    missing_codes = statements_codes - codes_set
    if missing_codes:
        issues.append(f"statements 中有 {len(missing_codes)} 个代码不在 codes 数组中: {sorted(missing_codes)[:10]}...")
    
    return issues


def save_json(filepath: Path, data: Dict[str, Any], indent: int = 1) -> None:
    """保存 JSON 文件，使用制表符缩进以匹配原格式"""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, separators=(",", ": "))


def update_hpstatements():
    """主函数：更新 hpstatements 文件"""
    print("=" * 60)
    print("开始更新 hpstatements 文件")
    print("=" * 60)
    
    # 1. 下载最新数据
    print("\n步骤 1: 下载最新数据")
    latest_zh = download_json(ZH_URL)
    latest_en = download_json(EN_URL)
    
    if not latest_zh or not latest_en:
        print("错误: 无法下载最新数据，请检查网络连接")
        return False
    
    # 2. 读取当前文件
    print("\n步骤 2: 读取当前文件")
    current_zh = load_json(ZH_FILE)
    current_en = load_json(EN_FILE)
    
    if not current_zh or not current_en:
        print("警告: 当前文件可能不存在或为空，将使用最新数据作为基础")
        if not current_zh:
            current_zh = latest_zh.copy()
        if not current_en:
            current_en = latest_en.copy()
    
    # 3. 合并数据
    print("\n步骤 3: 合并数据")
    merged_zh = merge_statements(current_zh, latest_zh)
    merged_en = merge_statements(current_en, latest_en)
    
    print(f"中文文件: {len(current_zh.get('codes', []))} -> {len(merged_zh.get('codes', []))} 个代码")
    print(f"英文文件: {len(current_en.get('codes', []))} -> {len(merged_en.get('codes', []))} 个代码")
    
    # 4. 验证完整性
    print("\n步骤 4: 验证完整性")
    zh_issues = validate_completeness(merged_zh, "zh")
    en_issues = validate_completeness(merged_en, "en")
    
    if zh_issues:
        print("中文文件问题:")
        for issue in zh_issues:
            print(f"  - {issue}")
    
    if en_issues:
        print("英文文件问题:")
        for issue in en_issues:
            print(f"  - {issue}")
    
    if not zh_issues and not en_issues:
        print("验证通过: 所有代码都有对应的 statements")
    
    # 5. 保存文件
    print("\n步骤 5: 保存文件")
    try:
        HPSTATEMENTS_DIR.mkdir(parents=True, exist_ok=True)
        save_json(ZH_FILE, merged_zh)
        save_json(EN_FILE, merged_en)
        print(f"已保存: {ZH_FILE}")
        print(f"已保存: {EN_FILE}")
        print("\n更新完成！")
        return True
    except Exception as e:
        print(f"保存失败: {e}")
        return False


if __name__ == "__main__":
    success = update_hpstatements()
    sys.exit(0 if success else 1)
