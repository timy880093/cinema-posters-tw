# 公開資料契約 v1

`data.json` 是 UTF-8 JSON 物件，與網站同一目錄，下列值僅用於說明，測試資料不得發布

```json
{
  "version": 1,
  "generatedAt": "2026-12-21T14:17:00Z",
  "sources": [
    {
      "id": "spot",
      "name": "光點華山電影館",
      "url": "https://www.spot-hs.org.tw/news/events.html",
      "status": "ok",
      "lastSuccessAt": "2026-12-21T14:17:00Z",
      "count": 1
    }
  ],
  "events": [
    {
      "id": "spot-2026-example",
      "source": "spot",
      "movie": "範例電影",
      "gift": "A3 海報",
      "week": 2,
      "start": "2026-12-22",
      "end": "2026-12-25",
      "dates": ["2026-12-22", "2026-12-25"],
      "venues": ["光點華山電影館"],
      "sessions": "限耶誕特別場",
      "description": "購買指定套票，每張票附一張海報，送完為止",
      "url": "https://www.spot-hs.org.tw/news/events.html",
      "image": null,
      "imageKind": null,
      "checkedAt": "2026-12-21T14:10:00Z",
      "origin": "automatic"
    }
  ]
}
```

## 解讀

- 時間戳用 UTC、秒精度、尾碼 Z，日期用台北曆日 YYYY-MM-DD，含起訖兩日，依實際日曆驗證，週次為正整數或 null，首週為 1
- `start`、`end` 是該款贈品的適用範圍，各可為 null，單日兩者相同，不連續日期用完整有序 `dates`，有列日期時僅限這些日子，無清單用空陣列
- 外層活動起訖與週次辦法衝突時，以明載場次的條件為準，說明補充公告期間與差異，須保留售票與放映日的語意，未明確的結束日、跨年、週次和適用場不可自行推定
- `venues` 僅列已指明的分店，未明確用空陣列，`sessions` 是簡短純文字，未明確用 null，記錄廳別、時段、版本和特殊限制，長條件放 `description`
- `movie`、`gift`、`description` 必填，使用原片名、簡短贈品名稱與必要事實摘要，不複製整篇內容，`url` 是官方明細或能定位該項的官方列表
- `image` 是允許的官方 HTTPS 圖片 URL 或 null，`imageKind` 分別用 `gift`、`announcement`、`movie` 或 null 表示特典示意、活動宣傳、電影主視覺或無圖片，兩欄同時存在或同時為 null
- `source` 對應唯一影城代碼，`id` 使用來源、穩定公告識別與週次或方案區分，同名不同院線、不同廳別與同片換週不能互蓋，禁止以列表順位或抓取時間為鍵
- `origin` 為 `automatic` 或 `verified`，後者是依官網人工核對的補充，`checkedAt` 記錄這一筆實際確認時間，讀取舊檔或重跑時不得冒充重新確認
- `status` 用 `ok`、`partial`、`error` 表示該次完整讀取、部分取得、有錯誤且未更新，`lastSuccessAt` 是最近一次完整讀取時間或 null，`count` 計算畫面可查的該來源資料數，含保留項目
- `generatedAt` 是整份快照建立時間，所有來源皆失效時除明確下架外停止發布，前端以現在時間獨立判斷逾期

## 模組交接

- `posters/registry.py` 維護每一來源的 `id`、`name`、`url`、准許連線主機與圖片主機，見 [來源](SOURCES.md)
- `posters/sources/<id>.py` 各提供 `collect(fetch, today)`，`fetch(url)` 只傳回已驗證官網的文字，失敗丟出例外，`today` 是台北的 Python date
- 回傳二元組 `(events, complete)`，每筆為上述字典，管線補上 `source`、`checkedAt`、`origin`，`id` 含來源前綴，以小寫英數和連字號組成
- 確認列表結構正常且無海報才回 `([], True)`，部分詳情失敗且已有可信資料可回 `(events, False)`，無法辨識頁面、來源受阻或無有效局部結果要丟出例外
- `verified/<id>.json` 是核對後的完整事件陣列，僅用於無法自動可靠處理的官方內容，同鍵可用新核實資料更正，舊手工紀錄不覆蓋更新資料，表單式補充也要通過同一驗證
- `python -m posters --previous previous/data.json --output dist/data.json` 執行全流程，首次啟動允許明確無前版，既有損壞前版必須失敗，離線驗證用 `python -m posters --validate dist/data.json`

## 合併、移除與期限

1. 同一筆的分館、日期、廳別與票種必須適用於彼此，組合不同就拆筆，例如甲館 22 日、乙館 25 日不能合成兩館兩天
2. 全部讀取成功用該來源新自動資料取代舊自動資料，完整空列表亦然，部分成功按 ID 更新並保留本輪未核實的舊自動資料及時間，失敗僅沿用，未完整成功不得更新來源的成功時間
3. 人工資料每次只從主線的 verified 重建，不複製前版人工紀錄，同 ID 採較新的核對時間，時間相同時人工更正優先，移除人工補充後若同筆自動資料也需下架，必須一起加進撤除清單
4. 最後套用 `verified/withdrawn.json` 內的事件 ID 陣列，所有來源都失效時原則上不發布，僅允許從有效前版確實刪除明列下架項的緊急更新，不得變動其他事件、偽造核對時間或帶入新增資料，清單保留期間即使重抓也不能復活
5. 有明確截止日的資料，結束後保留 30 天供回查，無截止日以明載起日與最後核對日兩者中較晚者為基準，超過 30 天退出清單，僅有單邊日期或日期皆未知的活動標示待確認，查指定日只有明載適用的日期或完整區間才能命中
6. 無效事件、格式不明或整批重複不能蓋過前次可信資料，來源失敗必須回報，初次啟動前版缺少和既有檔案讀取失敗以不同途徑處理
