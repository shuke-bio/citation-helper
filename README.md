# 文献引用助手 (Citation Helper)

把下载好的文献 PDF 拖进来，选一个期刊格式，一键生成能直接粘进正文 References 的规范引用列表。

Windows 10 / 11 64 位 · 免安装 · 全本地解析 · 免费使用

![界面](assets/screenshot.png)

---

## 下载

| 方式 | 链接 |
|---|---|
| 在线下载页 | [shuke-bio.github.io/citation-helper](https://shuke-bio.github.io/citation-helper/) |
| 最新版压缩包（直链） | [citation-helper_v2.7_win64.zip](https://github.com/shuke-bio/citation-helper/releases/latest/download/citation-helper_v2.7_win64.zip) |
| 全部版本 | [Releases](https://github.com/shuke-bio/citation-helper/releases) |

**v2.7 · 59.7 MB · ZIP 已包含全部运行库**

SHA256（大写）:

```
C0C4A792297CA11AAE7513517B40346AD1EDC56F6B57100648C8B84D97586D89
```

校验方法（在 ZIP 所在目录打开 PowerShell）：

```powershell
Get-FileHash .\citation-helper_v2.7_win64.zip -Algorithm SHA256
```

### 使用

1. 解压到**新的空文件夹**（不要覆盖旧版本目录，也不要直接在压缩包里双击运行）。
2. 双击 `文献引用助手.exe`。
3. 把 PDF 拖进左侧虚线框，或直接拖文件夹；支持 PDF / RIS / NoteExpress / EndNote(.enw)，重复文献自动去重。
4. 右上角选目标期刊，点「复制带格式」粘进 Word，或点「导出」存成 .docx / 纯文本 / RTF / HTML。

Windows 可能提示「SmartScreen 无法扫描」——未购买代码签名证书的正常现象，点「更多信息 → 仍要运行」即可；程序不上传任何文件，只向 Crossref 发查询。

---

## 功能

- **批量导入**：PDF、RIS、NoteExpress、EndNote(.enw)、知网与 PubMed 文本粘贴，一次几十上百篇。
- **自动取字段**：先从 PDF 文本里定位 DOI，再走 Crossref 换权威元数据（题名、全部作者、年份、卷期页、文章号、DOI）；断网时退回本地解析。
- **实时预览**：选完格式立刻看到最终效果，改标签顺序同步刷新。
- **标签自由编排**：题名、作者、年份、年月日、刊名、刊名缩写、卷、期、卷(期)、页码、起始页、终止页、文章号、DOI、出版者、出版地，以及逗号/句点/分号/冒号/括号/连字符/斜杠、`et al.`、`等` 等标点标签，拖拽调序。
- **作者数量严格截断**：选「作者（前 3 位）/前 N 位/前 10 位」时，超过 N 位一律只保留前 N 位并补 `et al.` / `等`，不会被期刊默认阈值放行成全部作者。
- **字段互斥去重**：同一字段在序列中只保留一个，同义标签（题目/英文题目、期刊全称/缩写、年份/年月日、卷号/卷(期)、页码/起始页/终止页、作者全部/前 3 位/前 10 位/前 N 位/第一作者/通讯作者）自动互斥替换。
- **中文期刊**：内置《遗传》《作物学报》《植物遗传资源学报》《生物技术通报》等 11 个中文核心格式，条目可在「校对」里补卷期页。
- **导出**：Word(.docx) 已按宋体 + Times New Roman、悬挂缩进、两端对齐排好；另有纯文本、RTF、HTML；「复制带格式」粘贴保留刊名斜体。
- **深浅两套皮肤**：标签按分组着色（题录蓝、作者紫、标识青、标点灰、结构橙），系统深色模式下不会变黑底。
- **排序**：按导入顺序 / 作者 / 年份 / 标题，支持中文在前·英文在后（各组按第一作者拼音/字母、同作者再按年份），自动编号。

## 支持的期刊模板（49 个）

英文刊只收中科院 2025 分区表一区、二区（二区仅保留 8 本最常用的），三区四区不收录。

- **中科院一区（24）**：Plant Cell、Plant Physiology、New Phytologist、Molecular Plant、The Plant Journal、Plant Biotechnology Journal、Plant, Cell & Environment、Nature Plants、Trends in Plant Science、Plant Communications、Journal of Integrative Plant Biology、Science China Life Sciences、Annual Review of Plant Biology、Plant Diversity、Plant Phenomics、Horticultural Plant Journal、The Crop Journal、Theoretical and Applied Genetics、Rice、Journal of Integrative Agriculture、Field Crops Research、Pest Management Science、Postharvest Biology and Technology、Agriculture, Ecosystems & Environment
- **中科院二区（8）**：Journal of Experimental Botany、Annals of Botany、Plant Science、Frontiers in Plant Science、BMC Plant Biology、Plant Cell Reports、Environmental and Experimental Botany、Journal of Plant Physiology
- **中文核心（植物类，11）**：遗传、作物学报、植物遗传资源学报、生物技术通报、中国农业科学、植物学报、分子植物育种、中国水稻科学、农业生物技术学报、植物生理学报、园艺学报
- **通用（6）**：GB/T 7714-2015、APA 7、Vancouver、Harvard、Nature 通用、Science 通用

有官方 CSL 样式的期刊（Plant Physiology、New Phytologist、Molecular Plant、The Plant Journal、PBJ、PCE、JXB、Annals of Botany、Science China Life Sciences、Pest Management Science 等）模板按 CSL 渲染样例反推、逐字符校对；其余按出版社通用风格（Elsevier / Springer / Wiley / OUP / Cell Press / Nature / ACS / BMC）实现。作者截断规则示例：

| 期刊 | 触发截断 | 截断后保留 |
|---|---|---|
| Plant Cell / Plant Physiology | ≥11 位 | 前 10 位 + et al. |
| New Phytologist / Molecular Plant | ≥11 位 | 前 10 位 + et al. |
| The Plant Journal | ≥10 位 | 前 3 位 + et al. |
| PBJ / PCE | ≥8 位 | 前 6 位（PCE 再补末位作者） |
| JXB | ≥11 位 | 前 3 位 + et al. |
| Annals of Botany | ≥7 位 | 前 3 位 + et al. |
| 中文核心 / GB/T 7714 | ≥4 位 | 前 3 位 + 等 / et al. |

完整清单见 [49个期刊模板清单.md](49个期刊模板清单.md)。

---

## 从源码运行

```bash
python -m venv .venv
.venv\Scripts\activate
pip install PySide6 python-docx PyMuPDF
python main.py
```

要求 Python 3.10+。

## 重新打包（Windows）

```powershell
python -m PyInstaller --noconfirm --windowed --name "文献引用助手" `
  --icon "assets\app.ico" --add-data "data;data" --add-data "assets;assets" `
  --hidden-import docx main.py
pwsh -ExecutionPolicy Bypass -File tools\slim_dist.ps1
```

`dist\文献引用助手\` 整目录压缩成 ZIP 即为发行包。

## 改模板

编辑 `tools/make_template_library.py` → `python tools/make_template_library.py` 重新生成 `data/templates.json` → 跑 `python tests/test_templates.py` 与 `python tests/health_check.py` 验证。

## 检查更新

「检查更新」读取 `data/update.json` 里的 `update_url`。若返回的新版本号高于当前版本且含下载地址，程序会自动下载安装包、按 `sha256`/`size` 校验、替换程序目录并重启；失败时按钮会变为「重试下载」。更新源需返回：

```json
{"version": "2.7", "url": "https://.../releases/tag/v2.7", "download_url": "https://.../citation-helper_v2.7_win64.zip", "sha256": "...", "size": 62548713, "notes": "更新说明"}
```

若只有 `version`/`url`（无 `download_url`/`zip_url`），则回退为显示「打开发布页」。v2.5/v2.6 没有下载器，需手动下载一次 v2.7，之后才能使用应用内一键自动更新。

`version.json` 已放在仓库根目录，可按需挂到任意可访问的静态地址（GitHub Pages、jsDelivr、自有服务器）。

---

## 下载页（官网单页）

`下载页/index.html` 就是官网首页：改完 push 到 `main`，`.github/workflows/pages.yml` 会自动部署到
<https://shuke-bio.github.io/citation-helper/>（约 30 秒），不需要再手动上传到任何托管平台。

按钮指向 `releases/latest/download/` 直链，因此**换版本只需发新 Release 并改页面上的版本号与 SHA256**，链接本身不变。

## 目录结构

```
main.py                    入口
core/                      解析与格式化引擎
  models.py                Reference / Author
  pdfmeta.py               PDF 文本抽取、DOI 定位、中文题名猜测
  crossref.py              Crossref 查询（限速 + 重试）
  openalex.py / nlm.py     OpenAlex / PubMed 元数据回补
  authors.py               作者姓名格式化与各刊截断规则
  tags.py                  标签体系与渲染
  formatter.py             纯文本 / HTML / RTF 输出
  docxexport.py            Word(.docx) 输出
  journaldb.py             刊名缩写（LTWA + 常用刊映射）
  ris.py                   RIS / NoteExpress 解析
  templatelib.py           模板库读写
  pipeline.py              并发调度
  paths.py                 源码 / 打包后的资源定位
ui/                        PySide6 界面（主题、主窗口、校对对话框）
data/templates.json        49 个期刊模板
data/csl/                  CSL 样式文件
data/update.json           更新源配置
tools/                     模板生成、图标、截图、打包瘦身脚本
tests/                     健康检查、端到端、引擎与界面测试
下载页/index.html          官网单页（下载、功能、FAQ）
```

## 第三方组件

| 组件 | 许可 | 用途 |
|---|---|---|
| [PySide6](https://www.qt.io/qt-for-python) | LGPL-3.0 | 图形界面 |
| [PyMuPDF](https://pymupdf.readthedocs.io/) | AGPL-3.0 | PDF 文本抽取 |
| [python-docx](https://python-docx.readthedocs.io/) | MIT | Word 导出 |

本仓库自身代码以 MIT 许可发布；第三方组件仍受各自许可约束（PyMuPDF 为 AGPL-3.0，发行二进制时须一并提供源码，本仓库即为源码）。

## 免责声明

本工具仅用于整理参考文献格式，元数据由 Crossref 等公开接口提供，**引用前请自行核对卷期页与作者**。因格式错误导致的投稿问题，作者不承担责任。

识别不准、模板缺失、格式建议，欢迎提 [Issue](https://github.com/shuke-bio/citation-helper/issues)。
