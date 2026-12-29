# 安全邊界與通報

安全問題請用本庫的 [GitHub 私人漏洞通報](https://github.com/timy880093/cinema-posters-tw/security/advisories/new)，請勿在公開議題貼上憑證、個資或敏感內容

## 防禦

| 風險 | 控制 | 驗證 |
| --- | --- | --- |
| 惡意公告、跨站腳本與導向 | 僅輸出有長度限制的純文字，使用 textContent 等安全介面，詳情與圖片各自驗證 HTTPS 主機，腳本與連線僅限同源及網友回報用的固定主機，腳本網址經 Trusted Types 限定單一值，禁止外掛、表單送出、base 改寫與內嵌程式，外連加 noopener、noreferrer | 離線放入標籤、危險協定、錯誤主機與破圖，檢查無程式執行或不當連線 |
| 偽造請求與惡意來源 | 擷取目標固定，精確比對來源主機，拒絕帳密、異常連接埠、控制字元、私有及非公開位址，DNS 解析結果與實際連線一致，拒絕或逐跳重驗轉址，驗證 TLS | 模擬 DNS、轉址與逾時，不能連向私網，官網圖也需驗證 |
| 資源耗盡與資料污染 | 來源分開限速、連線及總時間限制、內容大小和型別限制、約束筆數、唯一鍵與日期，整份資料通過才寫入 | 超大資料、假成功、破損 JSON、重複 ID、日期逆序、全敗保護 |
| 高峰讀取與濫用 | 活動資料只讀靜態檔，無登入 session、任意 URL 代理或遠端搜尋端點，不存使用者查詢。唯一的寫入是[網友回報](docs/OPERATIONS.md#網友回報)，須通過真人驗證，只收現有活動與分店，每個訪客代碼每天最多 20 筆，資料表不開放直接讀寫 | 檢查頁面網路紀錄，壓測只對自有離線環境執行 |
| 第三方與供應鏈 | PR 唯讀，禁用 pull_request_target 執行外部程式，Actions 固定完整 SHA，Python 依賴鎖雜湊，更新、資料寫入、部署分權，禁止將外部資料串入指令 | 檢閱工作流程、固定版本、部署來源及權限，檢查產物不含隱藏資料 |
| 設定與資料曝光 | 最小發布清單，權杖不進記錄，無分析追蹤，圖片延遲載入且不送 Referer，明示外部圖源會收到基本網路資訊 | 核對快照、靜態資源、公開提交及實際回應 |

## 剩餘限制

GitHub Pages 上的 HTML 可以用 meta 設定大部分 CSP，但 [frame-ancestors 不支援 meta](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors)，不能宣稱有自訂 WAF、防框架回應標頭或無限 DDoS 承載能力，網站不提供敏感互動，若需額外標頭應更換支援的靜態平台

做法參考 [OWASP 跨站腳本防禦](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)、[OWASP 伺服器端請求防護](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) 與 [GitHub Actions 安全使用](https://docs.github.com/en/actions/reference/security/secure-use)，僅在本專案離線測試防禦，不對影城或外部平台做攻擊測試

主線要求走 PR、禁止強推與刪除，含管理者，單人維護的庫以實際非作者審查記錄及 CI 為合併依據，未要求同一帳號自我核准

擷取作業唯讀，寫入作業僅有固定快照所需的內容權限，部署作業才有 Pages、OIDC 所需權限，限制主線環境，不執行未信任資料與產物，寫入與部署前均核實目前提交與版本

[延後發布檢查](.github/workflows/hourly-slot.yml)每輪先以無權限工作記時，再以唯讀權限核對。獨立的派送工作才取得 `actions: write`，這項權限在平台層級涵蓋其他 Actions 操作，故不簽出程式，不讀外來文字，不使用長期權杖。請求固定本庫 `publish.yml` 的 `main`，由該流程重新驗證並決定是否寫入。呼叫端授予的是可重用工作流程的權限上限
