# 官網與收錄範圍

首批目標為台灣主要連鎖影城及可核對的獨立戲院，以下為 2026-12-21 的入口調查，實際連線結果與收錄筆數依每次更新為準

| 代碼 | 官網 | 取材與風險 |
| --- | --- | --- |
| broadway | [百老匯影城](https://www.broadway-cineplex.com.tw/news.html) | 官方公開影城活動列表與單筆公告，僅特典標題不足以證明有海報，不讀會員資訊 |
| vieshow | [威秀影城](https://www.vscinemas.com.tw/event/index.aspx) | 電影活動與詳情，同頁多週與特殊廳，部分環境回 403 |
| showtimes | [秀泰影城](https://www.showtimes.com.tw/programs/) | 逐片官網介紹中的特別場、套票、贈品與日期，排除僅寫電影海報的圖片替代文字 |
| ambassador | [國賓影城](https://www.ambassador.com.tw/home/EventList) | 好康及公告詳情，排除餐飲與非海報贈品 |
| sk | [新光影城](https://www.skcinemas.com/News/News) | 最新消息與活動內容，拒絕不安全圖源 |
| miramar | [美麗華影城](https://www.miramarcinemas.tw/News?Category=2) | 影城活動與圖片說明，單靠會員紅利圖不能推定有電影海報 |
| miranew | [美麗新影城](https://www.miranewcinemas.com/News/Index?type=1) | 影城活動與詳情，排除銀行刷卡頁 |
| in89 | [in89 豪華影城](https://www.in89cinemax.com/) | 分館活動及電影特別場，區分館別與場次，動態內容無法確認時標記 |
| venice | [威尼斯影城](https://www.venice-cinemas.com.tw/news.php?PID=2) | 最新活動與週次詳情，部分環境回 403 |
| spot | [光點華山電影館](https://www.spot-hs.org.tw/news/events.html) | 館內活動及首頁連結的專題頁，個別日期與套票分開 |
| mld | [MLD 台鋁影城](https://mldcinema.com.tw/topicList.php) | 主題活動中的明示海報方案，核對實際圖檔與領取規則，不取版面占位圖 |
| taipei | [光點台北](https://www.spot.org.tw/news_events/news.html) | 影城活動與圖文公告，購票特典與套票分列，純圖片內容需人工核對 |

## 斗六與嘉義

新增前先依[計畫](PLAN.md)升級讀取端。兩個網域共用相似版面，官網各自公告，適用活動與核對時間分開記錄

| 代碼 | 官網 | 範圍 |
| --- | --- | --- |
| uch | [環球中華影城](https://www.uch-movies.tw/news.aspx) | 雲林斗六館公開活動快訊及明細 |
| chiayi | [嘉年華影城](https://www.3d-movies.tw/news.aspx) | 嘉義市活動快訊及明細 |

只使用各自 HTTPS 官網的活動入口和圖片。清單縮圖歸類為活動宣傳圖，無可靠圖源時保留文字與連結。不把海報袋、立牌、餐飲贈品或僅有電影主視覺的介紹視為贈送海報

## 資料品質

1. 只收官方對外發布的電影海報活動，要有明確贈送、兌換、套票、加購或特典依據，不把電影宣傳圖、立牌、一般片介、卡片、已抽完的得獎名單或新聞轉述當作贈品
2. 圖片優先順序是特典、活動圖、電影主視覺，保留類型和來源，沒有可用圖時顯示文字，不能因缺圖捨棄有價值的公告
3. 只讀公開資訊，不登入、不接觸購票或會員交易，不繞過禁止擷取與驗證機制，尊重公告使用限制、robots 規則、限流和拒絕回應，受阻就標示
4. 針對圖片式公告或機讀受阻來源，可補上逐筆核對的事實、真實核對時間、官方連結與適用日期，手工補充不計作自動成功，售罄、過期或更正要能撤下
5. 每小時重讀官網，限制各來源總請求數、速率、逾時與回應大小，列表結構改變或 200 的錯誤頁不得被視為成功，個別來源失敗不能清空其他資料
6. 若官網只呈現宣傳檔期或未說明一般版適用與否，寫明「依官網公告」，不得猜測送完日、適用分店、週次或庫存

光點台北的領取規則全在活動圖，排程每小時比對特典區的標題與圖片網址，清單吻合才記錄完整比對成功，活動詳情仍保留人工核圖時間。任一項異動會回報失敗，需回到[特典區](https://www.spot.org.tw/news_events/news.html#gift)核對並以 PR 更新 `verified/taipei.json`，非海報周邊在解析器中列明。相同網址替換圖片內容無法由此比對識別

## 百老匯公開活動

- 以影城官網載入的 [活動列表](https://www.broadway-cineplex.com.tw/News/GetSPNews) 取得正整數公告編號，逐一核對公開詳情，讀取範圍不含會員、購票與銀行優惠
- [電影票可換海報的公告](https://www.broadway-cineplex.com.tw/news-info.html?sid=3515) 要分開判定開放兌換日及適用場次，只有圖上明載的日期、版本與週次才採用人工補充
- 2026/12/21 核對六張官網活動圖，以公告編號、標題、活動圖網址、發佈日及完整說明的摘要比對，贈品在說明內，任一欄改動即停止沿用舊圖上的欄位，標示待確認或保留可自動判讀的條件
- 自動核對時間代表文字公告讀取時間，引用圖片的說明另列人工核對日，官網若以相同網址換圖仍須人工複查，有誤依[下架程序](DATA.md)撤除
- 多週適用同一份海報時保留完整週次範圍，不把第一週當成唯一適用週次，遇未知多方案保留前版待核

## 人工比對範例

- [威秀每週特典](https://www.vscinemas.com.tw/event/detail.aspx?id=4161) 要分辨整檔起訖、單週區間、票種與跨影城限制
- [秀泰特殊場](https://www.showtimes.com.tw/programs/13243/) 要分辨開賣時間、售票張數、指定放映廳和活動日
- [光點華山館慶](https://www.spot-hs.org.tw/anniversary/anniversary2026.html) 同頁含不同片、同片不同版本、非連續日期與一般票不送的方案
