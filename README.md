# MSDS 表单生成工具 - Python GUI 版本

完整的 MSDS（化学品安全数据表）表单生成工具，包含文件上传解析、表单编辑和 Word 导出功能。

## 主要功能

- ✅ **16 部分完整表单**：涵盖 MSDS 所有标准部分
- ✅ **文件上传解析**：支持 Word、PDF、JSON、TXT 智能解析
- ✅ **Word 导出**：带页眉（文件名+Logo）和页脚（页码）的专业格式
- ✅ **PDF 导出（GHS 标准）**：从成分表自动生成符合 GHS 标准的 MSDS PDF
- ✅ **成分表管理**：添加/编辑成分信息（中文名、英文名、CAS号、含量）
- ✅ **自动数据检索**：使用 chemicals + PubChemPy 获取物化性质
- ✅ **GHS 危险性分类**：按 GB 30000 系列对混合物进行统一分类，区分实测、推定和待确认结论
- ✅ **混合物物理危险性**：支持闪点/初沸点、易燃气体/固体、气溶胶、爆炸物、氧化性、自反应、自热、遇水反应、金属腐蚀、加压气体等混合物试验数据；缺少试验数据时保留待确认项
- ✅ **运输合规信息**：GB 12268-2025 全量品名表（2861 行）+ GB 6944-2025 分类/包装类别，输出 UN、PSN、Class、PG、特殊规定、有限/例外数量
- ✅ **第 8/11/12 部分**：GBZ 2.1/EH40 多来源 OEL（不混算混合物限值）、急性毒理加和、实测生态终点与分类推导结果
- ✅ **审核签核**：自动检索结果带评估警告、暂定项和来源限制；导出前要求人工确认并绑定表单/评估指纹
- ✅ **数据管理**：保存/加载 JSON 格式数据
- ✅ **Logo 管理**：自定义页眉 Logo
- ✅ **独立 GUI 界面**：基于 PySide6 的桌面应用程序（`gui_pyside6/`）
- ✅ **通用产品编码**：公司级产品类别配置、自动型号编码、变体后缀、产品 ID 按公司隔离
- ✅ **备份与还原**：数据库、配置文件、API Key 分类备份，支持 ZIP 密码保护与一键还原

## 产品编码与公司类别配置

产品编号由“公司 + 产品类别”配置驱动，代码中不内置任何公司或业务类别。

1. 打开「数据库 → 公司配置数据库」或「配置管理 → 产品类别设置」。
2. 为每家公司维护类别：产品类别、中文名称、英文名称、产品编号（型号前缀）、识别码、型号位数（3/4/5 位）。
3. 在「成分表」中选择公司、产品类别后，系统会自动匹配编号前缀和中英文名，并分配下一个可用型号。
4. 需要小改动/稀释版本时，在“已有型号”中选择型号核并添加版本后缀（如 `/1`、`A`、`E1`），仍保持 3/4/5 位型号规则。
5. 产品 ID 唯一性为 `(公司, 产品ID)`，不同公司可以使用相同编号；产品档案、MSDS/TDS/配方/标签的查询都按公司隔离。

迁移已有产品档案：

```bash
python scripts/migrate_product_categories.py --dry-run   # 预览
python scripts/migrate_product_categories.py --apply     # 写入配置（自动备份）
```

## 备份与还原

通过「工具 → 备份还原」打开：

- **数据库**：MSDS/TDS/配方/标签/产品档案/公司配置/公司产品类别、基础化学数据库、标签图片、附件。
- **配置文件**：关键词映射、GHS 映射、默认模板、导出模板、GHS 标签模板、用户默认表单。
- **API 设置**：按 `.env` 中的 Key 逐项备份/还原，还原时按 Key 合并。
- **审计与缓存**：操作日志、导入日志、迁移清单、检索缓存，默认不勾选。

备份为标准 ZIP，可选密码保护（需 `pip install pyzipper`）。密码保护使用 AES ZIP，部分系统资源管理器不能直接打开，但可在本工具内还原。还原前会自动生成安全备份，目录默认合并覆盖，可勾选清理多余文件。API Key 在备份文件中为明文，请妥善保管。


## 安装与打包

开发环境运行：

```bash
pip install -r requirements.txt
python run_msds_pyside6.py
```

### 在线版（Ubuntu VPS / Docker）

项目新增了面向 VPS 的浏览器 Web 版（FastAPI），默认对外端口 **18443/tcp**，不占用 22/80/443/Odoo/sing-box 等已有端口。Windows 桌面版仍可继续使用，两者共享 `src/` 核心计算和导出规则。

```bash
cd /opt/msds
cp deploy/.env.example deploy/.env
# 编辑 deploy/.env 设置管理员密码
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

浏览器访问 `http://<服务器IP>:18443/`。在线版当前已实现：登录与角色、公司/产品/配方/理化性质、自动检索评估、16 部分自动填写、运输分类、OEL、审核签核、Word/PDF 导出和用户管理。详细部署、HTTPS、数据备份和功能范围见 [deploy/README.md](deploy/README.md)。

Windows 安装程序构建：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

- 应用目录：`dist/MSDSGenerator/`
- 安装程序：`packaging/output/MSDS_Generator_Setup_1.0.0.exe`
- 图标源文件：`assets/icons/msds_icon.svg`
- 打包细节见 [packaging/README.md](packaging/README.md)

安装包不包含 `.env`、公司业务数据库、产品档案、配方、标签图片和用户模板；这些数据请通过「工具 → 备份还原」迁移。

## 支持格式

| 格式 | 扩展名 | 说明 |
|------|--------|------|
| Word | `.doc`, `.docx` | 智能识别关键词并填入对应字段；`.doc` 需本机安装 LibreOffice |
| PDF | `.pdf` | 提取文本内容进行解析 |
| JSON | `.json` | 直接加载为表单数据 |
| 文本 | `.txt` | 解析纯文本内容 |

## 安装

```bash
pip install -r requirements.txt
```

## 快速开始

### 1. 运行 GUI 应用程序

```bash
python run_msds.py
# 或
python run_msds_pyside6.py
```

这将启动 PySide6 桌面应用程序，包含：
- 单页垂直滚动 + 右侧快速导航
- 16 个部分的 MSDS 表单编辑
- 工具栏：成分表、导出 Word/PDF、GHS 标签设计器、TDS 生成器、文件管理、数据库等
- 菜单栏：文件、导出、工具

### 2. 使用文件管理功能

1. 点击工具栏的"文件管理"按钮
2. 选择要解析的文件（支持 .doc/.docx/.pdf/.json/.txt）
3. 查看解析结果
4. 点击"应用到表单"将数据填充到表单

### 4. 成分表管理与 PDF 导出（GHS 标准）

1. 点击工具栏的"成分表"按钮
2. 在弹出的窗口中添加成分信息：
   - 中文名称（可选）
   - 英文名称（可选）
   - CAS号（必填，用于数据检索）
   - 含量比例（可选）
3. 点击"添加"保存成分
4. 点击"导出 PDF"按钮
5. 系统将：
   - 自动从 chemicals 和 PubChem 检索物化性质
   - 根据 GHS 标准自动判定危险性分类
   - 生成包含 H/P 声明的标准 MSDS PDF

**PDF 生成特性：**
- 自动检索沸点、熔点、闪点、密度、分子量
- 以统一 `MixtureAssessment` 生成第 2/11/12/14 部分，不再把多个旧引擎结果拼接
- 仅当提供混合物实测闪点/初沸点时自动给出易燃液体类别；缺初沸点等关键数据时保留“暂定/待确认”
- 物理危害必须有混合物试验或架桥数据，不从成分分类并集推断
- 采用 GB 30000 系列、GB 15258、GB/T 16483、GB/T 17519 的本地中文 H/P 文本
- 运输信息以 GB 12268-2025 全量品名表和 GB 6944-2025 为基础；IMDG 2024 Amendment 42-24 已接入完整海运 DGL（清洗后 2857 行）；JT/T 617.3-2018 道路表已清洗（2901 行，状态 complete）；IATA 完整表仍缺
- 完整 16 部分 MSDS 结构

### 5. 导出 Word 文档

1. 填写完表单数据
2. 点击"导出 Word"按钮
3. 选择保存位置
4. 生成的 Word 文档将自动包含：
   - 页眉：文件名（左侧）+ Logo（右侧，可选）
   - 页脚：第 X 页 / 共 Y 页

## 详细用法

### 1. 解析上传文件（Python API）

```python
from pathlib import Path
from src.file_manager import parse_uploaded_file, is_supported

path = Path("示例.pdf")
if not is_supported(path):
    print("不支持该格式")
else:
    result = parse_uploaded_file(path)
    # result["success"], result["message"], result["form_data"], result["raw_text"], result["meta"]
    for k, v in result["form_data"].items():
        print(k, "->", v)
```

### 2. 命令行

```bash
python cli_parse.py 示例.docx
python cli_parse.py 示例.pdf --raw    # 同时输出原始文本
python cli_parse.py 示例.json --keyword-map 我的映射.json
```

### 3. Web 上传 API（可选）

安装 `fastapi uvicorn python-multipart` 后：

```bash
python api_upload.py
# 或: uvicorn api_upload:app --host 0.0.0.0 --port 8000
```

- `GET /`：支持格式说明
- `POST /upload`：表单字段 `file` 上传，返回 `{ success, message, form_data, raw_text, meta }`

### 5. 导出 Word 文档（带页眉页脚）

```python
from pathlib import Path
from src.export_utils import export_form_data_to_word, export_text_to_word

# 导出表单数据
form_data = {
    "product_name": "乙醇",
    "cas_number": "64-17-5",
    "molecular_formula": "C2H6O",
}

export_form_data_to_word(
    form_data,
    Path("输出.docx"),
    file_name="MSDS_乙醇",           # 页眉显示的文件名
    logo_path="logo.png",            # 可选：页眉右侧 logo
    title="化学品安全数据表",        # 文档标题
)

# 导出文本内容
export_text_to_word(
    "产品名称：乙醇\nCAS号：64-17-5",
    Path("输出.docx"),
    file_name="产品说明",
)
```

**页眉页脚特性：**
- **页眉**：左侧显示文件名，右侧可显示 logo（通过 `logo_path` 参数）
- **页脚**：自动显示 "第 X 页 / 共 Y 页"，每页自动更新

运行示例：
```bash
python example_export.py
```

### 6. 自定义关键词映射

编辑项目根目录 `keyword_map.json`，可增删「关键词 → 表单字段」映射，例如：

```json
{
  "mappings": [
    { "keywords": ["产品名称", "化学品名"], "field": "product_name" },
    { "keywords": ["CAS号", "CAS"], "field": "cas_number" }
  ]
}
```

解析 Word / PDF / TXT 时，会按行匹配 `关键词：值` 或 `关键词 值`，将值填入对应 `field`。

## 项目结构

```
├── requirements.txt
├── keyword_map.json      # 关键词→字段映射
├── run_msds.py           # 启动脚本（PySide6）
├── run_msds_pyside6.py   # PySide6 启动实现
├── gui_pyside6/          # PySide6 GUI（主窗口、对话框、TDS、标签设计器）
├── cli_parse.py          # 命令行入口
├── api_upload.py         # 可选 Web 上传 API
├── example_export.py     # Word 导出示例
├── README.md
└── src/
    ├── file_manager.py      # 上传解析调度
    ├── keyword_extractor.py
    ├── word_exporter.py     # Word 导出（页眉页脚）
    ├── export_utils.py      # 导出便捷函数
    ├── ingredient_manager.py # 成分表管理 ⭐
    ├── chemical_data.py     # 化学数据检索 ⭐
    ├── ghs_classifier.py    # GHS 危险性分类 ⭐
    ├── pdf_generator.py     # PDF 生成（Jinja2+WeasyPrint）⭐
    └── parsers/
        ├── base.py
        ├── doc_parser.py    # Word .doc / .docx
        ├── pdf_parser.py    # PDF
        ├── json_parser.py   # JSON
        └── txt_parser.py    # TXT
```

## .doc 格式说明

`.doc` 为旧版 Word 格式，本模块通过 **LibreOffice** 无界面转换实现解析。请安装 LibreOffice 并将 `soffice` 加入 PATH，或安装在常见路径（如 `C:\Program Files\LibreOffice\program\soffice.exe`）。仅使用 `.docx` 时无需 LibreOffice。

## 许可

仅供内部使用。


## 分类、运输与审核说明

- **混合物试验数据**：工具栏/工具菜单的“混合物试验数据”可录入闪点、初沸点、易燃气体/固体、气溶胶、爆炸物、氧化性、自反应、有机过氧化物、自燃、自热、遇水反应、金属腐蚀、加压气体，以及混合物急性毒理（LD50/LC50）、皮肤/眼试验类别、STOT/致敏/CMR/吸入危害、水生急慢性实测终点、数据来源/方法/日期/报告编号/实验室/附件路径；数据随产品保存并进入自动检索、审核和证据链。`src/classification/engine.py` 的 `_assess_physical()` 只接受这些混合物试验/实测数据，没有数据时不会根据成分 H 代码自动生成混合物物理分类，而是写入 `unresolved`/审核报告；混合物实测毒理/生态端点优先于成分加和。
- **运输数据**：`chemical_database/gb12268_2025.json` 保留每个 UN 的 `rows` 变体（包装类别、浓度、形态），`get_entries()`/`select_entry()` 不再按 UN 去重丢弃变体，并按 PG、名称和物态消歧。`GB 6944-2025` 的完整优先级表以 `precedence.table_html` 和结构化 `precedence.matrix` 保留，3/8、3/6.1、6.1/8 组合由 `src/gb6944_precedence.py` 查表判定。自动检索可切换道路/铁路/海运/空运；IMDG Code 2024 Amendment 42-24 完整海运 DGL 已接入（清洗后 2857 行），JT/T 617.3-2018 道路表已清洗（2901 行，状态 complete），空运 IATA 完整表仍缺，界面会明确提示“尚未完整收录”；海运/道路完整时不再因缺表标记暂定。混合物试验数据可进一步给出 Class 2/4.1/4.2/4.3/5.1 候选（均标 provisional，需按现行运输规则核对）。
- **SDS一致性检查**：工具菜单“SDS一致性检查”和导出校验会检查第 2/3/8/11/12/14 部分与统一评估快照之间的一致性；H/P、信号词、成分 CAS、OEL、UN/PG 等冲突会阻止或提示导出。
- **审核中心 / 版本差异**：产品 → 审核工作流 → “审核中心 / 版本差异…”可查看产品版本、签核状态、历史版本差异，并在审核中心执行提交、批准、退回、废止状态流转。
- **外部运输规则表**：授权后的 IATA/IMDG/JT/T 617 规则可放入 `chemical_database/transport_modes/<mode>.json`，由 `src/transport_modal_data.py` 加载；缺少授权文件时明确标记未收录，不伪造完整规则。
- **暴露控制**：第 8 部分根据统一评估中的腐蚀、易燃、粉尘、吸入毒性、致敏等危害生成工程控制、呼吸/眼睛/手/身体防护建议。
- **DNEL/PNEC**：自动检索窗口提供 DNEL/PNEC 暴露数据表；当前本地库无完整数据时保持为空，不伪造限值。
- **公开 OEL 补充**：内置 `chemical_database/oel_crosswalk_2026.json`（SmartQHSE, DOI 10.5281/zenodo.20446747, CC BY 4.0）；同时接入用户提供的 `oel_supplied_2026.json`、ACGIH 2024 TLV、DGUV DNEL、JT/T 617.3-2018 道路品名表、IATA 66 版增编与 UN 2013 危险货物一览表。具体来源、范围和限制见 `docs/data-sources.md`。
- **审核签核**：自动检索窗口的“审核与签核”区会列出阻塞项、警告和提示。确认后，导出校验会校验评估指纹和表单指纹；评估或表单发生变化时旧签核自动失效。评估快照与签核记录随产品写入数据库，重开程序可恢复；批量导出遇到审核/签核错误时禁止绕过。
- **敏感/暂定结论**：`estimated`、`provisional`、`unresolved` 以及 M 因子缺失等不会静默变成确认结论，而是进入审核报告。
- **OSHA/NIOSH 自动同步**：`scripts/update_osha_oel.py`（或 `src/osha_oel_sync.py`）抓取 OSHA Annotated PEL Tables Z-1/Z-2/Z-3，清洗后写入 SQLite（默认 `chemical_database/oel_osha_annotated.sqlite3`），并提供 `--postgres-url` PostgreSQL 切换；工具菜单“更新 OSHA/NIOSH OEL 数据…”可调用同一流程。
- **PNEC 与 DNEL**：内置 NORMAN Lowest PNEC（`pnec_norman_2026.json`）与 DGUV 吸入 DNEL；经口/经皮 DNEL 通过 `dnel_extra_2026.json` 扩展。
- **统一规则引擎**：`transport_classification/rule_engine.py` 执行 ADR 2.2 规则表达式，候选保留规则/证据/状态。
- **UN Manual Class 1**：`un_manual_class1.json` 提供 53 个试验类型/判据索引。
- **ADR 6.2 病原体**：`adr_infectious.py` 提供 Category A 指示性清单查询。
- **ADR 规则**：`adr_precedence.py` 提供 2.1.3.10 矩阵；`adr_criteria.py` 提供 2.2 类别阈值。
- **运输规则引擎**：`src/transport_classification/` 统一生成分类候选，保留候选状态、规则来源和 N.O.S. 回填。
- **ADR 查询**：`src/adr_service.py` 提供严格 ADR 查询；第 14 部分和自动检索界面显示 ADR 信息。
- **UN/ADR 表**：`un_dgl_source.json` 与 `adr_table_a_2025.json` 已从原始 PDF 重新解析；早期错位 JSON 不再使用。
- **ECHA DNEL**：`scripts/fetch_echa_dnel.py` 抓取 ECHA CHEM 公开注册卷宗的吸入/经口/经皮 DNEL；`dnel_echa_2026.json` 已接入第 11 部分。
- **JT/T 617 规则表**：`jtt617_rules_2018.json` 提取 617.2/4/5/7 的分类、包装、危险识别号与隧道限制规则。
- **ADR 特殊规定**：`adr_2025_special_provisions.json` 保存 Chapter 3.3 的 369 条原文，Table A 使用的 331 个编号均有原文；`src/adr_special_provisions.py` 提供查询、条件性提示和 ADR 输出接入。
- **P6 回归/审计**：`tests/golden/transport_golden.json` 固定 17 个运输 golden 案例；`python scripts/run_p6_regression.py` 运行关键回归，`src/transport_audit.py` 生成运输记录和审计指纹。
- **SDS 数据输出**：第 8 部分 OEL、第 11 部分 DNEL、第 12 部分 PNEC 已接入生成；评估快照会保留 exposure_rows。
- **数据治理**：`dataset_manifest.json` 记录数据集校验和、行数和来源；工具菜单提供“数据版本检查”“运输数据缺口报告”。
- **数据质量**：工具菜单“数据质量检查”或 `src.data_quality` 可检查 GB 12268 行数/UN 数/同 PG 变体、GB 6944 优先级矩阵、H/P 覆盖和 OEL 数据表。

## 测试

```bash
python -m pytest tests -q
```

测试覆盖统一分类、GB H/P 文本、GB 12268 变体与运输查表、物理试验输入、气体 ppmV、审核指纹和导出签核门禁。


## 配方表工作区布局

- 主工具栏/工具菜单中的“混合物试验数据”独立入口已移除，功能并入“成分表管理”（配方表）窗口。
- 配方表窗口改为左右两栏：
  - 左栏：公司配置、产品标识、版本信息、添加成分、成分列表、生产工艺等，可独立滚动；
  - 右栏上半：理化性质（第九部分），独立滚动，单列字段排布；
  - 右栏下半：混合物试验数据（物理/毒理/生态），独立滚动。
- 混合物试验数据随配方记录保存到 `混合物试验数据` 字段；保存配方、关闭弹窗或加载配方版本时同步回当前产品数据，并触发审核/评估快照失效。
- 默认窗口大小 1480×960，打开后按左栏约 900px、右栏约 550px 分配；理化性质改为单列纵向排布，避免默认打开时左右栏重叠或裁切。
