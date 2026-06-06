# JSON MSDS 解析集成说明

## 核心特性

1. **多格式 JSON 支持**：支持嵌套 JSON、扁平 JSON、数组结构、键值对结构。
2. **智能字段映射**：自动识别 JSON 结构与 MSDS 字段的对应关系（精确匹配 + 模糊匹配）。
3. **模式自适应**：支持不同供应商/标准的 JSON 格式。
4. **数据标准化**：统一不同来源的数据格式（CAS 号、浓度、单位等）。
5. **化学实体处理**：自动提取和标准化化学品数据（成分、CAS 号、浓度）。
6. **GHS 信息解析**：提取并标准化 GHS 分类信息（H/P 代码、象形图）。
7. **模板自动填充**：将 JSON 数据映射到 MSDS 16 部分并自动填充。
8. **数据质量验证**：验证 JSON 数据的完整性和准确性。

## 技术实现

### 1. JSON MSDS 适配器 (`src/json_msds_adapter.py`)

- `flatten_json(data)`：将嵌套 JSON 扁平化为键值对，支持字典和列表嵌套。
- `map_json_to_msds_sections(data)`：智能映射 JSON 数据到 MSDS 16 部分。
  - **精确匹配**：直接匹配 `FIELD_MAPPING` 中的键名。
  - **模糊匹配**：键名包含关键词时自动匹配。
- `extract_ingredients_from_json(data)`：从 JSON 中提取成分信息（支持多种键名变体）。
- `normalize_cas_number(cas)`：标准化 CAS 号格式（`XXXXX-XX-X`）。
- `normalize_concentration(conc)`：标准化浓度值（统一为百分比格式）。
- `parse_json_msds(path)`：解析 JSON MSDS 文档，返回 `MSDSParseResult`。

### 2. JSON 解析器增强 (`src/parsers/json_parser.py`)

- 解析 JSON 时优先使用 `json_msds_adapter.map_json_to_msds_sections`（智能映射）。
- 若无适配器则回退到基础扁平化解析。
- 返回结果包含映射后的字段和原始 JSON 数据。

### 3. MSDS 解析器集成 (`src/msds_parser.py`)

- `parse_msds_file`：对 **JSON** 文件走 `parse_json_msds`（智能字段映射 + 结构化解析）。
- 其余格式（TXT）走 `parse_file` + `MSDSParser.parse_text`。

### 4. 字段映射表 (`FIELD_MAPPING`)

- **第一部分**：product_name, chemical_name, company, address, phone, email, cas_number
- **第二部分**：ghs_classification, signal_word, hazard_statements, h_codes, p_codes, pictograms
- **第三部分**：ingredients, components, composition, chemical_type
- **第九部分**：density, boiling_point, melting_point, flash_point, molecular_weight, molecular_formula
- **第十一部分**：ld50_oral, lc50_inhalation, acute_toxicity
- **第十四部分**：un_number, packing_group, transport_class

### 5. 依赖

- **必需**：`json`（Python 标准库，已有）。
- **可选**：jsonpath-ng、jmespath、pyyaml、cerberus、pydantic（见 `requirements.txt`、`dependency_manager.OPTIONAL_PACKAGES`）。

## 使用说明

- **从 JSON 导入**：文件管理 → 「从JSON文件导入」 → 选择 MSDS/SDS JSON 文件 → 解析预览 → 「应用到表单」。
- JSON 解析自动进行智能字段映射；解析结果含 16 部分、成分、GHS 等，并填入对应表单字段。

## 与 MSDS 生成程序集成

- 「从 JSON 导入」使用 `parse_msds_file`，JSON 分支调用 `parse_json_msds`。
- 解析结果 `MSDSParseResult` 与现有 `_apply_msds_data`、`_display_msds_result` 兼容，无需改动 GUI 逻辑。

## JSON 格式示例

### 示例 1：扁平 JSON
```json
{
  "product_name": "示例化学品",
  "cas_number": "12345-67-8",
  "ghs_classification": "易燃液体 类别2",
  "density": "0.85",
  "boiling_point": "120"
}
```

### 示例 2：嵌套 JSON（含成分）
```json
{
  "product": {
    "name": "示例化学品",
    "cas": "12345-67-8"
  },
  "ingredients": [
    {
      "chinese_name": "成分A",
      "english_name": "Component A",
      "cas_number": "11111-11-1",
      "concentration": "50"
    }
  ],
  "ghs": {
    "classification": "易燃液体",
    "h_codes": "H225",
    "p_codes": "P210"
  }
}
```

### 示例 3：数组结构
```json
[
  {
    "section": 1,
    "field": "产品名称",
    "value": "示例化学品"
  },
  {
    "section": 2,
    "field": "GHS危险性类别",
    "value": "易燃液体 类别2"
  }
]
```

## 数据提取能力

- **字段映射**：自动识别 50+ 常见 JSON 键名并映射到 MSDS 字段。
- **成分提取**：支持 `ingredients`、`components`、`composition` 等多种键名。
- **CAS 标准化**：自动验证和格式化 CAS 号（`XXXXX-XX-X`）。
- **浓度标准化**：统一浓度格式为百分比（`XX%`）。
- **嵌套处理**：自动扁平化嵌套 JSON 结构。
- **数组支持**：处理成分列表、字段数组等多种数组结构。
