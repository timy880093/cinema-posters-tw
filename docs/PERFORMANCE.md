# 靜態讀取驗收

在專案根目錄，以 Python 3.12 以上執行以下指令，`dist` 換成要驗收的發布目錄

```sh
python3 scripts/measure_reads.py dist
```

工具只讀取 `index.html`、`app.js`、`styles.css`、`ticket.svg` 和 `data.json`，列出每檔與合計的原始大小及 gzip 第 6 級壓縮大小，任一檔案缺少、大小為零或為符號連結就停止

## 驗收方式

- 僅在 `127.0.0.1` 臨時連接埠供應預先壓縮的五個檔案，50 個用戶端同步起跑，各自沿用 HTTP 連線依序讀取五檔四輪，共 1,000 次請求
- 每次檢查 HTTP 200、gzip 編碼及回應內容是否逐位元組吻合，逾時也計入錯誤
- 回報系統與 Python 版本、錯誤數、每秒成功讀取次數及成功請求 p95，當次讀取時間從送出請求算至收完並核對內容
- 零錯誤且五檔 gzip 合計不超過 100 KiB 才通過，未通過時回傳非零結束碼
- 在驗收紀錄附主線提交、資料的 `generatedAt` 與命令輸出，讓結果對得上實際發布版本

## 如何解讀

每次冷啟動假設五檔都下載一次，以 [GitHub Pages 每月 100 GB 流量軟上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) 的 100,000,000,000 位元組除以 gzip 合計並取整數，估算同源檔案可供下載的次數

此值未計協定開銷、快取命中、爬蟲或實際伺服器壓縮差異，外部圖片的流量與手機載入時間另行檢查

本機量測只反映該環境下的靜態讀取，未向 GitHub Pages 或影城發送請求，不能推算公開站尖峰吞吐或可用性保證
