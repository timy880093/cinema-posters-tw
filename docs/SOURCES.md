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
| mld | [MLD 台鋁影城](https://mldcinema.com.tw/topicList.php) | 官網不回應雲端主機，排程改比對[官方商店](#台鋁官方商店)的影城活動，官網一般特典由人工補充 |
| taipei | [光點台北](https://www.spot.org.tw/news_events/news.html) | 影城活動與圖文公告，購票特典與套票分列，純圖片內容需人工核對 |

## 停止同步的影城

2026/12/25 查核，以下 5 家的官網無法由雲端排程讀取，各試過至少 5 種管道仍無法穩定取得海報公告，已停止每小時讀取。網站標示「已停止同步」並保留官網連結，已核對的活動依原期限顯示，新活動只能人工補充

| 影城 | 官網對排程的反應 |
| --- | --- |
| 威秀 | HTTP 403，本機程式也相同，一般瀏覽器可開，由人工瀏覽後補充 |
| 威尼斯 | Cloudflare 驗證頁，本機也相同 |
| 美麗新 | HTTP 403，台灣本機可讀 |
| 新光 | TCP 連線逾時，台灣本機可讀 |
| 美麗華 | 導向購票等候室，本機也相同 |

官網以外的管道逐一以專案識別名稱實際連線，結果如下，社群平台因禁止自動蒐集而未連線，不計入次數

- 威秀
  1. 購票子網域 sales.vscinemas.com.tw，HTTP 403
  2. [爆米花官方商城](https://www.unicornpopcorn.com.tw/View/tw/event)，活動停在 2015 年，沒有海報
  3. [LINE 官方帳號頁](https://page.line.me/vieshow)，沒有海報公告
  4. [Google Play](https://play.google.com/store/apps/details?id=com.vieshow.vscinemas)，沒有海報公告
  5. [開眼電影網](https://www.atmovies.com.tw/showtime/t02a01/a02/)，只有場次
  6. [NOWnews 特典整理](https://www.nownews.com/news/6901103)，有單片套票內容，但屬媒體轉述，不作收錄依據
  7. [官方 YouTube 頻道](https://www.youtube.com/@vieshow_cinemas)，短片說明會公布部分海報特典與簡要購買條件，查看的 3 支都沒有完整檔期與適用影城。[服務條款](https://www.youtube.com/t/terms)禁止以爬蟲讀取，須改用需要金鑰的 [YouTube Data API](https://developers.google.com/youtube/v3/getting-started)，目前未設定，是恢復威秀更新的候選做法
- 威尼斯
  1. [官方 YouTube 頻道](https://www.youtube.com/channel/UCCYAuPVqX0mDmMrdPDVw8_w)，只有 2021 年的影廳宣傳片
  2. [開眼電影網](https://www.atmovies.com.tw/showtime/t03303/a03/)，只有場次
  3. [NOWnews 特典整理](https://www.nownews.com/news/6901103)，未提及該館
  4. [網路溫度計特典整理](https://dailyview.tw/popular/detail/33598)，未提及該館
  5. [桃園市政府新聞頁](https://www.tycg.gov.tw/NewsPage_Content.aspx?n=10&s=310485)，HTTP 428
- 美麗新
  1. 另一官方網域 miranewcinemas.com.tw，轉回同一網站
  2. [LINE 官方帳號頁](https://page.line.me/rpm0103a)，沒有海報公告
  3. [Google Play](https://play.google.com/store/apps/details?id=tw.com.mobimedia.miramar)，沒有海報公告
  4. [App Store](https://apps.apple.com/tw/app/id581548701)，沒有海報公告
  5. [開眼電影網](https://www.atmovies.com.tw/showtime/t02d06/a02/)，只有場次
  6. [NOWnews](https://www.nownews.com/news/6901103) 與[網路溫度計](https://dailyview.tw/popular/detail/33598)特典整理，未提及該館
- 新光
  1. 官方圖片主機 skcit.skcinemas.com，HTTP 403
  2. [LINE 官方帳號頁](https://page.line.me/166sqgrt)，只有據點介紹
  3. [官方 YouTube 頻道](https://www.youtube.com/@%E6%96%B0%E5%85%89%E5%BD%B1%E5%9F%8E-s1v)，沒有海報公告
  4. [新光三越官網](https://www.skm.com.tw/page_list/0/New)，最新活動沒有電影海報，曾刊登《捍衛戰士：獨行俠》海報活動的[舊活動頁](https://www.skm.com.tw/EventNews/eventsDetial?ActiveUUID=f354e4a6-774e-48c2-bf66-aa37c50c0b94&UUID=03870b7b-1e3e-4264-bb1f-ea00b8b051d7)已回 404
  5. [開眼電影網](https://www.atmovies.com.tw/showtime/t02b05/a02/)，只有場次
  6. [NOWnews 特典整理](https://www.nownews.com/news/6901103)，未提及該館
- 美麗華
  1. [美麗華商場影城頁](https://www.miramar.com.tw/theater)，內容由程式載入，只有固定圖片，沒有海報公告
  2. [App Store](https://apps.apple.com/tw/app/id1446574681)，沒有海報公告
  3. [開眼電影網](https://www.atmovies.com.tw/showtime/t02d05/a02/)，只有場次
  4. [NOWnews 特典整理](https://www.nownews.com/news/6901103)，只轉述已結束的 12/20 特別場與 12/16 至 12/22 首週特典
  5. [網路溫度計特典整理](https://dailyview.tw/popular/detail/33598)，為 7 月的單片整理，沒有近期公告
  6. [商場官方 Telegram](https://t.me/miramartw)，只有聯絡頁，沒有公開訊息

- Facebook、Instagram、Threads 的 robots.txt 明文禁止未經許可的自動蒐集，LINE VOOM 對一般爬蟲全面禁止，都不使用
- 媒體整理文逐片撰寫，沒有涵蓋各館的固定清單，也不符合只收官方公告的原則
- 恢復條件是官網重新開放或影城同意讀取，確認後移除 `posters/registry.py` 中該館的 `stopped=True`

美麗華與其他 4 家不同，並非拒絕讀取。12/23 雲端仍可完整讀取，之後訪客一律先進購票等候室。排程不代為排隊，以免占用購票名額，等候室關閉後即可恢復同步

## 台鋁官方商店

台鋁影城官網對 GitHub 雲端主機的 TCP 連線逾時，2026/12/25 查得台鋁[官方商店](https://shop.mld.com.tw/)的「市集／影城活動報名」分類會刊登附海報的特別場，雲端可讀，robots.txt 允許並要求間隔 5 秒

- 海報款名與兌換條件寫在商品圖上，排程每小時比對商品名稱、連結與圖片，與 `verified/mld.json` 吻合才算完整讀取。出現新活動、換圖或提前下架時回報失敗，需看圖後以 PR 更新，市集攤位報名不列入
- 只涵蓋商店販售的特別場。影城官網的一般購票特典不在比對範圍，仍需人工從[官網](https://mldcinema.com.tw/topicList.php)核對補充，來源狀態不代表官網特典已全部收錄
- 商品說明文字改動而圖片不變時無法由此比對識別

## 斗六與嘉義

兩館共用相似的版面，各有自己的官網，適用活動與核對時間分開記錄。每輪比對各站活動快訊前兩頁，僅讀公告日在台灣當日及往前 30 天內的明細。被推到第三頁或更早刊登的活動可能不在清單中

| 代碼 | 官網 | 範圍 |
| --- | --- | --- |
| uch | [環球中華影城](https://www.uch-movies.tw/news.aspx) | 雲林斗六館公開活動快訊及明細 |
| chiayi | [嘉年華影城](https://www.3d-movies.tw/news.aspx) | 嘉義市活動快訊及明細 |

只使用各自 HTTPS 官網的活動入口和圖片。優先取公告內唯一的同站完整圖，商品套組若有兩張則取第二張，無法確認時回到清單縮圖。原圖皆歸類為活動宣傳圖，僅展示核對過的海報範圍，無可靠圖源時保留文字與連結。不把海報袋、立牌、餐飲贈品或僅有電影主視覺的介紹視為贈送海報。若商品套組明載附送海報，標示商品限定，和相同海報的電影票兌換方案分開顯示

補發的場次時間和兌換券公告可能補充同一項活動。每家只在完整讀完本次清單與明細後比對這些項目。遇到部分失敗時，特別場套票與兌換券沿用該館前版及舊核對時間，其他獨立公告仍可更新

## 資料品質

1. 只收官方對外發布的電影海報活動，要有明確贈送、兌換、套票、加購或特典依據，不把電影宣傳圖、立牌、一般片介、卡片、已抽完的得獎名單或新聞轉述當作贈品
2. 贈品欄只展示獨立海報圖或公告上核對過的海報區域。資料保留原圖類型與來源，無法分辨款式時不展示整張活動圖或電影主視覺，仍保留文字與公告入口
3. 只讀公開資訊，不登入、不接觸購票或會員交易，不繞過禁止擷取與驗證機制，尊重公告使用限制、robots 規則、限流和拒絕回應，受阻就標示
4. 針對圖片式公告或機讀受阻來源，可補上逐筆核對的事實、真實核對時間、官方連結與適用日期，手工補充不計作自動成功，售罄、過期或更正要能撤下
5. 每小時重讀官網，限制各來源總請求數、速率、逾時與回應大小，列表結構改變或 200 的錯誤頁不得被視為成功，個別來源失敗不能清空其他資料
6. 若官網只呈現宣傳檔期或未說明一般版適用與否，寫明「依官網公告」，不得猜測送完日、適用分店、週次或庫存

光點台北的領取規則全在活動圖，排程每小時比對特典區的標題與圖片網址，清單吻合才記錄完整比對成功，活動詳情仍保留人工核圖時間。任一項異動會回報失敗，需回到[特典區](https://www.spot.org.tw/news_events/news.html#gift)核對並以 PR 更新 `verified/taipei.json`，非海報周邊在解析器中列明。相同網址替換圖片內容無法由此比對識別

## 秀泰限定場

- 公告逐列寫明日期與影城時，按列拆分分店，同館分列多日時合併日期，已過開演時間的場次即使從場次表消失，仍保留公告所列的適用日期
- 同頁有多種放映版本且只有一種送海報時，只採用能對應版本與特別場的贈品，未區分版本的開演時間不列入，領取期間另列在說明
- 分店重複、格式不明或多個版本各有海報且無法安全拆分時，回報該則解析失敗，等待複核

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

## 電影主視覺

- 2026/12/22 依片名與版本核對[秀泰一般場片介](https://www.showtimes.com.tw/programs/12970/)、[光點華山](https://www.spot-hs.org.tw/movie/nowplaying.html)、[光點台北](https://www.spot.org.tw/movies/201404/movies201404.html)、[嘉年華](https://www.3d-movies.tw/movie.aspx?getId=6102839F3F21BC4B&page=2)與[台鋁](https://mldcinema.com.tw/movieList.php)的電影海報，僅供辨識電影，不據此推定贈品或參與影城
- 秀泰特別場的片介圖可能是活動宣傳圖，改用一般場的電影海報。《哥吉拉-0.0》黑白版分開核圖，《神隱少女》本次上映的海報明載 25 週年
- 2026/12/25 依片名核對[國賓片單](https://www.ambassador.com.tw/home/MovieList?Type=0)的《五月天 5525 大電影：昨日重現》電影海報，只作封面
- [光點華山館慶](https://www.spot-hs.org.tw/anniversary/anniversary2026.html)的四片合圖僅取各自核過的海報範圍。網址、片名或原圖尺寸不符即停用。《即使媽媽已經不在了》目前只見搶先場活動圖，保留缺圖提示

## 海報圖樣查核

- 2026/12/22 對照[光點華山館慶](https://www.spot-hs.org.tw/anniversary/anniversary2026.html)及[光點台北](https://www.spot.org.tw/news_events/news.html#gift)，《南國再見，南國》的火車版可跨館比對，夜車版、歌女款分列。《蜂蜜幸運草》主視覺款和小優款分用同一張圖的不同區域
- [斗六第七週公告](https://www.uch-movies.tw/shownews.aspx?getId=B98FB6776EE7B497&getId1=5BAC95C7295C3321)明載王者基多拉，對照[百老匯](https://www.broadway-cineplex.com.tw/news-info.html?sid=3515)及[威秀](https://www.vscinemas.com.tw/event/detail.aspx?id=4161)的週次、版本和限定款名。多週共用的活動封面不能當成其中一週的贈品
- 斗六與嘉義僅接受各自官網 `/upload/other/` 下的單層圖片檔名，公告內舊式 HTTP 寫法只採用已檢查的同站路徑，一律以 HTTPS 讀圖。兩館流沙杯方案的第二張圖可核對「命運對峙」特殊印刷款，和電影票方案合併顯示圖樣，但保留不同領取門檻。威秀會員的橫幅另列
