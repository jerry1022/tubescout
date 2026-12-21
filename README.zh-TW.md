# TubeScout

零 API 金鑰、零付費點數的 YouTube 與 Shorts 競品分析工具，給創作者與開發者使用。

TubeScout 是 Python CLI 與 MCP 伺服器。它透過行程內的 [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) 讀取**公開**頻道與影片資料，可把快照存到本機 SQLite，也能以 FastMCP stdio 方式提供工具。不需要 YouTube Data API 金鑰。

English documentation: [README.md](README.md).

## 為什麼用 TubeScout

- 用 `uvx` 就能跑，不必 OAuth、不必付費點數
- 自動分開 **Shorts 短影音** 與 **長影片**，並分別計算中位數
- 以 **爆發分數**（該類型觀看次數 ÷ 中位數，例如 `3.4x`）找出爆紅標題
- 可產出英文或繁體中文（台灣用語）的每週 Markdown 回顧
- 可選擇自備 `YOUTUBE_API_KEY` 加快批次數據查詢；沒有金鑰也能完整使用

## 快速開始

```bash
# 從 GitHub 執行（尚未發布到 PyPI）
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout --help

# 本機專案
uvx --from . tubescout channel @YouTube
```

需要 Python 3.10 以上。

## CLI 範例

```bash
# 頻道總覽：Shorts / 長影片、觀看、按讚、留言、片長、日期、網址、中位數
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout channel @handle

# 依爆發分數列出突出影片
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout outlier @handle
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout channel @handle --outlier

# 關鍵字搜尋，可指定台灣語言與地區
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout search "AI Shorts" --shorts --lang zh-TW --region TW --sort outlier --limit 10

# 比較 2 到 6 個公開頻道
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout compare @channelA @channelB @channelC

# 儲存本機快照，並顯示相對上次的成長
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout snapshot @handle

# 每週回顧（預設英文；加上 --lang zh-TW 使用繁體中文）
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout snapshot @handle
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout report @handle --lang zh-TW
```

多數指令支援 `--json` 或 `--markdown`，方便人工閱讀與程式串接。`report` 預設輸出 Markdown；若要結構化資料請加 `--json`。

快照預設寫入 `~/.tubescout/tubescout.db`，可用 `--db` 或環境變數 `TUBESCOUT_DB` 覆寫。

### 可選的 YouTube Data API 金鑰

若設定 `YOUTUBE_API_KEY`，TubeScout 可用免費的 YouTube Data API v3 加快批次影片數據查詢。金鑰永遠不是必要條件，也不會寫入 SQLite 或出現在輸出中。

## MCP 伺服器

```bash
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout mcp
```

伺服器使用 stdio，提供：

| 工具 | 用途 |
| --- | --- |
| `channel_stats` | 公開頻道資訊、Shorts 與長影片、中位數 |
| `search_videos` | 關鍵字搜尋、篩選與排序 |
| `compare_channels` | 並排比較 2 到 6 個頻道 |
| `snapshot_channel` | 本機 SQLite 快照與成長差值 |
| `weekly_report` | 每週回顧 Markdown 與結構化資料 |
| `channel_outliers` | 近期影片的爆發分數 |

唯讀工具會標註 `readOnlyHint` 與 `idempotentHint`。`snapshot_channel` 只會寫入本機 SQLite。

### Claude Desktop

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

### Cursor

`.cursor/mcp.json`：

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

### Codex

`~/.codex/config.toml`：

```toml
[mcp_servers.tubescout]
command = "uvx"
args = ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
```

### Grok Bot

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

## 誠實限制

TubeScout 只能看到**公開**中繼資料。

- 無法取得 YouTube 工作室的私人數據：點閱率、曝光次數、續看率曲線、流量來源、收益，或 Shorts 的觀看／滑過比例。
- 公開數字可能延遲、被四捨五入，或在影片改為私人／地區限制時消失。
- Shorts 與長影片會優先使用頻道的 Shorts／影片分頁，再輔以網址與片長判斷（目前 Shorts 最長 3 分鐘），仍可能有例外。
- 搜尋結果的爆發分數是相對於**這次搜尋結果**中同類型的中位數，不是該頻道完整歷史。
- 公開擷取依賴 `yt-dlp`。YouTube 改版時請升級 `yt-dlp`。
- 部分網路或資料中心 IP 會觸發 YouTube 的機器人驗證。頻道分頁仍可能列出影片，但單支影片的按讚／留言數可能缺漏。此時 TubeScout 會盡量用公開頻道 RSS 補上觀看次數與日期。若要較完整的批次數據，可選擇設定 `YOUTUBE_API_KEY`。
- 成長差值至少需要一筆已存快照；第一次快照沒有可比較的基準。
- TubeScout 與 YouTube、Google 沒有隸屬關係。

## 開發

```bash
uv sync --extra dev
uv run ruff check src tests
uv run pytest
uv build
```

## 安全性

請見 [SECURITY.md](SECURITY.md)。TubeScout 會在擷取前驗證 YouTube 目標、只使用參數化 SQLite，且不會以 shell 呼叫 `yt-dlp`。

## 授權

MIT，見 [LICENSE](LICENSE)。
