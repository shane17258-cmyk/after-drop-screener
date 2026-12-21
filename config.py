# -*- coding: utf-8 -*-
"""策略參數設定。多數項目可用 run_all.py 的命令列參數覆蓋。"""

# ── 回測 / 測試區間 ────────────────────────────────────────────────
ANALYSIS_START = "2026-10-01"   # 範本測試起始日（波段低點須 >= 此日才列入分析）
ANALYSIS_END = None             # None = 最新資料日；可指定 "YYYY-MM-DD"
CONTEXT_DAYS = 210              # 往前多抓幾天，用來判斷本波高點（需 >= CYCLE_LOOKBACK_DAYS 交易日）

# ── 條件 A：融資餘額減少幅度 > 大盤跌幅 ──────────────────────────
# 比較基準：
#   "cycle"   = 本波高點：低點（或當日）往前 CYCLE_LOOKBACK_DAYS 個交易日內的最高收盤；
#               融資基準 = 該高點日起至高點後（含）的最高融資餘額（扣除 ETF）。
#               整段跌勢共用同一基準，符合「大盤從高點跌 X%、融資從高點少 Y%」的直覺。
#   "episode" = 各下跌波段自己 zigzag 的高點與波段內最高融資餘額。
REFERENCE_MODE = "cycle"
CYCLE_LOOKBACK_DAYS = 120

# ── 條件 B：大盤融資維持率門檻 ────────────────────────────────────
# 採用玩股網「扣除 ETF 資券進出行情」的大盤融資維持率（%）
MAINTENANCE_THRESHOLD = 140.0

# ── 下跌波段（zigzag，以收盤價切分）────────────────────────────────
ZIGZAG_PCT = 10.0               # 自極值反轉 >= 10% 視為一個新波段
MIN_DECLINE_PCT = 10.0          # 高點→低點跌幅 >= 10% 才列為「下跌波段」

# ── 尾段與類股篩選 ────────────────────────────────────────────────
TAIL_DAYS = 5                   # 尾段 = 低點前 N 個交易日
TAIL_INCLUDE_TROUGH = True      # True = 含低點當日（共 N 日）；False = 不含低點當日（低點前 N 日）
# 類股判定（以低點收盤為準，事後驗證）：
#   逆勢上漲：尾段報酬 > 0
#   抗跌    ：尾段跌幅 < 大盤尾段跌幅 × RESILIENT_TAIL_LOSS_RATIO
#             且 本波段報酬 > 大盤本波段報酬（整段跌幅小於大盤）
RESILIENT_TAIL_LOSS_RATIO = 0.5
MIN_ABS_TAIL_RETURN = None      # 可設 0.0 只留尾段上漲；None = 不額外限制
POST_TROUGH_DAYS = 5            # 低點後追蹤 N 個交易日（反彈觀察）

# ── 龍頭指標股 ────────────────────────────────────────────────────
LEADERS_PER_SECTOR = 3          # 各入選類股取市值前 N 大個股
LEADER_SORT = "market_cap"      # market_cap（低點當日收盤 × 已發行股數）；可改 "turnover"（低點當日成交值）

# ── 資料來源 ─────────────────────────────────────────────────────
WANTGOO_MARGIN_URL = "https://www.wantgoo.com/stock/-ETFA/margin-trading/historical-lending-balance"
TWSE_BFIJ3U_TREND_URL = "https://www.twse.com.tw/rwd/zh/marginTrading/BFIJ3U_TREND?response=json&date={date}&days={days}"
TWSE_MI_INDEX_URL = "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={date}&type={type}&response=json"
FINMIND_MARGIN_URL = ("https://api.finmindtrade.com/api/v4/data"
                      "?dataset=TaiwanStockTotalMarginPurchaseShortSale"
                      "&start_date={start}&end_date={end}")
TWSE_COMPANY_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?period1={p1}&period2={p2}&interval=1d"

# ── 33 個上市類股指數（排除 水泥窯製/塑膠化工/機電/電子工業 等綜合類）──
SECTOR_AGGREGATES = ["水泥窯製類指數", "塑膠化工類指數", "機電類指數", "電子工業類指數"]

# 證交所「產業別代碼」→ 類股指數名稱（類股指數名稱去掉「類指數」即為顯示名稱）
# 註：t187ap03_L 目前沒有產業別代碼 07 的公司，故「化學生技醫療」類指數無對應個股清單。
INDUSTRY_TO_SECTOR = {
    "01": "水泥",
    "02": "食品",
    "03": "塑膠",
    "04": "紡織纖維",
    "05": "電機機械",
    "06": "電器電纜",
    "07": "化學生技醫療",
    "08": "玻璃陶瓷",
    "09": "造紙",
    "10": "鋼鐵",
    "11": "橡膠",
    "12": "汽車",
    "14": "建材營造",
    "15": "航運",
    "16": "觀光餐旅",
    "17": "金融保險",
    "18": "貿易百貨",
    "20": "其他",
    "21": "化學",
    "22": "生技醫療",
    "23": "油電燃氣",
    "24": "半導體",
    "25": "電腦及週邊設備",
    "26": "光電",
    "27": "通信網路",
    "28": "電子零組件",
    "29": "電子通路",
    "30": "資訊服務",
    "31": "其他電子",
    "35": "綠能環保",
    "36": "數位雲端",
    "37": "運動休閒",
    "38": "居家生活",
}
