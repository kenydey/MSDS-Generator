# BUG 修复总结

## 已修复的问题

### 1. **WeasyPrint 导入失败导致程序无法启动**
   - **问题**：在 `src/__init__.py` 中直接导入 `pdf_generator` 会导致 WeasyPrint 导入失败，进而导致整个程序无法启动
   - **修复**：
     - 修改 `src/__init__.py`，使用延迟导入和 try-except 处理
     - 修改 `gui_pyside6/main_window.py`，使用延迟导入 PDF 生成器
     - 在 PDF 导出函数中添加可用性检查，如果不可用则显示友好的错误提示

### 2. **错误处理不完善**
   - **问题**：WeasyPrint 在 Windows 上需要系统级依赖，导入失败时没有友好的错误提示
   - **修复**：
     - 在 `src/pdf_generator.py` 中捕获 `OSError`（WeasyPrint 的系统依赖缺失）
     - 在 GUI 的 PDF 导出函数中添加详细的错误提示，包括安装说明

### 3. **chemicals 库导入和使用问题**
   - **问题**：chemicals 库可能有多种导入方式，需要更健壮的处理
   - **修复**：
     - 添加多种导入方式的尝试
     - 改进错误处理，确保即使 chemicals 库不可用，程序也能正常运行

## 当前状态

✅ **所有核心模块可以正常导入**
✅ **GUI 程序可以正常启动**（即使 PDF 功能不可用）
✅ **成分表管理功能正常**
✅ **Word 导出功能正常**
⚠️ **PDF 导出功能**：如果 WeasyPrint 未安装或缺少系统依赖，会显示友好的错误提示

## 使用说明

### 正常运行程序
```bash
python run_msds.py
# 或
python run_msds_pyside6.py
```

### 如果 PDF 功能不可用
程序会正常启动，但在点击"导出 PDF"时会显示错误提示。要使用 PDF 功能，需要：

1. 安装 Python 依赖：
   ```bash
   pip install jinja2 weasyprint pubchempy chemicals
   ```

2. 安装 WeasyPrint 的系统依赖（Windows）：
   - 参考：https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation
   - 通常需要安装 GTK+ 运行时库

### 测试程序
```bash
# 测试所有模块导入
python test_gui_import.py

# 测试成分表管理
python test_ingredient_pdf.py
```

## 注意事项

1. **WeasyPrint 系统依赖**：在 Windows 上，WeasyPrint 需要额外的系统库。如果不需要 PDF 功能，可以忽略此警告。
2. **chemicals 和 PubChemPy**：这些库用于自动检索化学数据。如果未安装，PDF 生成时可能无法获取物化性质数据，但不会导致程序崩溃。
3. **Word 导出功能**：完全独立，不依赖 PDF 相关库，可以正常使用。
