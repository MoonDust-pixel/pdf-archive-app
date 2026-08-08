# PDF 归档整理桌面应用（v3）

Windows 桌面应用（exe），脱离 AI 使用；应用内维护一棵「归档科目树」，手动完成 PDF 归档与总册合并生成。

## 目录结构

```
pdf_archive_app/
├── run_app.py               # 顶层入口（打包与脚本模式）
├── app/
│   ├── core/                # 数据/归档/总册（无 GUI 依赖）
│   │   ├── data.py          # 科目树 + 自动编号 + json 持久化
│   │   ├── archive.py       # 查重（文件名+大小）、移动
│   │   └── merge.py         # A4 缩放 + 完整目录封面 + 页码 + 总册
│   ├── ui/                  # PySide6 界面
│   │   ├── main_window.py
│   │   └── dialogs.py
│   └── main.py              # QApplication 入口
├── tests/                   # 无头测试 + GUI 冒烟
├── demo/                    # 演示数据 + 总册截图
├── build_app.py             # PyInstaller 打包脚本
└── requirements.txt
```

## 数据布局

应用根目录（默认本地路径，可在设置里修改）：

```
<应用根>\
├── <项目1>\                    ← 每个「项目」独立（类会计账套）
│   ├── 成册\归档总册.pdf        ← 该项目总册（A4 贴顶 + 多页目录 + 页码）
│   ├── 原始件\
│   │   ├── 1.1.1\*.pdf         ← 每个叶子科目一个子目录
│   │   └── ...
│   └── 应用数据.json            ← 科目表 / 文件顺序 / 设置
└── <项目2>\...
```

## 使用

### 脚本模式（开发/调试）

```bash
PYTHONIOENCODING=utf-8 python run_app.py
```

### 打包后

直接双击 `dist\PDF归档整理.exe` 运行。

### 应用根目录配置

启动时的「应用根目录」按以下优先级确定（失效可在注册表清除 / 设置环境变量后以新值重写）：

1. 环境变量 `PDF_ARCHIVE_ROOT`
2. Windows 注册表 `HKCU\Software\MoonDust\PDF归档整理\archive\root`（首次运行自动写入）
3. 代码内默认值

## 核心规则

| 维度 | 行为 |
|---|---|
| 科目建模 | 三级：材料 → 公司 → 单据类型（合同/发票/对账单），编号自动生成（1.x.x），存节点不重排 |
| 归属 | 手动选科目（树形选择器，类似会计软件） |
| 排序 | 应用内文件列表 ↑↓ 调整（持久化），调整后总册自动重建 |
| 查重 | 文件名 + 大小，相同跳过并弹「已跳过清单」（含非 PDF / 无效文件） |
| A4 统一 | 总册内等比缩放 + 贴顶 + 下方留白 + 左右居中；原始件不动 |
| 总册 | 一个总册，完整目录封面 + 全册页码，增量更新覆盖 |
| 删科目 | 仅从树中移除（磁盘文件保留），总册自动重建 |
| 数据安全 | 应用数据.json 原子写入（临时文件+替换），带格式版本号，损坏时提示 |

## 测试

```bash
# core 无头测试（数据/归档/总册）
PYTHONIOENCODING=utf-8 python tests/test_core.py

# GUI 冒烟（offscreen，需要 PySide6）
QT_QPA_PLATFORM=offscreen PYTHONIOENCODING=utf-8 python tests/test_gui.py
```

## 打包

```bash
python build_app.py
```

产物：`dist\PDF归档整理.exe`（单文件，约 60–100MB）。首次启动会解压到临时目录（耗时数秒）。

## 依赖

- Python 3.13（受管 venv）
- PySide6 ≥ 6.6
- PyMuPDF ≥ 1.24
- PyInstaller ≥ 6.0（仅打包时）
- 中文字体：自动加载 `C:\Windows\Fonts\msyh.ttc` / `simhei.ttf` / `simsun.ttc`

## 备注

- GUI 截图因 Qt offscreen 平台在 Windows 上对 CJK 字体渲染有限制（仅在 headless 测试时显示为方块），**实际双击 exe 在真实桌面运行中文显示正常**。
- 首次运行会在应用根目录创建默认项目与目录结构；首次启动可能稍慢。