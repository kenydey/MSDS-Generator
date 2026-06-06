# hpstatements 文件更新日志

## 更新日期
2026-02-10

## 更新内容

### 1. 补充缺失的代码

#### 英文文件 (hpstatements-en.json)
补充了以下缺失的代码及其英文 statements：

- **H303**: "May be harmful if swallowed."
- **H313**: "May be harmful in contact with skin."
- **H350I**: "May cause cancer by inhalation." (与 H350i 相同)
- **H360E**: "May damage fertility."
- **H401**: "Very toxic to aquatic life with long lasting effects."
- **P281**: "Wear protective gloves/protective clothing/eye protection/face protection." (与 P280 相同)

#### 中文文件 (hpstatements-zh.json)
- 在 codes 数组中添加了 **H360E**（之前仅在 statements 中存在）

### 2. 代码统计

更新前：
- 中文文件：257 个代码（codes 数组），258 个 statements
- 英文文件：252 个代码（codes 数组），252 个 statements

更新后：
- 中文文件：258 个代码（codes 数组），258 个 statements ✅
- 英文文件：258 个代码（codes 数组），258 个 statements ✅

### 3. 修复的问题

#### GHSTextRenderer 大小写处理
修复了 `_normalize_code` 方法，使其能够正确处理大小写混合的代码（如 H360Df, H361f, H361d, H361fd）。

**修改前**：所有代码都被转换为大写，导致大小写混合代码无法匹配。

**修改后**：保留包含小写字母的代码的原始大小写，其他代码转换为大写。

### 4. 验证结果

✅ 所有 codes 数组中的代码都能在 statements 中找到对应的文本
✅ 中英文文件代码数量一致（258 个）
✅ GHSTextRenderer 能够正确加载和渲染所有代码
✅ 测试通过：所有常见代码和组合代码都能正确检索

### 5. 测试覆盖

测试了以下类型的代码：
- 物理危险代码（H200-H299）
- 健康危险代码（H300-H399）
- 环境危险代码（H400-H499）
- 预防措施代码（P100-P599）
- 组合代码（如 H300+H310, P301+P310）
- 大小写混合代码（H360Df, H361f 等）
- EUH 代码

### 6. 文件版本

- `_contentVersion`: "latest = 2025-09-01"
- `_source`: "https://github.com/mhchem/hpstatements"
- `_url`: 
  - 中文: "https://mhchem.github.io/hpstatements/clp/hpstatements-zh-latest.json"
  - 英文: "https://mhchem.github.io/hpstatements/clp/hpstatements-en-latest.json"

## 后续维护建议

1. **定期更新**：每季度或半年从 mhchem/hpstatements 获取最新数据
2. **版本控制**：在更新时记录 `_contentVersion` 和更新日期
3. **自动化验证**：使用 `scripts/test_hpstatements.py` 定期验证文件完整性
4. **关注法规更新**：关注 ECHA CLP 法规更新，及时补充新代码

## 相关文件

- `scripts/analyze_hpstatements.py`: 分析文件差异
- `scripts/test_hpstatements.py`: 测试 GHSTextRenderer
- `scripts/update_hpstatements.py`: 更新脚本（用于未来从官方源更新）
- `src/ghs_text_renderer.py`: GHS 文本渲染引擎
