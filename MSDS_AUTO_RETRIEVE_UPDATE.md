# MSDS 自动检索功能更新说明

## 更新概述

已更新 MSDS 自动检索功能，实现了以下改进：

1. **集成 PubChem-MCP-Server**：作为主数据源，直接调用 PubChem REST API
2. **调整数据源优先级**：PubChem-MCP-Server → ChemInformant → PubChemPy → chemicals
3. **实现法规级 MSDS 判定引擎**：支持混合物分类、H/P 语句、Signal Word 判定
4. **增强字段支持**：新增毒理学摘要和安全操作建议字段

## 数据源调用优先级

对每个化学品成分，按以下顺序获取数据：

1. **首选：PubChem-MCP-Server**（主数据源）
   - 超时设置：10秒
   - 获取字段：分子式、分子量、GHS分类、H代码、P代码、沸点、熔点、密度、毒理学摘要、安全操作建议

2. **次选：ChemInformant**（补充）
   - 超时设置：5秒
   - 补齐缺失字段：分子量、沸点、密度等

3. **三选：PubChemPy**（补齐缺失字段）
   - 超时设置：5秒
   - 当 PubChem-MCP 和 ChemInformant 都缺少关键字段时调用

4. **兜底：chemicals库**（仅当有CAS且缺沸点/熔点时）
   - 仅用于补充沸点和熔点数据

5. **强制：ECHA CLP**（所有CAS都必须调用）
   - 超时设置：15秒
   - 获取 GHS 分类、H 代码、P 代码
   - ECHA CLP 数据覆盖其他所有来源的 GHS 分类

## 核心字段映射

每个化学品获取以下核心字段，用于填充 MSDS 的 Section 1/2/9/11：

- **Section 1**：安全操作建议
- **Section 2**：GHS分类、H代码（危险声明）、P代码（防范声明）
- **Section 9**：沸点、熔点、密度、闪点、自燃温度、蒸气压
- **Section 11**：毒理学摘要、急性经口LD50、急性吸入LC50

## 法规级 MSDS 判定引擎

### 功能说明

实现了"法规级 MSDS / SDS 自动判定引擎"，支持以下法规体系：

- UN GHS (Rev.7+)
- EU CLP (EC 1272/2008)
- OSHA HazCom 2012
- 中国 GB/T 16483 / GB 30000

### 核心设计原则

1. **一次判定，多法规映射**
   - classification 只算一次（UN GHS 逻辑）
   - CLP / OSHA / GB/T 16483 只做"表达层差异"

2. **判定顺序**（不可颠倒）
   - 成分分类 → 混合物分类
   - 分类 → H 语句
   - H 语句 → Signal Word
   - H → P（核心 P，非堆砌）

3. **混合物判定规则**
   - 使用 GHS 加合法（Additivity）
   - 适用 cut-off / concentration limit
   - 优先采用 GHS 表 3.x / 4.x

4. **H 语句处理**
   - 去重
   - 按危害类别分组（健康 / 理化 / 环境）
   - 保留最高严重等级

5. **Signal Word 判定**
   - Danger > Warning
   - 只出现一个
   - 由最高级别危害决定

6. **P 语句规则**
   - P 语句允许多选
   - 不允许堆砌
   - 每一类危害只选"审计可接受的核心 P 语句"

### 使用方法

```python
from src.ghs_regulation_engine import classify_mixture_msds

# 输入成分表
components = [
    {
        "name_cn": "硝酸镍",
        "name_en": "Nickel nitrate",
        "cas": "13138-45-9",
        "mass_percent": 5.2,
        "ghs_classification": {
            "Acute Tox. 4 (Oral)": True,
            "Skin Sens. 1": True,
            "Carc. 2": True,
            "Aquatic Chronic 3": True
        },
        "h_statements": ["H302", "H317", "H351", "H412"]
    },
    # ... 更多成分
]

# 执行判定
result = classify_mixture_msds(components)

# 输出结构
print(result["classification"])  # {"health": [...], "environment": [...]}
print(result["signal_word"])     # "Warning" 或 "Danger"
print(result["h_statements"])    # {"GHS": [...], "CLP": [...], "OSHA": [...], "GB": [...]}
print(result["p_statements"])     # {"core": [...], "by_hazard": {...}}
```

## 错误处理与降级

- 每个数据源都有超时设置（MCP: 10s，其他: 5s）
- 自动跳过不可用的数据源
- 记录失败原因供调试

## 数据合并策略

- **分子量、沸点等数值字段**：取最高优先级非空值
- **文本描述字段**：合并去重，用分号分隔
- **GHS分类**：ECHA CLP 数据覆盖其他所有来源

## 文件变更

### 新增文件

1. `src/pubchem_mcp_client.py` - PubChem-MCP-Server 集成模块
2. `src/ghs_regulation_engine.py` - 法规级 MSDS 判定引擎

### 更新文件

1. `src/msds_auto_retrieve.py` - 调整数据源优先级，集成 PubChem-MCP-Server
2. `src/auto_fill.py` - 更新以使用新的检索模块

## 依赖要求

无需新增依赖，所有功能使用标准库和现有依赖实现。

## 使用示例

```python
from src.msds_auto_retrieve import retrieve_for_msds

# 检索单个化学品
result = retrieve_for_msds("13138-45-9")  # CAS号
# 或
result = retrieve_for_msds("Nickel nitrate")  # 化学名称

# 获取各 Section 数据
section1 = result["section1"]  # 安全操作建议
section2 = result["section2"]  # GHS分类、H代码、P代码
section9 = result["section9"]  # 物化性质
section11 = result["section11"]  # 毒理学信息

# 获取原始数据
raw_data = result["raw"]
print(raw_data["molecular_formula"])  # 分子式
print(raw_data["molecular_weight"])   # 分子量
print(raw_data["safety_summary"])     # 安全操作建议
print(raw_data["toxicology_summary"])  # 毒理学摘要
```

## 注意事项

1. PubChem-MCP-Server 需要网络连接
2. ECHA CLP API 对所有 CAS 强制调用，可能需要较长时间
3. 建议在生产环境中实现缓存机制以提高性能
4. 所有数据源都有超时保护，避免长时间等待
