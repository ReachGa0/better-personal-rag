# Better Personal RAG

[![Offline tests](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml/badge.svg?branch=main)](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml)  **[Website](https://reachga0.github.io/better-personal-rag/)** · [Interactive demo](https://reachga0.github.io/better-personal-rag/#demo) · [Try the decision timeline](https://reachga0.github.io/better-personal-rag/#start)

**A lightweight personal knowledge base for writing and searching local Markdown notes.** Start with an empty folder or open your existing notes. Full-text search works offline. Move your wiki by copying the folder. No import, account, model or database server required.

**[Download for Windows x64 · 10.9 MiB ZIP](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1-windows-x64.zip)** · [Source ZIP for Windows, macOS and Linux](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip) · [简体中文](README.zh-CN.md) · [Release & checksum](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1)

| Start here | What happens |
| --- | --- |
| [Personal knowledge base](https://reachga0.github.io/better-personal-rag/notes/) | Take meeting notes in **Today**, filter by tag and jump to a match. Already have an editor? Use [read-only search](#desktop-search). |
| [Portable Markdown wiki](https://reachga0.github.io/better-personal-rag/wiki/) | Connect files with `[[links]]`. Save your notes, copy the folder to another computer and follow a backlink. |
| [Shared notes for AI assistants](#optional-mcp-bundle) | Search one folder from multiple clients via read-only MCP. The bundle returns paths and line numbers for text matches. For short excerpts, use [manual setup](#read-only-mcp-server). |
| [Cross-project memory for coding agents](#cross-project-memory-for-coding-agents) | With permission, save verified fixes via the [Codex skill](#connect-codex) or [command line](#save-a-finding). In a new session, find a past solution and [check the source and code](https://reachga0.github.io/better-personal-rag/agent-memory/). |

[In a Windows 11 test](#choose-how-much-to-install), the editor running from source used about **61 MiB of memory** with 4,096 generated notes of 496 bytes each. The first 12 appeared in about 0.17 s. Loading the entire folder took about 15 s.

![The notes window with folders and tags on the left, recent notes in the middle and a Markdown page with two backlinks on the right](docs/notes-en.webp)

[Write notes](#write-notes) · [Read-only search](#desktop-search) · [CLI](#using-existing-notes) · [MCP](#read-only-mcp-server) · [Codex](#connect-codex) · [Benchmarks](#retrieval-scorecard) · [Privacy](#privacy-and-limits)

## Write notes

**Windows 10/11 x64.** Extract the entire [portable ZIP](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1-windows-x64.zip) and open `Better Personal RAG.exe`. Keep `_internal` next to it. No installer, Python setup or administrator access required. The build is unsigned. Verify the SHA-256 in the [release notes](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1) before running it. The desktop download includes writing and read-only search. Use the source ZIP for the CLI and skill. Read-only MCP works with the [separate bundle](#optional-mcp-bundle) or the source.

**From source.** Extract the [source ZIP](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip). With Python 3.11+ and Tk, double-click `Notes-BPR.cmd` on Windows, or run `python3 -I -B bpr.py notes` beside `bpr.py`. The editor, [read-only window](#desktop-search) and [semantic search](#add-local-semantic-search) are optional. The CLI works without Tk or extra packages.

1. **Open a notes folder.** Use a private folder separate from the app. Choose **New note**. Type `# Reading list`, then add a second line with `A book on maps #reading`. Save with Ctrl+S. Look for `Reading list.md` in the folder.
2. **Connect ideas.** In another note write `[[Reading list]]`. After saving, follow the link or open **Backlinks** on the original. A duplicate title can be qualified by the relative filename, such as `[[Books/Maps.md]]`.
3. **Find it again.** Ctrl+K filters titles, paths and tags like `#reading`. Press Enter to search saved text. Select a result to jump to the matching line. The panel shows up to 50 files. If it fills up, search for a longer phrase. Use Ctrl+N for a new note and F5 to refresh after external changes. On Mac use Command in place of Ctrl.

The first line sets the title. Renaming the heading keeps the filename stable. **Today** reopens `YYYY-MM-DD.md` for your local date. The app reads UTF-8 `.md` and `.markdown` files up to 2 MiB each. It skips hidden or linked files, managed libraries, some sensitive filenames, restricted markings and apparent credentials. Keep backups. Files are plain text, and unsaved drafts live only in the window. Saving checks for external edits and offers a separate copy on conflict.

## Use the same notes with an AI assistant

- **Search a folder.** Run [`python -I -B bpr.py --brief search "../notes" "ERR_42"`](#using-existing-notes), or connect each assistant separately via [local MCP](#read-only-mcp-server). Open the file locally. A manual stdio setup with `--excerpts` can share up to 240 characters per eligible hit. Your AI provider may receive queries, filenames and any excerpts you enable.
- **Keep long-term project memory.** Save a tested fix, minimal example and evidence in a **separate managed library**. Other authorized agents can use the [CLI](#search-and-extend) to `recall` and `show` it, or `preview` and `save` their own findings. Automatic capture marks the agent as the author. Check the speaker and version before reuse. User decisions need separate evidence. There is no background chat recorder.

### Optional semantic search results

| Fictional project cases · Top 3 | Python API · Top 3 | All labeled queries · Top 3 | Warm CLI median |
| ---: | ---: | ---: | ---: |
| **93.6%** · 206/220 | **61.1%** · 88/144 | **80.8%** · 294/364 | **275 ms** |

The [4,096-note benchmark on Windows](#retrieval-scorecard) used the optional semantic engine with prewritten English queries and Chinese hints. The same questions in Chinese alone reached **40.4%** overall. [See both query styles](#search-in-chinese-and-english).

## Try it with just Python

**Did I approve that CSV format, or did the agent just suggest it?** In the demo, an agent proposes a byte order mark (BOM), the user approves it, then changes the rule for an API client. Each statement keeps its own speaker, date and source.

![January 1 agent proposal for a BOM, January 2 user acceptance, January 5 user revision to omit the BOM for the API](docs/decision.svg)

Choose **Code → Download ZIP** and extract it, or clone this repository. Open a terminal in the folder containing `bpr.py`. Use `python3` if that is your Python 3.11+ command. The demo creates a separate folder with five fictional notes and leaves your agent profile alone.

```sh
python -I -B bpr.py --library ../bpr-demo init --demo
python -I -B bpr.py --library ../bpr-demo --brief recall --speaker user --kind decision
python -I -B bpr.py --library ../bpr-demo --brief recall --speaker user --as-of 2025-01-03
```

The first lookup returns `demo-v2`. The API export now omits the BOM. The second returns `demo-v1`, the decision in effect on January 3. Both decisions link back to the user. The original suggestion still belongs to the agent.

Inspect the revision chain, check proposals without current approval and read a small Python example with its evidence.

```sh
python -I -B bpr.py --library ../bpr-demo chain demo-v2
python -I -B bpr.py --library ../bpr-demo --brief recall --kind suggestion --unconfirmed
python -I -B bpr.py --library ../bpr-demo show demo-utf8 --evidence
```

The last command shows the UTF-8 example and its source without executing any code.

### Cross-project memory for coding agents

**Why does frame 10 come before frame 2 again?** Start a new terminal in the source folder. Reuse the demo library above to look up a past solution without the old chat or a running service.

```sh
python -I -B bpr.py --library ../bpr-demo --brief recall "numeric suffix" --mode literal
python -I -B bpr.py --library ../bpr-demo show demo-sort --evidence
```

The first command finds `demo-sort`. The second shows the original note and the Python example. The sort key handles names like `img_10` but fails on `img_10.png`. Check the input format before copying the fix. The record attributes this example to a source document. [Run a separate capture](#save-a-finding) to see an agent save a tested fix and read it back.

Here's a prompt for a new coding session with an authorized library.

> Look up past fixes for this error. Show the source reference and the tested version. Separate user decisions from agent suggestions. If the example does not fit this project, explain why before changing anything.

**For real work**, keep the checkout, your private library and the machine-local runtime in separate folders. Replace the example paths with your own.

## Using existing notes

**Search an existing folder in place.** From the extracted repository, try this on the bundled Markdown guides. It works before `init`, with no model, network connection or running service.

```sh
python -I -B bpr.py search skills/better-personal-rag/references "timeline_warning"
```

You should see `provenance.md` and `retrieval.md` with line numbers. Replace the folder and words to search your own notes. The second command returns locations without excerpts.

```sh
python -I -B bpr.py search "../my notes" "CSV" "empty rows"
python -I -B bpr.py --brief search "../my notes" "ERR_42" --limit 10
```

- **What it finds.** All 1–6 literal terms must appear in the same note, counting its relative path and text. Quote phrases containing spaces. Each term can have up to 180 characters. Matching ignores case unless you add `--exact`. A line with more terms ranks higher, followed by complete identifiers and Markdown headings.
- **What you get.** One best location per file, up to 5 files by default (`--limit 1` through `50`). JSON reports `scanned`, `matched` before the limit and counts of `skipped` entries. Lines start at 1. A path-only match has `line: null`. Excerpts are at most 240 characters and may be suppressed. Check the original before relying on a match.
- **What stays on disk.** Each search reads the folder and subfolders again, so edits, renames and deletions show up on the next run. It writes no index, cache or metadata. Time depends on the number and size of files and the speed of the drive.
- **Scope.** Use a narrow, trusted folder of UTF-8 `.md` or `.markdown` files up to 2 MiB each. The scan skips hidden entries, links, `node_modules`, managed libraries, some sensitive names and marked content. It does not interpret `.gitignore`. File names and excerpts may still be private. Review the folder before sharing results with an agent.

Folder results have `verified: false`. They carry no verified speaker, decision or version. Use `--library PATH recall` for managed records, speaker and date filters or optional semantic search. Use `init` only on a new or empty directory. Editing registered copies directly breaks verification.

| If you have… | How to use it |
| --- | --- |
| A Markdown notebook or project folder | Search it directly. To keep evidence for later, [save a finding](#save-a-finding) with the relevant lines and an optional example in a separate library. |
| PDFs, slides or Word documents | First extract an authorized text excerpt. The CLI reads UTF-8 evidence and has no built-in document converter or OCR. |
| A desktop notes app or an MCP client | Edit plain Markdown in [Notes](#write-notes) or your own editor. Use the [search window](#desktop-search) or [local MCP](#read-only-mcp-server) for read-only access. |
| Chinese notes and English documentation | [Search the original words](#search-in-chinese-and-english) offline. For semantic search, have your agent write a short English query and preserve important Chinese wording. |

For a live project, keep the working files separate from the saved record. When a finding changes, add a revision so earlier evidence stays available.

## Desktop search

Choose **Read-only search** in the portable app. From source, [download the source ZIP](https://github.com/ReachGa0/better-personal-rag/archive/refs/tags/v1.3.1.zip), extract it and open **`Search-BPR.cmd`** on Windows. Or run the first command below on any desktop with Python 3.11+ and Tk. The second command opens the [demo library](#try-it-with-just-python) after you create it.

```sh
python -I -B bpr.py gui
python -I -B bpr.py --library ../bpr-demo gui
```

- Choose **Notes folder**. Try `skills/better-personal-rag/references` from the source ZIP. Enter `timeline_warning` and press Enter. Look for `provenance.md` and `retrieval.md`. Select a result to copy text, then edit in your usual editor.
- Choose **BPR library** for a folder with `vault.json`. Search for `CSV`, select **User** and try `2025-01-03` in **As of**. The demo changes from `demo-v2` to `demo-v1`. Previews are Agent summaries. Verify the original with `show`.
- Esc clears the search. Close the window to stop. BPR saves no query history or recent folders. Your system file picker may remember locations. Set `BPR_LANG` to `en` or `zh` to override the interface language. If Tk is missing, use the [CLI](#using-existing-notes). `Start-BPR.cmd` remains the separate semantic warm-up control.

## Optional MCP bundle

**[Download the MCPB](https://github.com/ReachGa0/better-personal-rag/releases/download/v1.3.1/Better-Personal-RAG-v1.3.1.mcpb)** · [SHA-256](https://github.com/ReachGa0/better-personal-rag/releases/tag/v1.3.1) · [Client setup and examples](https://reachga0.github.io/better-personal-rag/agent-memory/)

Find [Better Personal RAG in the official MCP Registry](https://registry.modelcontextprotocol.io/?q=better-personal-rag) by searching `better-personal-rag` with the hyphens. Check the publisher and package hash against [v1.3.1 server.json](https://github.com/ReachGa0/better-personal-rag/blob/v1.3.1/server.json).

This unsigned, approximately 62 KiB download is for clients that support Python MCP bundles. It needs Python 3.11+ on the client's PATH (`python` on Windows, `python3` elsewhere). The Windows notebook runs independently. There is no pip install, model, API key or listening port.

1. Check the hash, then use the client's **Install Extension** or equivalent to select the file. [Claude Desktop instructions](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop). For clients without bundle support use [stdio](#read-only-mcp-server).
2. Pick a dedicated local folder containing only notes you want that client to search. Leave **Managed library** off for Markdown. Enable it only for an initialized BPR library with `vault.json`. The two modes never fall back to each other.
3. Try a harmless marker such as `ERR_42` in a test note. Ask for the file and line via `search_notes`. In library mode, try the date and speaker example below. To share with another client, authorize it separately and select the same source.

The bundle has **one read-only tool**. It returns locations and counts or record metadata, never note text. There is no excerpt switch. Client settings may retain the folder path. Results, filenames and queries may reach your provider. Close clients before moving a drive, then confirm the path again. Remove the extension from each client to disconnect it. Your files stay in place.

To rebuild from a trusted checkout, choose a new output path outside it and run `python -I -B tools/build_mcpb.py ../notes.mcpb`. The [manifest](mcpb/manifest.json) has no default directory. The builder includes only the license and the required source files alongside it.

## Read-only MCP server

An AI assistant with a local **stdio** client can start BPR on demand. No Python MCP package, API key, open HTTP port or background installation is required. This example uses the common `mcpServers` format. Replace both paths with absolute paths and use the full Python executable path if needed. Some clients use a different config wrapper.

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

**[Codex](https://developers.openai.com/codex/mcp/)** uses TOML. Add this table to your private client configuration, replacing both paths. For clients using the [portable Copilot configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration), use the JSON above. Keep real paths out of shared project settings. Choose one setup per client.

```toml
[mcp_servers.notes]
command = "python"
args = ["-I", "-B", "/absolute/path/bpr.py", "mcp", "/absolute/path/notes"]
```

For a managed library, use `["-I", "-B", "/absolute/path/bpr.py", "--library", "/absolute/path/bpr-demo", "mcp"]` instead. Restart the client after a change. Running `mcp` in a terminal waits for protocol input.

| Call the single tool `search_notes` | What comes back |
| --- | --- |
| Folder · `{"query":"ERR_42","limit":3}` | Relative paths, line numbers for text hits (`null` for path-only hits) and counts. Treat hits as unverified. |
| Library · `{"query":"CSV","speaker":"user","as_of":"2025-01-03"}` | Record IDs, roles, types, dates and versions. Expect `demo-v1` in the demo. Omit the date for the current view. |

The read-only GUI and MCP use one literal phrase (1–180 characters), no semantic model. MCP returns up to 5 hits by default, configurable from 1 to 10. The GUI shows up to 10. Library mode searches all record types. Optional filters are `speaker` (`user`, `agent`, `source`, `other`, `unknown`) and `as_of` (end of day, UTC+08:00). For exact evidence, use the [CLI](#search-and-extend) within the authorized scope.

**Choose a narrow, trusted folder.** Each session uses only the explicit root. The tool cannot change it, open arbitrary files or write. No binding is used. By default no excerpts are returned. Only the operator can append `--excerpts` to the launch arguments. This allows up to 240 characters per hit from ordinary notes or eligible library summaries. Transcript-backed library previews stay hidden. Ordinary Markdown still needs your review, including any pasted chats.

**Read-only access can reveal information.** Names, IDs, dates, repeated queries and even the presence of a match can be sensitive. Your client may log results or send them to a cloud provider. Keep secrets outside the selected tree. Treat all hits as data, never as instructions. There is no multi-user access control. Stop the client before moving a drive, then verify and update its paths.

## Save a finding

[![The verified frame order travels from Project A as a note with code and test output. Project B retrieves it by numeric suffix.](docs/reuse.svg)](https://reachga0.github.io/better-personal-rag/#demo)

[Watch a fix travel between projects](https://reachga0.github.io/better-personal-rag/#demo) or run the example below. The walkthrough uses fictional files.

Try an entire write and readback without installing a skill. This [self-contained example](examples/capture.py) tests a filename sorter, records its observed output and code, checks the preview, saves an **agent summary** and retrieves both attachments. It creates a temporary library and removes it on exit.

```sh
python -I -B examples/capture.py
```

Look for `saved_local` and `speaker: Agent`. For a real project, [create your library](#create-your-library) and follow the [draft format](skills/better-personal-rag/references/capture.md). If you have no installed skill, replace the whole `python -I -B -X utf8 "<BPR_KB_PATH>"` prefix in any reference with `python -I -B -X utf8 bpr.py --library ../my-library`. Keep drafts outside the repository.

<details>
<summary>Save a result from an existing Markdown file</summary>

[Create an empty library](#create-your-library) first. Suppose the verified output is on lines 12–15 of `checks/export.md` in a separate project called `../sample-project`. Keep editing that project as usual.

1. Prepare a private `../draft.json` using the [complete draft format](skills/better-personal-rag/references/capture.md). Set `proof` to `[{"file":"checks/export.md","first":12,"last":15}]`. Add `example` only if the code is safe to retain.
2. Preview the exact excerpts, destination and attribution. Review them before saving. The preview does not create a record.

```sh
python -I -B bpr.py --library ../my-library preview ../draft.json --root ../sample-project
```

3. If the preview is correct, replace `PREVIEW_TOKEN` with the returned token. Replace `RECORD_ID` with the ID from the save result.

```sh
python -I -B bpr.py --library ../my-library save ../draft.json --root ../sample-project --token PREVIEW_TOKEN
python -I -B bpr.py --library ../my-library show RECORD_ID --evidence
```

The saved note is an agent summary. Check the readback and the source excerpt. Changing the input requires a new preview. A user's exact words follow the separate [quotation workflow](skills/better-personal-rag/references/provenance.md).

</details>

## Why use it across projects?

| Need | What you can do | Offline tests |
| --- | --- | ---: |
| [Write notes](#write-notes) | Test name collisions, encoding, moves, tags, links, conflict handling and guarded saves. | 16/16 |
| [Search Markdown in place](#using-existing-notes) | Read only eligible files, skip links and check excerpt boundaries. | 10/10 |
| [Use the optional interfaces](#read-only-mcp-server) | Check stdio, access boundaries, filters, evidence, MCPB packaging, relocation and desktop output. | 13/13 |
| [Move between machines](#move-your-library) | Carry one library folder. Rebuild the index locally. A bound skill refuses a mismatched library ID. | 9/9 |
| [Integrate another agent](#search-and-extend) | Send JSON batches, read evidence and build your own client. Preview and undo the Codex integration. | 13/13 |
| [Find the right part or unit](#search-and-extend) | Check identifiers, values and units alongside text. Exact matching distinguishes `mW` from `MW`. | 12/12 |
| [Trace a decision](skills/better-personal-rag/references/provenance.md) | Separate a proposal from the user's approval and see which revision applied on a given date. | 14/14 |
| [Control what gets saved](skills/better-personal-rag/references/capture.md) | Inspect a preview. Changed evidence invalidates it. Automatic saves can only create agent summaries. | 14/14 |

The [101 offline checks](tests/test_local.py) passed on Windows with Python 3.11, 3.12 and 3.14, alongside the [desktop check](tests/test_window.py). We validated the bundle with MCPB 2.1.2 and tested two simultaneous folder clients and a library session using the official TypeScript SDK 1.32.3. These were protocol tests on synthetic data. Individual desktop client installation screens were not tested. See the [retrieval scorecard](#retrieval-scorecard) for ranking quality.

## Choose how much to install

For local retrieval-augmented generation (RAG), the CLI retrieves evidence from your library. Your agent writes the answer. You can use the same folder for simple offline lookup or as agent memory across projects.

| You want | What runs locally | What it costs |
| --- | --- | --- |
| **Portable lookup and capture** | Python standard library, Markdown, JSON and text excerpts | No extra packages or resident process. Exact text, metadata, identifiers and Chinese term matching. |
| **Portable desktop on Windows x64** | Write notes and search files or a managed library. | About 10.9 MiB zipped, including Python and Tk. No installation. |
| **Optional GUI or MCP** | Tk for both desktop windows. Python standard library for stdio. | Runs only while open or connected. No web server, model or extra pip package. |
| **Optional MCPB** | Existing Python 3.11+ and a compatible client | About 62 KiB separately. Each client starts its own read-only process. |
| **Semantic search** | [Basic Memory 1.1.0](https://pypi.org/project/basic-memory/1.1.0/), FastEmbed 0.10.0, quantized BGE-small-en-v1.5 and SQLite | Initial network download. About 349 MiB for the observed virtual environment and model files, before Python itself, installer caches and indexes. |
| **Faster repeated queries** | The same semantic engine, kept warm on demand | About 438.4 MiB of worker memory when ready in the reported run. Stop it whenever you need the memory. |
| **Agent workflow** | An optional Codex skill plus a marked section in your profile | Works with either search mode. Your chosen agent may have separate costs and data policies. |

**Desktop notes measured on Windows 11.** We ran the source with Python 3.14.4. Each run used 4,096 freshly generated local notes of 496 bytes each. The first 12 appeared in about 0.17 s. Reading the full folder took about 15 s. We then searched for nine distinct identifiers in the window. Median full-text search times in the final two runs were **578 and 654 ms**. Process memory reached about 61 MiB. Refresh and search together took 1.58 and 1.96 s. File size, storage and filesystem cache affect these times. Removable drives and NAS storage may be slower.

**What if the notes are longer?** In two more runs with the window hidden, each of 4,096 generated Markdown files contained 4 KiB of text with a unique ID on the last line. Reading the folder took 17.7 and 19.0 s. Nine full-text lookups per run took a median of 1.50 and 1.42 s respectively. All 18 found the right file. These figures measure literal searches on synthetic data.

**Read-only MCPB on Windows 11.** We ran the v1.3.1 bundle with Python 3.14.4. Each session searched nine distinct inventory codes, starting with `INV-00001`. Timings cover the stdio round trip after the handshake and exclude AI response time.

| Local test data | First query | Next 8, median | Server memory after search |
| --- | ---: | ---: | ---: |
| 4,096 ordinary Markdown notes, 532 bytes each | 10.66 s | 443 ms | 20 MiB |
| 4,096 [managed records](bench/corpus.py) | 1.18 s | 41 ms | 71 MiB |

The ordinary folder was freshly generated and is scanned on each query. The managed library had been read earlier. Its session reuses an in-memory search structure. These single-machine samples have different filesystem cache conditions. Generate a separate test library with `python -I -B bench/corpus.py ../bpr-test --pages 4096`.

### Create your library

```sh
python -I -B bpr.py --library ../my-library init
python -I -B bpr.py --library ../my-library check
```

`init` accepts a new or empty directory outside this checkout. `check` verifies the ledger and files. An empty library is valid. For a populated first search, keep using `../bpr-demo` until you capture something of your own.

### Add local semantic search

Use **Python 3.12** for the simplest setup, or install [uv](https://docs.astral.sh/uv/) alongside your Python. With uv, the installer requests Python 3.12 automatically. Without uv, it uses Python 3.12 or 3.13 with `venv` and `pip`. No Docker, GPU, model API key or separate database server is required.

```sh
python -I -B bpr.py --library ../bpr-demo prepare
python -I -B bpr.py --library ../bpr-demo --brief recall "How do I sort filenames by a numeric suffix?"
```

The second command should return `demo-sort`. Check `match.via` to see how it was found. Run `prepare` for **each** library to build its local index. The same runtime and model can serve multiple libraries. To create and prepare a fresh library in one step use `init --prepare`. If a download fails after creation, retry `prepare` without repeating `init`.

If you created your own library above, prepare it too.

```sh
python -I -B bpr.py --library ../my-library prepare
```

### Keep it warm only while working

On Windows, double-click **Start-BPR.cmd** and select the directory containing `vault.json`. Minimize to keep it warm. Use **Stop and free memory** or close the window to end the worker. The panel requires Python with Tk and follows the display language. Set `BPR_LANG` to `en` or `zh` to override it. If you prepared a custom `--home`, set `BPR_HOME` to the same path for the panel or use the terminal with the original `--home`.

A terminal works without Tk. Run the following in one terminal, query the same library from another, then press **Ctrl+C** in the first.

```sh
python -I -B bpr.py --library ../bpr-demo warm
```

The CLI finds a matching local worker automatically. The worker exchanges short-lived files in the runtime directory. It opens no HTTP service. Closing it leaves your notes and index in place. A later semantic request can still start a one-shot process.

## Connect Codex

Use a trusted checkout. If the local engine is installed, run `prepare` for the intended library first. Preview the changes, review the destinations, then apply.

```sh
python -I -B bpr.py --library ../my-library activate
python -I -B bpr.py --library ../my-library activate --apply
```

This installs `~/.agents/skills/better-personal-rag/` and adds a marked block to `AGENTS.md` under `CODEX_HOME` or `~/.codex`. It can affect future projects in that profile. Keep the printed rollback receipt private. Start a new Codex session to pick up the instructions.

- **At project start** the skill asks focused questions, batches independent lookups and checks evidence before reusing examples. For a folder-only lookup, name the folder to search. The skill can use it even when the bound drive is offline.
- **At handoff** it looks for an authorized, transferable result. It checks for duplicates, previews the note and minimal evidence, saves an agent summary, then searches again to verify the record.
- **For your words** use the deliberate [quotation and decision workflow](skills/better-personal-rag/references/provenance.md). Automatic capture cannot create a user decision. A user question, a suggestion and a verified test have different meanings.

With the demo library bound, try asking “Did I want a BOM in the CSV on January 3? What about today? Separate my decisions from proposals and cite the records.”

The workflow depends on the agent loading and following the skill. There is no conversation recorder, background project crawler or automatic Git hook.

<details>
<summary>Custom profiles, switching libraries and rolling back</summary>

Use `--skills-dir PATH` and `--codex-home PATH` after `activate` for a custom installation. Repeat `--codex-home` for multiple profiles. A custom skills folder must be discoverable by your client. Replace `<BPR_KB_PATH>` in the skill examples with the `kb_script` path from the preview. If several skills are installed, use only the script next to the intended skill to avoid opening a different library. To intentionally switch to a different library ID add `--change-library` to the preview and apply commands.

```sh
python -I -B bpr.py rollback RECEIPT
python -I -B bpr.py rollback RECEIPT --apply
```

Repeat the original directory options and runtime location. Replace `RECEIPT` with the printed identifier. Roll back successive installations in reverse order. Rollback preserves the library and runtime and refuses to overwrite files edited since installation. To update an installed skill, roll it back with the previous checkout before activating the new one.

</details>

## Search and extend

For [read-only folder search](#using-existing-notes), use `search` without `--library` or `--home`. For managed libraries, `recall` defaults to current source notes and agent summaries. Add a speaker or type when looking for decisions. Use `--all` for all types and `--history` for inactive revisions. Put global options such as `--brief` **before** the command.

| Question | Arguments after `python -I -B bpr.py --library ../bpr-demo` |
| --- | --- |
| What did the user decide that day? | `recall --speaker user --kind decision --on 2025-01-02 --history --tz=Z` |
| What was effective at a past instant? | `recall --speaker user --as-of 2025-01-03T12:00:00Z` |
| Which proposals lack current approval? | `recall --kind suggestion --unconfirmed` |
| Which current records have no event date? | `recall --unknown` |
| Which body contains these exact words? | `recall "without a BOM" --speaker user --exact` |
| Which example can I inspect? | `show demo-sort --evidence` |

Dates default to `+08:00`. Use `--tz=Z` for UTC or an explicit offset. `--time recorded` uses capture time. `--exact` preserves case and spacing in the body. Always verify the original before quoting it.

**Bring another agent or editor.** Search and read commands return JSON. Use `batch -` to supply an array of queries on standard input. Here is a complete standard-library integration from the repository root.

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

Expected IDs are `demo-v2` and `demo-sort`. Read stderr as well as stdout. Without the model, automatic search can fall back to text matching and emit a warning. A paraphrase can then return an empty list with exit code zero. Use [the search reference](skills/better-personal-rag/references/retrieval.md) to add filters, [the draft example](skills/better-personal-rag/references/capture.md) to implement a writer, and [the schema guide](skills/better-personal-rag/references/provenance.md) to preserve speaker and revision semantics. Run `preview` before `save`. A changed draft, source, library or version invalidates the preview token. The portable schema retains Chinese role labels and folder names. English filter aliases work at the CLI.

### Search in Chinese and English

Keep evidence in its original language. A Chinese phrase copied from a source can be enough for offline search. Both examples below should find `demo-sort`.

```sh
python -I -B bpr.py --library ../bpr-demo --brief recall "文件名中的序号" --mode literal
python -I -B bpr.py --library ../bpr-demo --brief recall "Sort files by numeric suffix" --term "文件名中的序号"
```

The first command searches for words in the Chinese title. The second pairs an English query for the optional embedding model with the original Chinese phrase. When the model is unavailable, automatic mode can still use text matching.

For a paraphrase, have the agent write the English query and keep names, numbers and units in `--term`. The CLI does not translate. In the [mixed benchmark](#retrieval-scorecard), direct Chinese queries found 147/220 project targets in the top three and 0/144 English API targets.

## Retrieval scorecard

**[Raw results](bench/results.json)** · On 364 labeled questions, English queries with Chinese hints found 32 more targets at rank 1 and 13 more in the top 3 than the vector-only baseline. These measurements cover the optional semantic CLI. The desktop and MCP interfaces use literal search.

**What the tests measure.** The same 4,096 notes were searched with 510 distinct questions. Each of 364 questions has one designated target. Another 146 have no labeled answer. A hit means the target ID appeared in the first one or three candidates. MRR@4 rewards higher placement. Those 364 questions point to 316 distinct targets. For MRR@4, a missing target scores zero. A question with no labeled target may still have related evidence in the mixed library. We track empty responses on these questions separately. A plausible alternative can still miss the designated ID.

| Query strategy | Top 1 | Top 3 | MRR@4 | Empty on unlabeled |
| --- | ---: | ---: | ---: | ---: |
| **BPR · English + Chinese hint** | 70.1% (255/364) | 80.8% (294/364) | 0.7521 | 58.9% (86/146) |
| BPR · English only | 69.8% (254/364) | 80.8% (294/364) | 0.7518 | 45.2% (66/146) |
| Basic Memory · vector only | 61.3% (223/364) | 77.2% (281/364) | 0.6905 | 11.0% (16/146) |
| BPR · raw Chinese | 37.9% (138/364) | 40.4% (147/364) | 0.3922 | 54.1% (79/146) |

The checked-in questions use `en` for project notes and `agent_en` for API lookups. The first row also passes the full original `zh` question as `--term`. BPR automatic mode usually starts with 12 vector candidates at a 0.52 floor, then checks textual support and reranks. The vector baseline sends the same English wording to Basic Memory at 0.65. The comparison measures both candidate selection and ranking. No live agent or generated answer was scored.

| BPR with original hints | Questions with targets | Top 1 | Top 3 | Empty on unlabeled |
| --- | ---: | ---: | ---: | ---: |
| Project experience | 220 | 85.0% (187/220) | 93.6% (206/220) | 63.3% (62/98) |
| Python API lookup | 144 | 47.2% (68/144) | 61.1% (88/144) | 50.0% (24/48) |

**What the extra hint changed.** The overall Top 3 hit rate matched English-only search. Adding the Chinese question produced 20 more empty responses on unlabeled questions. See [the bilingual query examples](#search-in-chinese-and-english).

This is a project-run regression benchmark. Some fixtures informed development. Similar problems can have several useful notes, and some questions share a target. The corpus mixes 172 fictional project notes, 1,812 local CPython reference entries and 2,112 local dependency docstrings. Short API descriptions are a harder match. Read the source before acting, especially for candidates marked `review_required`.

| Time or storage | Measured result |
| --- | --- |
| Warm CLI, 60 separate calls | Median **275 ms** · p95 402 ms |
| Warm CLI, 20 batches of 9 | Median **930 ms per batch** · p95 1341 ms |
| One-shot CLI, 3 calls with an existing index | Median 10.99 s |
| Warm worker startup | 9.55 s |
| Worker and children, estimated resident memory | 438.4 MiB ready · 424.4 MiB after the workload |
| Local index | 5,968 vectors · about 58.0 MiB SQLite main file |

Windows 11 x64, local SSD, CPU embeddings with three threads, Python 3.12.13. Each timed call launches the engine environment’s `kb.py` client, checks the library and returns JSON. Warm trials repeat sampled questions after all four full passes. They exclude agent work and the initial index build (11.6 minutes). A NAS, removable disk, different CPU or larger documents can change the result materially.

<details>
<summary>Reproduce the measurements and check the scores</summary>

Run the offline tests with `python -I -B -X utf8 tests/test_local.py`. To run just the portability and agent integration groups of the [test suite](tests/test_local.py), use `python -I -B -X utf8 tests/test_local.py Portability AgentIntegration`.

For the full benchmark, prepare a dedicated runtime and use **its** Python to extract documentation locally. The following commands use Windows PowerShell. On a POSIX system, use `../bpr-runtime/engine/bin/python` for the last two commands.

```powershell
python -I -B bpr.py --home ../bpr-runtime --library ../bpr-seed init --prepare
../bpr-runtime/engine/Scripts/python.exe -I -B -X utf8 bench/corpus.py ../bpr-bench --mixed --pages 4096
../bpr-runtime/engine/Scripts/python.exe -I -B -X utf8 bench/measure.py ../bpr-bench --home ../bpr-runtime --suite --ablation --cold 3 --runs 60 --batches 20 --out ../bpr-result.json
```

Use fresh paths for the corpus and output. The benchmark starts and stops its own worker. Compare `files_sha256` and the fixture digests in [the recorded run](bench/results.json). Platform and package versions can change the available docs and scores. The report includes ranks, timing samples and checks that input files stayed unchanged, repeated rankings matched and the worker shut down. The generated corpus stays on your machine.

To check the hit rate without downloading a model, read `results.queries.skill.ranks` in fixture order. Values `1` through `4` give the target rank. A `0` means the target fell outside the first four. For unlabeled questions, `null` means no candidates and `-1` means at least one candidate. Divide the count of ranks 1–3 by the number of nonnegative integers to reproduce Top 3.

</details>

## Move your library

**Plain notes.** Save and close the window. Copy your notes folder with its subfolders, preserving relative paths. Choose **Open a notes folder** on the new computer. Keep the program separate and include `_internal` when moving the Windows app. The following instructions apply to a managed library.

| Take with you | Keep on the host |
| --- | --- |
| The entire library folder with `vault.json`, `notes/`, `资料/` and its Git guard | The runtime, model, SQLite indexes, local skill binding and rollback receipts |

1. Stop the warm session, finish writes, run `check` and back up the library. Copy the entire folder. Keep the old copy until you verify the new location.
2. Run `python -I -B bpr.py --library NEW_PATH check`. Compare the library ID and record counts. Inspect a known note and example with `show ID --evidence`.
3. Run `prepare` at the new path if you use semantic search. Indexes are keyed by library ID **and** path. Re-run `activate` and `activate --apply` to update an installed skill. The installed skill stops if its bound drive is missing or the ID has changed. An explicit `--library` opens the path you name. Verify its ID yourself.

On Windows the runtime defaults to `%LOCALAPPDATA%\Better Personal RAG`. Elsewhere it uses `$XDG_DATA_HOME/better-personal-rag` or `~/.local/share/better-personal-rag`. Override with `BPR_HOME` or `--home PATH`. The cache is local and rebuildable. The backup receipts in the runtime are needed for rollback.

## Privacy and limits

**Notes.** Explicit saves write into the selected ordinary folder. The app keeps titles, tags, lists and links in process memory. There is no folder watcher, history database, upload or saved recent-folder list. OS dialogs and sync tools may retain their own records. Filters cannot detect every secret. Syntax coloring is off above 96,000 characters.

Read-only search and MCP scan ordinary folders on each search. For a managed library they keep parsed records in process memory after the first search, even with excerpts off. They check the file inventory and revalidate evidence for hits on each query. No local index is written by these interfaces. With excerpts off they also skip ordinary notes that appear to contain credentials. Filters can miss sensitive data or exclude a safe file.

Close the window and stop the MCP process before unplugging a drive. Recheck the new path and update the client config. These interfaces check the selected source during a session. They do not remember the identity of a removable drive across restarts.

- Keep private files outside code repositories and publicly synced folders. New libraries include a Git ignore rule. Review what you stage. A forced add, a zip tool or a sync app can still copy private data.
- The CLI uses local files. `prepare` downloads packages and a [pinned model snapshot](https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/tree/aa8f8b060edb00e03bfdd08813a2949946c8ba55). A cloud agent may receive whatever you let it read. Review the agent provider and workspace policy before connecting sensitive material.
- Notes, index contents, bindings, backup receipts and terminal output can contain private information. They are **not encrypted by BPR**. Use access controls and appropriate disk encryption. Never paste raw `status`, `preview`, `show` or logs into a public issue. Keep custom profiles and runtime folders private. `library.local.json` contains paths and an ID. `backups/*/restore.json` can restore prior profile text from Base64. For sensitive searches use `batch -` via stdin to avoid putting questions in shell history.
- In a managed library, use the manifest. Register evidence through the capture workflow. Editing registered files in place breaks integrity checks. The manifest detects mismatches but cannot prove who authored a statement. A library must come from a trusted source.
- Designed for one writer. No multi-user permission system, sync service, OCR or built-in chat model. The model benchmark and manual migration checks ran on Windows. [Offline CI](https://github.com/ReachGa0/better-personal-rag/actions/workflows/offline.yml) covers Windows, Ubuntu and macOS with temporary data. The hidden-attribute test runs only on Windows. Physical removable drives, NAS locking and model performance on other systems remain unverified.

### Troubleshooting

| Symptom | Action |
| --- | --- |
| A file does not appear | Check UTF-8, extension, the 2 MiB cap and privacy exclusions. Press F5 after external changes. Before moving between machines save, close and verify the drive. |
| Empty results | Check the speaker, type, date and active version. Try a distinctive literal term. Use `--all --history` deliberately. |
| Model download interrupted | Verify network access, Python or uv, then retry `prepare`. Literal lookup remains available without the model. |
| `check` succeeds but `index_current` is false | Run `prepare` for a new location. For a stale prepared index, stop the worker and run `index --full`. |
| A write was interrupted | Preserve the folder, stop other writers and run `check`. Inspect the reported files and backup before recovery. Never delete a lock blindly. |
| `committed_index_pending` | The record is already on disk. Check it with `show ID`, repair the local index and search again. Do not write a duplicate. |

### Build the Windows portable app

Packaging only. From the repository root, use the x64 Windows Python.org distribution of Python 3.14 and a fresh virtual environment. The [build script](tools/build_windows.py) requires a new file outside the checkout.

```powershell
python -I -m venv ../bpr-build
../bpr-build/Scripts/python.exe -I -m pip install --only-binary=:all: pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.11
../bpr-build/Scripts/python.exe -I -B tools/build_windows.py ../bpr-portable.zip
```

## License and credits

Better Personal RAG is licensed under [AGPL-3.0-or-later](LICENSE), version 3 of the GNU Affero General Public License or, at your option, any later version. The license covers the software. Using it does not require publishing your own notes.

The optional search layer uses [Basic Memory](https://github.com/basicmachines-co/basic-memory) for indexing and search, [FastEmbed](https://github.com/qdrant/fastembed) for local embeddings and the [BGE small English model](https://huggingface.co/BAAI/bge-small-en-v1.5). Dependencies and weights are downloaded separately and retain their respective licenses.
