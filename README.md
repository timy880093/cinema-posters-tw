# 海報場

[查電影海報特典](https://timy880093.github.io/cinema-posters-tw/) · [最新更新紀錄](https://github.com/timy880093/cinema-posters-tw/actions/workflows/publish.yml) · [公開資料](https://github.com/timy880093/cinema-posters-tw/blob/snapshots/data.json)

查台灣影城官網公布的電影海報贈品、週次、日期、場次與領取條件，保留原公告讓影迷購票前核對

這是獨立的非營利查詢工具，與影城無隸屬關係，活動期間不代表現場仍有庫存

## 怎麼查

1. 預設看電影封面牆，也可切換清單，點電影在畫面中央查看各款贈品海報、影城、場次與適用日期，點視窗外的暗色背景或按 Esc 回到原位
2. 用片名、款名、週次或影廳搜尋，例如「制霸款」或「哥吉拉 第7週」，也可選影城與日期，指定日只列明確涵蓋該日的活動，實際兌換時間請看領取方式
3. 點圖放大海報，點影城場次看明細或開啟官方公告，右上方可查看各影城讀取狀態及人工核對筆數

以官方款名和規格優先比對，名稱不明時分開列出。只顯示能確認的海報圖樣，部分取自逐款核對的官網公告局部。沒有圖的活動仍可查詢，圖片只供辨識，尺寸和印刷以各館公告為準

只收台灣影城官方公開資訊，包括威秀與秀泰。每小時第 17 分由 GitHub Actions 嘗試更新，另有[延遲時的補位檢查](docs/OPERATIONS.md#每小時發布檢查)，仍可能漏跑。官網封鎖、資訊只在圖片中或內容不明時，會保留查核時間與待確認標示，不能視為即時庫存或完整片單

## 本機預覽

Python 3.12 以上，需連網安裝依賴。以下指令用已發布的公開快照預覽，不會重抓影城或改動資料分支

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary :all: --require-hashes -r requirements.txt
python -m unittest discover -s tests
mkdir -p previous
curl --fail --silent --show-error --proto '=https' https://raw.githubusercontent.com/timy880093/cinema-posters-tw/snapshots/data.json -o previous/data.json
python -m posters --validate previous/data.json
python -c "from pathlib import Path; from scripts.release import stage; stage(Path('previous/data.json').read_bytes())"
python -m http.server 8080 --bind 127.0.0.1 --directory dist
```

在瀏覽器開啟 `http://127.0.0.1:8080/`。如要實際更新本機資料，執行 `python -m posters --previous previous/data.json --output dist/data.json`，只有首次建立無前版的環境才用 `--bootstrap`

瀏覽器測試需 Node.js 20 以上和 Chrome，可用 `CHROME_PATH` 指定執行檔。測試以隔離樣本執行，不會操作使用者的瀏覽器

```sh
npm ci --prefix tests/web --ignore-scripts
npm test --prefix tests/web
python scripts/measure_reads.py dist
```

## 專案文件

| 要查的事 | 文件 |
| --- | --- |
| 協作規則、分支與驗收 | [AGENTS.md](AGENTS.md) |
| 需求、先後順序與完成條件 | [實作計畫](docs/PLAN.md) |
| 對照需求與規範的意見、取捨 | [交叉審查](docs/REVIEW.md) |
| 技術選型、讀取量與費用邊界 | [架構](docs/ARCHITECTURE.md) |
| 版面、操作與可及性 | [介面設計](docs/DESIGN.md) |
| 官網入口、收錄規則與資料欄位 | [來源](docs/SOURCES.md) 與 [資料契約](docs/DATA.md) |
| 防禦、公開資料及通報 | [安全](SECURITY.md) |
| 正式站各來源、排程、介面、圖片和流量實測 | [交付驗收](docs/VERIFICATION.md) |
| 測試範圍、發布、故障處理 | [驗證](docs/TESTING.md)、[讀取實測方法](docs/PERFORMANCE.md) 與 [維運](docs/OPERATIONS.md) |
