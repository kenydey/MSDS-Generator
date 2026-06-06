# MSDS 自动生成引擎使用说明

## 功能概述

已实现"法规级 MSDS / SDS 自动生成引擎 + 数据编排器"，主要功能包括：

1. **成分危险判定**：自动判定成分是否为危险化学品
2. **数据自动检索**：按优先级调用多个数据源获取化学数据
3. **混合物分类**：基于 GHS 加合法进行混合物分类
4. **MSDS 字段填充**：自动填充 MSDS 各章节字段

## 核心模块

### 1. `src/ingredient_hazard_classifier.py` - 成分危险判定模块

判定成分是否为危险成分的规则：

- ✅ **危险成分**（满足任一条件）：
  - 在 CLP / GHS 中存在分类（健康 / 理化 / 环境）
  - 存在任何 H 语句（不论类别）
  - 属于 GHS cut-off 以上的混合物危险贡献成分
  - 属于法规强制披露物质（CLP / GB）

- ✅ **非危险成分**：
  - 无 GHS 分类
  - 无 H 语句
  - 不参与混合物加合法判定

### 2. `src/data_orchestrator.py` - 数据编排器

按优先级调用数据源，支持超时、重试、自动降级：

1. **PubChem-MCP-Server**（首选，10秒超时，retry=1）
2. **ChemInformant**（次选，5秒超时，retry=1）
3. **PubChemPy**（三选，5秒超时，retry=1）
4. **chemicals**（兜底，5秒超时，retry=1，仅当有CAS且缺沸点/熔点时）
5. **ECHA CLP**（强制调用，15秒超时，retry=1，最终裁决权）

### 3. `src/msds_section_filler.py` - MSDS 章节字段填充模块

自动填充以下章节：

- **Section 1**：安全操作建议（来自 P 语句归纳 + 安全摘要）
- **Section 2**：危险性概述（GHS分类、H语句、Signal Word、P语句）
- **Section 9**：理化性质（沸点、熔点、密度、闪点等）
- **Section 11**：毒理学（LD50、LC50、分类信息等）

### 4. `src/msds_auto_generator.py` - 主模块

整合所有功能的主入口。

## 使用方法

### 基本用法

```python
from src.msds_auto_generator import process_ingredients_table, add_hazard_column_to_table

# 输入成分表
ingredients = [
    {
        "cas": "107-21-1",
        "name": "Ethylene glycol",
        "name_cn": "乙二醇",
        "mass_percent": 50.0
    },
    {
        "cas": "7732-18-5",
        "name": "Water",
        "name_cn": "水",
        "mass_percent": 50.0
    }
]

# 处理成分表（完整处理）
result = process_ingredients_table(ingredients)

# 输出结果
print("危险成分：", result["hazardous_ingredients"])
print("非危险成分：", result["non_hazardous_ingredients"])
print("混合物分类：", result["mixture_classification"])
print("Signal Word：", result["signal_word"])
print("H 语句：", result["h_statements"])
print("P 语句：", result["p_statements"])
print("MSDS 章节：", result["sections"])

# 仅为成分表添加危险判定列
updated_table = add_hazard_column_to_table(ingredients)
for ing in updated_table:
    print(f"{ing['name_cn']}: {ing['hazard_status']}")
```

### 输出结构

```python
{
    "hazardous_ingredients": [
        {
            "cas": "107-21-1",
            "name": "Ethylene glycol",
            "name_cn": "乙二醇",
            "mass_percent": 50.0,
            "classification": ["Acute Tox. 4", "STOT RE 2"],
            "h_statements": ["H302", "H373"],
            "p_statements": ["P260", "P270", "P301+P312"],
            "reason": "存在GHS/CLP分类; 存在H语句"
        }
    ],
    "non_hazardous_ingredients": [
        {
            "cas": "7732-18-5",
            "name": "Water",
            "name_cn": "水",
            "mass_percent": 50.0
        }
    ],
    "mixture_classification": {
        "health": ["Acute Tox. 4", "STOT RE 2"],
        "environment": []
    },
    "signal_word": "Warning",
    "h_statements": ["H302", "H373"],
    "p_statements": {
        "core": ["P260", "P270", "P301+P312", "P314"],
        "by_hazard": {
            "acute_toxicity": ["P270", "P301+P312"],
            "stot": ["P260", "P314"]
        }
    },
    "sections": {
        "section1": {
            "安全操作建议": "P260; P270; P301+P312; P314\n\n[安全摘要]"
        },
        "section2": {
            "GHS分类": "Acute Tox. 4; STOT RE 2",
            "H代码": "H302; H373",
            "信号词": "Warning",
            "P代码": "P260; P270; P301+P312; P314"
        },
        "section9": {
            "沸点(°C)": "197.3 °C",
            "熔点(°C)": "-12.9 °C",
            "密度(g/cm³)": "1.113 g/cm³",
            "闪点(°C)": "111 °C",
            "自燃温度(°C)": "无可用数据",
            "蒸气压(kPa)": "无可用数据"
        },
        "section11": {
            "毒性信息": "急性经口LD50: 4700 mg/kg\n急性毒性: Acute Tox. 4\n危险声明: H302"
        }
    },
    "ingredient_data": [...]
}
```

## 进度回调

支持进度回调函数：

```python
def progress_callback(current: int, total: int, identifier: str):
    print(f"处理进度: {current}/{total} - {identifier}")

result = process_ingredients_table(ingredients, progress_callback=progress_callback)
```

## 错误处理

所有数据源调用都支持：
- ✅ 超时保护（自动跳过超时的数据源）
- ✅ 重试机制（retry=1）
- ✅ 自动降级（失败时自动尝试下一个数据源）
- ✅ 错误记录（记录失败原因）

## 注意事项

1. **ECHA CLP 强制调用**：所有 CAS 号都会强制调用 ECHA CLP API，可能需要较长时间
2. **速率限制**：每次调用后会有 0.3 秒的延迟，避免 API 限流
3. **网络连接**：需要网络连接才能调用外部 API
4. **数据优先级**：ECHA CLP 数据具有最终裁决权，会覆盖其他来源的 GHS 分类

## 集成到 GUI

在 GUI 中集成时，可以在成分表的"删除"按钮前添加一列显示危险状态：

```python
# 在 GUI 中调用
updated_table = add_hazard_column_to_table(ingredients_table)

# 在表格中显示
for row in updated_table:
    hazard_status = row.get("hazard_status", "未知")
    # 显示在表格中，例如：
    # - "危险化学品"（红色）
    # - "非危化学品"（绿色）
```

## 法规支持

支持以下法规体系：

- ✅ UN GHS (Rev.7+)
- ✅ EU CLP (EC 1272/2008)
- ✅ OSHA HazCom 2012
- ✅ 中国 GB/T 16483 / GB 30000

所有判定基于"一次判定，多法规映射"的架构，确保一致性。
