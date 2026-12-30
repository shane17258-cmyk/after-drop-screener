# 大跌後選股：融資去槓桿 × 尾段逆勢類股篩選

在大盤下跌過程中，當 **融資餘額減少幅度 > 大盤跌幅**（去槓桿比指數跌得更兇）且 **大盤融資維持率 < 140%**（接近斷頭／追繳壓力區）時，
找出下跌「尾段」仍 **逆勢抗跌或上漲** 的類股，並列出各類股的 **龍頭指標股**（市值前 3 大，★ 標示成交值最大者）。

測試區間：**2026-10-01 ～ 最新交易日**（每日由雲端自動更新；目前資料至 2026-12-30），結果見 [`output/report.md`](output/report.md)（文字報告）與 [`output/index.html`](output/index.html)（單一檔案互動網頁，可直接用瀏覽器開啟）。

- 線上瀏覽：**https://shane17258-cmyk.github.io/after-drop-screener/**
- 原始碼：https://github.com/shane17258-cmyk/after-drop-screener

---

## 快速開始

```powershell
pip install -r requirements.txt
python run_all.py
```

執行順序：抓資料（`fetch_data.py`）→ 計算大盤條件／波段（`analyze.py`）→ 類股與龍頭篩選（`screen.py`）→ 產生報告（`report.py`）→ 產生互動網頁（`webpage.py`）。
第一次執行需下載 33 類股指數（約 200 個交易日）與龍頭股所需日期的個股行情，約 2～4 分鐘；之後以 `data/` 快取為準，只補抓缺少的日期。

常用命令列參數（覆蓋 `config.py`）：

| 參數 | 說明 |
| --- | --- |
| `--start 2026-10-01 --end 2026-12-21` | 指定測試區間（預設：`config.ANALYSIS_START` ～ 最新資料日） |
| `--reference cycle\|episode` | 條件 A 基準：`cycle`＝本波高點（回看 120 交易日）起算（預設）；`episode`＝各下跌波段自身高點起算 |
| `--threshold 140` | 條件 B：大盤融資維持率門檻（%） |
| `--tail-days 5` | 尾段＝低點前 N 個交易日 |
| `--resilient-ratio 0.5` | 「抗跌」門檻：尾段跌幅須小於大盤尾段跌幅的此倍數 |
| `--leaders 3` | 每類股龍頭股檔數 |
| `--leader-sort market_cap\|turnover` | 龍頭股以市值（預設）或低點當日成交值排序 |
| `--refresh` | 忽略快取，重新抓取所有資料 |

例：`python run_all.py --threshold 145 --tail-days 5 --resilient-ratio 0.5 --refresh`

---

## 規則

### 1. 條件（逐日評估）

- **條件 A｜融資減少幅度 > 大盤跌幅**
  `－(融資餘額變動%) > －(大盤跌幅%)`，兩者自同一基準日起算。
  - `cycle` 模式（預設）：基準日＝當日往前 120 個交易日內的最高收盤（本波高點）；融資基準＝該高點日起最高的「扣除 ETF 融資餘額」。
  - `episode` 模式：各下跌波段自身 zigzag 高點與波段內最高融資餘額。
- **條件 B｜大盤融資維持率 < 140%**：採玩股網「扣除 ETF 資券進出行情」的維持率（[連結](https://www.wantgoo.com/stock/margin-trading/exclude-etf/taiex)）。
- **訊號日**＝條件 A 且條件 B 同時成立。

### 2. 下跌波段與尾段

- 加權指數收盤價 **zigzag 10%**：自極值反轉 ≥ 10% 確認高／低點；相鄰「高點 → 低點」跌幅 ≥ 10% 為一個下跌波段。
- **尾段**＝波段低點前 5 個交易日（預設含低點當日，可用 `TAIL_INCLUDE_TROUGH` 調整）。
- 尾段內任一交易日為訊號日 → 該波段 **觸發**；最後一個低點尚未反轉確認時標為「低點暫定」，照常檢驗但會標註。

### 3. 類股篩選（以低點收盤事後驗證）

- 尾段報酬＝類股指數低點收盤 ÷ 尾段前一日收盤 − 1；波段報酬＝類股指數低點收盤 ÷ 波段高點收盤 − 1。
- **逆勢上漲**：尾段報酬 > 0。
- **抗跌**：尾段跌幅 < 大盤尾段跌幅 × `RESILIENT_TAIL_LOSS_RATIO`（預設 0.5），且 波段報酬 > 大盤波段報酬。
- 範圍：證交所 33 個上市類股指數（排除水泥窯製、塑膠化工、機電、電子工業等 4 個綜合類）。

### 4. 龍頭指標股

- 每個入選類股，以「低點當日收盤 × 已發行普通股數」市值取前 3 大（依證交所產業別代碼對應類股）。
- **★**＝入選者中低點當日成交值最大者；`turnover_rank_sector`＝該股在整個類股當日成交值的名次。
- 同步列出個股尾段／波段／低點後／至最新日報酬與標籤（逆勢上漲／抗跌／落後）。

---

## 檔案結構

```
cb-dashboard/
├─ run_all.py          一鍵執行（含命令列參數）
├─ config.py           所有參數與資料來源設定
├─ fetch_data.py       資料抓取與快取（data/）
├─ analyze.py          大盤條件、zigzag 波段、尾段與訊號判定
├─ screen.py           類股篩選、龍頭指標股
├─ report.py           讀取 output/*.csv 產生 report.md
├─ webpage.py          讀取 output/*.csv 產生單一檔案互動網頁 index.html
├─ update_and_push.py  更新並發佈：run_all.py → 同步 docs/ → commit → push（GitHub Pages）
├─ serve.py            本機靜態伺服器：提供 output/ 的 http:// 網址
├─ .github/workflows/update.yml  GitHub Actions 每日雲端排程（週一至週五 08:30、18:30 台北時間）
├─ .gitignore
├─ web/
│  ├─ style.css               網頁樣式（由 webpage.py 內嵌）
│  └─ app.js                  走勢圖與互動腳本（由 webpage.py 內嵌）
├─ requirements.txt
├─ data/               各資料來源快取（CSV，隨版控更新以便 incremental 抓取）
│  ├─ twii_daily.csv           加權指數日收盤
│  ├─ margin_exetf.csv         玩股網 扣除ETF 融資餘額／大盤融資維持率
│  ├─ margin_total.csv         FinMind 全市場融資餘額（對照）
│  ├─ official_keeprate.csv    證交所官方全市場擔保維持率（對照）
│  ├─ sector_index.csv         33 類股指數日收盤
│  ├─ quotes_YYYYMMDD.csv      各股當日收盤／成交值（僅快取用到的日期）
│  └─ stock_master.csv         上市公司產業別、已發行股數
├─ docs/               GitHub Pages 發佈目錄（由 output/ 同步，含 .nojekyll）
└─ output/
   ├─ report.md                 完整報告
   ├─ index.html                互動網頁（單一檔案、無外部相依，可離線開啟）
   ├─ episodes.csv              下跌波段彙總（含觸發判定）
   ├─ episode_daily.csv         各波段逐日明細（條件A/B、訊號、尾段標記）
   ├─ daily_metrics.csv         分析區間逐日指標
   ├─ pivots.csv                zigzag 轉折點（供走勢圖標記）
   ├─ sectors_all.csv           觸發波段 × 全部 33 類股
   ├─ sectors_qualified.csv     觸發波段 × 入選類股
   └─ leaders.csv               入選類股之龍頭指標股
```

## 互動網頁（`output/index.html`）

- 直接雙擊 `output/index.html` 即可用瀏覽器開啟；CSS、JS 與資料全部內嵌，不需網路或伺服器。
- 內容：結論摘要 KPI、加權指數 × 融資維持率 × 扣除 ETF 融資餘額走勢圖（滑鼠移入顯示逐日數值；底色標示尾段、虛線為 140% 門檻）、下跌波段總覽、未觸發波段說明、非尾段訊號日、各觸發波段明細（條件卡、逐日檢查、入選類股、龍頭股）、33 類股排名（可切換 E2/E3、搜尋、依類型篩選、點欄位排序）、龍頭指標股（可依類股／標籤篩選、搜尋、排序）、規則與資料來源。
- 改參數重跑 `python run_all.py` 會一併重新產生 `output/report.md` 與 `output/index.html`；若只想更新網頁：`python webpage.py`。

## GitHub Pages 與每天自動更新

- **線上網址**：https://shane17258-cmyk.github.io/after-drop-screener/
  - GitHub Pages 來源：`main` 分支的 `/docs` 目錄（含 `.nojekyll`）；push 後 GitHub 會自動重建。
  - `docs/` 由 `update_and_push.py` 從 `output/` 同步（`index.html`、`report.md`、各 CSV），網頁內的報告／CSV 下載連結在線上可直接使用。
- **原始碼**：https://github.com/shane17258-cmyk/after-drop-screener
- **每天自動更新（免開機）**：由 GitHub Actions workflow [`.github/workflows/update.yml`](.github/workflows/update.yml) 在 **週一至週五 08:30 與 18:30（台北時間；UTC cron `30 0`／`30 10`）** 雲端執行 `python update_and_push.py`：先跑 `run_all.py`（抓最新資料 → 重算 → 產生報告與網頁），再同步 `docs/`、commit、push 到 GitHub，Pages 隨後自動重建。**電腦關機或 OpenCode 未開啟都不影響**。
  - GitHub Actions 的 `schedule` 為共享佇列、非保證準點，實際啟動可能延遲數小時，但每個平日仍會執行兩次；需要立即更新時，可在 GitHub repo 的 **Actions → 每日更新（雲端）→ Run workflow** 手動觸發（`workflow_dispatch`）。
  - 雲端抓取失敗時會自動退回：加權指數 Yahoo 缺最新日時，以證交所 `MI_INDEX (type=IND)` 的發行量加權股價指數補齊，且與 `data/twii_daily.csv` 快取合併、不刪除較新的快取日期；玩股網直連被 Cloudflare 阻擋時，自動改用 Google 翻譯代理或 `r.jina.ai` 取得同一份 -ETFA 歷史 JSON，最後才退回既有快取。
- 本機仍可手動執行 `python update_and_push.py` 立即更新並推送（只更新本機、不推送可用 `--no-push`；只同步 `docs/` 可用 `--sync-only`）。
- **本機預覽**：`python serve.py` 會在 `http://127.0.0.1:8765/` 提供 `output/`（只綁定本機、唯讀、`Cache-Control: no-store`）。重新產生 `index.html` 後，瀏覽器重新整理即可看到新版；按 `Ctrl+C` 停止。

## 資料來源

| 資料 | 來源 | 備註 |
| --- | --- | --- |
| 加權指數日收盤 | Yahoo Finance Chart API（`^TWII`）；不足時以證交所 `MI_INDEX?type=IND` 補齊 | 波段切分、大盤跌幅；快取合併，不會被較舊的 Yahoo 回應覆蓋 |
| 大盤融資維持率、融資餘額（扣除 ETF） | 玩股網 `https://www.wantgoo.com/stock/margin-trading/exclude-etf/taiex`（頁面後端 JSON：`/stock/-ETFA/margin-trading/historical-lending-balance`；雲端直連受阻時經 Google 翻譯代理／`r.jina.ai` 備援） | 條件 A、B 的依據；當日數值通常盤後才更新 |
| 全市場融資餘額（含 ETF） | FinMind `TaiwanStockTotalMarginPurchaseShortSale` | 僅對照 |
| 官方全市場擔保維持率 | 證交所「臺股儀表板」`BFIJ3U_TREND`（上市） | 僅對照；與玩股網扣除 ETF 版本差異大 |
| 33 類股指數 | 證交所 `MI_INDEX?type=IND` | 類股篩選 |
| 個股收盤價、成交值 | 證交所 `MI_INDEX?type=ALL` | 龍頭股（只抓用到的日期） |
| 產業別、已發行股數 | 證交所 OpenAPI `t187ap03_L` | 個股↔類股對應、市值 |

> 證交所端點偶爾回 HTTP 428，程式內建遞增等待重試；類股指數與個股行情依日期快取，中斷後重跑只補缺漏。所有資料抓取失敗時都優先保留 `data/` 既有快取，避免雲端一次失敗就清空歷史。

## 2026-10-01 ～ 2026-12-30 最新結果（預設參數）

- 下跌波段 3 個：E1 10/06→11/06（-20.31%）、E2 11/11→11/20（-18.58%）、E3 12/03→12/15（-14.13%，低點暫定）。
- **E1 未觸發**：尾段 11/02～11/06，維持率在 11/05（134.86%）、11/06（129.68%）已 <140%，但融資減幅（-13.42%、-20.07%）均未大於大盤跌幅（-16.55%、-20.31%），條件 A 不成立。
- **E2 觸發**（尾段 11/16～11/20 連 5 日訊號）：入選 8 類（皆抗跌）— 居家生活、食品、建材營造、貿易百貨、汽車、觀光餐旅、紡織纖維、鋼鐵。
- **E3 觸發**（尾段 12/09～12/15，訊號日 12/11、12/14、12/15）：入選 17 類 — 逆勢上漲：通信網路、資訊服務、食品；抗跌 14 類（汽車、數位雲端、貿易百貨、其他、觀光餐旅、航運、運動休閒、生技醫療、造紙、電子通路、橡膠、鋼鐵、水泥、紡織纖維）。
- 各類股龍頭指標股與完整排名見 `output/report.md`。

## 注意事項

- **事後驗證**：尾段與類股強弱以「已出現的低點」回推；實務上訊號在尾段內逐日出現（報告列出每日條件），但「這裡是尾段」要等低點確立才知道。E3 低點 12/15 尚未達 zigzag 10% 反轉確認，若再破低結果會變。
- **維持率口徑**：條件 B 用玩股網扣除 ETF 的維持率；證交所官方全市場擔保維持率同期最低 151.78%（11/20），整段未低於 140%，兩者不可混用。
- **資料時間差**：玩股網通常盤後較晚更新；若最新交易日尚未更新，該日條件 B 為無法判定（報告會標註）。
- **市值快照**：龍頭股市值用低點當日收盤 × 最新已發行股數，非歷史股數；當日無成交／停牌者不納入。
- **類股對應**：依證交所產業別代碼；「化學生技醫療」目前無產業別 07 之上市公司，故無對應龍頭股清單。
- **龍頭股≠強勢股**：龍頭股是市值前 3 大，報告已同步標示其報酬與強弱標籤。

## 重新產生報告

只改參數或已有 `output/*.csv` 時，可單獨執行 `python report.py`（僅重讀 CSV 產生 `report.md`）或 `python webpage.py`（僅重讀 CSV 產生 `index.html`）。
