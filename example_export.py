# -*- coding: utf-8 -*-
"""Word 导出示例脚本"""

from pathlib import Path
from src.export_utils import export_form_data_to_word, export_text_to_word

if __name__ == "__main__":
    # 示例 1：导出表单数据
    form_data = {
        "product_name": "乙醇",
        "cas_number": "64-17-5",
        "molecular_formula": "C2H6O",
        "appearance": "无色透明液体",
        "usage": "溶剂、消毒剂",
    }

    output1 = Path("导出示例_表单数据.docx")
    success1 = export_form_data_to_word(
        form_data,
        output1,
        file_name="MSDS_乙醇",
        title="化学品安全数据表",
        # logo_path="logo.png",  # 可选：页眉右侧 logo
    )
    print(f"导出表单数据: {'成功' if success1 else '失败'} -> {output1}")

    # 示例 2：导出文本内容
    text_content = """
第一章 产品信息
产品名称：乙醇
CAS号：64-17-5

第二章 物理化学性质
外观：无色透明液体
分子式：C2H6O
分子量：46.07

第三章 安全信息
危险性：易燃液体
储存条件：阴凉、通风处
    """.strip()

    output2 = Path("导出示例_文本内容.docx")
    success2 = export_text_to_word(
        text_content,
        output2,
        file_name="产品说明_乙醇",
        title="产品说明书",
    )
    print(f"导出文本内容: {'成功' if success2 else '失败'} -> {output2}")

    print("\n提示：")
    print("- 页眉：左侧显示文件名，右侧可显示 logo（通过 logo_path 参数）")
    print("- 页脚：自动显示 '第 X 页 / 共 Y 页'")
