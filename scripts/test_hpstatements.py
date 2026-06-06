# -*- coding: utf-8 -*-
"""测试 hpstatements 文件：验证 GHSTextRenderer 能否正确加载和渲染所有代码"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# 添加项目根目录到路径
_ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT_DIR))

from src.ghs_text_renderer import GHSTextRenderer, get_default_renderer

HPSTATEMENTS_DIR = _ROOT_DIR / "hpstatements"
ZH_FILE = HPSTATEMENTS_DIR / "hpstatements-zh.json"
EN_FILE = HPSTATEMENTS_DIR / "hpstatements-en.json"


def load_json(filepath: Path) -> dict:
    """加载 JSON 文件"""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def test_renderer():
    """测试 GHSTextRenderer"""
    print("=" * 60)
    print("测试 GHSTextRenderer")
    print("=" * 60)
    
    try:
        renderer = GHSTextRenderer()
        print("[OK] GHSTextRenderer 初始化成功")
    except Exception as e:
        print(f"[FAIL] GHSTextRenderer 初始化失败: {e}")
        return False
    
    # 加载 codes 数组
    zh_data = load_json(ZH_FILE)
    en_data = load_json(EN_FILE)
    zh_codes = set(zh_data.get("codes", []))
    en_codes = set(en_data.get("codes", []))
    
    print(f"\n中文文件代码数: {len(zh_codes)}")
    print(f"英文文件代码数: {len(en_codes)}")
    
    # 测试一些常见代码
    test_codes = [
        "H200", "H225", "H300", "H301", "H302", "H303", "H310", "H311", "H312", "H313",
        "H330", "H350", "H350i", "H350I", "H360", "H360E", "H360F", "H400", "H401", "H410",
        "P101", "P280", "P281", "P301", "P302", "P310",
        "H300+H310", "H301+H311", "P301+P310", "P302+P352",
    ]
    
    print(f"\n测试 {len(test_codes)} 个代码的渲染...")
    
    missing_zh = []
    missing_en = []
    not_found_zh = []
    not_found_en = []
    
    for code in test_codes:
        zh_result = renderer.render_statement([code], "ZH")
        en_result = renderer.render_statement([code], "EN")
        
        zh_text = zh_result[0] if zh_result else ""
        en_text = en_result[0] if en_result else ""
        
        if "[Code Not Found" in zh_text:
            not_found_zh.append(code)
            print(f"  [FAIL] {code}: 中文未找到")
        elif code not in zh_codes:
            missing_zh.append(code)
            print(f"  [WARN] {code}: 中文 codes 数组中缺失")
        else:
            print(f"  [OK] {code}: 中文 OK")
        
        if "[Code Not Found" in en_text:
            not_found_en.append(code)
            print(f"  [FAIL] {code}: 英文未找到")
        elif code not in en_codes:
            missing_en.append(code)
            print(f"  [WARN] {code}: 英文 codes 数组中缺失")
        else:
            print(f"  [OK] {code}: 英文 OK")
    
    # 测试所有 codes 数组中的代码
    print(f"\n测试所有 codes 数组中的代码...")
    all_codes = zh_codes | en_codes
    
    not_found_all_zh = []
    not_found_all_en = []
    
    for code in sorted(all_codes):
        zh_result = renderer.render_statement([code], "ZH")
        en_result = renderer.render_statement([code], "EN")
        
        zh_text = zh_result[0] if zh_result else ""
        en_text = en_result[0] if en_result else ""
        
        if "[Code Not Found" in zh_text and code in zh_codes:
            not_found_all_zh.append(code)
        
        if "[Code Not Found" in en_text and code in en_codes:
            not_found_all_en.append(code)
    
    # 汇总结果
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    if not_found_zh:
        print(f"\n[FAIL] 测试代码中，中文未找到: {len(not_found_zh)} 个")
        print(f"  {not_found_zh[:10]}...")
    else:
        print("\n[OK] 所有测试代码的中文渲染正常")
    
    if not_found_en:
        print(f"\n[FAIL] 测试代码中，英文未找到: {len(not_found_en)} 个")
        print(f"  {not_found_en[:10]}...")
    else:
        print("\n[OK] 所有测试代码的英文渲染正常")
    
    if not_found_all_zh:
        print(f"\n[FAIL] codes 数组中的代码，中文未找到: {len(not_found_all_zh)} 个")
        print(f"  {not_found_all_zh[:20]}...")
    else:
        print("\n[OK] 所有 codes 数组中的代码，中文渲染正常")
    
    if not_found_all_en:
        print(f"\n[FAIL] codes 数组中的代码，英文未找到: {len(not_found_all_en)} 个")
        print(f"  {not_found_all_en[:20]}...")
    else:
        print("\n[OK] 所有 codes 数组中的代码，英文渲染正常")
    
    success = not (not_found_zh or not_found_en or not_found_all_zh or not_found_all_en)
    
    if success:
        print("\n" + "=" * 60)
        print("[OK] 所有测试通过！")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("[FAIL] 部分测试失败，请检查上述问题")
        print("=" * 60)
    
    return success


if __name__ == "__main__":
    success = test_renderer()
    sys.exit(0 if success else 1)
