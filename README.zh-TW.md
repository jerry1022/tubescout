# TubeScout

零 API 金鑰、零付費點數的 YouTube 與 Shorts 競品分析工具，給創作者與開發者使用。

TubeScout 是 Python CLI 與 MCP 伺服器。它透過行程內的 [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) 讀取**公開**頻道與影片資料，可把快照存到本機 SQLite，也能以 FastMCP stdio 方式提供工具。不需要 YouTube Data API 金鑰。

English documentation: [README.md](README.md).

## 為什麼用 TubeScout

- 用 `uvx` 就能跑，不必 OAuth、不必付費點數
- 自動分開 **Shorts 短影音** 與 **長影片**，並分別計算中位數
- 以 **爆發分數**（該類型觀看次數 ÷ 中位數，例如 `3.4x`）找出爆紅標題
- 可產出英文或繁體中文（台灣用語）的每週 Markdown 回顧
- 可查影片詳情、批次查詢、正規網址解析、字幕、留言、YouTube 自動完成關鍵字、公開 Hashtag 動態、公開播放清單分析，以及公開直播／首播分析
- 能從公開留言抽出英文與中文的觀眾提問，方便找下一支影片題目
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

# 解析網址或 11 碼影片 ID，再查公開影片詳情（一次 1 到 50 支）
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout resolve "https://youtu.be/dQw4w9wgGcQ"
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout video dQw4w9wgGcQ --json
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout video dQw4w9wgGcQ aqz-KE-bpKQ --markdown

# 公開字幕、留言與觀眾提問、YouTube 自動完成
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout transcript dQw4w9wgGcQ --lang zh-TW --kind any --format timestamps
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout comments dQw4w9wgGcQ --limit 30 --sort top --questions-only
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout suggest "AI Shorts" --lang zh-TW --region TW

# 公開 Hashtag 動態樣本：Shorts / 長影片、中位數、爆發分數、共現標籤
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout hashtag "#AI" --limit 30 --sort outlier
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout hashtag ai台灣 --shorts --markdown --lang zh-TW

# 公開播放清單分析：順序、Shorts／長影片、中位數、爆發分數、總片長、順序觀察
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout playlist "https://www.youtube.com/playlist?list=PLdemoPlaylist01" --limit 50
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout playlist PLdemoPlaylist01 --markdown --lang zh-TW

# 公開直播與首播：即將開始／直播中／已結束、中位數、爆發分數、星期與時段
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout live @handle --limit 12 --tz UTC
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout live @handle --markdown --lang zh-TW --tz Asia/Taipei
```

多數指令支援 `--json` 或 `--markdown`，方便人工閱讀與程式串接。`report` 預設輸出 Markdown；若要結構化資料請加 `--json`。`transcript` 使用 `--format text|timestamps|json`。

快照預設寫入 `~/.tubescout/tubescout.db`。本機 CLI 可用 `--db` 或環境變數 `TUBESCOUT_DB` 覆寫。MCP 的快照與每週回顧工具不接受用戶端傳入的資料庫路徑，只使用 `TUBESCOUT_DB` 或預設資料庫。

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
| `resolve_url` | 正規網址，以及影片或頻道識別碼 |
| `video_details` | 單支影片的公開數據、標籤、分類與 Short 標記 |
| `videos_batch` | 一次查 1 到 50 支影片的公開詳情 |
| `video_transcript` | 公開字幕，轉成純文字與時間軸片段 |
| `video_comments` | 公開留言，並抽出觀眾提問 |
| `search_suggest` | YouTube 搜尋自動完成關鍵字 |
| `hashtag_videos` | 公開 Hashtag 動態樣本，含 Shorts 分流、爆發分數與共現標籤 |
| `playlist_videos` | 公開播放清單樣本，含順序、中位數、爆發分數、總片長與順序觀察 |
| `channel_live` | 公開頻道直播與首播：狀態、觀看次數、中位數、爆發分數，以及星期／時段排名 |

唯讀工具會標註 `readOnlyHint` 與 `idempotentHint`。`snapshot_channel` 只會寫入設定好的本機 SQLite（`TUBESCOUT_DB` 或 `~/.tubescout/tubescout.db`）。MCP 工具不接受 `db_path` 參數。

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

- 公開資料不含私人指標。擁有者可匯入 CTR，授權 Analytics 後可查流量來源、單片留存及另行授權的收益。無法由公開資料推斷 Shorts 滑過比例。
- 公開數字可能延遲、被四捨五入，或在影片改為私人／地區限制時消失。
- Shorts 與長影片會優先使用頻道的 Shorts／影片分頁，再輔以網址與片長判斷（目前 Shorts 最長 3 分鐘），仍可能有例外。
- 搜尋結果的爆發分數是相對於**這次搜尋結果**中同類型的中位數，不是該頻道完整歷史。
- 公開擷取依賴 `yt-dlp`。YouTube 改版時請升級 `yt-dlp`。
- 部分網路或資料中心 IP 會觸發 YouTube 的機器人驗證。頻道分頁仍可能列出影片，但單支影片的按讚／留言數可能缺漏。此時 TubeScout 會盡量用公開頻道 RSS 補上觀看次數與日期。若要較完整的批次數據，可選擇設定 `YOUTUBE_API_KEY`。
- 成長差值至少需要一筆已存快照；第一次快照沒有可比較的基準。
- 逐字稿依賴公開字幕軌。自動字幕可能缺漏、延遲，或在部分影片、語言、資料中心 IP 上被擋。
- 留言擷取依賴公開留言是否開放。關閉留言、年齡限制或資料中心 IP 驗證時，可能只拿到較少留言，甚至沒有。觀眾提問是用規則抽取，不是語言模型。
- 自動完成建議來自 YouTube 公開 suggest 端點，會隨語言、地區與時間變動。
- Hashtag 動態（`/hashtag/<tag>`）是 YouTube **公開、不完整、依排序抽出的樣本**，不是使用該標籤的完整影片目錄，也不是私人分析數據。
- 播放清單分析只讀取**公開**清單頁。私人或未公開清單無法開啟。隱藏或缺少的觀看次數會留空。順序觀察（哪些順位觀看較高、後半段中位數是否較低）是公開資料推估，不是 YouTube 工作室的續看率、流量來源或播放清單點閱率。
- 直播與首播分析讀取頻道**公開**的 `/streams` 分頁。每筆資料會依公開的 `live_status`／`was_live`／`release_timestamp` 分成即將開始、直播中、已結束或狀態不明。同時在線人數、聊天室、超級留言與 YouTube 工作室直播數據**無法**透過這條路徑取得，也不會捏造。
- TubeScout 與 YouTube、Google 沒有隸屬關係。

## 開發

```bash
uv sync --extra dev
uv run ruff check src tests
uv run pytest
uv build
```

## 安全性

請見 [SECURITY.md](SECURITY.md)。TubeScout 會在擷取前驗證 YouTube 目標、把字幕與 suggest 請求限制在 HTTPS 的 YouTube／Google 主機、只使用參數化 SQLite，且不會以 shell 呼叫 `yt-dlp`。

## 授權

MIT，見 [LICENSE](LICENSE)。

## 成長雷達與留言選題

```bash
uv run tubescout snapshot @handle
# 至少一小時後再執行報表，建議每天保存一次快照
uv run tubescout report @handle --lang zh-TW --html > radar.html
uv run tubescout comments dQw4w9wgGcQ --ideas --limit 100
```

週報選最接近七天前的快照，實際間隔可能超過或短於七天。日均增量是兩次觀看數之差除以經過天數。未滿一小時、缺值或沒有共同影片時不推算。首次出現在比較樣本中的影片不一定是新上架。HTML 可離線篩選影片類型、點欄名排序。點影片連結需連網。

選題榜只使用這次抓到的觀眾提問，統一全半形、英文大小寫、空白與常見句尾標點後，依次數、已知按讚總數排序。語意相似但用字不同的問題會分開列出。MCP 的 weekly_report 回傳 growth，video_comments 回傳 ideas。

## 離線成長回放

```bash
uv run tubescout replay @handle > replay.html
uv run tubescout replay @handle --limit 60 --json
```

使用已存的頻道代號或 UC ID。預設從最新 30 筆快照往回選，保留相隔至少一小時的時間點。
開啟 HTML 後可播放、拖曳時間軸、篩選影片類型。總觀看顯示當期樣本，日均增量需要兩次觀測，
加速榜需要三次。若日均增量由 100 增至 350，加速榜就顯示 +250。缺少資料不補零。
資料完全來自本機，如需分享 HTML，請注意檔案內含這段期間的影片標題、ID 與觀看紀錄。

## 選題研究與多頻道追蹤

```bash
uv run tubescout studio @mychannel @rival1 @rival2 --limit 30
uv run tubescout watch add @mychannel @rival1 @rival2
uv run tubescout watch list
uv run tubescout watch run --limit 30
uv run tubescout watch remove @rival2
```

第一個頻道為主頻道，可另加五個競品。可只分析自己。兩個命令皆支援 `--json`。
追蹤清單存於快照資料庫，`watch run` 每次手動執行一次，保存快照並產生選題報告。
移除頻道保留歷史快照。部分更新失敗時仍輸出其他頻道的結果，結束碼為 1。
主頻道失敗時跳過選題報告。MCP 提供 `creator_studio` 和 `channel_watchlist`。

- Shorts 與長影片分開計算。依公開上架日期統計各星期的觀看中位數，同一星期幾至少兩支才參與排名。
- 比較有無數字、問號、重複關鍵詞的觀看中位數和樣本數。中文以 2–4 字片段近似，英文統一大小寫。
- 競品同類至少三筆有效觀看數且中位數大於零，才列出達兩倍中位數且主頻道同類樣本未出現的標題詞，附原片連結。
- 標題詞可能只代表用字不同。樣本無法證明整個頻道沒做過該主題。累積觀看受片齡等因素影響，不能推斷因果或最佳發片時刻。

## 互動選題工作室

```bash
# 直接抓公開資料，或使用既有的 snapshot / watch run 紀錄
uv run tubescout studio @mychannel @rival --html > studio.html
uv run tubescout studio @mychannel @rival --offline --html > saved.html
```

離線模式只讀取各頻道最新快照，缺少資料時直接提示，不連網。可用 `--db` 指定既有資料庫。
各頻道擷取時間可能不同，請展開「快照時間」核對。MCP 的 creator_studio 也支援 offline=true。
HTML 內可搜尋競品標題詞、比較星期與標題特徵，跨格式收藏題目並改寫構想。
收藏內容僅保留在目前頁面，關閉前請匯出文字企劃清單。分享報表前請留意其中的頻道和影片資料。

## 1.0 監控與分析指南

```bash
uv run tubescout serve
# 瀏覽 http://127.0.0.1:8787，加入自己的頻道及競品，按更新快照
uv run tubescout monitor --interval 3600 --visual
uv run tubescout radar @mychannel @rival --floor 100
uv run tubescout ideas @mychannel @rival --video VIDEO_ID --query 攝影
uv run tubescout thumbnails @mychannel --channel --limit 5
uv run tubescout export @mychannel @rival -o report.xlsx
```

- 儀表板只供單人本機使用，沒有帳號驗證。Docker 可用 `docker compose up --build` 啟動，加入頻道後執行 `docker compose --profile monitor up -d` 啟動每小時更新，資料存入具名卷。勿將服務公開到網路。
- 命令列 monitor 預設執行一次。加上 --interval 後程序需持續運作，最短 300 秒。快取預設 3600 秒，--ttl 0 強制更新。watch run 也可加 --ttl 秒數，僅更新過期頻道。失敗時 429、503 或逾時最多重試兩次。
- 相隔一小時以上的兩筆快照可算日均增量，三筆可看加速度。最近日均增量至少達門檻且為上段兩倍稱為爆發，若之前曾達門檻再降至一半，則標為二次成長。首次觀測不等於上片。互動率採各影片（讚＋留言）除以觀看的中位數。覆蓋率表示當期有可比較觀看數的影片比例。
- 雷達顯示樣本標題變化及前後增量、熱門詞的加速與降溫。縮圖僅存分析結果和像素指紋。編碼差異可能被判為換圖，中央邊緣占比只是構圖參考。--visual 會在更新時檢查各類前三支。縮圖和標題都只能從開始記錄後比較。
- 選題分數由相對觀看（40）、重複出現（15）、成長（15）、觀眾提問（20）及搜尋建議（10）組成。缺資料不加分。字幕取前三秒內開始的完整片段，情緒採中英關鍵字規則。可指定最多五個 --video。--prompt 產生企劃提示，MCP 的 creator_brief 由用戶端模型生成企劃。請先確認可分享其中的公開留言。
- 推播預設關閉。設定環境變數 TUBESCOUT_TELEGRAM_TOKEN、TUBESCOUT_TELEGRAM_CHAT 或 TUBESCOUT_DISCORD_WEBHOOK，明確加入 --notify telegram 或 --notify discord 才會發送。每次最多六筆事件，同一平台、頻道、影片和事件成功送達後冷卻 24 小時。請勿提交憑證。
- CSV 匯出影片資料。Excel 另有頻道、趨勢、標題變化與缺失資料表。MCP 新工具有 batch_radar、opportunity_radar 及 thumbnail_history。

## 2.0 創作者工作區

執行 `tubescout serve` 後在本機開啟 `/app`，可切換繁中、英文或日文。加入頻道後排程更新，多次快照才能計算增速。安裝到主畫面只會快取介面，分析仍須連回本機。原版首頁、CLI 及部分分析欄位維持原語言。

- `tubescout discovery @demo @rival` 比較增速、互動與發布後 1、6、24、72 小時的實際觀測。缺精確時間不補值。加兩個以上 `--video ID` 可指定對戰。
- `tubescout heatmap @demo @rival` 顯示最新影片所在週往前八週的題材擴散。日文假名、拉丁文字與漢字只是標題線索，無法代表國別。
- `tubescout lab @demo --idea "新手攝影"` 比較爆款特徵並產生標題、縮圖及系列草稿。加 `--video ID` 會連線抓字幕找轉折與剪輯段落。先記錄縮圖才有影像特徵。
- `tubescout universe @demo @rival --html map.html` 匯出互動圖。加 `--query 攝影` 搜尋競爭頻道，加 `--video ID` 比對留言問題與標題供給。
- `tubescout maintain --days 180` 預覽過期資料。加 `--archive backup.db.gz` 建立完整備份，另加 `--apply` 才會刪除舊快照，每個頻道保留最後一筆。
- `tubescout daily` 列出追蹤摘要。加 `--at 00:00 --refresh` 會在程序開啟期間每天台灣時間早上八點抓取。MCP 的 daily_intelligence 和 creator_lab 提示可由連接的 AI 生成文字，research_batch 可整批分析。
- `tubescout owner --csv studio.csv` 僅在本機分析 YouTube Studio 匯出的各影片曝光點閱率百分比。OAuth 需安裝 owner 額外依賴與自備 Google 桌面 OAuth 用戶端，操作見英文說明。請勿分享金鑰或報表。

## 3.0 創作情報

先用 `tubescout watch add @demo @rival` 建立追蹤清單，再執行 `tubescout watch run` 與 `tubescout serve`。把範例換成實際頻道。瀏覽器開啟 /app，從導覽列進入 /atlas 歷史圖表、/brief 每日情報或 /ops 診斷頁面。

| 指令 | 用途 |
| --- | --- |
| forecast @demo | 用首日實測值和至少五支已滿七天的同類影片估算七日觀看區間。分數是排名，回測只用當時已成熟的樣本。 |
| strategy @demo --weekly 3 --seconds 60 | 內容健檢、情境試算與 30 天行事曆。透過 MCP strategy_copilot 可自由提問。 |
| intelligence @demo @rival | 最新快照往前七天的競品變動，另加 --online 查可見狀態與合作揭露。 |
| audience VIDEO_ID VIDEO_ID | 留言情緒、重複文字、需求分群與 FAQ 企劃。 |
| experiment @demo | 實驗紀錄與重複勝出策略。輸入方式見英文文件。 |
| agent --refresh --at 00:00 | 常駐執行，每天台灣時間早上八點產生情報。另加 --model 名稱可使用本機 Ollama。 |

未啟用模型時使用範本。昨日結果是按歷史觀測重建的回測。無法從公開資訊斷定推薦原因或區分所有刪除與私人影片。同步、備份、PostgreSQL 公開快照鏡像、Redis 快取和診斷皆需自行啟用。私人分析不加入情報。預設不發送通知。

## 5.0 創作工作台

啟動 `tubescout serve`，前往 http://127.0.0.1:8787/creator 。空資料庫可試用示範，或在 /app 加入追蹤。同步按快照編號增量載入，清理或還原資料庫後請重整。離線只快取介面與示範。品牌、負責人與標題改版紀錄存在此瀏覽器，權限另由 /board 管理。

- 按 Ctrl / Cmd + K 查詢本機樣本或切換工具。地區只比對文字。戰情室按最近兩次不同時間的觀測換算日增量。頻道取樣範圍可能不同。流量回放加總各片最後已知觀看，年度匯出按 UTC 年內首次與末次觀測差計算。
- 用 `tubescout lab @demo --idea 旅遊 --video VIDEO_ID` 的 JSON 補充開場和已儲存的縮圖指標。用 owner 單片 JSON、影片秒數與 SRT 或 VTT 比對留存。這些檔案只在分頁讀取。
- `tubescout shorts 自有影片.mp4 字幕.srt cuts --count 2` 需要支援 libass、libx264 的 FFmpeg 與中文字型。置中裁切並燒錄字幕，輸出 15–60 秒直式影片，請檢查構圖。有安裝本機 Ollama 模型可加 `--model 模型名` 選片，或用 `tubescout screenplay "主題" 模型名` 寫逐字稿。
- 用 `tubescout daily --at 00:00 --refresh --backup ./private --model 模型名` 常駐執行每日 UTC 摘要及備份。省略模型可輸出 JSON。備份不自動刪除。用 `tubescout vault before.db` 備份，停止服務後加 `--restore` 還原可信任的 SQLite，原資料會另存 .bak。
- owner 預設只授權當次。選用 `--profile 名稱` 會透過 keyring 保存更新憑證，請使用可信任的作業系統鑰匙圈，不同帳號分開命名。解除連結時請撤銷 Google 授權並刪除鑰匙圈內的 TubeScout 項目。

## 4.0 製作工作室

安裝原始碼時使用 `pip install ".[creative]"` 可啟用影像與文書工具。OCR 另需 Tesseract 及對應語言包。AI 使用已安裝的本機 Ollama 模型或 MCP 用戶端。核心功能不需要模型。

| 指令 | 用途 |
|---|---|
| broadcasts @demo @rival --ics live.ics | 直播首播排程、回放增量與可能撞期。未提供長度時暫估一小時。 |
| story VIDEO_ID --query 剪輯 | 字幕章節、節奏、重複內容與搜尋。加 --model 指定向量模型。 |
| vision VIDEO_ID --html compare.html | 保存手機尺寸縮圖並比較版本、OCR、焦點和人臉數量。 |
| ledger @demo --interval 900 | 首日紀錄預測，後續核對七日成效。另需持續收集快照。 |
| markets --html markets.html | 地區榜單、題材落差和地圖。需官方金鑰或自行提供 CSV。 |
| business @demo @rival --pdf kit.pdf | 報價與商業資料包。預設單價是假設值。私人收益用 revenue 另行授權。 |
| library preference --text 偏好短句 | 本機偏好。以 published 記錄已拍過的題材。 |
| member editor1 editor | 產生看板編輯金鑰，執行 serve 後開啟 /board。viewer 僅查看，revoke 撤銷。 |
| monthly @demo --folder reports | 常駐產生上月簡報。依快照估算，並非 Studio 完整觀看。 |
| crew @demo @rival --request 台灣AI工具 --longs 3 --shorts 7 --html plan.html | 下週製作企劃。加入 --model 模型名稱可依序執行八個角色。 |

Chrome 可透過開發人員模式載入 src/tubescout/extension 資料夾。擴充功能只查詢本機 8787 服務。請勿將本機儀表板開放至公網。板卡與研究庫、縮圖及備份可能含個人資料，請妥善保存。
