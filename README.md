# WatchMark · 追剧标记

A tiny Windows app that remembers **where you stopped watching** — across sites, across weeks, without relying on any platform's watch history.

一个只做一件事的小工具：**记住每个作品你看到哪儿了**。粘贴链接，回车，进度入库；下次想继续，搜一下就能找回。

![主界面](docs/screenshots/main.png)

## 为什么需要它 / Why

平台自带的观看历史有两个问题：会被你后来看的视频**挤到列表深处**，以及**换站、换账号、会员过期就消失**。当你想在两周后继续看《名侦探柯南》第 612 集时，那个"第 612 集"往往找不回来了。

WatchMark 的做法是把**作品名 + 进度**当作记录本身，链接只是附带的跳转入口。域名变了、链接失效了，进度照样在。

## 功能 / Features

- **粘贴即记录**：支持纯链接，也支持从 App 复制的**整段分享文案**（标题往往就在文字里，成功率最高）
- **自动解析**：B站 视频/番剧直接拿标题、第几集、分 P、UP 主；抖音、小红书、公众号尽力而为
- **自动去重**：B站认 BV/ep/ss 号，抖音认视频 ID，小红书认笔记 ID，网页认 URL —— 换短链再贴也不会重复
- **三条件筛选**：来源（B站/小红书/抖音/公众号/网页/其他）× 状态（在看/搁置/看完/弃了）× 关键词搜索，来源按钮上直接显示条数
- **导入时间 / 导入时长**：每条记录什么时候加进来的、已经存了多久，一眼看到
- **可靠的备份**：数据跟着程序走（便携），每日 JSON 快照 + 手动导出导入，重装系统也能恢复
- **纯本地**：不登录、不上传、不需要账号，断网也能查看和编辑

## 截图 / Screenshots

| 主界面 | 按来源筛选 | 编辑记录 |
|---|---|---|
| ![main](docs/screenshots/main.png) | ![filter](docs/screenshots/filter.png) | ![edit](docs/screenshots/edit.png) |

## 平台支持情况 / Platform support

自动解析的能力**因站而异**，这里如实说明，免得你上线后发现不对：

| 平台 | 能自动拿到 | 说明 |
|---|---|---|
| **B站 番剧/影视** | 剧名、第几集、总集数、封面 | 走公开接口，最可靠 |
| **B站 普通视频/分P** | 标题、UP 主、P几/共几P、封面 | `?p=14` 能直接算出第 14 个分P |
| **抖音** | 标题 + 集数 | 必须粘**整段分享文案**；只粘纯链接只能拿到视频 ID |
| **小红书** | 标题（可能被平台截断） | 未登录会被跳转登录页，标题常来自分享摘要 |
| **公众号** | 文章标题 | 实验性支持，链接失效时需手填 |
| **其他网页** | 页面标题 | 自动剔除"首页""Releases"这类无意义词 |
| 需要登录才可见的内容 | —— | 拿不到，手动填一次即可 |

> 解析失败不是死路：程序会先用占位名入库，你双击卡片改个名字就能继续用。**核心价值不依赖解析成功。**

## 快速开始 / Quick start

### 方式一：下载 exe（推荐）

到 [Releases](../../releases) 下载 `WatchMark.exe`，双击运行。

- 首次启动约 3–5 秒（单文件程序要先解包，正常现象）
- 未做代码签名，Windows 可能提示"已保护你的电脑" → 点「更多信息」→「仍要运行」
- 想要更稳妥可以等一次杀软扫描，或自己从源码打包

### 方式二：从源码运行

需要 Python 3.10+（开发环境为 3.12）：

```bash
pip install -r requirements.txt
python app/main.py
```

### 方式三：自己打包 exe

```bash
pip install pyinstaller
cd app
pyinstaller --noconfirm --clean --windowed --onefile --name WatchMark main.py
# 产物：app/dist/WatchMark.exe
```

## 怎么用 / Usage

1. 打开程序，输入框自动获得焦点
2. 复制视频地址（或整段分享文案），`Ctrl+V` 粘贴
3. 按 `Enter` —— **立刻入库**，标题在后台补全（卡片先显示"解析中…"，1 秒左右变成真名），不用等
4. 想继续看：搜剧名 → 点「打开」用默认浏览器打开上次的链接

快捷键：`Ctrl+F` 搜索，`Esc` 回到粘贴框。

进度栏是**自由文本**，不强制数字：`第 612 集`、`P14 / 45`、`第 3 章`、`看到一半` 都行。

## 数据存在哪里 / Where is my data

便携模式，数据就在程序旁边：

```
WatchMark.exe
data\
├── data.db                        主库（SQLite）
├── backups\
│   └── watchmark-2026-12-02.json  每日快照，保留最近 30 份
└── config.json                    设置（改过备份目录才生成）
```

- **拷贝整个文件夹 = 备份全部数据**，换电脑拷过去双击就能继续用
- 只复制 exe 不带 `data\` 会被当成新环境，建一个空库
- 建议把「备份设置」指向 OneDrive / 坚果云 / 移动硬盘，等于免费异地备份
- 数据目录不可写时（例如放进 `C:\Program Files\`）会自动退回 `%APPDATA%\WatchMark`

## 已知限制 / Known limitations

- **平台接口随时会变**：B站/抖音都改过接口，解析失效属于正常范围，不是程序坏了
- **抖音只粘纯链接拿不到标题**：详情页是 JS 空壳，服务端不返回内容
- **小红书标题可能被截断**：平台侧限制
- **公众号为实验性支持**
- 仅在 Windows 上验证过（Win10/11）
- 「弃了」状态目前没有独立筛选按钮，只能在「全部」里看到

## 免责声明 / Disclaimer

本项目用于**记录个人观看进度**，不下载、不缓存、不转存任何视频内容，不绕过登录、付费或版权保护，也不提供任何内容的获取渠道。

解析功能仅读取公开页面的标题等信息。使用者应自行遵守所在平台的服务条款与当地法律。

## 许可证 / License

代码以 **MIT** 协议开源，见 [LICENSE](LICENSE)。

界面基于 **PySide6 / Qt**，其许可证为 **LGPLv3**。打包分发时请遵守 LGPL 的要求：保留 Qt 许可证声明，并提供重新链接/替换 Qt 库的方式（本项目提供完整源码与打包命令，即满足这一条件）。

## 开发 / Development

```
app/
├── main.py              入口（--selftest 可做无界面冒烟测试）
├── core/
│   ├── parser.py        链接解析：B站/抖音/小红书/公众号/通用网页
│   ├── store.py         SQLite 存储、便携目录、配置
│   └── backup.py        JSON 快照、导入导出
└── ui/
    ├── main_window.py   主窗口、卡片、筛选、编辑对话框
    └── theme.py         深色主题 QSS
tools/
├── probe.py             命令行解析测试：python tools/probe.py <链接> [...]
└── make_screenshots.py  生成 README 截图（离屏渲染，不弹窗）
prototype/index.html     最早的界面原型（纯静态，可浏览器打开）
docs/ROADMAP.md          需求与进展记录
```

新增一个平台只需要两步：在 `core/parser.py` 的 `detect()` 里识别域名，写一个 `_parse_xxx()` 返回 `{platform, uid, title, num, unit, total}`；UI 无需改动。

## 贡献 / Contributing

发现解析失效，最有用的报错方式是提供**一条真实链接**（可把标题部分打码）和期望的结果。欢迎开 Issue。

## 更新日志 / Changelog

- `v0.1.0` 粘贴记录、B站/抖音/小红书解析、去重、搜索与筛选、来源分类、导入时间与时长、便携数据与快照备份
