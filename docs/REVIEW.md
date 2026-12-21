# 計畫交叉審查

以 [草案 13398af](https://github.com/timy880093/cinema-posters-tw/commit/13398af402d4fd3010bb0bc0289c482abce6f8c2) 對照空白主線，三位代理獨立閱讀，以下均採納，重複發現分開保留以核對影響

## 規範審查

| 風險 | 處置與驗收 |
| --- | --- |
| 高，全部來源故障時無法下架 | 資料契約定義緊急只刪除路徑，驗證全敗及跨輪不復活 |
| 高，部分成功或人工刪除時舊資料留存 | 分開合併自動資料與重建人工清單，保留各筆真實確認時間 |
| 中，私人通報當時未啟用 | 已開啟，GitHub API 查回 enabled 為 true |
| 中，獨立複核排在合併之後 | 各 PR 合併之前檢查固定版本，整合後再複驗 |

共 4 項，最高風險為撤稿與部分更新不一致，草案沒有可判定的程式結構異味

## 需求審查

| 風險 | 處置與驗收 |
| --- | --- |
| 高，分店和場次交叉誤配 | 不同適用組合拆筆，測不相符查詢為零 |
| 高，手工刪除與失敗保留衝突 | 撤除清單優先，補完整、部分和失敗三種跨輪測試 |
| 高，少數來源可能掩蓋其他來源未更新 | 每個入口獨立列狀態、筆數與官網證據 |
| 中，未知和單邊日期 | 保留待確認項目，指定日只命中明載日期與完整區間 |
| 中，只有壞圖檢查不足以證明圖片可用 | 真實瀏覽器核對圖種、片名、可見圖片與失敗筆數 |

共 5 項，最高風險為影迷誤判場次、舊項復活與部分來源被忽略

## 架構審查

| 風險 | 處置與驗收 |
| --- | --- |
| 高，舊提交重跑或狀態競爭 | 寫入和部署前核對主線、舊檔版本與當次資料，線上比對雜湊 |
| 高，部分更新、人工移除與無期限資料 | 資料契約加入合併、下架與 30 天期限 |
| 高，發布權限與主線保護 | 主線已要求 PR 並納入管理者，Actions 已要求完整 SHA，CI 建好後補必要檢查並複查環境 |
| 中，外站圖片主導流量 | 優先縮圖、延遲載入，分開量測手機圖片流量與同源核心資料 |
| 中，私人通報入口失效 | 已啟用並確認 |

共 5 項，最高風險為舊版覆寫、舊資料復活與權限過大，採單一 GitHub 平台，保留其他靜態平台的適用條件

## 實作交叉審查

按合併順序列出各 PR 複核的最後版本與主線壓縮提交。主責和負責實作的代理分開，審查由其他代理或主責閱讀差異、重做檢查。單一帳號下未建立自我核准，表列的是工作期間的實際複核，前九張 PR 在 CI 建立前以本機驗證，從第十張起合併須通過 GitHub Actions 的 `checks`

| PR | 複核版本 | 主線 | 核對項目 | 核對時的測試 |
| --- | --- | --- | --- | --- |
| [#1](https://github.com/timy880093/cinema-posters-tw/pull/1) | `b37cbcc` | `a3b81d5` | 規範、需求、架構三方意見已寫入定稿，14 項逐條核對 | 文件、契約與參照 |
| [#3](https://github.com/timy880093/cinema-posters-tw/pull/3) | `91631f9` | `d5fa082` | 主責核對資料驗證、重導向、失敗保留與撤除順序 | 28 項 Python |
| [#2](https://github.com/timy880093/cinema-posters-tw/pull/2) | `df06444` | `ef387b4` | 審查代理核對 6 官網，修正日期、拆館、漏抓與誤判後複核 | 48 項 Python |
| [#5](https://github.com/timy880093/cinema-posters-tw/pull/5) | `271a50f` | `9a1959b` | 主責確認量測只在回送位址，逐次檢查壓縮內容 | 整合 53 項 Python |
| [#4](https://github.com/timy880093/cinema-posters-tw/pull/4) | `f157d41` | `6dcb2bd` | 前端審查代理確認跨午夜焦點、過期資料重試、舊版保護 | 14 項瀏覽器 |
| [#6](https://github.com/timy880093/cinema-posters-tw/pull/6) | `f22a5b7` | `86590a7` | 官網審查代理複核省略月份、全週送完、加場重複與雙款套票 | 整合 87 項 Python |
| [#7](https://github.com/timy880093/cinema-posters-tw/pull/7) | `4d6ca8c` | `6d7b1bd` | 另一位審查代理重播台鋁、光點台北，抽查活動圖與手工標記 | 106 項 Python、15 項瀏覽器 |
| [#8](https://github.com/timy880093/cinema-posters-tw/pull/8) | `a96aa4d` | `e967f6b` | 複核百老匯 6 張圖、公告異動失效與兩種日期，檢查合併後的主機名單 | 114 項 Python、15 項瀏覽器 |
| [#9](https://github.com/timy880093/cinema-posters-tw/pull/9) | `8b9d106` | `5de3dd2` | 指定影城複核移除錯誤分店、分開售票與兌換期限，同週不同版本拆筆 | 116 項 Python |
| [#10](https://github.com/timy880093/cinema-posters-tw/pull/10) | `21d9022` | `a253d82` | 發布審查代理重現寫入後中斷，複核只重送相同資料及緊急下架 | [127 項 Python、15 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50829155375) |
| [#11](https://github.com/timy880093/cinema-posters-tw/pull/11) | `6e4baf5` | `b6703cc` | 複核每來源一次逾時重試、停止條件和沿用筆數 | [131 項 Python、15 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50830371958) |
| [#12](https://github.com/timy880093/cinema-posters-tw/pull/12) | `0538a2a` | `fa12f39` | 獨立比對首排、逐家篩選、全部活動保留、窄螢幕圖種和載圖量 | [131 項 Python、18 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50830928491) |
| [#13](https://github.com/timy880093/cinema-posters-tw/pull/13) | `286b431` | `51878c1` | 審查代理複核更新按鈕名稱、大圖鍵盤捲動和關閉後焦點 | [131 項 Python、20 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50832967351) |
| [#15](https://github.com/timy880093/cinema-posters-tw/pull/15) | `b3cf8bf` | `754e7a4` | 核對同片第 7 週、週年、空白、首週與多週方案，真實快照在 320 與 390 寬各可查到三家 | [131 項 Python、24 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50835448626) |
| [#14](https://github.com/timy880093/cinema-posters-tw/pull/14) | `1723ce9` | `ef6a585` | 補測一般 2D、只有特定版本贈送、各館適用日與領取時間，修正普通購票漏收後複核 | [138 項 Python、24 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50835867783) |
| [#16](https://github.com/timy880093/cinema-posters-tw/pull/16) | `fe48318` | `5edd2c2` | 補充計畫審查加入舊分頁、重送、復原，獨立重播名單升級與跨館連結阻擋 | [138 項 Python、26 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50836759867) |
| [#17](https://github.com/timy880093/cinema-posters-tw/pull/17) | `9b46c98` | `99ee87a` | 獨立複核名單升級與跨公告失敗，重播六項中斷、保留與恢復 | [160 項 Python、26 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50838432444) |
| [#18](https://github.com/timy880093/cinema-posters-tw/pull/18) | `fdf0d84` | `635c5a0` | 獨立重現首次繪製後位移，核對讀取、空資料、失敗、鍵盤與停用 JavaScript | [160 項 Python、29 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50840676716) |
| [#19](https://github.com/timy880093/cinema-posters-tw/pull/19) | `b8e8534` | `359b86d` | 兩位獨立審查代理檢查備援時序，補齊單輪失敗、列間隔離及新舊主線處理 | [160 項 Python、29 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50848752286) |
| [#20](https://github.com/timy880093/cinema-posters-tw/pull/20) | `2ad6d1c` | `29ad055` | 分別複核發布群組內重查及計時、唯讀查核、獨立派送，確認自動略過和手動復原 | [175 項 Python、29 項瀏覽器](https://github.com/timy880093/cinema-posters-tw/actions/runs/50850100509) |
