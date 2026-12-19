# 外部数据来源与导入说明

本文件记录可公开获取的外部数据、当前内置状态和需要授权的数据。

## 已内置

### GB 12268-2025 / GB 6944-2025

- 文件：`chemical_database/gb12268_2025.json`、`gb6944_2025.json`
- 用于危险货物品名表、包装类别、优先级表和运输基础判定。
- 现有数据来自标准文本的表格提取，不在此处重新分发原标准 PDF。

### OEL 公开交叉数据集

- 文件：`chemical_database/oel_crosswalk_2026.json`
- 来源：SmartQHSE Ltd, *Occupational Exposure Limits Crosswalk 2026 — OSHA PEL / NIOSH REL / ACGIH TLV / UK WEL / EU IOELV*
- DOI：`10.5281/zenodo.20446747`
- 许可：CC BY 4.0
- 内容：28 种常见工业物质的 OSHA PEL、NIOSH REL、ACGIH TLV、EH40 WEL、EU IOELV 共 117 行。
- 注意：该数据集仅作为补充来源，使用前应按现行权威标准核对；空白不代表没有限值。
- 代码入口：`src/oel_crosswalk.py`、`src/oel_service.py`。
- 数据质量检查：`src/data_quality.py` 的 `validate_oel_crosswalk()`。

## 已建立导入接口但未内置完整表

### IATA DGR / IMDG / JT/T 617

- 目录：`chemical_database/transport_modes/`
- 文件：`road.json`、`rail.json`、`sea.json`、`air.json`
- 加载器：`src/transport_modal_data.py`
- 每份文件应包含 `authority`、`version`、`effective_date`、`checksum` 和 `rows`。
- 没有授权文件时明确返回 `missing`；不得用非授权抓取数据伪造完整表。

### 完整 ACGIH / OSHA / NIOSH 数据

- 目前仅内置上述 28 种物质的公开交叉数据；
- 完整 OSHA/NIOSH 可基于美国政府公开数据继续导入；
- ACGIH TLV 为版权数据，需要授权来源；
- 新数据可按 `oel_crosswalk_2026.json` 的行结构扩展，或替换为独立数据文件。

### DNEL / PNEC

- 当前代码已支持解析 `dnel_rows` / `pnec_rows` 并显示来源；
- `chemical_database` 暂无完整 DNEL/PNEC 数据文件；
- 接入时应记录：CAS、终点、数值、单位、来源、适用介质/途径。

## 不应自动补齐的内容

- IATA DGR、IMDG、JT/T 617 的完整版权表；
- 无授权来源的 ACGIH TLV 全量数据；
- 任何无法追溯来源或未经核对的 OEL、DNEL/PNEC 数值。


## 用户本轮提供并已接入的数据

### OEL 对照表（OSHA / NIOSH / ACGIH / GBZ）

- 文件：`OEL_Comparison_ACGIH_OSHA_NIOSH_GBZ2.1.xlsx`、`OSHA_NIOSH_OEL_Tables.xlsx`
- 处理结果：`chemical_database/oel_supplied_2026.json`（397 行）
- 来源/类型/限值保留原始文本；包含 OSHA PEL、NIOSH REL、ACGIH TLV、GBZ 2.1-2019。
- 注意：表格中的数值为原始文本，使用前必须按现行标准核对。

### ACGIH 2024 TLV

- 来源：用户提供的 `ACGIH-2024-TLV-Book.pdf`
- MinerU 解析页：第 31-90 页（Adopted Values — Chemical Substances）
- 处理结果：`chemical_database/acgih_2024.json`（830 行，691 个 CAS）
- 仅包含 TWA/STEL/Ceiling 的已采纳化学物质值；未包含 Intended Changes、生物限值附录。
- 代码入口：`src/acgih_library.py`。

### DGUV DNEL 列表

- 来源：用户提供的 `dnel-substance-list.xlsx`（DNEL-list）
- 处理结果：`chemical_database/dnel_dguv_2026.json`（6032 行）
- 提取字段：Name、CAS、EC、DNEL inhalation local/systemic、TRGS900/MAK/EU 标记。
- 代码入口：`src/dnel_library.py`、`src/exposure_data.py`。
- 这是吸入 DNEL 列表，不是 PNEC 完整库。

### JT/T 617.3-2018 道路品名表（已清洗）

- 来源：用户提供的 JT/T 617.3-2018 扫描 PDF，MinerU 解析：440 页。
- 清洗脚本：`scripts/build_jtt617_road.py`
- 处理结果：
  - `chemical_database/jtt617_3_2018.json`（2901 行，2309 个 UN）
  - `chemical_database/transport_modes/road.json`（道路模式表，状态 `complete`）
  - `chemical_database/jtt617_road_crosswalk.json`（与 GB 12268-2025 的覆盖交叉校验）
- 清洗内容：
  - `class` 中 OCR 的中文数字 `三` 修正为 `3`；
  - `pg` 的 `1/2/3` 规范为 `I/II/III`；
  - `pg` 字段中的“禁运”“不受 JT/T 617…限制”分离为 `road_status` / `road_restriction`，不再当作包装类别；
  - 名称/字段空白清理；保留 `pg_raw` 便于审计；
  - 与 GB 12268-2025 按 UN 交叉：重叠 2308 个 UN，JT-only 1 个、GB-only 39 个（版本/体系差异，详见 crosswalk）。
- 字段：中文/英文名称、类别、分类代码、PG、道路状态、特殊规定、有限/例外数量、包装、罐体、运输类别、装卸/操作、危险性识别号等。
- 说明：`complete` 表示 JT/T 617.3-2018 表内已全量导入/清洗；与 GB 12268-2025 的版本差异仍应按 crosswalk 和现行法规核对。
- 规则辅助：`src/jtt617_rules.py` 还提供 `class1_compatibility_group()`（Class 1 配装组）和 `toxic_pg()`（JT/T 617.2 急性毒性包装类别阈值）。

### IATA DGR 66 版中文增编

- 来源：用户提供的 `IATA 危险品规则.pdf`
- 实际内容：28 页增编，不是完整 DGR 表；已解析其中第 18/19 页的增编条目。
- 处理结果：`chemical_database/transport_modes/air.json`，状态 `amendment`，11 行。
- 不能把它当作完整 IATA DGR；空运缺少的条目继续标记暂定。

### 联合国《第 3 部分危险货物一览表》

- 来源：用户提供的 2013 年中文危险货物一览表 PDF
- MinerU 解析：166 页
- 处理结果：`chemical_database/un_tdg_2013_zh.json`（2819 行）
- 仅作历史对照/候选检索，不作为现行版本；当前运输判定仍以 GB 12268-2025 / GB 6944-2025 为准。

### IMDG Code 2024 Amendment 42-24 DGL

- 权威来源：`IMDG_Code-amdt_42_24.pdf`（954 页，IMO Amendment 42-24 英文完整文本）。
- 中文/德文名称补充：`imdg_dgl_full18_final.json` / `.xlsx`（用户提供，JSON 与 XLSX 逐行一致）。
- 构建脚本：`scripts/build_imdg_2024.py`
- 清洗结果：
  - `chemical_database/imdg_dgl_2024.json`：2857 行，2346 个 UN，英文 DGL 字段以官方 PDF 表格为准；中文/德文名称在匹配后补充。
  - `chemical_database/transport_modes/sea.json`：运输引擎加载的完整海运表，状态 `complete`。
- 清洗处理：
  - 英文名称从 PDF 恢复空格；`UN 3082` 等异常名称已修正；
  - 中文名称末尾 `!` 清除；
  - 官方 PDF 中有但 JSON 没有的 13 行为 PDF-only，保留并标注中文缺失；
  - JSON 中无法匹配官方 PDF 的 4 行进入 `quarantine`（含空行 `1169` 与重复/错位 `1479`、`1481` 行），不进入运行表；
  - PDF 表格偶有空单元格时仅用 JSON 字段回退，不覆盖 PDF 的非空英文值。
- 质量结果：
  - 2857 行英文名称全部非空；
  - 2857 行均有中文名称：2822 行来自提供的 JSON，35 行缺失后用 GB 12268-2025 相同 UN/Class/PG 的中文名称补齐（`name_zh_source = "GB 12268-2025"`）；
  - JSON/XLSX 一致性：true。
- 数据限制：其中 35 行中文为 GB 12268-2025 交叉引用，不是 IMDG 官方中文版逐字翻译；`3488` 的 LaTeX 公式已转成可读的 `200 mL/m³`、`500 LC₅₀`。缺失的英文/中文不再存在；`stowage/properties` 已改用官方 PDF 英文表格值，不再使用旧 JSON 的德语字段。


## OSHA Annotated PEL Tables 自动同步脚本

- 脚本：`scripts/update_osha_oel.py`
- 核心模块：`src/osha_oel_sync.py`
- 数据源：
  - https://www.osha.gov/annotated-pels/table-z-1
  - https://www.osha.gov/annotated-pels/table-z-2
  - https://www.osha.gov/annotated-pels/table-z-3
- 默认输出：`chemical_database/oel_osha_annotated.sqlite3`
- 数据库表：
  - `osha_raw`：原始行 JSON、来源 URL、抓取时间
  - `oel_limits`：按来源拆分的 OSHA PEL / Cal/OSHA PEL / NIOSH REL 限值
  - `meta`：来源和抓取时间
- PostgreSQL 切换：
  ```bash
  python scripts/update_osha_oel.py --postgres-url "postgresql+psycopg2://user:password@host/db"
  ```
  需要 SQLAlchemy + psycopg2；SQLite 与 PostgreSQL 使用相同表结构。
- 工具菜单增加“更新 OSHA/NIOSH OEL 数据…”动作，调用同一同步函数。
- 注意：OSHA 页面的 ACGIH TLV 列是 ACGIH 链接/访问提示，不是数值；数值型 ACGIH TLV 使用单独的 `acgih_2024.json`。


## PNEC 与经口/经皮 DNEL

- PNEC：`chemical_database/pnec_norman_2026.json`，来自 NORMAN Ecotoxicology Database — Lowest PNECs（1317 行，包含淡水、海水、沉积物、鱼类、软体动物等）；为优先排序用途的 Lowest PNEC，使用前按权威 PNEC 核对。
- 代码入口：`src/pnec_library.py`。
- 经口/经皮 DNEL：`src/dnel_library.py` 已支持读取 `chemical_database/dnel_extra_2026.json` 的可选补充数据；当前用户提供的 DGUV 文件只有吸入 DNEL。
- 自动检索的 DNEL/PNEC 表现在会同时显示：
  - DGUV 吸入 DNEL（局部/系统）；
  - NORMAN PNEC（淡水/海水/沉积物/生物）；
  - 上游预取的 DNEL/PNEC（如有）。

## JT/T 617 分册解析覆盖

- `chemical_database/jtt617_sections_2018.json` 记录 JT/T 617.1 ~ 617.7 的 MinerU 解析表数量和文本块数量。
- 当前运行时主要使用 JT/T 617.3 的品名/运输要求；其余分册已解析为后续分类、包装、托运和运输条件规则的数据基础。
- `src/transport_gap_report.py` 生成 `chemical_database/transport_gap_report.json`，对比 GB 12268、JT/T 617.3、UN 2013 和各运输方式规则表覆盖。

## 数据版本、备份与审计

- 数据集清单位于 `chemical_database/dataset_manifest.json`。
- 清单记录每个数据集的路径、大小、SHA-256、行数、来源/版本等信息。
- `src/dataset_registry.py` 提供 `build_manifest()`、`verify_manifest()` 和 `summary_text()`。
- 备份清单已加入 OSHA SQLite、ACGIH、DNEL、PNEC、JT/T 617 和运输方式规则表。
- OSHA 同步成功后会刷新数据清单并写入审计日志。


## SDS 第 8/11/12 部分数据输出

- 第 8 部分：OEL 表输出 5 列（组分、CAS、限值、类型、备注）；来源、区域、标准版本、临界效应和抓取信息合并到备注，兼容现有 Word/PDF 5 列表格。
- 第 11 部分：新增 `DNEL` 字段，按组分/终点/数值单位/来源输出。
- 第 12 部分：新增 `PNEC` 字段，按组分/介质/数值单位/来源输出。
- `assessment_to_legacy()` 增加 `exposure_rows`，保存/恢复评估快照后可继续生成 DNEL/PNEC。
- `SECTION_FIELDS` 新增 DNEL/PNEC 可选字段，并列入推荐字段（不强制空项报错）。
- `sds_consistency` 增加一致性检查：评估有 DNEL/PNEC 但第 11/12 部分为空时提示。

## OEL 多来源差异与优先级

- `src/oel_conflicts.py` 提供同组分/同类型组的多来源数值差异提示，只提示不改值。
- `chemical_database/oel_source_priority.json` 可按地区配置来源优先级；选择区域时 OEL 会按该顺序排序。
- 工具菜单增加“OEL多来源差异检查”。
- 注意：不同国家/机构的定义不同，数值差异不能直接当作错误。

## 数据新鲜度与备份

- `dataset_registry.summary_text()` 会提示超过 180 天未更新的数据集。
- 备份清单已加入 OEL 来源优先级配置。
- OSHA 同步成功后刷新数据清单并写入审计日志。


## ECHA 经口/经皮 DNEL 抓取

- 脚本：`scripts/fetch_echa_dnel.py`
- 数据：`chemical_database/dnel_echa_2026.json`
- 来源：ECHA CHEM 公开注册卷宗（REACH registration dossiers）的 Toxicological information Summary (DN(M)ELs)
- 已抓取 30 个常见工业物质，得到 118 条 DNEL 行；其中：
  - 经口 24 条；
  - 经皮 35 条；
  - 吸入 59 条；
  - 覆盖工人/一般人群、长期/急性、系统/局部效应。
- 每条保留注册号、卷宗 ID、来源 URL、最后更新日期。
- 解析入口：`src/dnel_library.py`；经口/经皮 DNEL 会进入自动检索和第 11 部分。
- 9 个目标物质在公开卷宗中未解析到 DNEL 行（如二甲苯、乙苯、二氧化钛、炭黑等），不生成推断值。
- 使用前按 ECHA 当前数据核对；不要将本项目数据视为官方授权副本。

## JT/T 617.2/4/5/7 规则表

- 构建脚本：`scripts/build_jtt617_rules.py`
- 数据：`chemical_database/jtt617_rules_2018.json`
- 查询服务：`src/jtt617_rules.py`
- 已提取：
  - 617.2 第 1 类配装组、第 3 类包装类别、毒性包装类别、气体组别；
  - 617.4 包装指南（207 个代码）；
  - 617.5 危险性识别号（96 个）和标签表；
  - 617.7 隧道限制代码（12 个）和灭火器配置表。
- 运输结果新增：
  - JT617 包装指南说明；
  - JT617 危险性识别号含义；
  - JT617 隧道限制说明。
- 工具菜单新增“JT/T 617 规则表”。
- 规则表为查询与展示数据；正式分类/包装判定仍需结合 JT/T 617.1 及原文。


## UN DGL 与 ADR 2025 Table A 重新解析

上一轮提供的 `un_dgl_11cols.json` / `adr_table_a_13cols.json` 经检查存在列错位、名称与类别合并、字段截断等问题，因此未作为运输判定数据使用。

本轮改为从原始 PDF 重新解析：

- `03b_DGL.pdf` → `un_dgl_source.json`
  - 2262 行、2262 个 UN；
  - 11 列按原表结构拆分：UN、名称、类别/项别、次要危险性、包装类别、特殊规定、有限数量、包装规范、IBC、罐体、罐体特殊规定；
  - 源 PDF 元数据为 2004 年，条目至 UN 3468；使用前应确认版本。
- `adr-2025-dangerous-goods-road-english-vol-1.pdf` → `adr_table_a_2025.json`
  - 2939 行、2347 个 UN；
  - 左页 14 列 + 右页 9 列合并，保留同一 UN 的多个 PG/变体；
  - 版本：ADR 2025（2025-01-01 起适用）。
- 构建脚本：`scripts/build_dangerous_goods_tables.py`（PyMuPDF `find_tables`，不是 MinerU）。
- 数据质量检查已加入：UN DGL 源表、ADR Table A。
- 运输缺口报告已将两者与 GB 12268 做覆盖对照。


## ADR 2025 Table A 西班牙语官方表翻译

- 源文件：`tabla_a_adr_2025_boe.xls`（BOE España, ADR 2025）
- 翻译脚本：`scripts/translate_adr_table_a.py`
- 输出：
  - `chemical_database/adr_table_a_2025_trilingual.json`：2939 行，包含 `name_es` / `name_en` / `name_zh` 及全部代码字段；
  - `chemical_database/adr_table_a_2025_trilingual.xlsx`：英语、中文、三语名称对照三个 sheet。
- 英文名称：按行序与 ADR 2025 英文卷 I Table A 对齐；中文名称：按 UN 从 GB 12268-2025 取中文名，全部 2939 行均有中文名称。
- 西班牙语中的 `NO ESTA SOMETIDO AL ADR`、`TRANSPORTE PROHIBIDO` 等文字在英/中 sheet 中已翻译；编码、数量、罐体等代码字段保持原样。
- 早期 `adr_table_a_13cols.json` 列错位，不再作为数据源。
- ADR 已接入 `transport_modes/adr.json` 与运输方式“ADR（欧洲道路）”；transport_service 会在结果中输出 ADR 字段。
- 已增加 `src/adr_service.py`：严格按 UN/PG/类别/名称查询，无法唯一确定时返回 `ambiguous`/`not_found`，不静默取第一条。
- 已增加 `src/transport_classification/` 规则引擎：
  - `models.py`：TransportCandidate / TransportClassification；
  - `rules.py`：Class 3/8/6.1 与 Class 2/4/5 试验候选；
  - `engine.py`：统一生成候选并保留 rule_id/source/basis/status；
  - `transport_service` 已改为调用引擎，并在 `_detail["classification_candidates"]` 保留候选审计信息；
  - 自动生成的 N.O.S. UN 会回查 GB 12268 并补全中文运输名称；多候选仍保留歧义提示。
- 第 14 部分新增 `ADR信息` 字段；自动检索界面显示 ADR 详情；ADR 结果与 GB 12268 的包装说明等差异会写入“ADR冲突”和运输注意事项。


## ADR 2025 Part 2 解析

- 脚本：`scripts/build_adr_part2.py`
- 数据：`chemical_database/adr_2025_part2.json`
- 来源：`adr-2025-dangerous-goods-road-english-vol-1.pdf` 的 PDF 第 121–286 页（Part 2）。
- 提取内容：
  - 166 页清洗文本；
  - 375 个按 `2.x.x.x` 编号切分的段落（363 个唯一编号）；
  - 48 个 PyMuPDF 检测的表格；
  - `2.1.3.5.3` 优先顺序 9 项；
  - `2.1.3.10` 优先顺序表（PDF 第 127 页）；
  - Class 1–9 的段落索引：
    ```text
    Class 1: 2.2.1
    Class 2: 2.2.2
    Class 3: 2.2.3
    Class 4.1/4.2/4.3: 2.2.41/2.2.42/2.2.43
    Class 5.1/5.2: 2.2.51/2.2.52
    Class 6.1/6.2: 2.2.61/2.2.62
    Class 7: 2.2.7
    Class 8: 2.2.8
    Class 9: 2.2.9
    ```
- 查询服务：`src/adr_part2.py`；工具菜单新增“ADR 2025 Part 2”。
- 注意：这是 Part 2 文本/规则索引，不是完整自动分类算法；Class 1/5.2/7 等仍需试验数据或主管机关批准。


## ADR 2025 2.1.3.10 优先顺序矩阵与 2.2 阈值

- `adr_2025_part2.json.precedence_matrix`：
  - 22 个行标签、18 个列标签；
  - 处理了第 127 页的旋转表格；
  - `SOL LIQ` 单元格拆分为 solid/liquid 两个结果；
  - `6.1` 的 DERMAL/ORAL/INHAL 通道保留原标签；
  - `a` 脚注标记保留在 raw 中。
- 查询服务 `src/adr_precedence.py`：
  - `resolve_candidates`、`order_candidates`；
  - ADR 运输模式中用于候选排序；
  - `order_candidates` 在矩阵没有覆盖时使用 2.1.3.5.3 的保守等级作为回退。
- `scripts/build_adr_class_criteria.py` → `adr_2025_class_criteria.json`：
  - 13 个 Class（1、2、3、4.1、4.2、4.3、5.1、5.2、6.1、6.2、7、8、9）；
  - 50 项阈值/条件；
  - 每项保留来源段落编号；
  - 查询服务 `src/adr_criteria.py`，包含 Class 3/6.1/8 的基础 PG 阈值函数。
- ADR 候选的来源字段同时标注 `GB 6944-2025` 和 `ADR 2025 2.2.x`；Class 1/5.2/6.2/7 仍保留专门数据要求，不伪造自动结论。


## ADR 2025 2.2 统一运输规则表达式

- 构建脚本：`scripts/build_adr_transport_rules.py`
- 数据：`chemical_database/adr_2025_transport_rules.json`
- 规则引擎：`src/transport_classification/rule_engine.py`
- 规则数：29 条，覆盖 Class 1/2/3/4.1/4.2/4.3/5.1/5.2/6.1/6.2/7/8/9。
- 规则使用三值逻辑（True/False/None）：
  - 缺失字段返回 None，不当成 False；
  - `all` / `any` / `not`；
  - 叶子条件支持 `eq/ne/lt/le/gt/ge/in/exists/missing/truthy`。
- `TransportClassification.candidates` 现在主要由规则引擎生成；每个候选保留：
  - `rule_id`
  - `source`
  - `basis`
  - `status`
  - `inputs`
  - `assumptions`
- Class 1/5.2/6.2/7 的规则只在存在专门输入时匹配，并明确返回 `not_determinable`，不自动猜 UN。
- 规则输入来自现有统一评估：闪点/初沸点、ATE、皮肤腐蚀类别、混合物试验属性、水生环境危害等。


## ADR 2025 规则补充（第二轮）

- `adr_2025_transport_rules.json` 已扩展到 56 条规则，新增：
  - Class 2 气溶胶组别、气体组别；
  - Class 4.1 燃烧时间/湿润区/金属粉末/摩擦点火；
  - Class 4.2 自燃、2.5 cm/10 cm 自热、450 L 自燃温度；
  - Class 4.3 遇水气体释放速率（L/kg/min、L/kg/h）；
  - Class 5.1 O.1/O.2/O.3 比较结果输入；
  - Class 5.2 类型 A–G、SADT 输入；
  - Class 6.1 V/LC50 蒸气判据；
  - Class 6.2 Category A/B、宿主路由；
  - Class 7 核素/活度/运输指数输入；
  - Class 8 腐蚀性混合物计算的输入门槛；
  - Class 9 水生环境混合物加和门槛；
  - Class 1 试验系列 1–8 输入门槛。
- `src/adr_criteria.py` 新增：
  - `mixture_ate()`：按加和公式计算混合物 ATE；
  - `vapor_pg()`：按 V/LC50 判据返回 Class 6.1 PG。
- 新增 `scripts/build_adr_infectious.py` 与 `adr_2025_infectious_pathogens.json`：
  - 从 ADR 2.2.62.1.4.1 提取 Category A 指示性病原体；
  - 63 条示例（人类 49 / 动物 14）；
  - 查询服务 `src/adr_infectious.py`。


## ADR 2025 完整算法化补充

- `adr_2025_organic_peroxides.json`：
  - 从 2.2.52.4 提取 244 条配方；
  - 覆盖 UN 3101–3120（含 Exempt）；
  - 保留浓度、稀释剂 A/B、惰性固体、水、包装方法、控制温度、应急温度；
  - 服务 `src/adr_organic_peroxides.py`。
- `adr_2025_class1_codes.json`：
  - 27 个分类代码/UN 条目映射；
  - 保留 division、compatibility_group、entries；
  - 服务 `src/adr_class1.py`。
- `adr_2025_radioactive.json`：
  - Class 7 通用 A1/A2 三类限值；
  - 服务 `src/adr_radioactive.py`，含 TI 与包装类别基础计算。
- `src/adr_criteria.py` 新增：
  - `class8_mixture_pg`：2.2.8.1.6.3 加权浓度算法（支持 SCL/GCL）；
  - `aquatic_mixture_category`：Class 9 急性/慢性混合物加和判据；
  - `mixture_ate`、`vapor_pg`。
- `adr_2025_transport_rules.json` 扩展至 64 条规则。
- 注意：Class 1 试验系列 1–8 的完整判据在 UN Manual of Tests and Criteria；本数据保存了 ADR 分类代码与 UN 映射，但最终项别/配装组仍需试验和主管机关确认。


## ADR 2025 进一步算法化（第三轮）

- `adr_2025_radionuclides.json`：
  - 从 Table 2.2.7.2.2.1 提取 375 个具体核素行；
  - 含 A1/A2、豁免浓度/豁免托运活度；
  - 查询 `src/adr_radioactive.py::lookup_radionuclide`。
- `adr_2025_aquatic_m_factors.json`：
  - ADR 2.2.9.1.10.4.2 M 因子表；
  - 急性 5 个区间、慢性 5 个区间（NRD/RD）；
  - 服务 `src/adr_aquatic.py`。
- `adr_2025_class1_test_series.json`：
  - 试验系列 1–8 的高层用途：1–4 acceptance，5–7 division，8 ANE 排除；
  - 结合 `src/adr_class1.classify_from_tests` 使用。
- `src/adr_organic_peroxides.select_organic_peroxide`：
  - 按名称、浓度、稀释剂 A/B、惰性固体、水、控制/应急温度筛选；
  - 返回 matched / ambiguous / not_found。
- `src/adr_criteria.class8_bridging`：
  - 支持稀释、批次、PG I 浓缩、内插、相似混合物架桥的高层校验；
  - 条件不完整返回 not_determinable。
- `adr_2025_transport_rules.json` 65 条规则，新增：
  - Class 8 加权计算/架桥入口；
  - Class 9 混合物分类；
  - Class 1 分类代码；
  - Class 5.2 UN 查询入口；
  - Class 6.2 UN 3549 医疗废物入口。
- 注：Class 1 试验系列的具体判据、Class 8 完整流程图/架桥细项仍需对应 UN Manual/完整流程图数据；当前提供高层流程和可审计输入。


## ADR 2025 Class 9 杂项与 M 因子自动汇总

- `adr_2025_class9_entries.json`：
  - 从 2.2.9.3 提取 M1–M11 共 11 组、43 个 UN 条目引用；
  - 服务 `src/adr_class9.py`：`groups()`、`lookup_group()`、`lookup_un()`、`classify_misc_group()`。
- `src/adr_aquatic.py` 新增 `mixture_from_ingredients()`：
  - 根据成分的 Acute 1 / Chronic 1 / Chronic 2、LC50/NOEC、快速降解性和浓度；
  - 自动查 M 因子并汇总 Acute 1 / Chronic 1 / Chronic 2；
  - 再调用 `mixture_category()` 得到混合物分类。
- 规则数据现为 66 条；新增 Class 9 M1–M11 组入口。


## UN Manual of Tests and Criteria Rev.8 — Class 1

- 来源：`ST_SG_AC.10_11_Rev.8e_WEB.pdf`，Part I 第 24–231 页。
- 构建脚本：`scripts/build_un_manual_class1.py`
- 数据：`chemical_database/un_manual_class1.json`
- 内容：
  - 208 页清洗文本；
  - 1039 个按章节号切分段落；
  - 53 个试验类型（series 1–8）；
  - Figure 10.1–10.8 页面索引；
  - 每个试验类型保留试验代码、名称、章节号、页码、Test criteria 段落。
- 查询服务：`src/un_manual_class1.py`
  - `test_types()`、`test_type("1(a)")`、`criteria_for("1(a)")`、`paragraph("11.1.1")`、`figures()`。
- 说明：这是 UN Manual 原文/判据索引；Class 1 最终项别/配装组仍需按试验结果和主管机关批准。


## ADR 2025 补充提取（Class 8 / 7 / 9）

- `adr_2025_class8_flow.json`：
  - Figure 2.2.8.1.6.3 的 9 个节点、9 条边；
  - 节点/边文本按官方图保存；
  - 服务 `src/adr_class8.py`。
- `adr_2025_class7_package.json`：
  - 2.2.7.2.4 分类条款（7 段）；
  - 2.2.7.2.5 特殊安排（1 段）；
  - 2.2.7.2.6 在 ADR 2025 Part 2 中未找到段落，已记入 missing_sections；
  - 保留相关 Table 240/245。
  - 服务 `src/adr_radioactive.py::package_data/package_paragraphs`。
- `adr_2025_class9_table_a.json`：
  - 从 Table A 提取全部 Class 9 行（51 行）；
  - 保留 UN、名称、M1-M11 分类代码、PG、标签、特殊规定、包装、运输类别等；
  - 服务 `src/adr_class9.py::table_a_rows/lookup_table_a`。


## Class 9 自动混合物判断升级

- `assessment.components[].eco_data` 现在自动转换为 Class 9 水生环境成分：
  - `acute`/`chronic` 分类；
  - `acute_endpoint_mg_l`/`chronic_endpoint_mg_l`；
  - `m_factor`；
  - `mass_percent`；
  - H400/H410/H411 分类回退。
- `mixture_from_ingredients()` 现在支持：
  - 显式 M 因子优先；
  - 缺省按 LC50/NOEC 查 M 因子表；
  - Acute/Chronic 1 成分浓度 0.1% 门槛；
  - 其他成分 1% 门槛；
  - 自动输出 Acute 1/Chronic 1/Chronic 2；
  - 返回 warnings 和 tier=summation。
- 运输规则引擎已自动读取 assessment 中的生态毒理成分数据，不需要手工传 `aquatic_ingredients`。


## Class 9 完整自动判断升级（分层）

- `src/adr_aquatic.py` 新增：
  - `classify_tested_mixture()`：按 2.2.9.1.10.4.3 / Table 2.2.9.1.10.3.1 直接分类测试混合物；
  - `additivity_acute()`：急性 L(E)C50m 加和公式；
  - `additivity_chronic()`：慢性 EqNOECm 加和公式；
  - `aquatic_bridging()`：稀释/批次/浓缩/内插/相似混合物架桥校验。
- `mixture_from_ingredients()` 现在：
  - 已分类成分按 summation + M 因子；
  - 未分类但有 LC50/NOEC 的成分先计算 additivity，再将得到的部分类别送入 summation；
  - 缺少急/慢性数据的相关成分输出 warnings；
  - 返回 `tier = summation` 或 `summation+additivity`。
- `transport_classification/engine.py` 现在按层级读取：
  1. `aquatic_mixture_lc50/noec/ecx`（tested mixture）
  2. `aquatic_bridging`（bridging）
  3. `aquatic_ingredients` 或 assessment 自动生态数据（summation/additivity）
  并输出 `aquatic_mixture_tier`、`aquatic_mixture_warnings`。


## Class 9 完全自动判断补强

- M 因子：
  - 超出表内区间后按 10 倍区间继续推算；
  - 慢性 RD 首档按 ADR 的 `-` 不适用处理，进入求和时按 1；
- 测试混合物：
  - 支持 fish/crustacea/algae 多终点取最低有效值；
  - 支持 water solubility 截断；
  - 覆盖快速/非快速降解、BCF、logKow 的慢性回退。
- 加和：
  - 已将急性 `L(E)C50m`、慢性 `EqNOECm` 与 summation 串接；
  - 保留未分类成分 additivity 结果和 warnings。
- 架桥：
  - 增加稀释、批次、浓缩、内插、相似混合物的附加例外参数；
  - 条件不明确时返回 not_determinable。
- 多方法：
  - 同时计算 tested/bridging/summation，按 `more_conservative_category` 取最严；
  - 输出 `aquatic_mixture_methods`。
- M1–M11：
  - `adr_class9.recommend_group()` 支持 Table A 或描述自动推荐；
  - `pg_for()` 仅返回 Table A 明确给出的 PG II/III；
  - 规则中增加 Class 9 PG II/III 分支。


## Class 9 完整索引与 2.2.9 章节规则

- `adr_2025_class9_index.json`：
  - 51 行 Table A；
  - 169 个名称/别名键；
  - 支持按 UN、英文名、中文名、`or` 变体、括号别名查询；
  - 服务 `src/adr_class9.py::find_entries`。
- `recommend_group()` 已升级为 Table A 精确匹配优先，再退回关键词；
  - 多个变体返回 ambiguous 和 candidates。
- `validate_entry()`：
  - 校验 UN/名称；
  - 比较 Table A packing_group；
  - 返回 `special_provisions` 和 `pg_conflict`。
- 2.2.9.1.7 电池：
  - `recommend_battery()` 覆盖 UN 3090/3091/3480/3481/3536/3551/3552；
  - 未通过 38.3 测试返回 not_accepted。
- 2.2.9.1.11 GMO：`recommend_gmo()` → UN 3245 / M8。
- 2.2.9.1.12：ADR 2025 中为 Deleted，`section_1_12_status()` 明确返回 deleted。
- 2.2.9.1.14：`recommend_other()` 提示 M11，再用 Table A 索引精确确认。
- 水生环境分类结果会自动映射：
  - 液体 -> M6；
  - 固体 -> M7；
  - 无法确定物态 -> 仅警告，不强行选择。


## Class 1 UN Manual 判据执行器

- 模块：`src/un_manual_class1_rules.py`
- 已绑定 UN Manual Rev.8 的 53/53 个试验类型：
  - `evaluate_test(code, observations)`：逐试验 +/-、阈值、来源段落和 basis；
  - `evaluate_series(series, results)`：系列 1–8 的通过/失败/未确定汇总；
  - `classify_from_test_results(results, compatibility_group)`：调用既有 Class 1 高层流程。
- 关键阈值示例：
  - 1(A)/2(A) gap test：管体完全碎裂或见证板击穿；
  - 1(B)/2(B) Koenen：limiting diameter 1.0/2.0 mm；
  - 1(C)(I) 最大压力 2070 kPa；
  - 2(C)(I) 690→2070 kPa 上升时间 <30 ms；
  - 3(A)(II) lowest impact energy <=2 J；
  - 3(B)(I) lowest friction load <80 N；
  - 5(A)/7(A) 铅柱压缩 >=3.2 mm；
  - 8(E) MBP <5.6 MPa（取自 Manual PDF 18.8.1.4.1）。
- 缺少观测值返回 `not_determinable`；不会推定 + 或 -。
- 说明：部分 6(c) / 7 系列视觉或多表判据以结构化布尔观测输入，仍需实验报告和主管机关确认；当前不等同于替代 UN 试验机构。


## ADR 2025 Chapter 3.3 特殊规定

- 来源：`adr-2025-dangerous-goods-road-english-vol-1.pdf`，PDF 第 609–662 页。
- 构建脚本：`scripts/build_adr_special_provisions.py`
- 数据：`chemical_database/adr_2025_special_provisions.json`
  - 369 条特殊规定原文；
  - Table A 实际使用 331 个编号；
  - 无原文缺失；
  - 处理 `640C/D/...` 到 `640` 的 Alias。
- 查询/解析：`src/adr_special_provisions.py`
  - `lookup()` / `for_row()` / `evaluate_special_provisions()`；
  - 输出原文、页码、`kind`、`conditional`、`hard_prohibited`、`not_subject`、`requirements`、`missing`。
- 接入：
  - `src/adr_service.py` 的 ADR block 输出特殊规定编号和原文摘要；
  - `src/transport_service.py` 对条件性条款/疑似无条件禁止/未解析编号写入 assumptions；
  - 条件性条款不会被直接当作禁止或允许。


## Class 8 流程图执行与 Class 7 包装辅助（P3）

- Class 8：
  - `src/adr_criteria.py::class8_mixture_trace()` 按 Figure 2.2.8.1.6.3 逐步计算并返回每一步的 `sum`、阈值、贡献项和 `passed`；
  - `class8_mixture_pg()` 复用同一 trace，不重复两套算法；
  - `src/adr_class8.py::classify_mixture()` 提供流程图执行入口；
  - `class8_bridging()` 增加稀释、批次、浓缩、内插、相似混合物的例外条件参数；
  - ADR 例子 2 可复现：PG I sum=0.2、PG II sum=0.8、PG III sum=3.0 -> PG III。
- Class 7：
  - `limits_for_radionuclide()`：具体核素优先，无匹配回退通用 A1/A2，并标明 basis；
  - `type_a_assessment()`：Type A 特殊形式按 A1、其他形式按 A2 校验活动活度；
  - 已有 `transport_index()`、`package_category()`、`fissile_exempt()`。
- 限制：Class 7 的除包例外、LSA/SCO、Type B/C、易裂变包件和临界安全指数仍需按 2.2.7.2.4/后续表格逐项补齐；当前不会用缺失数据伪造结论。


## Class 7 包装分类补充（P3）

- `excepted_package_limit()` / `assess_excepted_package()`：Table 2.2.7.2.4.1.2 的固体/液体/气体、特殊形式/其他形式、仪器/物品/材料、item/package 活动限值，以及 5 μSv/h 外表面剂量率和 UF6 <0.1 kg 条件。
- `type_a_mixture_assessment()`：多核素 Type A 的 ΣB_i/A1_i + ΣC_j/A2_j <= 1。
- `uf6_package_assignment()`：UF6 UN 2977/2978/3507 分配条件和固态/内压/空率要求。
- `assess_type_b_or_c()`：Type B(U)/B(M)/C 必须提供匹配的主管机关批准证书；无证书返回 not_determinable。
- `assess_package()`：包装分类总入口；excepted / Type A / UF6 / B(U)/B(M)/C 已接入，LSA、SCO 在给定 group 时映射 UN，特殊安排仍明确返回 not_determinable。
- `classify_lsa()`：LSA-I/II/III 阈值，支持 LSA-I 矿/天然铀、30×豁免浓度、氚 0.8 TBq/l、A2/g 阈值、LSA-III 固体非粉末条件。
- `classify_sco()`：SCO-I/II/III 表面污染阈值（β/γ与低毒α、其他α分别处理）。
- `un_for_industrial_group()`：LSA-I/II/III、SCO-I/II/III 的 UN 2912/3321/3322/3324/3325/2913/3326 映射，区分 FISSILE 与 non-fissile/fissile-excepted。
- 仍未完成：易裂变包件完整例外/CSI（ADR Volume I 未含 CSI 细节，需 Volume II 或后续权威数据）、Type B/C 设计批准细化、特殊安排完整判定。


## P4 多模式比较与审计 / P3 Type A 设计试验

- 多模式：
  - `src/multimodal_transport.py::build_mode_comparison()` 默认比较道路 JT/T 617、ADR 2025、IMDG 2024，可选 air/rail；
  - 输出每个模式的 UN/PSN/Class/PG、状态、规则完整性、假设、IMDG/ADR 摘要；
  - 发现 UN/PSN/Class/PG 不一致时生成 `conflicts`，不改写各模式原始结论；
  - `fingerprint` 为比较摘要的 SHA-256，写入审核报告和 `review_confirm` 审计事件。
  - 自动检索弹窗新增「比较多模式」按钮及比较文本区；检索完成自动刷新，比较结果进入审核报告（multimodal-compare / multimodal-conflict）。
- Type A：
  - `src/adr_radioactive.py::special_form_test_assessment()`：ADR 2.2.7.2.3.3 特殊形式尺寸、冲击/撞击/弯曲/800°C/10min、浸出 ≤2 kBq 或泄漏率、单方批准 checklist；
  - `src/class7_type_a_design.py::type_a_design_test_assessment()`：ADR 6.4.7 / 6.4.15 的 Type A 包件设计试验条件（水喷 5 cm/h 1h、自由跌落 1.2 m、堆码 24h max(5×最大重量,13kPa×投影面积)、6kg/3.2cm/1m 贯穿、泄漏与表面剂量率增加 ≤20%）；
  - 缺失任一必要观测仍返回 not_determinable。


## Class 7 剩余项：fissile / CSI / 特殊安排

- `fissile_exception_assessment()`：ADR 2.2.7.2.3.5 (a)–(f) 初筛，含 U-235 富集度、Pu/U-233 比例、均匀性、硝酸铀酰溶液 N/U、U-235 3.5g、总裂变核素 2g/45g、CV33 (4.3)(b)/(d)/(e) 条件。
- `criticality_safety_index()`：ADR 6.4.11.14，`CSI = 50 / min(N_normal, N_accident)`；N 均为无限时 CSI=0。
- `criticality_summary()`：CSI 合计 <=50 校验；超过 50 标记 exceeds_limit，需主管机关批准/特殊安排。
- `assess_special_arrangement()`：必须有主管机关批准引用；支持有效期、批准运输方式检查；缺失批准返回 not_determinable；`assess_package("special arrangement", ...)` 已接入。
- 仍未实现：完整 6.4.11 临界安全评估（中子通量/几何/燃耗等 N 值计算）、全部 Z 值表与 6.4.11.2 豁免计算、6.4.11.5-13 的完整分析。


## P6 golden tests、回归和审计

- Golden：`tests/golden/transport_golden.json`（17 个已审阅案例）+ `.sha256` 完整性摘要。
  - 覆盖道路/ADR/海运运输结果、Class 1 判据、ADR special provisions、Class 7 例外/LSA/SCO/CSI、多模式比较。
  - 快照只能通过 `python scripts/generate_transport_golden.py` 重新生成，生成后必须人工审阅 diff 并更新摘录。
- 回归入口：
  ```powershell
  python scripts/run_p6_regression.py          # 9 个关键文件
  python scripts/run_p6_regression.py --full   # 全量
  ```
- 审计：`src/transport_audit.py`
  - `transport_audit_record(info)`：模式、状态、UN/PSN/Class/PG、规则版本、规则完整性、假设数量及 SHA-256；
  - `multimodal_audit_record(comparison)`：多模式指纹、冲突字段与记录指纹。
- Golden 测试要求：
  - 快照 hash 能验证；
  - 同一输入重建后所有已选字段严格一致；
  - 任何期望变化都提示人工复核，不会被测试静默覆盖。


## Class 7 证书与 fissile 组合评估 / special provisions 条件逐条评估

- `src/class7_authorization.py`
  - `assess_authorization_certificate(certificate, kind, shipment_date, actual_mode)`：
    - kind = special_arrangement / design / shipment；
    - 检查必备字段、有效期、批准运输方式、特殊安排声明核心措辞；
    - 仅做结构化内容检查，不认证签名/主管机关真伪。
  - `assess_fissile_package(...)`：
    - 先接受 2.2.7.2.3.5 例外结果；
    - 否则要求 package CSI（由给定 N_normal/N_accident 计算或直接提供）；
    - 检查最小外部尺寸 >=10 cm、封记、CSI 合计 <=50；
    - >50 时要求主管机关批准/特殊安排引用。
  - `assess_type_b_or_c(..., certificate=...)` 与 `assess_package("Type B(U)", certificate=...)` 已接入证书核心字段检查。
- `src/adr_special_provisions.py`
  - `evaluate_special_provisions(value, context)` 新增：
    - 显式 `context["conditions"][id]=True/False`；
    - 自动数值条件：contains not more than / more than X % substance、concentration >X%、浓度 mg/kg 阈值；
    - 每条 item 增加 `condition_result`、`condition_source`、`evaluation`；
    - 顶层增加 `applicable`、`not_applicable`、`unresolved_conditions`、`coverage`。
  - 仍不能仅凭自然语言把全部 158 条条件性 special provisions 自动转成语义规则；没有足够上下文时逐条返回 not_determinable，不用猜测补全。


## Class 7 6.4.11.2 例外公式（ADR 2025 Volume II）

- 数据来源：ADR 2025 Volume II（`adr-2025-vol-ii.pdf`，6.4.11.2/Table 6.4.11.2；官方 PDF：https://www.euraca.eu/media/frmeo2lm/adr-2025-vol-ii.pdf）。
- 新增 `z_for_enrichment()`：Z = 2200 / 850 / 660 / 580 / 450，按最高富集度选值。
- `fissile_exception_csi(kind, ...)`：
  - (a) `CSI = 50×5×(U-235/Z + 其他裂变核素/280)`
  - (b) `CSI = 50×2×(U-235/Z + 其他裂变核素/280)`
  - (c) `CSI = 50×2×(U-235/450 + 其他裂变核素/280)`
- `assess_6_4_11_2_exception()`：检查最小尺寸、试验后保持内容物/尺寸/防止 10 cm 立方体进入、CSI<=10（a/b）、总裂变核素<=15 g（c）及 (d) 慢化剂条件。
- `moderator_condition_assessment()`：Be/含氘氢化材料/石墨/其他同素异形碳的总质量限制，1 g/1000 g 豁免。
- `plutonium_exception_assessment()`：6.4.11.3 ≤1000 g Pu、易裂变 Pu<=20%、U<=1% Pu 质量；CSI=50×2×Pu/1000。
- `criticality_analysis_assessment()`：接收合格临界安全分析证据（方法/代码版本/同位素组成/几何/慢化/反射/报告/合格人员/N_normal/N_accident），只接受标明 approved_method=True 的分析并计算 CSI；不做中子输运求解。
- `assess_fissile_package(..., criticality_analysis=...)` 已接入该证据检查。
- 仍未自动完成：真实中子输运/临界安全物理求解本身。


## Class 7 证书字段补齐（ADR Volume II 5.1.5）

- special arrangement 证书现要求：类型、主管机关、签发/到期日期、法规、声明、包装说明、授权内容、操作控制、补偿措施、应急安排、管理体系、签名、批准运输方式。
- design 证书现要求：类型、主管机关、签发/到期日期、法规、声明、包装识别、包装说明、图纸、授权内容、包容系统、操作控制、应急安排、管理体系、签名。
- shipment 证书现要求：类型、主管机关、签发/到期日期、法规、声明、操作控制、包装设计引用、实际内容、应急安排、管理体系、签名。
- `CERT_OPTIONAL_FISSILE` 列出易裂变证书附加字段：CSI、临界安全证明、空隙假设、辐照裕量、环境温度范围；当前作为提示/可选字段，不能替代主管机关批准。
- 仍未验证：签名/发证机关真伪、外部数据库核验、法律效力。


## OEL 第 8 部分备注清理

- OSHA Annotated PELs SQLite 行的 `备注` 现在只保留表号（Z-1/Z-2/Z-3）；`来源URL`、`抓取时间` 继续保留在数据行中作审计，不进入第 8 部分显示。
- `src/oel_notes.py::format_oel_note()` 统一生成：`标准来源 | 区域 | 标准版本 | 临界效应 | 表号`。
  例：`NIOSH REL | 美国 | OSHA Annotated PELs | Z-1`。
- 兼容旧数据：已有 `备注` 中的“抓取 …；https://…”会被清除；重复的来源/区域/版本片段不会再次拼接。
- `oel_service` 的 OEL 行去重键加入 `标准版本` 和 `备注`（表号），不合并 NIOSH REL、OSHA PEL、Cal/OSHA PEL 等不同来源/不同表的行。
- 回归测试：`tests/test_oel_note_cleanup.py`。
- 旧数据迁移：主窗口载入旧 `__oel_rows__` 或旧第 8 部分表格文本时，也会清理第 5 列中的抓取时间/URL。
