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
