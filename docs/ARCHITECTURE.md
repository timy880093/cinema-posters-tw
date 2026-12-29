# 架構與取捨

## 先看流量方向

影迷常在上映、開賣或換週時同時查詢，影城公告的更新頻率遠低於查詢次數，適合把昂貴的網路存取與解析放在發布前完成

```text
影城公開頁面 ── 每小時排程 ── 各來源獨立擷取、辨識、驗證
                                   ↑ 上次有效資料、核對過的補充資料
                                   ↓
                              新的完整 JSON
                             ↙             ↘
                snapshots 分支留存     靜態介面與同一份 JSON
                                             ↓
                                  GitHub Pages 快取分發
                                             ↓
                                  讀者裝置搜尋、篩選與查看
```

讀者不會觸發影城公告擷取，只有打開活動明細時才向 Supabase 讀取網友回報，瀏覽器依畫面需要才會載入影城圖片，圖源有自己的頻寬與使用條件

## 決策

| 問題 | 選擇與代價 | 何時改變 |
| --- | --- | --- |
| 介面 | 原生 HTML、CSS、JavaScript，單頁查詢，無前端套件或建置服務，仍須手動測鍵盤與狀態同步 | 需要跨頁互動或大量共用元件時再評估框架 |
| 整理公告 | Python 3.12 以上、Beautiful Soup 搭配內建 HTML 解析器、固定依賴雜湊，適合異質頁面與離線測試 | 依賴動態顯示的頁面先找官網本身提供的公開資料，無法辨識則回報 |
| 寫入與復原 | 公開的獨立資料分支保存 JSON，程式碼 PR 不帶每小時異動，讀者不碰 GitHub API，需監控歷史增長 | 資料差異及長期歷史讓儲存或檢出過重時再分片與歸檔 |
| 服務 | GitHub 公開庫、標準 Linux Actions、Pages，無額外雲端密鑰或自管主機，犧牲部分回應標頭控制與嚴格排程保證 | 實測頻寬逼近上限或要完整自訂回應標頭時優先評估 Cloudflare Workers Static Assets |
| 可用性 | 單一來源失效沿用該來源上一版並顯示時間，全部失敗時除明確下架外不取代線上資料，靜態頁自行判斷過期 | 若需要準點或跨區備援，要另評估排程與告警服務 |

活動資料不設資料庫，也沒有會員或個人化伺服器，只有需要在幾分鐘內更新的網友回報使用 Supabase，故障時活動清單照常顯示，查詢內容留在使用者裝置，先把預算與維護成本用在判斷海報、特典規則與更新品質

## 容量與預算

- [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) 每月流量軟上限 100 GB，發布站點上限 1 GB，也可能遇到限流，適合本案非營利公開資訊站，無法承諾任意峰值
- 以同源核心檔案壓縮後 100 KiB 估，100 GB 約可供 97 萬次冷啟動，實際需扣除協定開銷、其他請求和爬蟲，這是頻寬試算，須另量實際大小與受控並發，不能換算為 CDN 保證的每秒請求數
- 公開庫使用 [標準託管執行器](https://docs.github.com/en/billing/concepts/product-billing/github-actions)，不使用大型或付費執行器，短期成品用於交接，不將庫當圖床
- 每小時一次每月約 672 至 744 次，[Cloudflare Pages 免費版](https://developers.cloudflare.com/pages/platform/limits/) 每月 500 次建置，逐次觸發平台建置會超額，[Workers 靜態資產請求](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/) 免費且無次數上限，改用時需處理帳號、部署授權與額度
- 來源頁和大量圖片不打包進 JSON，限制項目數與字串長度，延遲載圖，接近預算先縮短已結束資料保留期、拆分歷史與壓縮資料，再按免費服務限制遷移

## 一致性邊界

排程、手動和合併後更新共用一個發布群組，前一次寫入或發布未結束時不互相取消，讀取最新有效狀態後產生完整快照，再以既有檔案版本檢查並寫入，拒絕覆蓋其他寫入

只有快照寫入成功才能發布同一批資料，發布失敗仍保留原站，下一批會由已驗證狀態繼續，來源健康和網站是否過期分開顯示

新舊瀏覽器快取可能同時存在，沿用穩定的資料版本，破壞性變更要先部署兼容的讀取端，並避免混用新舊檔案

寫入和部署前各核對當前 main 是否仍指向本次提交，因為 [重新執行會沿用舊提交](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)，僅靠排隊不足以避免舊版覆蓋新版

更新狀態使用 [GitHub Contents API](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents) 的前版 blob SHA 或同等的原子版本保護，不盲目重試衝突，部署前比對快照仍是這次寫入的版本，部署後比較線上資料與本輪產物的雜湊，允許快取在有限時間內更新

## 排程延遲的取捨

[原生排程](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)有延遲或漏跑的可能，本專案另採[環境計時](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#wait-timer)在執行器外等待，每批 24 次、逐次檢查。每輪只用短時間的標準執行器，無須額外託管、長期密鑰或讀者觸發。兩條途徑都依賴 GitHub，仍可能一起中斷，並且增加檢查工作的執行次數

[唯一的發布流程](../.github/workflows/publish.yml)會在取得正式發布群組後再次確認本小時內容，避免原生和補位同時收到通知而重複擷取。補位的等待不會鎖住主線發布。操作和停用方式見[維運](OPERATIONS.md#每小時發布檢查)
