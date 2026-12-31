# -*- coding: utf-8 -*-
"""
資料抓取與快取。

資料來源：
  1. 加權指數日 K            Yahoo Finance chart API (^TWII)
  2. 大盤融資維持率/融資餘額  玩股網「扣除 ETF 資券進出行情」(-ETFA)
  3. 大盤融資餘額（總額，參考） FinMind TaiwanStockTotalMarginPurchaseShortSale
  4. 官方全市場擔保維持率     證交所「臺股儀表板」BFIJ3U_TREND（參考）
  5. 33 個上市類股指數        證交所 MI_INDEX (type=IND)
  6. 上市公司基本資料與股本    證交所 OpenAPI t187ap03_L
  7. 個股當日收盤/成交值       證交所 MI_INDEX (type=ALL)，只快取用到的日期
"""
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import requests

import config as C

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "application/json,text/plain,*/*",
})


# ──────────────────────────────────────────────────────────────────
# 共用工具
# ──────────────────────────────────────────────────────────────────
def _get_json(url, tries=10, base_sleep=1.2, timeout=40, allow_html_json=False):
    """GET 並回傳 JSON；證交所偶發 428/限流時以遞增等待重試。"""
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    if allow_html_json:
                        last = "non-json 200"
                    else:
                        raise
            else:
                last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = str(e)
        time.sleep(base_sleep * (i + 1))
    raise RuntimeError(f"GET failed ({last}): {url}")


def _num(s):
    if s is None:
        return np.nan
    s = str(s).strip().replace(",", "").replace("%", "")
    if s in ("", "--", "---", "X0", "N/A", "null"):
        return np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


def _cache_path(name):
    return os.path.join(DATA_DIR, name)


# ──────────────────────────────────────────────────────────────────
# 1. 加權指數
# ──────────────────────────────────────────────────────────────────
COLS_TWII = ["date", "open", "high", "low", "close"]


def _fetch_twse_taiex(date):
    """證交所 MI_INDEX(type=IND) 的加權指數收盤；休市／尚未公佈回傳 None。"""
    url = C.TWSE_MI_INDEX_URL.format(date=date.replace("-", ""), type="IND")
    try:
        j = _get_json(url, tries=3, base_sleep=1.0, timeout=40)
    except Exception:
        return None
    for t in j.get("tables") or []:
        fields = [str(f).strip() for f in (t.get("fields") or [])]
        if "指數" not in fields or "收盤指數" not in fields:
            continue
        name_i = fields.index("指數")
        close_i = fields.index("收盤指數")
        for row in t.get("data") or []:
            if str(row[name_i]).strip() == "發行量加權股價指數":
                val = _num(row[close_i])
                if np.isfinite(val) and val > 0:
                    return round(float(val), 2)
    return None


def fetch_twii(start_date, end_date):
    out = _cache_path("twii_daily.csv")
    cached = pd.read_csv(out) if os.path.exists(out) else pd.DataFrame(columns=COLS_TWII)
    if (not cached.empty and "--refresh" not in sys.argv
            and cached["date"].max() >= end_date and cached["date"].min() <= start_date):
        return cached[cached["date"] <= end_date].reset_index(drop=True)

    p1 = int(datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    p2 = int((datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=2)).replace(tzinfo=timezone.utc).timestamp())
    url = C.YAHOO_CHART_URL.format(ticker="%5ETWII", p1=p1, p2=p2)
    fetched = pd.DataFrame(columns=COLS_TWII)
    j = None
    for host in ("query1", "query2"):
        try:
            j = _get_json(url.replace("query1", host), tries=4, base_sleep=1.0)
            break
        except Exception:
            continue
    if j is not None:
        try:
            res = j["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            tz = timezone(timedelta(hours=8))
            rows = []
            for i, ts in enumerate(res["timestamp"]):
                d = datetime.fromtimestamp(ts, tz).strftime("%Y-%m-%d")
                c = q["close"][i]
                if c is None:
                    continue
                rows.append({
                    "date": d,
                    "open": q["open"][i],
                    "high": q["high"][i],
                    "low": q["low"][i],
                    "close": round(float(c), 2),
                })
            fetched = pd.DataFrame(rows, columns=COLS_TWII).dropna(subset=["close"])
            fetched = fetched[(fetched["date"] >= start_date) & (fetched["date"] <= end_date)]
        except Exception as e:
            print(f"  [TWII] Yahoo 回應解析失敗：{str(e)[:100]}")
            fetched = pd.DataFrame(columns=COLS_TWII)
    else:
        print("  [TWII] Yahoo 取得失敗，改以快取＋證交所備援")

    # 合併快取：Yahoo 有時只回舊資料，不可因此刪掉快取中較新的日期
    frames = [x for x in (cached, fetched) if x is not None and not x.empty]
    df = (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS_TWII))
    if not df.empty:
        df = (df.drop_duplicates(subset=["date"], keep="last")
                .sort_values("date").reset_index(drop=True))
        df = df[df["date"] <= end_date].reset_index(drop=True)

    # 補齊快取最後一日之後、到 end_date 為止缺少的平日（休市日自然查無資料）
    fallback_days = []
    if not df.empty:
        last_d = datetime.strptime(df["date"].max(), "%Y-%m-%d").date()
        end_d = datetime.strptime(end_date, "%Y-%m-%d").date()
        d = last_d + timedelta(days=1)
        while d <= end_d:
            if d.weekday() < 5:
                ds = d.strftime("%Y-%m-%d")
                close = _fetch_twse_taiex(ds)
                if close is not None:
                    df = pd.concat([df, pd.DataFrame([{
                        "date": ds, "open": close, "high": close, "low": close, "close": close,
                    }])], ignore_index=True)
                    fallback_days.append(ds)
                time.sleep(0.15)
            d += timedelta(days=1)
        df = df.sort_values("date").reset_index(drop=True)

    if df.empty:
        raise RuntimeError("無法取得 ^TWII 日資料")

    df.to_csv(out, index=False, encoding="utf-8-sig")
    extra = f"；Yahoo {len(fetched)} 筆；證交所備援補 {len(fallback_days)} 日"
    if fallback_days:
        extra += f"（{', '.join(fallback_days)}）"
    print(f"  [TWII] {len(df)} 筆  {df.date.min()} ~ {df.date.max()}{extra}")
    return df


# ──────────────────────────────────────────────────────────────────
# 2. 玩股網 扣除 ETF 融資餘額 / 大盤融資維持率
# ──────────────────────────────────────────────────────────────────
def _parse_wantgoo_margin(rows):
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("回應不是非空陣列")
    df = pd.DataFrame(rows)
    if not {"date", "lendingBalance", "marginRatio"}.issubset(df.columns):
        raise RuntimeError(f"欄位不符：{list(df.columns)[:8]}")
    df["date"] = (pd.to_datetime(df["date"], unit="ms", utc=True)
                  .dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d"))
    df = df.rename(columns={"lendingBalance": "margin_balance_exetf",
                            "marginRatio": "maintenance_ratio"})
    df["margin_balance_exetf"] = pd.to_numeric(df["margin_balance_exetf"], errors="coerce")
    df["maintenance_ratio"] = (pd.to_numeric(df["maintenance_ratio"], errors="coerce") * 100).round(2)
    df = df.dropna(subset=["date", "margin_balance_exetf", "maintenance_ratio"])
    df = df[["date", "margin_balance_exetf", "maintenance_ratio"]].sort_values("date")
    df["margin_balance_exetf"] = df["margin_balance_exetf"].astype("int64")
    df = df.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    if df.empty:
        raise RuntimeError("解析後無有效資料")
    return df


def _fetch_wantgoo_yandex():
    """透過 Yandex 網頁翻譯代理取得玩股網 JSON（繞過對雲端機房 IP 的 Cloudflare 阻擋）。
    代理端（Yandex 伺服器）代為連線玩股網；重試時加時間戳避開代理端快取。"""
    last = None
    for i in range(3):
        target = C.WANTGOO_MARGIN_URL
        if i > 0:
            sep = "&" if "?" in target else "?"
            target = f"{target}{sep}_cb={int(time.time())}"
        url = ("https://translate.yandex.com/translate?url="
               + urllib.parse.quote(target, safe="") + "&lang=en")
        try:
            r = SESSION.get(url, timeout=75,
                            headers={"Accept": "application/json,text/plain,*/*"})
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = str(e)[:120]
        time.sleep(1.0 + i)
    raise RuntimeError(f"Yandex 翻譯代理失敗（{last}）")


def _fetch_wantgoo_translate():
    """透過 Google 翻譯代理取得玩股網 JSON（繞過對雲端機房 IP 的 Cloudflare 阻擋）。"""
    p = urllib.parse.urlsplit(C.WANTGOO_MARGIN_URL)
    host = p.netloc.replace(".", "-") + ".translate.goog"
    q = p.query + ("&" if p.query else "") + "_x_tr_sl=zh-TW&_x_tr_tl=en&_x_tr_hl=en"
    url = urllib.parse.urlunsplit((p.scheme, host, p.path, q, ""))
    last = None
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=60, headers={"Accept": "application/json,text/plain,*/*"})
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = str(e)[:120]
        time.sleep(1.0 + i)
    raise RuntimeError(f"Google 翻譯代理失敗（{last}）")


def _fetch_wantgoo_jina():
    """r.jina.ai 備援；目標被 Cloudflare 擋時 data.httpStatus 會是 403。"""
    url = "https://r.jina.ai/" + C.WANTGOO_MARGIN_URL
    last = None
    for i in range(2):
        try:
            r = SESSION.get(url, timeout=90, headers={
                "Accept": "application/json", "X-No-Cache": "true"})
            if r.status_code == 200:
                payload = r.json()
                data = payload.get("data") or {}
                status = data.get("httpStatus")
                if status and int(status) >= 400:
                    raise RuntimeError(f"目標回應 HTTP {status}")
                content = data.get("content")
                if isinstance(content, str):
                    a, b = content.find("["), content.rfind("]")
                    if a >= 0 and b > a:
                        content = content[a:b + 1]
                    return json.loads(content)
                raise RuntimeError("回應缺少 content")
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = str(e)[:120]
        time.sleep(1.0 + i)
    raise RuntimeError(f"r.jina.ai 備援失敗（{last}）")


def fetch_margin_exetf():
    out = _cache_path("margin_exetf.csv")
    cached = pd.read_csv(out) if os.path.exists(out) else None
    df = None
    errs = []
    try:
        df = _parse_wantgoo_margin(
            _get_json(C.WANTGOO_MARGIN_URL, tries=2, base_sleep=0.5, timeout=20))
        print("  [玩股網 -ETFA] 直連成功")
    except Exception as e:
        errs.append(f"直連：{str(e)[:100]}")
        for label, fn in (("Yandex 翻譯代理", _fetch_wantgoo_yandex),
                          ("Google 翻譯代理", _fetch_wantgoo_translate),
                          ("r.jina.ai 代理", _fetch_wantgoo_jina)):
            try:
                df = _parse_wantgoo_margin(fn())
                print(f"  [玩股網 -ETFA] 直連不可用，改用{label}備援")
                break
            except Exception as e2:
                errs.append(f"{label}：{str(e2)[:100]}")
    if df is not None:
        if cached is not None and not cached.empty:
            df = (pd.concat([cached, df], ignore_index=True)
                    .drop_duplicates(subset=["date"], keep="last")
                    .sort_values("date").reset_index(drop=True))
        df.to_csv(out, index=False, encoding="utf-8-sig")
    else:
        print(f"  [玩股網 -ETFA] 取得失敗：{'；'.join(errs)}")
        if cached is None:
            raise RuntimeError("無法取得玩股網 -ETFA 資料，且無快取")
        print("  [玩股網 -ETFA] 改用既有快取資料")
        df = cached
    print(f"  [玩股網 -ETFA] {len(df)} 筆  {df.date.min()} ~ {df.date.max()}；"
          f"最新維持率 {df.iloc[-1]['maintenance_ratio']:.2f}%")
    return df


# ──────────────────────────────────────────────────────────────────
# 3. 全市場融資餘額總額（FinMind，僅作對照）
# ──────────────────────────────────────────────────────────────────
def fetch_margin_total(start_date, end_date):
    out = _cache_path("margin_total.csv")
    try:
        j = _get_json(C.FINMIND_MARGIN_URL.format(start=start_date, end=end_date), tries=4, base_sleep=2.0)
        rows = [x for x in j.get("data", []) if x.get("name") == "MarginPurchaseMoney"]
        if not rows:
            raise RuntimeError("FinMind 無資料")
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df["margin_balance_total"] = df["TodayBalance"].astype(float) / 1e3  # 元 -> 仟元（與 TWSE 同步）
        df = df[["date", "margin_balance_total"]].sort_values("date")
        df.to_csv(out, index=False, encoding="utf-8-sig")
        print(f"  [FinMind 融資總額] {len(df)} 筆  {df.date.min()} ~ {df.date.max()}")
        return df
    except Exception as e:
        print(f"  [FinMind 融資總額] 取得失敗（略過對照）：{e}")
        if os.path.exists(out):
            return pd.read_csv(out)
        return pd.DataFrame(columns=["date", "margin_balance_total"])


# ──────────────────────────────────────────────────────────────────
# 4. 證交所 全市場擔保維持率（官方，參考）
# ──────────────────────────────────────────────────────────────────
def fetch_official_keeprate(end_date):
    out = _cache_path("official_keeprate.csv")
    try:
        ymd = end_date.replace("-", "")
        j = _get_json(C.TWSE_BFIJ3U_TREND_URL.format(date=ymd, days=120), tries=12, base_sleep=1.5)
        df = pd.DataFrame(j.get("data", []))
        if df.empty:
            raise RuntimeError("empty")
        df["date"] = pd.to_datetime(df["date"], format="%Y%m%d").dt.strftime("%Y-%m-%d")
        df = df.rename(columns={"keepRate": "official_keep_rate",
                                "belowAccNum": "below_acc_num",
                                "callAccNum": "call_acc_num"})
        df = df[["date", "official_keep_rate", "below_acc_num", "call_acc_num"]].sort_values("date")
        df.to_csv(out, index=False, encoding="utf-8-sig")
        print(f"  [證交所 擔保維持率] {len(df)} 筆  {df.date.min()} ~ {df.date.max()}")
        return df
    except Exception as e:
        print(f"  [證交所 擔保維持率] 取得失敗（略過）：{e}")
        if os.path.exists(out):
            return pd.read_csv(out)
        return pd.DataFrame(columns=["date", "official_keep_rate"])


# ──────────────────────────────────────────────────────────────────
# 5. 33 個上市類股指數（MI_INDEX type=IND）
# ──────────────────────────────────────────────────────────────────
def fetch_sector_indices(trade_dates):
    out = _cache_path("sector_index.csv")
    cached = None
    if os.path.exists(out) and "--refresh" not in sys.argv:
        cached = pd.read_csv(out)
    have = set(cached["date"].unique()) if cached is not None else set()

    agg = set(C.SECTOR_AGGREGATES)
    frames = [cached] if cached is not None else []
    fetched_any = False
    todo = [d for d in trade_dates if d not in have]
    print(f"  [類股指數] 需要 {len(trade_dates)} 日、已快取 {len(trade_dates) - len(todo)} 日，抓取 {len(todo)} 日…")
    t0 = time.time()
    for n, d in enumerate(todo, 1):
        ymd = d.replace("-", "")
        url = C.TWSE_MI_INDEX_URL.format(date=ymd, type="IND")
        j = None
        for attempt in range(10):
            try:
                r = SESSION.get(url, timeout=30)
                if r.status_code == 200:
                    j = r.json()
                    break
            except Exception:
                pass
            time.sleep(0.6 + attempt * 0.8)
        if j is None:
            print(f"    ! {d} 抓取失敗，略過")
            continue
        tables = j.get("tables") or []
        rows = []
        for t in tables:
            if not t or not t.get("data"):
                continue
            for row in t["data"]:
                name = str(row[0]).strip()
                if name.endswith("類指數") and name not in agg:
                    rows.append({
                        "date": d,
                        "sector": name[:-3],  # 去掉「類指數」
                        "close": _num(row[1]),
                        "pct_change": _num(row[4]),
                    })
            if rows:
                break
        if rows:
            frames.append(pd.DataFrame(rows))
            fetched_any = True
        if n % 15 == 0 or n == len(todo):
            print(f"    {n}/{len(todo)}  {d}  ({time.time() - t0:.1f}s)")
        time.sleep(0.15)

    if fetched_any:
        df = pd.concat(frames, ignore_index=True)
        df = df.drop_duplicates(subset=["date", "sector"], keep="last").sort_values(["date", "sector"])
        df.to_csv(out, index=False, encoding="utf-8-sig")
    else:
        df = cached if cached is not None else pd.DataFrame()
    if not df.empty:
        print(f"  [類股指數] 共 {df.sector.nunique()} 類、{df.date.nunique()} 日")
    return df


# ──────────────────────────────────────────────────────────────────
# 6. 上市公司基本資料（產業別、股本）
# ──────────────────────────────────────────────────────────────────
def fetch_stock_master():
    out = _cache_path("stock_master.csv")
    j = _get_json(C.TWSE_COMPANY_URL, tries=5, base_sleep=1.5)
    df = pd.DataFrame(j)
    df = df.rename(columns={
        "公司代號": "stock_id", "公司簡稱": "stock_name", "產業別": "industry_code",
        "已發行普通股數或TDR原股發行股數": "shares",
        "出表日期": "as_of",
    })
    df["industry_code"] = df["industry_code"].astype(str).str.strip().str.zfill(2)
    df["shares"] = df["shares"].map(_num)
    df["sector"] = df["industry_code"].map(C.INDUSTRY_TO_SECTOR)
    df = df[df["sector"].notna() & (df["shares"] > 0)].copy()
    df = df[["stock_id", "stock_name", "industry_code", "sector", "shares"]]
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  [上市公司] {len(df)} 檔（33 類股範圍）")
    return df


# ──────────────────────────────────────────────────────────────────
# 7. 個股當日行情（MI_INDEX type=ALL；依日期快取）
# ──────────────────────────────────────────────────────────────────
def fetch_stock_quotes(date, stock_ids=None):
    """回傳 date 當日所有上市個股的收盤價與成交值；只保留 stock_ids（若有給）。"""
    out = _cache_path(f"quotes_{date.replace('-', '')}.csv")
    if os.path.exists(out) and "--refresh" not in sys.argv:
        df = pd.read_csv(out, dtype={"stock_id": str})
    else:
        url = C.TWSE_MI_INDEX_URL.format(date=date.replace("-", ""), type="ALL")
        j = None
        for attempt in range(10):
            try:
                r = SESSION.get(url, timeout=90)
                if r.status_code == 200:
                    j = r.json()
                    break
            except Exception:
                pass
            time.sleep(0.8 + attempt * 0.8)
        if j is None:
            raise RuntimeError(f"MI_INDEX ALL 抓取失敗：{date}")
        rows = []
        for t in j.get("tables") or []:
            if not t or not t.get("data"):
                continue
            fields = t.get("fields") or []
            if "證券代號" in fields and "收盤價" in fields and "成交金額" in fields:
                idx = {f: i for i, f in enumerate(fields)}
                for row in t["data"]:
                    rows.append({
                        "stock_id": str(row[idx["證券代號"]]).strip(),
                        "close": _num(row[idx["收盤價"]]),
                        "turnover": _num(row[idx["成交金額"]]),
                        "volume": _num(row[idx["成交股數"]]),
                    })
                break
        if not rows:
            raise RuntimeError(f"MI_INDEX ALL 無個股表：{date}")
        df = pd.DataFrame(rows).drop_duplicates(subset=["stock_id"])
        df.to_csv(out, index=False, encoding="utf-8-sig")
    if stock_ids is not None:
        df = df[df["stock_id"].isin(set(stock_ids))]
    return df


def main():
    end = C.ANALYSIS_END or datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    fetch_start = (datetime.strptime(C.ANALYSIS_START, "%Y-%m-%d")
                   - timedelta(days=C.CONTEXT_DAYS)).strftime("%Y-%m-%d")
    print(f"[fetch_data] 分析區間 {C.ANALYSIS_START} ~ {end}；前導資料自 {fetch_start} 起")
    twii = fetch_twii(fetch_start, end)
    fetch_margin_exetf()
    fetch_margin_total(fetch_start, end)
    fetch_official_keeprate(end)
    fetch_sector_indices(twii["date"].tolist())
    fetch_stock_master()


if __name__ == "__main__":
    main()
