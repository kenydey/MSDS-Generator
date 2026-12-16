# MSDS Generator 分类与标签标准登记

本文件记录本次升级查阅/使用的标准版本和适用边界。标准 PDF 原件位于
`documents/`，不进入安装包；运行时只使用整理后的 JSON 数据表。

## 官方查询入口

- 国家标准全文公开系统：<https://openstd.samr.gov.cn/>
- 人力资源社会保障部（GBZ 职业卫生标准）：<https://www.mohrss.gov.cn/>
- 全国标准信息公共服务平台：<https://std.samr.gov.cn/>
- UNECE GHS：<https://unece.org/transport/dangerous-goods/ghs-rev8-2023>

> 标准正式文本应在上述官方渠道获取；本项目不重新分发受版权保护的 PDF。

## 已查阅的用户提供文件

| 文件 | 用途 |
| --- | --- |
| `GB+30000.1-2024.pdf` | GHS 总则：分类优先级、标签要素、象形图先后顺序 |
| `GBT+16483-2008.pdf` | SDS 内容和格式；第 2/8/11/12/14/16 部分 |
| `GBT+17519-2013.pdf` | SDS 编写指南；组分 OEL、混合物数据与披露 |

> 工作副本位于 `C:\Users\kenyd\Downloads\`。

## 当前采用的版本

| 标准 | 状态/版本 | 本项目的使用范围 |
| --- | --- | --- |
| GB 30000.1-2024 | 现行（GHS Rev.8） | 标签要素、信号词、象形图优先权 |
| GB 30000.2~.29-2013 | 现行系列 | 健康、环境、物理危险分类 |
| GB 30000.30-2025 | 现行（2026-07-01 实施） | 退敏爆炸物标签/H 代码；混合物仍需试验数据 |
| GB 15258-2009 | 现行 | 化学品安全标签编写 |
| GB/T 16483-2008 | 现行 | SDS 内容与格式 |
| GB/T 17519-2013 | 现行 | SDS 编写指南 |
| GBZ 2.1-2019 + 2024 修改单 | 现行 | 工作场所有害因素职业接触限值 |
| GB 12268-2025 | 现行，2025-10-01 实施 | 危险货物品名表 |
| GB 6944-2025 | 现行，2025-10-01 实施 | 危险货物分类和品名编号 |
| GB 30000.18-2013 | 现行 | 急性毒性加和公式、ATE 与途径 |
| GB 30000.28-2013 | 现行 | 水生环境急性/慢性危害、M 因子 |

## 版本边界和废止项

- **GB/T 24774-2009 已于 2025-11-03 废止**，不再作为现行引用；其内容不能
  直接作为本项目的分类依据。
- GB 15258 的新版修订在本次实现时尚未作为现行版本采用；当前仍按 GB 15258-2009
  和 GB 30000.1-2024 标签规则实现。
- GB 12268-2012、GB 6944-2012 已由 2025 版替代；旧版只保留为人工对照，不用于
  默认运输输出。
- IATA/IMDG/JT/T 617、GB 18218、GB/T 18664、GB 39800 系列需要更多版本化
  表格和适用场景参数，列入后续专项，不在当前自动结论中伪造“完全合规”。

## 运输数据表

- `chemical_database/gb12268_2025.json` 由 MinerU 精准解析
  `documents/GB12268-2025.pdf` 表 1 生成，覆盖 PDF 第 12–388 页：
  - 完整表 2861 行，13 栏；
  - 2347 个唯一 UN 编号，358 个 UN 存在包装类别或浓度/形态变体；
  - `rows` 保留全部行；`entries` 是按 UN 去重的兼容视图（最严格 PG）。
- `chemical_database/gb6944_2025.json` 保存 GB 6944-2025 的类别/项别、
  包装类别和危险性先后顺序通用规则，并包含第 4.3.1 条表 1 的完整 HTML
  表格（`precedence.table_html`）及结构化 `precedence.matrix`；3/8、3/6.1、6.1/8 组合由 `src/gb6944_precedence.py` 查询。完整 UN 条目仍以 GB 12268 数据表为准。
- 生成脚本：`scripts/build_gb12268_json.py`（输入为 MinerU
  `content_list.json`，不随运行时执行）。

## 规则落点

- 危急优先权/标签要素：`src/classification/rules.py`
- 混合物分类（含物理试验输入）：`src/classification/engine.py`
- 单物质物理试验字段提取：`src/classification/inputs.py`
- 混合物物理/毒理/生态试验录入：`gui_pyside6/dialogs/physical_test_dialog.py`、主窗口工具栏“混合物试验数据”
- 数据质量检查：`src/data_quality.py`、工具菜单“数据质量检查”
- 审核/签核持久化：`src/msds_database.py`、`src/assessment_review.py`
- SDS 跨章节一致性校验：`src/sds_consistency.py`、`src/msds_export_validator.py`
- 审核中心/版本差异：`src/review_center.py`、`gui_pyside6/dialogs/review_center_dialog.py`
- 外部运输方式规则表：`src/transport_modal_data.py`、`chemical_database/transport_modes/<mode>.json`
- 暴露控制建议：`src/exposure_controls.py`、`src/msds_section_generators.py`
- DNEL/PNEC 暴露数据：`src/exposure_data.py`
- 公开 OEL 交叉数据：`src/oel_crosswalk.py`、`chemical_database/oel_crosswalk_2026.json`
- 外部数据来源与导入说明：`docs/data-sources.md`
- 旧接口适配：`src/classification/service.py`、`src/ghs_regulation_engine.py`
- 第 8 部分 OEL：`src/oel_service.py`（GBZ/EH40 多来源，不计算混合物加权）
- 第 14 部分运输：`src/transport_service.py`（GB 12268 变体 + GB 6944 基础规则）
- 审核/签核：`src/assessment_review.py`、`src/msds_export_validator.py`
- 第 11/12 部分实测毒理/生态终点：`src/classification/engine.py`
- H/P 中文文本：`src/ghs_text_renderer.py` 优先读取本地
  `chemical_database/hazard_statements.json` 与 `precaution_statements.json`
  （GB 30000/GB 15258 中文文本）；仅当本地 GB 文本缺少某个代码时，才使用
  少量明确标注的补充表述或外部 hpstatements 数据。
