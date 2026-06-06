# 自动依赖安装功能

## 功能说明

程序首次启动时会自动检查并安装所有必需的依赖包，无需手动运行 `pip install`。

## 支持的依赖包

程序会自动检查并安装以下依赖：

### 核心依赖
- `python-docx>=0.8.11` - Word 文档处理
- `pdfplumber>=0.10.0` - PDF 解析
- `PyPDF2>=3.0.0` - PDF 处理
- `chardet>=5.2.0` - 字符编码检测

### 数据处理
- `pandas>=2.0.0` - 数据处理
- `openpyxl>=3.1.0` - Excel 文件处理

### GHS MSDS PDF 生成依赖
- `pubchempy>=1.0.4` - PubChem API 访问
- `chemicals>=0.1.0` - 化学数据检索
- `jinja2>=3.1.0` - HTML 模板引擎
- `weasyprint>=60.0` - PDF 生成

## 工作流程

1. **程序启动时**：自动检查所有依赖包是否已安装
2. **发现缺失依赖**：弹出对话框询问是否自动安装
3. **用户确认后**：显示进度窗口，后台自动安装所有缺失的依赖
4. **安装完成**：显示成功或失败消息

## 使用方式

### 首次运行
```bash
python run_msds.py
# 或
python run_msds_pyside6.py
```

程序会自动检测缺失的依赖，并询问是否安装。

### 跳过依赖检查
如果不想在启动时检查依赖，可以修改代码：
```python
main(check_dependencies=False)
```

## 技术实现

### 依赖检查模块
- `src/dependency_manager.py` - 依赖管理和自动安装模块
- `check_package_installed()` - 检查单个包是否已安装
- `install_package()` - 安装单个包
- `check_and_install_dependencies()` - 检查并安装所有缺失的依赖

### GUI 集成
- `gui_pyside6/dialogs/dependency_manager_dialog.py` - PySide6 依赖管理对话框
- 菜单「工具 → 依赖管理」或工具栏入口打开

## 注意事项

1. **网络连接**：自动安装需要网络连接以下载包
2. **管理员权限**：某些系统可能需要管理员权限安装包
3. **WeasyPrint 系统依赖**：WeasyPrint 在 Windows 上需要额外的系统库（GTK+），Python 包管理器无法自动安装
4. **安装时间**：首次安装可能需要几分钟时间，请耐心等待

## 手动安装

如果自动安装失败，可以手动运行：
```bash
pip install -r requirements.txt
```

## 更新依赖列表

要添加新的依赖，编辑 `src/dependency_manager.py` 中的 `REQUIRED_PACKAGES` 列表。
