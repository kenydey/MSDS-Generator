# -*- coding: utf-8 -*-
"""分析 hpstatements 文件，识别缺失的代码"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Set, Any

_ROOT_DIR = Path(__file__).parent.parent
HPSTATEMENTS_DIR = _ROOT_DIR / "hpstatements"
ZH_FILE = HPSTATEMENTS_DIR / "hpstatements-zh.json"
EN_FILE = HPSTATEMENTS_DIR / "hpstatements-en.json"


def load_json(filepath: Path) -> Dict[str, Any]:
    """加载 JSON 文件"""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def extract_codes_from_statements(statements: Dict[str, str], lang: str) -> Set[str]:
    """从 statements 对象中提取所有代码"""
    codes = set()
    prefix = f"latest/{lang}/"
    for key in statements.keys():
        if key.startswith(prefix):
            code = key[len(prefix):]
            codes.add(code)
    return codes


def main():
    print("分析 hpstatements 文件...")
    
    zh_data = load_json(ZH_FILE)
    en_data = load_json(EN_FILE)
    
    zh_codes_array = set(zh_data.get("codes", []))
    en_codes_array = set(en_data.get("codes", []))
    
    zh_statements = extract_codes_from_statements(zh_data.get("statements", {}), "zh")
    en_statements = extract_codes_from_statements(en_data.get("statements", {}), "en")
    
    print(f"\n中文文件:")
    print(f"  codes 数组: {len(zh_codes_array)} 个代码")
    print(f"  statements: {len(zh_statements)} 个代码")
    
    print(f"\n英文文件:")
    print(f"  codes 数组: {len(en_codes_array)} 个代码")
    print(f"  statements: {len(en_statements)} 个代码")
    
    # 找出中文有但英文没有的代码
    missing_in_en_codes = zh_codes_array - en_codes_array
    missing_in_en_statements = zh_statements - en_statements
    
    # 找出英文有但中文没有的代码
    missing_in_zh_codes = en_codes_array - zh_codes_array
    missing_in_zh_statements = en_statements - zh_statements
    
    print(f"\n中文有但英文 codes 数组缺失: {len(missing_in_en_codes)} 个")
    if missing_in_en_codes:
        print(f"  {sorted(missing_in_en_codes)}")
    
    print(f"\n中文有但英文 statements 缺失: {len(missing_in_en_statements)} 个")
    if missing_in_en_statements:
        print(f"  {sorted(missing_in_en_statements)[:20]}...")
    
    print(f"\n英文有但中文 codes 数组缺失: {len(missing_in_zh_codes)} 个")
    if missing_in_zh_codes:
        print(f"  {sorted(missing_in_zh_codes)}")
    
    print(f"\n英文有但中文 statements 缺失: {len(missing_in_zh_statements)} 个")
    if missing_in_zh_statements:
        print(f"  {sorted(missing_in_zh_statements)[:20]}...")
    
    # 检查 codes 数组和 statements 的一致性
    zh_codes_missing_statements = zh_codes_array - zh_statements
    en_codes_missing_statements = en_codes_array - en_statements
    
    print(f"\n中文 codes 数组中有但 statements 缺失: {len(zh_codes_missing_statements)} 个")
    if zh_codes_missing_statements:
        print(f"  {sorted(zh_codes_missing_statements)}")
    
    print(f"\n英文 codes 数组中有但 statements 缺失: {len(en_codes_missing_statements)} 个")
    if en_codes_missing_statements:
        print(f"  {sorted(en_codes_missing_statements)}")


if __name__ == "__main__":
    main()
