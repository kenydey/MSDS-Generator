# Word MSDS 解析集成说明

## 核心特性

1. **格式全面支持**：支持 `.docx`、`.doc` 格式，处理文本、表格、图片。
2. **智能章节识别**：自动识别 MSDS 的 16 个标准章节（中英文）。
3. **字段精准提取**：基于正则和多模式匹配提取字段（产品名称、CAS、成分、理化、GHS 等）。
4. **化学实体识别**：准确提取化学成分、CAS 号、浓度。
5. **GHS 信息解析**：自动提取危险象形图、H/P 语句（H225、P210 等）。
6. **多引擎提取**：按序尝试 python-docx → docx2txt → mammoth → pypandoc → antiword（.doc）。
7. **表格处理**：自动识别并提取 Word 表格中的成分信息。

## 技术实现

### 1. Word MSDS 适配器 (`src/word_msds_adapter.py`)

- `extract_word_text(path)`：多引擎 Word 文本提取，返回 `(text, table_count, engine, metadata)`。
  - **.docx**：python-docx → docx2txt → mammoth → pypandoc
  - **.doc**：antiword → pypandoc → LibreOffice（通过 doc_parser）
- `parse_word_msds(path)`：多引擎提取后，调用 `MSDSParser.parse_text`，返回 `MSDSParseResult`。

### 2. Word 解析器增强 (`src/parsers/doc_parser.py`)

- 解析 Word 时优先使用 `word_msds_adapter.extract_word_text`（多引擎）。
- 若无适配器则回退到 python-docx（.docx）或 LibreOffice（.doc）。
- 返回结果包含表格数量、使用的引擎等元信息。

### 3. MSDS 解析器集成 (`src/msds_parser.py`)

- `parse_msds_file`：对 **Word** 文件（.doc, .docx）走 `parse_word_msds`（多引擎 + 结构化解析）。
- 其余格式（JSON/TXT）走 `parse_file` + `MSDSParser.parse_text`。

### 4. 依赖

- **必需**：python-docx（已有）。
- **可选**：
  - **.docx**：docx2txt、mammoth、pypandoc（见 `requirements.txt`、`dependency_manager.OPTIONAL_PACKAGES`）。
  - **.doc**：antiword（需系统安装，Linux/Unix）、pypandoc（需 pandoc）、LibreOffice（需系统安装）。

## 使用说明

- **从 Word 导入**：文件管理 → 「从Word文件导入」 → 选择 MSDS/SDS Word 文档 → 解析预览 → 「应用到表单」。
- Word 解析自动使用多引擎提取；解析结果含 16 部分、成分、GHS 等，并填入对应表单字段。

## 与 MSDS 生成程序集成

- 「从 Word 导入」使用 `parse_msds_file`，Word 分支调用 `parse_word_msds`。
- 解析结果 `MSDSParseResult` 与现有 `_apply_msds_data`、`_display_msds_result` 兼容，无需改动 GUI 逻辑。

## 引擎优先级说明

### .docx 文件
1. **python-docx**（默认）：最可靠，支持表格提取，段落与表格分别处理。
2. **docx2txt**：快速，保留格式，适合简单文档。
3. **mammoth**：保留格式，HTML 转换，适合复杂格式。
4. **pypandoc**：需安装 pandoc，支持多种格式转换。

### .doc 文件（旧格式）
1. **antiword**：Linux/Unix 工具，需系统安装。
2. **pypandoc**：需安装 pandoc。
3. **LibreOffice**：需系统安装 LibreOffice，通过无界面转换。

## 数据提取能力

- **文本提取**：段落、表格单元格、标题等。
- **表格识别**：自动识别成分表格，提取 CAS 号、浓度、中英文名称。
- **章节识别**：16 个 GHS 标准章节（中英文标题模式）。
- **GHS 信息**：H 代码、P 代码、GHS 象形图自动提取。
