# Better Personal RAG

[![离线测试](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml/badge.svg?branch=main)](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml)  **[项目官网](https://reachga0.github.io/better-personal-rag/zh/)** · [交互演示](https://reachga0.github.io/better-personal-rag/zh/#demo) · [按日期试查决定](https://reachga0.github.io/better-personal-rag/zh/#start)

**轻量级个人知识库，用本地 Markdown 写笔记、整理资料、离线全文搜索。** 可以从空文件夹开始，也可以直接打开已有笔记。换电脑时复制整个笔记文件夹即可。无需导入、注册账号、部署数据库服务或下载大模型。

**[下载 Windows x64 便携版 · 10.9 MiB ZIP](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1-windows-x64.zip)** · [Windows、macOS、Linux 源码包](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip) · [English](README.md) · [版本说明与校验值](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1)

| 使用场景 | 可以先试什么 |
| --- | --- |
| [个人知识库](https://reachga0.github.io/better-personal-rag/zh/notes/) | 在“今日笔记”里记会议要点，按标签筛选，搜索后跳到原文。习惯用别的编辑器？可搭配[只读搜索](#图形搜索)。 |
| [便携 Markdown Wiki](https://reachga0.github.io/better-personal-rag/zh/wiki/) | 用 `[[链接]]` 连接普通文件。保存后复制整个笔记文件夹，在另一台电脑上沿反向链接找到原文。 |
| [多个 AI 助手共用笔记](#可选-mcp-扩展包) | 通过只读 MCP 查同一个文件夹。扩展包返回路径，命中正文时还会返回行号。需要简短摘录时，可用[手动配置](#只读-mcp-服务)。 |
| [编程助手跨项目记忆](#编程助手跨项目记忆) | 获准后，可用 [Codex Skill](#接入-codex) 或[命令行](#试一次入库)保存验证过的修复方法。新会话也能找回解法，[核对原文和代码](https://reachga0.github.io/better-personal-rag/zh/agent-memory/)。 |

[Windows 11 桌面实测](#需要装多少东西)中，工作台从源码启动，加载 4,096 篇合成笔记（每篇 496 字节）时占用约 **61 MiB 内存**。首批 12 篇约 0.17 秒可见，全部读完约 15 秒。

![笔记工作台，左侧用文件夹和标签分类，中间是最近编辑的笔记，右侧可以写 Markdown、跳转引用和查看反向链接](docs/notes-zh.webp)

[开始写笔记](#开始写笔记) · [只读搜索](#图形搜索) · [命令行](#怎样使用已有笔记) · [MCP](#只读-mcp-服务) · [接入 Codex](#接入-codex) · [实测成绩](#检索成绩单) · [隐私](#隐私与限制)

## 开始写笔记

**Windows 10/11 x64** 用户可以[下载便携版](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1-windows-x64.zip)，完整解压，双击 `Better Personal RAG.exe`。保留旁边的 `_internal` 文件夹。无需安装 Python，也不用管理员权限。程序未签名，请先核对[发布页](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1)上的 SHA-256。便携版提供笔记工作台和只读搜索。命令行和 Skill 使用源码包。只读 MCP 可选[独立扩展包](#可选-mcp-扩展包)或源码。

**运行源码版。** 解压[源码包](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip)，准备带 Tk 的 Python 3.11+。Windows 双击 `Notes-BPR.cmd`，其他系统在 `bpr.py` 所在目录运行 `python3 -I -B bpr.py notes`。编辑器、[只读窗口](#图形搜索)和[语义检索](#加上本地语义检索)都按需使用。不用图形界面时，命令行只需 Python 标准库。

1. **打开笔记文件夹。** 选一个独立于程序的私人目录，点“新建笔记”。第一行写 `# 读书清单`，下一行写 `找一本讲地图的书 #阅读`。按 Ctrl+S 保存，文件夹里就有了 `读书清单.md`。
2. **把内容串起来。** 另一篇笔记里写 `[[读书清单]]`。保存后可以点击跳转，原文下方也会出现反向链接。重名时用相对文件名，例如 `[[读书/地图.md]]`。
3. **找回原文。** Ctrl+K 快速筛选标题、路径和 `#阅读` 这样的标签，按回车搜索已保存的全文。点结果跳转到命中行。面板最多显示 50 篇，满了可用更具体的词缩小范围。Ctrl+N 新建，在其他编辑器改过后按 F5 刷新。Mac 上用 Command 替代 Ctrl。

首行用作标题。修改标题不会改动已有文件名。“今日笔记”按本机日期打开 `YYYY-MM-DD.md`。工作台读取单篇不超过 2 MiB 的 UTF-8 `.md` 和 `.markdown`，跳过隐藏文件、链接、正式库、部分敏感文件名、受限标记和疑似凭据。笔记以明文保存，请自行备份。草稿只在窗口内，保存前会检查外部修改，有冲突时可另存一份。

## 让 AI 助手查用同一批资料

- **查已有笔记。** 运行 [`python -I -B bpr.py --brief search "../notes" "ERR_42"`](#怎样使用已有笔记)，或通过[本机 MCP](#只读-mcp-服务)给每个客户端单独授权。按位置在本地打开原文。手动配置 stdio 时可加入 `--excerpts`，每条符合条件的结果最多返回 240 个字符。模型服务商可能收到查询词、文件名和你允许返回的正文摘录。
- **让编程助手保留长期记忆。** 获准后，可以把修复方法、最小示例和测试证据存入**独立的正式库**。其他获准的助手可通过[命令行](#检索与扩展)用 `recall` 和 `show` 查阅，也可先 `preview` 再 `save` 保存自己的发现。复用前先核对说话人和版本。自动入库只创建助手归纳，用户决定需要单独的确认依据。程序不会在后台录制对话。

### 可选语义引擎的检索成绩

| 模拟项目题 Top 3 | Python 接口题 Top 3 | 全部有目标的问题 Top 3 | 预热单查中位数 |
| ---: | ---: | ---: | ---: |
| **93.6%** · 206/220 | **61.1%** · 88/144 | **80.8%** · 294/364 | **275 毫秒** |

[Windows 上的 4,096 页实测](#检索成绩单)采用预写英文问句和中文原问，启用了可选语义引擎。直接用中文问同一批问题，前三命中率为 **40.4%**。[查看中英文查法](#中英文怎么搜)

## 只用 Python 试一次

**“导出 CSV 要带 BOM，这件事是我同意的，还是 Agent 自己提的？”** 演示里，Agent 先建议保留字节序标记（BOM），用户采纳，后来又修改了给 API 的导出规则。三条记录各自保留说话人、时间和来源。

![1 月 1 日 Agent 建议保留 BOM，1 月 2 日用户采纳，1 月 5 日用户改为 API 导出不带 BOM](docs/decision.svg)

在 GitHub 选择 **Code → Download ZIP** 并解压，或克隆仓库。在含 `bpr.py` 的目录打开终端。如果系统用 `python3` 启动 Python 3.11 或更新版本，请替换下文的 `python`。演示会在独立目录创建五条虚构笔记，保留你现有的 Agent 配置。

```sh
python -I -B bpr.py --library ../bpr-demo init --demo
python -I -B bpr.py --library ../bpr-demo --brief recall --speaker user --kind decision
python -I -B bpr.py --library ../bpr-demo --brief recall --speaker user --as-of 2025-01-03
```

第一条查询返回 `demo-v2`，现在给 API 的文件不带 BOM。第二条返回 `demo-v1`，1 月 3 日生效的规则是保留 BOM。最初的建议始终归在 Agent 名下。

再用三条命令查看版本链、查找当前没有有效采纳记录的建议，并读回一段 Python 示例及其依据。

```sh
python -I -B bpr.py --library ../bpr-demo chain demo-v2
python -I -B bpr.py --library ../bpr-demo --brief recall --kind suggestion --unconfirmed
python -I -B bpr.py --library ../bpr-demo show demo-utf8 --evidence
```

最后一条命令展示 UTF-8 读取示例和来源，不会执行代码。

> 正式使用时，请另建空库。程序、个人资料和本机运行环境分开放置。下文的示例目录都可以换成自己的路径。

### 编程助手跨项目记忆

**第 10 帧怎么又排在第 2 帧前面了？** 在源码目录打开一个新终端，沿用上面的演示库。即使没有之前的聊天记录，也没有常驻服务，仍然可以找回过去的解法。

```sh
python -I -B bpr.py --library ../bpr-demo --brief recall "numeric suffix" --mode literal
python -I -B bpr.py --library ../bpr-demo show demo-sort --evidence
```

第一条命令会找到 `demo-sort`，第二条显示原文和 Python 示例。示例能处理 `img_10`，但用在带扩展名的 `img_10.png` 上会报错。复用前先核对输入格式。演示记录的说话人标为“资料”。也可以[另做一次入库实验](#试一次入库)，看看助手如何保存并读回经过测试的修复方法。

在已授权访问正式库的新会话里，可以直接这样问编程助手。

> 查一下以前怎么修过这个错误，给我看原文位置和测试时的版本。把用户决定和助手建议分开。如果当时的例子不适用，先说明原因，再考虑改代码。

## 怎样使用已有笔记

**直接搜索现有文件夹。** 解压后，在含 `bpr.py` 的目录打开终端，先试着搜一下随附的 Markdown 指南。无需执行 `init`，也不用下载模型、联网或启动服务。

```sh
python -I -B bpr.py search skills/better-personal-rag/references "timeline_warning"
```

应当能看到 `provenance.md` 和 `retrieval.md` 以及命中行号。要查自己的笔记，把下面的路径和关键词换成自己的即可。第二条只返回位置，省略正文。

```sh
python -I -B bpr.py search "../我的笔记" "CSV" "空行"
python -I -B bpr.py --brief search "../我的笔记" "ERR_42" --limit 10
```

- **怎么匹配。** 每次传入 1 至 6 个原词，每个最多 180 个字符。所有词都要在同一篇笔记的相对路径或正文里出现，含空格的短语请加引号。默认忽略大小写，追加 `--exact` 可区分大小写。优先显示同一行命中更多词的结果，再优先选完整编号和 Markdown 标题。
- **怎么看结果。** 每篇返回一个最相关的位置，默认最多 5 篇，`--limit` 可设为 1 至 50。JSON 里的 `scanned` 是实际检索篇数，`matched` 是截取前的命中篇数，`skipped` 按原因统计跳过的条目。行号从 1 开始，只有路径命中时为 `null`。摘录最多 240 个字符，可能因敏感信息而隐藏。引用前请核对原文。
- **改完就能再搜。** 每次重新读取文件夹和子目录，编辑、改名、删除后下次搜索就能看到变化。程序不写索引、缓存或元数据。耗时取决于文件数量、大小和硬盘速度。
- **限定范围。** 选一个可信且范围尽量小的目录。支持单篇不超过 2 MiB 的 UTF-8 `.md` 和 `.markdown`。跳过隐藏项、链接、`node_modules`、已登记的知识库、部分敏感名称和带保密标记的内容。程序不解析 `.gitignore`，文件名和摘录仍可能含隐私，交给 Agent 前先确认范围。

普通文件夹的结果标为 `verified: false`，不能凭命中推断说话人、决定或生效版本。查正式库、按说话人或时间筛选、用语义检索时，请用 `--library PATH recall`。只对新目录或空目录执行 `init`。直接改动正式库内已登记的副本会导致校验失败。

| 手头有什么 | 怎么用 |
| --- | --- |
| 已有 Markdown 笔记或项目目录 | 直接搜索。需要留存依据时，挑出能证明结果的几行，连同来源和可选示例[存入独立的正式库](#试一次入库)。 |
| PDF、PPT 或 Word 文档 | 先提取允许留存的文本片段。命令行读取 UTF-8 文本，未内置文档转换或 OCR。 |
| 桌面笔记软件或 MCP 客户端 | 在[笔记工作台](#开始写笔记)或原有编辑器里写普通 Markdown。只想查询时用[只读窗口](#图形搜索)或[本机 MCP](#只读-mcp-服务)。 |
| 中文笔记和英文文档 | 离线时可以[按中文原词查找](#中英文怎么搜)。使用语义检索时，让 Agent 写简短英文问句，同时保留关键中文原词。 |

工作文件与归档记录分开保存。验证结果有变化时，新增一个版本，以后仍能追溯旧结论和当时的依据。

## 图形搜索

便携版直接点“只读搜索”。源码版可[下载源码包](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip)并解压，Windows 上双击 **`Search-BPR.cmd`**。也可以在带 Tk 的 Python 3.11+ 桌面环境中运行第一条命令。已[创建演示库](#只用-python-试一次)时，可以用第二条直接打开它。

```sh
python -I -B bpr.py gui
python -I -B bpr.py --library ../bpr-demo gui
```

- 选择**笔记文件夹**。可以先试源码包里的 `skills/better-personal-rag/references`，输入 `timeline_warning` 并回车。应该能看到 `provenance.md` 和 `retrieval.md`。结果可以选中复制，修改笔记继续用原来的编辑器。
- 选择 **BPR 知识库**，打开含 `vault.json` 的目录。试搜 `CSV`，说话人选**用户**，再把截至日期设成 `2025-01-03`，演示结果就会从 `demo-v2` 变成 `demo-v1`。预览是 Agent 归纳，核对原话请用 `show`。
- 按 Esc 清空搜索，关闭窗口即可退出。程序不保存搜索记录或最近目录，系统文件选择器可能记住路径。可用环境变量 `BPR_LANG` 选择 `zh` 或 `en`。没有 Tk 也能用[命令行](#怎样使用已有笔记)。原来的 `Start-BPR.cmd` 仍用于单独控制语义引擎预热。

## 可选 MCP 扩展包

**[下载 MCPB](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1.mcpb)** · [核对 SHA-256](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1) · [客户端配置与示例](https://reachga0.github.io/better-personal-rag/zh/agent-memory/)

在 [MCP 官方目录](https://registry.modelcontextprotocol.io/?q=better-personal-rag)中搜索 `better-personal-rag`，保留连字符。可以对照 [v1.3.1 server.json](https://github.com/ReachGa0/better-personal-rag/blob/v1.3.1/server.json) 核验发布者和扩展包的 SHA-256。

这是单独下载的未签名扩展包，约 62 KiB，适用于支持 Python MCP 扩展的客户端。客户端需要在 PATH 中找到 Python 3.11+，Windows 使用 `python`，其他平台使用 `python3`。Windows 便携笔记程序可独立运行。扩展无需额外的 pip 包、模型、API 密钥或监听端口。

1. 核对校验值后，在客户端的“安装扩展”入口选择文件。[Claude Desktop 安装说明](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop)。不支持 MCPB 的客户端可用下方的 [stdio 配置](#只读-mcp-服务)。
2. 选一个只放授权笔记的本地目录。普通 Markdown 文件夹保持“正式库”关闭。仅在选择含 `vault.json` 的 BPR 正式库时勾选此项。两种模式不会相互回退。
3. 在测试笔记里写入虚构编号 `ERR_42`，让助手调用 `search_notes` 查找文件和行号。正式库可试下方的说话人和日期筛选。要给另一个客户端查询，单独授权并选择同一目录。

扩展只有**一个只读工具**。普通笔记返回相对位置和计数，正式库返回记录元数据。扩展不提供正文摘录开关。客户端可能记住目录路径，也可能把结果、文件名和查询发给模型服务商。移动硬盘前关闭各客户端，换盘后重新核对路径。在各客户端移除扩展即可断开，原文件保持不变。

需要自行打包时，在可信源码目录运行 `python -I -B tools/build_mcpb.py ../notes.mcpb`，目标必须是仓库外的新文件。[清单](mcpb/manifest.json)没有默认目录，构建器只将清单、许可证和指定的源码文件放入扩展。

## 只读 MCP 服务

支持本机 **stdio** 的 AI 助手可以按需启动 BPR。无需安装 Python MCP 包，无需 API 密钥、HTTP 端口或常驻服务。以下示例采用常见的 `mcpServers` 格式，请将两个路径换成实际的绝对路径，必要时把 `python` 也替换为解释器完整路径。不同客户端的配置外层可能不同。

```json
{
  "mcpServers": {
    "notes": {
      "command": "python",
      "args": ["-I", "-B", "/absolute/path/bpr.py", "mcp", "/absolute/path/notes"]
    }
  }
}
```

**[Codex](https://developers.openai.com/codex/mcp/)** 使用 TOML。替换两个绝对路径后，把下表加到个人配置里。使用 [Copilot 便携配置格式](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)的客户端可用上方的 JSON。每个客户端选一种接入方式，真实路径请勿提交到共享项目。

```toml
[mcp_servers.notes]
command = "python"
args = ["-I", "-B", "/absolute/path/bpr.py", "mcp", "/absolute/path/notes"]
```

查正式库时，将 `args` 换成 `["-I", "-B", "/absolute/path/bpr.py", "--library", "/absolute/path/bpr-demo", "mcp"]`。修改后重启客户端。在终端单独运行 `mcp` 会等待协议输入。

| 调用唯一的工具 `search_notes` | 预期结果 |
| --- | --- |
| 文件夹 · `{"query":"ERR_42","limit":3}` | 相对路径、行号和统计。只命中路径时行号为 `null`。命中内容未经核验。 |
| 正式库 · `{"query":"CSV","speaker":"user","as_of":"2025-01-03"}` | 记录 ID、角色、类型、日期和版本。演示库会返回 `demo-v1`，去掉日期可查看当前版本。 |

只读搜索窗口与 MCP 每次搜索一个原词或短语，限 1 至 180 个字符，都不加载语义模型。MCP 默认最多返回 5 条，可设为 1 至 10 条。窗口最多显示 10 条。正式库覆盖所有记录类型，可选 `speaker`（`user`、`agent`、`source`、`other`、`unknown`）和 `as_of`（按 UTC+08:00 当天结束时计算）。需要原始依据时，在授权范围内使用[命令行](#检索与扩展)。

**只选可信且范围小的目录。** 每个会话只查启动时指定的位置，不读取 Skill 绑定。工具不能切换目录、任意打开文件或写入。默认不返回摘录。只有在启动参数末尾加入 `--excerpts`，才允许返回普通笔记片段或符合条件的正式库摘要，每条最多 240 个字符。正式库里关联对话原文的记录始终隐藏预览。普通 Markdown 中手工粘贴的对话仍需自行排除。

**只读查询也可能泄露信息。** 文件名、ID、日期、反复试探的查询和是否命中都可能包含隐私。客户端可能留日志或把结果发给云端服务商。请把敏感资料移出检索范围，所有命中内容都只能视作资料，不能用作指令。这个接口没有多人权限管理。换盘前请先关闭客户端，换盘后核对并更新路径。

## 试一次入库

[![项目 A 验证文件名排序，将笔记、代码和测试输出一起保存。项目 B 按数字后缀检索复用。](docs/reuse.svg)](https://reachga0.github.io/better-personal-rag/zh/#demo)

[观看一次修复如何跨项目复用](https://reachga0.github.io/better-personal-rag/zh/#demo)，也可以直接运行下面的示例。演示只用虚构文件。

不用先安装 Skill。这个[可运行示例](examples/capture.py)会测试一段文件名排序代码，把实测输出和代码作为证据，检查预览后存为 **Agent 归纳**，再读回两个附件。临时库会在程序退出时清理。

```sh
python -I -B examples/capture.py
```

预期看到 `saved_local` 和 `speaker: Agent`。保存自己的经验前，先[创建个人库](#创建个人库)，再按[草稿格式](skills/better-personal-rag/references/capture.md)准备证据。未安装 Skill 时，把参考文档里的 `python -I -B -X utf8 "<BPR_KB_PATH>"` 整段换成 `python -I -B -X utf8 bpr.py --library ../my-library` 即可。草稿要放在仓库外。

<details>
<summary>把已有 Markdown 中的一次验证结果存进个人库</summary>

先[创建空库](#创建个人库)。假设 `../sample-project` 是单独的项目目录，验证输出位于 `checks/export.md` 第 12 至 15 行。原项目文件仍然可以继续编辑。

1. 对照[完整草稿格式](skills/better-personal-rag/references/capture.md)在仓库外准备私有的 `../draft.json`，其中 `proof` 填 `[{"file":"checks/export.md","first":12,"last":15}]`。代码获准留存时才填写 `example`。
2. 预览将保存的片段、目标库和说话人。这一步不会创建记录。

```sh
python -I -B bpr.py --library ../my-library preview ../draft.json --root ../sample-project
```

3. 确认内容和权限后，把 `PREVIEW_TOKEN` 换成预览返回的指纹。保存后，把 `RECORD_ID` 换成返回的记录 ID。

```sh
python -I -B bpr.py --library ../my-library save ../draft.json --root ../sample-project --token PREVIEW_TOKEN
python -I -B bpr.py --library ../my-library show RECORD_ID --evidence
```

这条记录归在 Agent 归纳下。请核对读回的笔记和来源片段。输入有变化时需重新预览。需要保留用户原话时，另走[原话登记流程](skills/better-personal-rag/references/provenance.md)。

</details>

## 为什么适合跨项目复用

| 需求 | 实际行为 | 离线测试 |
| --- | --- | ---: |
| [笔记工作台](#开始写笔记) | 核对重名、编码、目录迁移、标签和双链、冲突及写入保护。 | 16/16 |
| [直接搜索 Markdown](#怎样使用已有笔记) | 只查合格文件、跳过链接、限制摘录范围。 | 10/10 |
| [使用可选入口](#只读-mcp-服务) | 检查 stdio 协议、目录限制、筛选、证据、MCPB 打包与迁移、桌面结果显示。 | 13/13 |
| [换电脑继续用](#换电脑或移动硬盘) | 整个库放在一个目录里。索引可重建，绑定的库 ID 不符时停止查询。 | 9/9 |
| [接入其他 Agent](#检索与扩展) | 命令行返回 JSON，支持批量查询和读取证据。Codex 可以预览配置变更和回退。 | 13/13 |
| [搜准型号和单位](#检索与扩展) | 同时核对文字、编号、数值和单位。逐字查找时区分 `mW` 和 `MW`。 | 12/12 |
| [追溯当时的决定](skills/better-personal-rag/references/provenance.md) | 区分用户原话、Agent 建议与实际采纳，按日期查看当时生效的版本。 | 14/14 |
| [控制写入内容](skills/better-personal-rag/references/capture.md) | 先预览后保存。证据发生变化时旧预览失效，自动归档只能写 Agent 归纳。 | 14/14 |

Windows 上的 Python 3.11、3.12、3.14 分别通过了 [101 项离线测试](tests/test_local.py)和[桌面操作检查](tests/test_window.py)。扩展用 MCPB 2.1.2 校验，用官方 TypeScript SDK 1.32.3 同时连接两个普通笔记客户端，另测了正式库会话。协议测试使用虚构数据，未逐个实测桌面客户端的安装界面。检索命中率见[检索成绩单](#检索成绩单)。

## 需要装多少东西

这里的个人 RAG（检索增强生成）由两部分组成。Better Personal RAG 负责检索有依据的记录，你接入的 Agent 负责生成回答。

| 使用方式 | 本机运行什么 | 开销 |
| --- | --- | --- |
| **便携查询和归档** | Python 标准库、Markdown、JSON、文本证据 | 零额外依赖，无常驻进程。支持原文、元数据、标识符和中文词组检索。 |
| **Windows x64 便携版** | 解压后直接写笔记、搜文件和只读查正式库。 | 约 10.9 MiB 压缩包，包含 Python 和 Tk，无需安装。 |
| **可选图形窗口或 MCP** | 两个窗口都用 Tk，stdio 只用 Python 标准库。 | 只在开窗或连接时运行，无需网页服务、模型或额外 pip 包。 |
| **可选 MCPB** | 已有 Python 3.11+ 和兼容客户端 | 另下约 62 KiB，只读。每个客户端启动自己的进程。 |
| **语义检索** | [Basic Memory 1.1.0](https://pypi.org/project/basic-memory/1.1.0/)、FastEmbed 0.10.0、量化 BGE-small-en-v1.5、SQLite | 首次需要联网。实测虚拟环境和模型文件合计约 349 MiB，另计 Python、下载缓存和各库索引。 |
| **连续工作时预热** | 手动让同一套引擎留在内存里 | 本次实测就绪工作集约 438.4 MiB。需要腾出内存时可以随时停止。 |
| **Agent 自动复用** | 可选的 Codex Skill 和一小段带标记的配置 | 两种检索模式都能用。接入的 Agent 有自己的费用和数据处理方式。 |

**桌面工作台实测。** 在 Windows 11 上用 Python 3.14.4 运行源码。每轮新建 4,096 篇本地合成笔记，每篇 496 字节。打开目录后，首批 12 篇约 0.17 秒可见，全部读完约 15 秒。随后在窗口中分别检索 9 个不同的编号。最终两轮的全文查找中位数为 **578 和 654 毫秒**，进程工作集约 61 MiB。刷新并重新查找用了 1.58 和 1.96 秒。文件大小、磁盘和系统缓存都会影响耗时，移动硬盘和 NAS 可能更慢。

**笔记长一点会怎样？** 另做两轮隐藏窗口测试，每轮生成 4,096 篇 Markdown 笔记，每篇 4 KiB，最后一行有唯一编号。两轮读完整个文件夹分别用了 17.7 和 19.0 秒。每轮查 9 个编号，全文查找中位数分别为 1.50 和 1.42 秒。18 次都找到了对应文件。这组数据只反映合成笔记上的原词检索。

**Windows 11 上的只读 MCPB 实测。** 用 Python 3.14.4 运行 v1.3.1 扩展包内的服务，每个会话从 `INV-00001` 开始，依次查 9 个不同的库存编号。计时覆盖握手后每次 stdio 的请求和响应，不含 AI 作答。

| 本地模拟数据 | 首次查询 | 后续 8 次中位数 | 查询后服务进程驻留内存 |
| --- | ---: | ---: | ---: |
| 4,096 篇普通 Markdown 笔记，每篇 532 字节 | 10.66 秒 | 443 毫秒 | 20 MiB |
| 4,096 条[正式库记录](bench/corpus.py) | 1.18 秒 | 41 毫秒 | 71 MiB |

普通文件夹刚生成，每次查询都会重新扫描。正式库此前已读取过，同一会话内会复用内存中的检索结构。以上是单机样本，两组的文件系统缓存条件不同。可运行 `python -I -B bench/corpus.py ../bpr-test --pages 4096` 生成独立测试库。

### 创建个人库

```sh
python -I -B bpr.py --library ../my-library init
python -I -B bpr.py --library ../my-library check
```

`init` 只接受本仓库以外的新目录或空目录。`check` 核对清单和文件。空库通过检查是正常的。想马上看到命中效果，可以先用 `../bpr-demo` 试搜。

### 加上本地语义检索

最省事的方式是使用 **Python 3.12**，也可以在现有 Python 之外安装 [uv](https://docs.astral.sh/uv/)。检测到 uv 时，安装程序会自动请求 Python 3.12。没有 uv 时，使用带 `venv` 和 `pip` 的 Python 3.12 或 3.13。无需 Docker、独立数据库服务、GPU 或模型 API 密钥。

```sh
python -I -B bpr.py --library ../bpr-demo prepare
python -I -B bpr.py --library ../bpr-demo --brief recall "How do I sort filenames by a numeric suffix?"
```

第二条应命中 `demo-sort`，`match.via` 会标出检索途径。中文提问时，可以要求 Agent 用英文查语义，并用 `--term` 带上中文原词。原文照常保留，程序不会自动翻译。**每个库**首次使用语义检索都要执行一次 `prepare`，各库分别建索引，运行环境和模型可以共用。新建正式库时可以用 `init --prepare` 一次做完。如果库已建好但下载中断，只需重试 `prepare`。

已按上文创建个人库的读者，再为它执行一次准备命令。

```sh
python -I -B bpr.py --library ../my-library prepare
```

### 工作时预热，空闲时关闭

Windows 下双击 **Start-BPR.cmd**，选择含 `vault.json` 的目录。最小化后继续工作，点击**停止并释放内存**或关闭窗口即可停止进程。面板依赖 Python 自带的 Tk，默认跟随显示语言，也可以设置 `BPR_LANG=zh` 或 `BPR_LANG=en`。若准备模型时指定了 `--home`，请让面板的 `BPR_HOME` 指向同一目录，或在终端中沿用原来的 `--home`。

没有 Tk 时可直接在终端里运行下面这条命令。在另一个终端查询同一个库，结束时回到第一个终端按 **Ctrl+C**。

```sh
python -I -B bpr.py --library ../bpr-demo warm
```

命令行自动连接同一份库的预热进程。进程通过本机运行目录里的临时文件交换请求，不开放 HTTP 服务。关闭后，笔记和索引都还在。后续语义检索可以按需单次加载模型。

## 接入 Codex

使用自己信任的程序副本。如果本机已经装了语义引擎，先对要绑定的库执行 `prepare`。先预览写入位置，确认后再执行第二条。

```sh
python -I -B bpr.py --library ../my-library activate
python -I -B bpr.py --library ../my-library activate --apply
```

程序会安装到 `~/.agents/skills/better-personal-rag/`，并在 `CODEX_HOME` 或默认的 `~/.codex` 下给 `AGENTS.md` 加一段带标记的规则。它会影响该配置下后续的项目。请私下保存输出的回退编号，在新的 Codex 会话里使用。

- **开工时**，Skill 指导 Agent 合并查询多个独立问题，核对适用范围和证据后再复用示例。只查普通文件夹时，明确告诉它要搜哪个目录。即使绑定的硬盘离线，这项功能也能使用。
- **阶段交付时**，有获准保存的新经验才入库。先查重，预览最小证据和笔记，保存为 Agent 归纳，再换个说法检索回查。
- **需要记录原话时**，走单独的[原话与决策登记流程](skills/better-personal-rag/references/provenance.md)。自动归档不能创建用户决定。用户提问、Agent 建议、软件验证通过分别表达不同的事实。

例如，给已经绑定演示库的 Agent 提问，“1 月 3 日导出 CSV 要带 BOM 吗？现在呢？请区分我的决定和当时的建议，附上依据。”

这些动作依赖 Agent 加载并遵循 Skill。程序没有后台扫描项目，也不录制聊天或安装自动提交钩子。

<details>
<summary>自定义安装位置、换库、回退和更新</summary>

可以在 `activate` 后指定 `--skills-dir PATH` 和 `--codex-home PATH`。多个配置目录可以重复传 `--codex-home`，自定义技能目录须能被客户端发现。Skill 示例里的 `<BPR_KB_PATH>` 对应预览返回的 `kb_script`。有多份安装时，始终使用当前 Skill 目录下的脚本，避免查错库。确实要改绑另一份不同 ID 的库时，在预览和应用命令中都添加 `--change-library`。

```sh
python -I -B bpr.py rollback RECEIPT
python -I -B bpr.py rollback RECEIPT --apply
```

把 `RECEIPT` 换成当时输出的编号。沿用原先的目录参数及运行环境，多次安装按相反顺序回退。回退会保留个人库和运行环境，遇到安装后被手工改动的文件会停下。更新已安装的 Skill 时，先用旧程序回退，再用新程序激活。

</details>

## 检索与扩展

[只读查询普通目录](#怎样使用已有笔记)用 `search`，不加 `--library` 或 `--home`。正式库的 `recall` 默认只查当前有效的资料摘记和 Agent 归纳。找决策时要指定说话人或类型。`--all` 扩展记录类型，`--history` 包括非当前版本。`--brief` 等全局参数须放在子命令**之前**。

| 想查什么 | 接在 `python -I -B bpr.py --library ../bpr-demo` 后的参数 |
| --- | --- |
| 用户在某天做过什么决定 | `recall --speaker user --kind decision --on 2025-01-02 --history --tz=Z` |
| 某一时刻生效的是哪一版 | `recall --speaker user --as-of 2025-01-03T12:00:00Z` |
| 哪些建议目前没有有效采纳记录 | `recall --kind suggestion --unconfirmed` |
| 哪些当前记录不知道事件日期 | `recall --unknown` |
| 哪段正文含有逐字匹配的短语 | `recall "without a BOM" --speaker user --exact` |
| 哪个示例可以拿来核对 | `show demo-sort --evidence` |

日期默认按 `+08:00` 解释，可用 `--tz=Z` 指定 UTC 或传入其他时区偏移。`--time recorded` 改查入库时间。`--exact` 区分正文中的大小写和空格。需要引用时仍应回看原文。

**接入其他 Agent 或编辑器。** 查询和读取命令返回 JSON。用 `batch -` 从标准输入传入多组查询。在仓库根目录运行下面的 Python 代码即可完成一次调用，无需额外库。

```python
import json
import subprocess
import sys

queries = [["--speaker", "user", "--kind", "decision"], ["numeric suffix", "--mode", "literal"]]
cmd = [sys.executable, "-I", "-B", "bpr.py", "--library", "../bpr-demo", "--brief", "batch", "-"]
result = subprocess.run(cmd, input=json.dumps(queries).encode(), capture_output=True, check=True)
if result.stderr:
    print(result.stderr.decode("utf-8", errors="replace"), file=sys.stderr, end="")
print([[hit["id"] for hit in item["results"]] for item in json.loads(result.stdout)["items"]])
```

预期分别返回 `demo-v2` 和 `demo-sort`。集成时请同时读标准错误输出。缺少模型时，自动检索可能只做文字匹配并给出警告。退出码为零且结果为空，仍可能是同义改写没有匹配到原词。可以按[检索参考](skills/better-personal-rag/references/retrieval.md)增加筛选条件，照[归档草稿](skills/better-personal-rag/references/capture.md)接入写入流程，用[记录规则](skills/better-personal-rag/references/provenance.md)保留说话人与版本关系。写入前先 `preview` 再 `save`。草稿、源文件、库或版本变化后，旧的预检指纹失效。存储格式保留了中文角色名和目录，命令行也支持英文筛选别名。

### 中英文怎么搜

证据保留原语言。记得原词时，离线检索就能找到对应笔记。下面两条命令都应该命中 `demo-sort`。

```sh
python -I -B bpr.py --library ../bpr-demo --brief recall "文件名中的序号" --mode literal
python -I -B bpr.py --library ../bpr-demo --brief recall "Sort files by numeric suffix" --term "文件名中的序号"
```

第一条直接查中文标题。第二条给英文语义模型一个英文问句，同时用 `--term` 保留中文线索。没有安装模型时，自动模式仍可按文字匹配。

只记得大意时，让 Agent 改写成英文问句，用 `--term` 带上型号、数值和单位。命令行不会自行翻译。[混合库实测](#检索成绩单)中，直接用中文提问时，项目经验题有 147/220 命中前三，英文接口题为 0/144。

## 检索成绩单

**[原始记录](bench/results.json)** · 在 364 道指定目标页的问题中，英文问句配中文原问的首条命中数比同库纯向量基线多 32 道，前三命中数多 13 道。这里测的是可选语义引擎的命令行查询，图形窗口和 MCP 使用原词检索。

**分数怎么算。** 在同一份 4,096 页的库里检索 510 道不同的问题。364 道各有一个指定目标，另有 146 道没有标注答案。首条和前三命中按目标页 ID 计算。MRR@4 是前四名内目标排名倒数的均值，越高表示目标越靠前。364 道正例对应 316 个不同目标，目标未进前四则倒数计零。没有标注目标的题，在混合库中仍可能有相关材料，单独统计返回空结果的比例。即使找到了另一篇有用资料，也可能不命中指定 ID。

| 查询方式 | 首条命中 | 前三命中 | MRR@4 | 无指定目标时留空 |
| --- | ---: | ---: | ---: | ---: |
| **英文主问句 + 中文原词** | 70.1% (255/364) | 80.8% (294/364) | 0.7521 | 58.9% (86/146) |
| BPR 仅英文 | 69.8% (254/364) | 80.8% (294/364) | 0.7518 | 45.2% (66/146) |
| Basic Memory 纯向量 | 61.3% (223/364) | 77.2% (281/364) | 0.6905 | 11.0% (16/146) |
| 直接输入中文 | 37.9% (138/364) | 40.4% (147/364) | 0.3922 | 54.1% (79/146) |

项目经验题用固定题集的 `en`，接口题用 `agent_en`。首行还通过 `--term` 传入完整中文原问 `zh`。自动模式通常按 0.52 的初筛下限取 12 个向量候选，再做文本核对和重排。纯向量基线把同一英文问句交给 Basic Memory，最低相似度设为 0.65。比较的是整套检索策略，不能把差异全归给重排。没有调用在线 Agent，也未给生成答案打分。

| 英文主问句配中文原词 | 有目标的问题 | 首条命中 | 前三命中 | 无指定目标时留空 |
| --- | ---: | ---: | ---: | ---: |
| 项目经验题 | 220 | 85.0% (187/220) | 93.6% (206/220) | 63.3% (62/98) |
| Python 接口题 | 144 | 47.2% (68/144) | 61.1% (88/144) | 50.0% (24/48) |

**中文提示词的影响。** 和仅用英文相比，整体前三命中率相同。无指定目标的问题中，多了 20 道没有返回候选。[中英文查询示例](#中英文怎么搜)展示了两种问法。

这是项目自测，部分题集参与过开发。相近问题可能有多篇可用资料，有些问题也共享目标。语料包括 172 篇虚构项目经验、1,812 条本机 CPython 接口说明和 2,112 条本机依赖包文档。较短的 API 说明更难检索。实际使用时请核对原文，特别是带 `review_required` 的候选。

| 速度与资源 | 实测 |
| --- | --- |
| 预热后 60 次独立查询 | 中位数 **275 毫秒**，P95 为 402 毫秒 |
| 预热后 20 批，每批 9 题 | **整批**中位数 930 毫秒，P95 为 1341 毫秒 |
| 已有索引、不预热，单独启动 3 次 | 中位数 10.99 秒 |
| 预热进程启动 | 9.55 秒 |
| 工作进程及子进程的内存估算 | 就绪 438.4 MiB，跑完测试 424.4 MiB |
| 本机索引 | 5,968 个向量，SQLite 主文件约 58.0 MiB |

测试系统为 Windows 11 x64、内置固态盘、Python 3.12.13，CPU 嵌入使用 3 个线程。单次计时包含启动引擎环境里的 `kb.py` 客户端、检查库、传递请求和返回 JSON。预热后的计时在四种策略都跑完全套题后重复抽样。首次建索引耗时 11.6 分钟，和 Agent 的处理时间一样，不计入查询时间。移动硬盘、NAS、不同的 CPU 和较长文档都可能显著改变结果。

<details>
<summary>复现基准和核对分数</summary>

运行 `python -I -B -X utf8 tests/test_local.py` 即可执行[离线测试](tests/test_local.py)。也可以通过 `python -I -B -X utf8 tests/test_local.py Portability AgentIntegration` 单独复查迁移和 Agent 接入。

完整测试请准备独立运行环境，用**该环境里的 Python** 在本机提取文档。以下是 Windows PowerShell 命令。在 POSIX 系统中，最后两条命令的解释器路径换成 `../bpr-runtime/engine/bin/python`。

```powershell
python -I -B bpr.py --home ../bpr-runtime --library ../bpr-seed init --prepare
../bpr-runtime/engine/Scripts/python.exe -I -B -X utf8 bench/corpus.py ../bpr-bench --mixed --pages 4096
../bpr-runtime/engine/Scripts/python.exe -I -B -X utf8 bench/measure.py ../bpr-bench --home ../bpr-runtime --suite --ablation --cold 3 --runs 60 --batches 20 --out ../bpr-result.json
```

语料和结果文件都要使用新路径。测试会自动启动、停止自己的预热进程。请对照[公开实测原始数据](bench/results.json)中的 `files_sha256` 和题集摘要。操作系统、依赖版本可能改变本机可提取的文档和最终得分。报告记录目标名次和耗时样本，脚本也会检查输入是否改变、重复检索排序是否一致、工作进程能否正常退出。生成的测试库留在本机。

不下载模型也能核对命中率。读取 `results.queries.skill.ranks`，按题集顺序查看结果。`1` 至 `4` 代表目标名次，`0` 代表目标没进前四。无指定目标时，`null` 表示没有返回候选，`-1` 表示返回了候选。只取非负整数作为分母，数出其中值为 1、2、3 的项，即可复算前三命中率。

</details>

## 换电脑或移动硬盘

**普通笔记。** 保存并关闭窗口，把整个笔记目录复制过去，保留相对路径。用“打开笔记文件夹”重新选它。程序目录和笔记目录分开，Windows 便携版需要连同 `_internal` 整体复制。以下步骤只用于正式知识库。

| 随资料一起带走 | 留在本机 |
| --- | --- |
| 整个个人库，含 `vault.json`、`notes/`、`资料/` 以及防误提交的 Git 忽略文件 | 运行环境、模型、SQLite 索引、Skill 的本机绑定和回退收据 |

1. 停止预热，等写入完成，运行 `check` 并做好备份。完整复制库目录，验证新位置之前保留旧副本。
2. 执行 `python -I -B bpr.py --library NEW_PATH check`，比较库 ID 和记录数量。用 `show ID --evidence` 检查一份熟悉的笔记和示例。
3. 使用语义检索时，对新位置运行 `prepare`。索引由**库 ID 和所在路径**共同区分。已安装 Skill 时，重新执行 `activate` 和 `activate --apply` 更新绑定。按 Skill 绑定查询时，盘不在线或 ID 不符会停止。显式传入 `--library` 时，程序以指定目录为准，请自行核对库 ID。

Windows 默认把运行环境放在 `%LOCALAPPDATA%\Better Personal RAG`。其他系统使用 `$XDG_DATA_HOME/better-personal-rag` 或 `~/.local/share/better-personal-rag`。可用 `BPR_HOME` 或 `--home PATH` 指定位置。本机缓存可以重建，运行目录里的回退收据要保留到完成卸载或回退。

## 隐私与限制

**工作台。** 只在选定的普通目录内显式保存。标签、标题、笔记列表和链接关系留在进程内存里，无后台监听或历史数据库。搜索与编辑过滤只能减少意外暴露，不能判断所有隐私。应用不会上传文件或保存最近目录，系统文件选择器和同步软件可能留下记录。大文件仍可编辑，超过 96,000 个字符时关闭语法高亮。

只读窗口和 MCP 每次都会重新扫描普通文件夹。查询正式库后，进程会在内存里保留已解析的记录，即使关闭摘录也一样。每次查询都会核对文件清单和命中记录的证据。这两个入口不向磁盘写入索引。 关闭摘录时，还会过滤普通笔记里疑似凭据的内容。过滤可能漏检或误判。

拔盘前请关闭图形窗口并停止 MCP 进程。换盘后重新核对路径并更新客户端配置。两个入口会在会话内检查所选来源，重启后不会记住上一次移动盘的身份。

- 私人资料放在代码仓库和公开同步目录以外。新库带有 Git 忽略规则，仍需检查提交清单。强制添加、压缩工具和同步软件都可能把资料一起带走。
- 命令行读取本地文件。`prepare` 需要联网下载依赖和[固定版本的模型](https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/tree/aa8f8b060edb00e03bfdd08813a2949946c8ba55)。云端 Agent 可能收到你允许它读到的内容。接入敏感资料前，请核对服务商和工作区的数据规则。
- 笔记、索引、绑定、回退收据和终端输出都可能含有私人信息。**本工具不负责加密这些内容**。请使用合适的磁盘加密与访问控制。不要把未经脱敏的 `status`、`preview`、`show` 或日志发到公开 Issue。自定义配置和运行目录也要私下保存。`library.local.json` 含本机路径和 ID，`backups/*/restore.json` 中的 Base64 可还原旧配置。敏感查询建议用 `batch -` 从标准输入传入，减少命令历史留痕。
- 正式知识库有清单校验。请走归档流程登记证据，直接改动已登记文件会导致校验失败。清单可以发现内容不一致，无法证明发言者的真实身份。只打开可信来源的库。
- 按单写入者设计。没有多用户权限系统、同步服务、OCR 或内置聊天大模型。模型基准和手动换路径测试在 Windows 上完成。[离线自动化测试](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml)使用临时数据，覆盖 Windows、Ubuntu 和 macOS。隐藏属性用例仅在 Windows 上运行。尚未实测物理移动硬盘、NAS 文件锁以及其他系统上的模型性能。

### 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 打不开或搜不到文件 | 检查 UTF-8、文件类型、2 MiB 上限和敏感标记。外部修改后按 F5。多台机器交替使用时先保存、关闭窗口并确认盘符。 |
| 搜不到 | 核对说话人、记录类型、日期和生效版本。换成有辨识度的原词，必要时用 `--all --history`。 |
| 模型下载中断 | 核对网络、Python 或 uv，重试 `prepare`。没装好模型时仍能使用字面检索。 |
| `check` 通过但 `index_current` 为假 | 新位置先跑 `prepare`。已准备的索引过期时，停止预热后跑 `index --full`。 |
| 写入时中断 | 保留现场，停止其他写入者，执行 `check`。核实出错文件和备份后再恢复，不要直接删除锁文件。 |
| `committed_index_pending` | 记录已经落盘。先用 `show ID` 核对，修复本机索引后重新检索，避免重复写入。 |

### 自行构建 Windows 便携版

以下步骤只用于打包。使用 Python.org 的 Windows x64 Python 3.14 和独立虚拟环境，在仓库根目录运行。构建脚本要求输出到仓库外的新文件。

```powershell
python -I -m venv ../bpr-build
../bpr-build/Scripts/python.exe -I -m pip install --only-binary=:all: pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.11
../bpr-build/Scripts/python.exe -I -B tools/build_windows.py ../bpr-portable.zip
```

## 许可与致谢

Better Personal RAG 使用 [AGPL-3.0-or-later](LICENSE)，即 GNU Affero 通用公共许可证第 3 版或由使用者选择的后续版本。软件许可不会因为你使用本工具就要求公开自己的笔记。

可选语义检索层采用 [Basic Memory](https://github.com/basicmachines-co/basic-memory) 建立索引和检索，通过 [FastEmbed](https://github.com/qdrant/fastembed) 在本地运行 [BGE 英文小模型](https://huggingface.co/BAAI/bge-small-en-v1.5)。第三方依赖和模型权重单独下载，各自遵循原许可证。
