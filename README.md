# DiscordBot
一些寫好玩的小工具

## Twitch 開台 Discord 通知（GitHub Actions）

此功能會在指定時段檢查 Twitch 是否開台，並透過 Discord Bot 發送 Embed 通知。既有 C# 範例檔案維持不變；自動通知改由 `scripts/twitch_notify.py` 與 `.github/workflows/twitch-notify.yml` 執行。

本倉庫為公開專案。Discord Bot Token、頻道 ID、身分組 ID 與其他目標設定都**不可**寫進程式碼、workflow、狀態檔或本說明，一律放在 GitHub Secrets / Variables。

### 需要設定的 Secrets 與 Variables

請到倉庫的 `Settings → Secrets and variables → Actions` 新增：

**Secrets（必要）**

| 名稱 | 說明 |
| --- | --- |
| `DISCORD_BOT_TOKEN` | Discord Bot Token，發送通知時必填 |
| `DISCORD_CHANNEL_ID` | 要發送通知的 Discord 頻道 ID，發送通知時必填 |
| `TWITCH_LOGIN` | 要追蹤的 Twitch 登入名稱（也可改放到 Variables 的 `TWITCH_LOGIN`） |

**Secrets（選用）**

| 名稱 | 說明 |
| --- | --- |
| `DISCORD_ROLE_ID` | 開台時要標記的 Discord 身分組 ID。只有在啟用角色標記時才會使用 |

**Variables（選用）**

| 名稱 | 預設 | 說明 |
| --- | --- | --- |
| `TWITCH_LOGIN` | （無） | 若未把登入名稱放在 Secrets，可改放這裡 |
| `ENABLE_ROLE_PING` | `false` | 設為 `true` 且已設定 `DISCORD_ROLE_ID` 時，通知會標記該身分組 |

未設定 `ENABLE_ROLE_PING` 或值為 `false` 時，訊息內容為空，且不會標記任何人，適合先做測試。

### 建議上線流程

1. **先在測試頻道驗證**
   - 將 `DISCORD_CHANNEL_ID` 設為測試頻道 ID
   - 不要設定 `ENABLE_ROLE_PING`，或將它保持為 `false`
   - 確認 Bot 能在測試頻道發言
2. **再切換到正式頻道**
   - 將 `DISCORD_CHANNEL_ID` 改為正式頻道 ID
   - 若需要標記身分組，設定 Secret `DISCORD_ROLE_ID`，並把 repository variable `ENABLE_ROLE_PING` 設為 `true`

### 排程

Workflow 會在每週一至週六、台北時間 19:00–21:00 每 15 分鐘檢查一次：

- `*/15 11-12 * * 1-6`（UTC）
- `0 13 * * 1-6`（UTC，對應台北時間 21:00）

同一場直播只通知一次；若距離上次通知未滿 3 小時，也會略過，避免 OBS 短暫斷線造成重複通知。狀態寫在 `state/twitch_state.json`，成功發送後才會由 Actions 提交回倉庫。

### 手動測試

1. 打開 GitHub 的 `Actions → Twitch Live Notify → Run workflow`
2. 建議第一次勾選 `dry_run`：只檢查 Twitch 狀態，不發送 Discord 訊息，也不改狀態檔
3. 若要實際發送到目前設定的頻道，保持 `dry_run` 為關閉
4. 手動執行時 `enable_role_ping` 預設為關閉；只有在你明確打開、且已設定 `DISCORD_ROLE_ID` 時才會標記身分組

本機也可只做檢查（不需 Discord Token 或頻道 ID）：

```bash
python3 scripts/twitch_notify.py --dry-run --login YOUR_TWITCH_LOGIN
```
