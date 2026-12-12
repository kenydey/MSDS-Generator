# MSDS Generator 打包说明

## 产物

- 应用程序目录：`dist/MSDSGenerator/`
- 安装程序：`packaging/output/MSDS_Generator_Setup_1.0.0.exe`

## 依赖

- Python 3.14（当前环境）
- `PyInstaller >= 6.22`
- Inno Setup 6（默认使用 `packaging/tools/innosetup/{app}/ISCC.exe`，也可使用系统安装的 `ISCC.exe`）

## 构建

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

只构建应用、不生成安装程序：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SkipInstaller
```

只重新生成安装程序（已有 `dist/MSDSGenerator`）：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SkipApp
```

## 图标

- 矢量源文件：`assets/icons/msds_icon.svg`
- 主图：`assets/icons/msds_1024.png`
- Windows 图标：`assets/icons/msds.ico`（16～256 多尺寸）
- 安装向导图：`packaging/installer_wizard.bmp`、`packaging/installer_small.bmp`

修改 SVG 后重新生成：

```powershell
python packaging\make_icons.py
```

需要 Pillow 与 ImageMagick。

## 安装包内容策略

安装包只包含程序、参考化学数据库、GHS 象形图和 Ghostscript。

构建时会裁剪 PyInstaller 误带入的 PyTorch / ONNX Runtime / gRPC 等可选运行时（约 420 MB），
应用本身不使用这些包。

**不会**包含：

- `.env` / API Key
- `chemical_database/msds_config.json` 等业务数据库
- `company_config.json`、`company_product_categories.json`
- `label_assets/` 标签图片
- `chemical_database/templates/` 用户导出模板
- `ghs_templates/` 用户标签模板（含公司 Logo）
- 审计日志、检索缓存、上次会话

这些数据由用户首次启动后创建，或通过「工具 → 备份还原」迁移。

## 运行行为

- 打包版禁止运行时 `pip install`/`pip show`，避免 `sys.executable` 重新启动 GUI。
- 启动时使用单实例锁，重复双击不会打开多个窗口。
- 依赖管理窗口在打包版中仅显示状态，不提供在线安装/升级。

### 多开问题根因

PyInstaller 打包后 `sys.executable` 指向 `MSDSGenerator.exe`。旧版依赖检查在
`importlib.metadata`/导入检测失败后执行：

```text
MSDSGenerator.exe -m pip show <package>
```

这会重新启动 GUI，新进程又继续做依赖检查，形成无限多开。现已：

1. 冻结环境跳过 `pip show` fallback；
2. 冻结环境拒绝 `pip install`/升级；
3. 增加单实例锁作为兜底。

## 安装位置

默认按用户安装到：

```text
%LOCALAPPDATA%\Programs\MSDS Generator
```

无需管理员权限；目录可写，业务数据库会保存在程序目录下。

## 签名

当前安装包未做 Authenticode 代码签名。正式分发前建议使用代码签名证书签名 `MSDSGenerator.exe` 和安装程序，避免 SmartScreen 警告。
