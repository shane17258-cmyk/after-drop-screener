# -*- coding: utf-8 -*-
"""
步驟 4：讀取 output/ 下的 CSV，產生 Markdown 報告 output/report.md。

可獨立執行（python report.py）：只重讀既有輸出，不重新抓資料或計算。
"""
import math
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

import config as C
import fetch_data as F

BASE_DIR = F.BASE_DIR
OUT_DIR = os.path.join(BASE_DIR, "output")
DASH = "—"


# ──────────────────────────────────────────────────────────────────
# 格式化工具
# ──────────────────────────────────────────────────────────────────
def _b(v):
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    return str(v).strip().lower() in ("true", "1", "yes")


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def pct(x, digits=2, sign=True):
    v = _f(x)
    if v is None:
        return DASH
    return f"{v:+.{digits}f}%" if sign else f"{v:.{digits}f}%"


def pp(x, digits=2):
    v = _f(x)
    return DASH if v is None else f"{v:+.{digits}f}"


def num(x, digits=1):
    v = _f(x)
    return DASH if v is None else f"{v:,.{digits}f}"


def yi(x, digits=1):
    """仟元 -> 億元。"""
    v = _f(x)
    return DASH if v is None else f"{v / 1e5:,.{digits}f}"


def tick(b):
    return "✓" if _b(b) else "✗"


def md_table(headers, rows):
    out = ["| " + " | ".join(str(h) for h in headers) + " |",
           "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(out)


def _read_csv(name, **kw):
    path = os.path.join(OUT_DIR, name)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    try:
        return pd.read_csv(path, **kw)
    except pd.errors.EmptyDataError:
        return None


def _dates_cn(d):
    """'2026-11-20' -> '11/20'"""
    return f"{d[5:7]}/{d[8:10]}"


# ──────────────────────────────────────────────────────────────────
def main():
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    eps = _read_csv("episodes.csv")
    ed = _read_csv("episode_daily.csv", dtype={"episode_id": str})
    dm = _read_csv("daily_metrics.csv", dtype={"episode_id": str})
    sec_all = _read_csv("sectors_all.csv", dtype={"episode_id": str})
    sec_q = _read_csv("sectors_qualified.csv", dtype={"episode_id": str})
    leaders = _read_csv("leaders.csv", dtype={"episode_id": str, "stock_id": str})

    if eps is None or dm is None or eps.empty:
        raise RuntimeError("output/ 缺少 episodes.csv 或 daily_metrics.csv，請先執行 analyze.py / run_all.py")

    for col in ("signal_dates", "tail_signal_dates", "first_signal_date", "first_tail_signal_date",
                "margin_peak_date", "min_ratio_date", "tail_base_date"):
        if col in eps.columns:
            eps[col] = eps[col].fillna("").astype(str).replace("nan", "")

    dates = dm["date"].tolist()
    end_date = dates[-1]
    start_date = dates[0]
    close_by_date = dm.set_index("date")["index_close"].astype(float)

    def post_info(trough):
        i = dates.index(trough)
        j = min(len(dates) - 1, i + C.POST_TROUGH_DAYS)
        return dates[j], j - i

    mr_valid = dm[dm["maintenance_ratio"].notna()] if "maintenance_ratio" in dm.columns else pd.DataFrame()
    margin_latest_date = mr_valid["date"].max() if not mr_valid.empty else DASH
    dm_pos = dm[dm["signal"].map(_b)]
    off_min = _f(dm["official_keep_rate"].min()) if "official_keep_rate" in dm.columns else None
    off_min_date = (dm.loc[dm["official_keep_rate"].idxmin(), "date"]
                    if "official_keep_rate" in dm.columns and dm["official_keep_rate"].notna().any() else DASH)

    tail_inline = (f"低點前 {C.TAIL_DAYS} 個交易日（含低點當日）" if C.TAIL_INCLUDE_TROUGH
                   else f"低點前 {C.TAIL_DAYS} 個交易日（不含低點當日）")
    tail_short = f"低點前{C.TAIL_DAYS}日" + ("含低點" if C.TAIL_INCLUDE_TROUGH else "不含低點")
    trig = eps[eps["triggered"].map(_b)].copy()
    untrig = eps[~eps["triggered"].map(_b)].copy()

    L = []          # report lines
    add = L.append

    # ══════════════════════════════════════════════════════════════
    # Header
    # ══════════════════════════════════════════════════════════════
    add("# 大跌後選股：融資去槓桿 × 尾段逆勢類股 篩選報告")
    add("")
    add(f"- **測試區間**：{start_date} ～ {end_date}")
    add(f"- **資料截止**：加權指數 {end_date}；玩股網大盤融資維持率／融資餘額（扣除 ETF）{margin_latest_date}"
        + (f"（{end_date} 當日尚未更新）" if margin_latest_date != end_date else ""))
    add(f"- **報告產生時間**：{now}（UTC+8）")
    add("- **條件 A 基準**："
        + (f"本波高點＝當日往前 {C.CYCLE_LOOKBACK_DAYS} 個交易日內最高收盤，融資基準＝該高點日起最高融資餘額（扣除 ETF）"
           if C.REFERENCE_MODE == "cycle" else "各下跌波段自身 zigzag 高點與波段內最高融資餘額"))
    add("")

    # ══════════════════════════════════════════════════════════════
    # 1. 結論摘要
    # ══════════════════════════════════════════════════════════════
    add("## 1. 結論摘要")
    add("")
    add(f"以收盤價 zigzag {C.ZIGZAG_PCT:.0f}% 切分，測試區間共有 **{len(eps)} 個下跌波段**"
        f"（跌幅 ≥ {C.MIN_DECLINE_PCT:.0f}%）；其中 **{len(trig)} 個波段在尾段（低點前 {C.TAIL_DAYS} 個交易日）"
        f"出現完整訊號**（條件 A：融資餘額減幅 > 大盤跌幅；條件 B：大盤融資維持率 < {C.MAINTENANCE_THRESHOLD:.0f}%）。")
    add("")
    rows = []
    for _, e in eps.iterrows():
        eid = str(int(e["episode_id"]))
        q = sec_q[sec_q["episode_id"] == eid] if sec_q is not None else pd.DataFrame()
        n_q = len(q) if not q.empty else 0
        n_rise = int((q["badge"] == "逆勢上漲").sum()) if n_q else 0
        n_res = int((q["badge"] == "抗跌").sum()) if n_q else 0
        rows.append([
            f"E{eid}", f"{e['peak_date']} → {e['trough_date']}" + ("" if _b(e["trough_confirmed"]) else "（低點暫定）"),
            pct(e["decline_pct"]),
            f"{e['tail_start']} ～ {e['tail_end']}（{int(e['tail_days'])} 日）",
            pct(e["tail_return_pct"]), pct(e["margin_decline_pct"]),
            pct(e["min_maintenance_ratio"], sign=False),
            (e["tail_signal_dates"].replace(",", "、") if e["tail_signal_dates"] else "無"),
            "**觸發**" if _b(e["triggered"]) else "未觸發",
            str(n_q) if _b(e["triggered"]) else DASH,
            f"{n_rise}／{n_res}" if _b(e["triggered"]) else DASH,
        ])
    add(md_table(["波段", "高點 → 低點", "波段跌幅", f"尾段（{tail_short}）", "尾段大盤報酬",
                  "融資減幅(自基準高點)", "維持率最低", "尾段內訊號日", "結果", "入選類股數", "逆勢上漲／抗跌"], rows))
    add("")
    for _, e in trig.iterrows():
        eid = str(int(e["episode_id"]))
        q = sec_q[sec_q["episode_id"] == eid] if sec_q is not None else pd.DataFrame()
        q = q.sort_values("rank", key=lambda s: pd.to_numeric(s, errors="coerce")) if not q.empty else q
        rise = q[q["badge"] == "逆勢上漲"]["sector"].tolist() if not q.empty else []
        res = q[q["badge"] == "抗跌"]["sector"].tolist() if not q.empty else []
        mark = "" if _b(e["trough_confirmed"]) else "（低點暫定）"
        add(f"- **E{eid}（{e['peak_date']} → {e['trough_date']}{mark}，波段 {pct(e['decline_pct'])}）**："
            f"尾段 {e['tail_start']}～{e['tail_end']} 內 {len(e['tail_signal_dates'].split(',')) if e['tail_signal_dates'] else 0} 日觸發訊號"
            f"（{e['tail_signal_dates'].replace(',', '、') if e['tail_signal_dates'] else '無'}）。"
            f"33 類股中入選 **{len(q)} 類**：逆勢上漲 {len(rise)} 類"
            + (f"（{'、'.join(rise)}）" if rise else "")
            + f"、抗跌 {len(res)} 類" + (f"（{'、'.join(res)}）" if res else "") + "。")
    for _, e in untrig.iterrows():
        eid = str(int(e["episode_id"]))
        add(f"- **E{eid}（{e['peak_date']} → {e['trough_date']}，波段 {pct(e['decline_pct'])}）未觸發**："
            f"尾段維持率最低 {pct(e['min_maintenance_ratio'], sign=False)}（{e['min_ratio_date']}），"
            f"條件 A（融資減幅 {pct(e['margin_decline_pct'])} vs 大盤自基準高點 {pct(e['index_decline_vs_ref_pct'])}）"
            f"{'成立' if _b(e['condA_at_trough']) else '不成立'}，"
            f"條件 B {'成立' if _b(e['condB_at_trough']) else '不成立'}；詳見 3.1。")
    add("")

    # 目前狀態
    if not mr_valid.empty:
        r = mr_valid.iloc[-1]
        last_dm = dm.iloc[-1]
        has_ref = str(last_dm.get("ref_peak_date", "")).strip() not in ("", "nan")
        has_mref = str(r.get("ref_peak_date", "")).strip() not in ("", "nan")
        if has_ref:
            add(f"**資料截止日狀態**：加權指數 {end_date} 收 {num(last_dm['index_close'], 2)}"
                f"（自基準高點 {last_dm['ref_peak_date']} {pct(last_dm['index_decline_pct'])}）。"
                f"最近一筆融資資料為 {r['date']}"
                + (f"（{end_date} 當日尚未更新）" if r["date"] != end_date else "")
                + f"：扣除 ETF 融資餘額 {yi(r['margin_balance_exetf'])} 億元（自高點 {pct(r['margin_decline_pct'])}）、"
                f"大盤融資維持率 {pct(r['maintenance_ratio'], sign=False)} → 條件 A {'成立' if _b(r['condA']) else '不成立'}、"
                f"條件 B {'成立' if _b(r['condB']) else '不成立（維持率在門檻以上）'}。")
        else:
            add(f"**資料截止日狀態**：加權指數 {end_date} 收 {num(last_dm['index_close'], 2)}。"
                f"最近一筆融資資料為 {r['date']}"
                + (f"（{end_date} 當日尚未更新）" if r["date"] != end_date else "")
                + f"：扣除 ETF 融資餘額 {yi(r['margin_balance_exetf'])} 億元、"
                f"大盤融資維持率 {pct(r['maintenance_ratio'], sign=False)}；"
                "此日非下跌波段期間，episode 模式下不計算基準與條件。")
        add("")

    # ══════════════════════════════════════════════════════════════
    # 2. 規則與參數
    # ══════════════════════════════════════════════════════════════
    add("## 2. 規則與參數")
    add("")
    add("**條件（逐日評估）**")
    add("")
    add(f"- **條件 A｜融資減少幅度 > 大盤跌幅**：同一基準日起算，`－融資餘額變動% > －大盤跌幅%`（兩者皆為負值時，即融資減得比指數多）。"
        + (f"基準日＝當日往前 {C.CYCLE_LOOKBACK_DAYS} 個交易日內的最高收盤日（本波高點）；融資基準＝該日起最高之扣除 ETF 融資餘額。"
           if C.REFERENCE_MODE == "cycle" else "基準日＝所屬下跌波段的 zigzag 高點；融資基準＝波段內最高之扣除 ETF 融資餘額。"))
    add(f"- **條件 B｜大盤融資維持率 < {C.MAINTENANCE_THRESHOLD:.0f}%**：採玩股網「扣除 ETF 資券進出行情」之維持率（`https://www.wantgoo.com/stock/margin-trading/exclude-etf/taiex`）。")
    add("- **訊號日**：條件 A 且 條件 B 同時成立。")
    add("")
    add("**下跌波段與尾段**")
    add("")
    add(f"- 加權指數收盤價 zigzag {C.ZIGZAG_PCT:.0f}%：自極值反轉 ≥ {C.ZIGZAG_PCT:.0f}% 確認一個高／低點；相鄰「高點 → 低點」且跌幅 ≥ {C.MIN_DECLINE_PCT:.0f}% 者為一個下跌波段。")
    add(f"- **尾段**＝波段{tail_inline}。若尾段內任一日為訊號日 → 該波段「觸發」。")
    add("- 最後一個低點若尚未反轉達確認幅度，標記為「低點暫定」並照常檢驗，但於報告中註明。")
    add("")
    add("**類股篩選（以低點收盤事後驗證）**")
    add("")
    add("- 尾段報酬 ＝ 類股指數低點收盤 ÷ 尾段前一日收盤 − 1；波段報酬 ＝ 類股指數低點收盤 ÷ 波段高點收盤 − 1。")
    add("- **逆勢上漲**：尾段報酬 > 0。")
    add(f"- **抗跌**：尾段跌幅 < 大盤尾段跌幅 × {C.RESILIENT_TAIL_LOSS_RATIO:g}（即尾段報酬 > {C.RESILIENT_TAIL_LOSS_RATIO:g} × 大盤尾段報酬），"
        "且 波段報酬 > 大盤波段報酬（整段跌幅小於大盤）。")
    add("- 其餘類股不列入；全部 33 類股排名見附錄。")
    add("")
    add("**龍頭指標股**")
    add("")
    add(f"- 於每個入選類股中，以「低點當日收盤 × 已發行普通股數」計算市值，取前 {C.LEADERS_PER_SECTOR} 大"
        + ("（改以低點當日成交值排序）" if C.LEADER_SORT == "turnover" else "") + "。")
    add("- **★** ＝ 入選者中低點當日成交值最大者；「成交值名次」＝ 該股在整個類股當日成交值的排名。")
    add("- 個股標籤規則同類股（以波段高點、尾段基準日、低點收盤計算）。")
    add("")
    add(md_table(["參數", "設定", "說明"], [
        ["ZIGZAG_PCT", f"{C.ZIGZAG_PCT:g}%", "zigzag 反轉確認幅度"],
        ["MIN_DECLINE_PCT", f"{C.MIN_DECLINE_PCT:g}%", "列入下跌波段的最小跌幅"],
        ["REFERENCE_MODE", C.REFERENCE_MODE, "cycle＝本波高點起算；episode＝各波段高點起算"],
        ["CYCLE_LOOKBACK_DAYS", str(C.CYCLE_LOOKBACK_DAYS), "cycle 模式回看交易日數"],
        ["MAINTENANCE_THRESHOLD", f"< {C.MAINTENANCE_THRESHOLD:g}%", "條件 B 門檻"],
        ["TAIL_DAYS", str(C.TAIL_DAYS), "尾段長度（交易日）"],
        ["TAIL_INCLUDE_TROUGH", str(C.TAIL_INCLUDE_TROUGH), "True＝尾段含低點當日；False＝不含低點當日"],
        ["RESILIENT_TAIL_LOSS_RATIO", f"{C.RESILIENT_TAIL_LOSS_RATIO:g}", "抗跌：尾段跌幅須小於大盤尾段跌幅的此倍數"],
        ["MIN_ABS_TAIL_RETURN", "無" if C.MIN_ABS_TAIL_RETURN is None else f"{C.MIN_ABS_TAIL_RETURN:g}%", "不額外限制尾段報酬下限"],
        ["LEADERS_PER_SECTOR", str(C.LEADERS_PER_SECTOR), "每類股龍頭股檔數"],
        ["LEADER_SORT", C.LEADER_SORT, "龍頭股排序依據（market_cap／turnover）"],
    ]))
    add("")

    # ══════════════════════════════════════════════════════════════
    # 3. 下跌波段總覽
    # ══════════════════════════════════════════════════════════════
    add("## 3. 下跌波段總覽")
    add("")
    rows = []
    for _, e in eps.iterrows():
        eid = str(int(e["episode_id"]))
        rows.append([
            f"E{eid}", e["peak_date"], num(e["peak_close"], 2), e["trough_date"], num(e["trough_close"], 2),
            "確認" if _b(e["trough_confirmed"]) else "暫定",
            pct(e["decline_pct"]),
            f"{e['tail_start']} ～ {e['tail_end']}",
            e["tail_base_date"], num(e["tail_base_close"], 2), pct(e["tail_return_pct"]),
        ])
    add(md_table(["波段", "高點日", "高點收盤", "低點日", "低點收盤", "低點", "波段跌幅",
                  "尾段", "尾段前基準日", "基準日收盤", "尾段大盤報酬"], rows))
    add("")
    rows = []
    for _, e in eps.iterrows():
        eid = str(int(e["episode_id"]))
        rows.append([
            f"E{eid}", e["ref_peak_date_at_trough"], pct(e["index_decline_vs_ref_pct"]),
            f"{e['ref_peak_date_at_trough']}", f"**{e['margin_ref_peak_date_at_trough']}**（{yi(e['margin_ref_max_at_trough'])} 億）",
            yi(e["margin_trough_balance"]), pct(e["margin_decline_pct"]),
            pct(e["margin_total_decline_pct"]),
            f"{pct(e['min_maintenance_ratio'], sign=False)}（{e['min_ratio_date']}）",
            tick(e["condA_at_trough"]), tick(e["condB_at_trough"]),
            (e["signal_dates"].replace(",", "、") if e["signal_dates"] else "無"),
            (e["tail_signal_dates"].replace(",", "、") if e["tail_signal_dates"] else "無"),
            "**觸發**" if _b(e["triggered"]) else "未觸發",
        ])
    add(md_table(["波段", "條件A基準高點", "指數自基準高點", "融資基準高點(日)", "低點融資餘額(億)",
                  "融資減幅", "對照：含ETF融資減幅", "最低維持率（日）", "條件A＠低點", "條件B＠低點",
                  "全波段訊號日", "尾段內訊號日", "結果"], rows))
    add("")
    add("> 「＠低點」為波段低點當日的條件狀態；「融資基準高點」為條件 A 實際採用的最高融資餘額（扣除 ETF）及其日期，"
        "融資減幅＝低點融資餘額 ÷ 融資基準高點 − 1。全波段訊號日為高點日至低點日之間所有訊號日；觸發與否只看「尾段內訊號日」。")
    add("")

    # ── 3.1 未觸發波段 ────────────────────────────────────────────
    if not untrig.empty:
        add(f"### 3.1 未觸發波段")
        add("")
        for _, e in untrig.iterrows():
            eid = str(int(e["episode_id"]))
            sub = ed[(ed["episode_id"] == eid) & (ed["is_tail"].map(_b))] if ed is not None else pd.DataFrame()
            add(f"**E{eid}：{e['peak_date']} → {e['trough_date']}（{pct(e['decline_pct'])}）**")
            add("")
            # 尾段內條件 B 成立的日子（或維持率最低日）
            full = ed[ed["episode_id"] == eid] if ed is not None else pd.DataFrame()
            cb = full[full["condB"].map(_b)] if not full.empty else pd.DataFrame()
            if cb.empty:
                add(f"- 整段期間大盤融資維持率均未低於 {C.MAINTENANCE_THRESHOLD:.0f}%（最低 {pct(e['min_maintenance_ratio'], sign=False)}，{e['min_ratio_date']}）→ 條件 B 不成立。")
            else:
                parts = []
                for _, r in cb.iterrows():
                    parts.append(f"{r['date']}（維持率 {pct(r['maintenance_ratio'], sign=False)}，"
                                 f"指數自基準高點 {pct(r['index_decline_pct'])} vs 融資減幅 {pct(r['margin_decline_pct'])}"
                                 f"{'，條件A成立' if _b(r['condA']) else '，條件A不成立'}）")
                add(f"- 整段期間條件 B 成立日共 {len(cb)} 日：" + "；".join(parts) + "。")
            add(f"- 尾段（{e['tail_start']}～{e['tail_end']}）內沒有任何一日同時滿足條件 A 與條件 B → 不觸發。")
            add("")
            if not sub.empty:
                rows = []
                for _, r in sub.iterrows():
                    rows.append([r["date"], num(r["close"], 2), pct(r["index_decline_pct"]),
                                 yi(r["margin_balance_exetf"]), pct(r["margin_decline_pct"]),
                                 pct(r["maintenance_ratio"], sign=False), tick(r["condA"]), tick(r["condB"]),
                                 "**✓**" if _b(r["signal"]) else "✗"])
                add(f"尾段逐日檢查（E{eid}）：")
                add("")
                add(md_table(["日期", "加權收盤", "指數自基準高點", "融資餘額(扣ETF,億)", "融資減幅", "大盤融資維持率",
                              "條件A", "條件B", "訊號"], rows))
                add("")

    # ── 3.2 條件成立但不在尾段的日子 ───────────────────────────────
    non_tail_sig = dm[dm["signal"].map(_b) & ~dm["is_tail"].map(_b)]
    add("### 3.2 條件成立、但不在任何波段尾段的訊號日")
    add("")
    if non_tail_sig.empty:
        add("無。")
    else:
        add("以下日期同樣滿足條件 A 且條件 B，但落在波段低點之後（反彈／整理期）或非尾段，依規則不列入「尾段觸發」：")
        add("")
        rows = []
        for _, r in non_tail_sig.iterrows():
            d = r["date"]
            in_ep = eps[(eps["peak_date"] <= d) & (eps["trough_date"] >= d)]
            if not in_ep.empty:
                state = f"E{int(in_ep.iloc[0]['episode_id'])} 下跌途中（非尾段）"
            else:
                prev = eps[eps["trough_date"] < d]
                if not prev.empty:
                    p = prev.sort_values("trough_date").iloc[-1]
                    n = dates.index(d) - dates.index(p["trough_date"])
                    state = f"E{int(p['episode_id'])} 低點（{p['trough_date']}）後第 {n} 個交易日，反彈／整理期"
                else:
                    state = "無對應下跌波段"
            rows.append([d, state, num(r["index_close"], 2), pct(r["index_decline_pct"]), yi(r["margin_balance_exetf"]),
                         pct(r["margin_decline_pct"]), pct(r["maintenance_ratio"], sign=False)])
        add(md_table(["日期", "所處狀態", "加權收盤", "指數自基準高點", "融資餘額(扣ETF,億)", "融資減幅", "大盤融資維持率"], rows))
    add("")

    # ══════════════════════════════════════════════════════════════
    # 4. 觸發波段明細
    # ══════════════════════════════════════════════════════════════
    sec_no = 3
    for _, e in trig.iterrows():
        sec_no += 1
        eid = str(int(e["episode_id"]))
        post_d, post_n = post_info(e["trough_date"])
        idx_post = (close_by_date[post_d] / close_by_date[e["trough_date"]] - 1) * 100 if post_d != e["trough_date"] else np.nan
        idx_latest = (close_by_date[end_date] / close_by_date[e["trough_date"]] - 1) * 100
        sub = ed[ed["episode_id"] == eid] if ed is not None else pd.DataFrame()

        add(f"## {sec_no}. 觸發波段 E{eid}：{e['peak_date']}（{num(e['peak_close'], 2)}）→ {e['trough_date']}（{num(e['trough_close'], 2)}）")
        add("")
        if not _b(e["trough_confirmed"]):
            need = e["trough_close"] * (1 + C.ZIGZAG_PCT / 100)
            add(f"> ⚠️ **低點暫定**：{e['trough_date']} 低點 {num(e['trough_close'], 2)} 之後，至 {end_date} 收 {num(close_by_date[end_date], 2)}"
                f"（+{idx_latest:.2f}%），尚未達到 zigzag {C.ZIGZAG_PCT:.0f}% 反轉確認門檻 {num(need, 2)}；若後續再破低，波段高／低點與尾段會隨之改變。")
            add("")
        add(f"- **波段**：{e['peak_date']} {num(e['peak_close'], 2)} → {e['trough_date']} {num(e['trough_close'], 2)}，跌幅 **{pct(e['decline_pct'])}**。")
        add(f"- **條件 A**：基準高點 {e['ref_peak_date_at_trough']}，大盤自基準高點 {pct(e['index_decline_vs_ref_pct'])}；"
            f"扣除 ETF 融資餘額基準高點 {yi(e['margin_ref_max_at_trough'])} 億元（{e['margin_ref_peak_date_at_trough']}）→ 低點 {yi(e['margin_trough_balance'])} 億元"
            f"（波段內最高為 {yi(e['margin_peak_balance'])} 億元，{e['margin_peak_date']}），"
            f"減幅 **{pct(e['margin_decline_pct'])}** → 融資減幅大於大盤跌幅，**成立**。")
        add(f"- **條件 B**：大盤融資維持率最低 **{pct(e['min_maintenance_ratio'], sign=False)}**（{e['min_ratio_date']}）< {C.MAINTENANCE_THRESHOLD:.0f}%，**成立**。")
        add(f"- **尾段**：{e['tail_start']} ～ {e['tail_end']}，{tail_inline}；基準日 {e['tail_base_date']} 收 {num(e['tail_base_close'], 2)}；"
            f"尾段大盤 **{pct(e['tail_return_pct'])}**。尾段內訊號日：**{e['tail_signal_dates'].replace(',', '、')}**（首個訊號日 {e['first_tail_signal_date']}）。")
        add(f"- **低點後追蹤**：低點後 {post_n} 個交易日（{post_d}）大盤 **{pct(idx_post)}**；至 {end_date} **{pct(idx_latest)}**。")
        add("")

        add(f"### {sec_no}.1 條件逐日檢查（E{eid} 全波段）")
        add("")
        if not sub.empty:
            rows = []
            for _, r in sub.iterrows():
                rows.append([
                    ("**" + r["date"] + "**") if _b(r["signal"]) else r["date"],
                    num(r["close"], 2), pct(r["index_decline_pct"]),
                    yi(r["margin_balance_exetf"]), pct(r["margin_decline_pct"]),
                    ("**" + pct(r["maintenance_ratio"], sign=False) + "**") if _b(r["signal"]) else pct(r["maintenance_ratio"], sign=False),
                    pct(r["official_keep_rate"], sign=False),
                    tick(r["condA"]), tick(r["condB"]), "✓" if _b(r["signal"]) else "✗",
                    "✓" if _b(r["is_tail"]) else "",
                ])
            add(md_table(["日期", "加權收盤", "指數自基準高點", "融資餘額(扣ETF,億)", "融資減幅", "大盤融資維持率",
                          "官方維持率(對照)", "條件A", "條件B", "訊號", "尾段"], rows))
        add("")

        # ── 類股 ──
        add(f"### {sec_no}.2 尾段逆勢類股")
        add("")
        q = sec_q[sec_q["episode_id"] == eid].copy() if sec_q is not None else pd.DataFrame()
        if q.empty:
            add("無類股入選。")
            add("")
        else:
            q["_rank"] = pd.to_numeric(q["rank"], errors="coerce")
            q = q.sort_values("_rank")
            n_rise = int((q["badge"] == "逆勢上漲").sum())
            n_res = int((q["badge"] == "抗跌").sum())
            add(f"大盤尾段 {pct(e['tail_return_pct'])}、波段 {pct(e['decline_pct'])}。"
                f"入選 **{len(q)} 類**：逆勢上漲 {n_rise} 類、抗跌 {n_res} 類。"
                f"（抗跌門檻：尾段報酬 > {pct(_f(e['tail_return_pct']) * C.RESILIENT_TAIL_LOSS_RATIO if _f(e['tail_return_pct']) is not None else None)}"
                f" 且 波段報酬 > {pct(e['decline_pct'])}）")
            add("")
            rows = []
            for _, r in q.iterrows():
                rows.append([
                    str(int(r["_rank"])), r["sector"], f"**{r['badge']}**",
                    pct(r["tail_return_pct"]), pp(r["rel_tail_pct"]),
                    pct(r["episode_return_pct"]), pp(r["rel_episode_pct"]),
                    pct(r["post_trough_return_pct"]), pct(r["to_latest_return_pct"]),
                ])
            add(md_table(["排名", "類股", "類型", "尾段報酬", "相對大盤(尾段,pp)", "波段報酬", "相對大盤(波段,pp)",
                          f"低點後{post_n}日", f"至 {_dates_cn(end_date)}"], rows))
            add("")

        # ── 龍頭股 ──
        add(f"### {sec_no}.3 龍頭指標股")
        add("")
        lead = leaders[leaders["episode_id"] == eid].copy() if leaders is not None else pd.DataFrame()
        if q.empty:
            add("無入選類股。")
            add("")
        elif lead.empty:
            add("入選類股無對應之上市公司個股清單。")
            add("")
        else:
            add(f"各入選類股取低點（{e['trough_date']}）市值前 {C.LEADERS_PER_SECTOR} 大個股；市值＝低點收盤 × 已發行普通股數。"
                f"★＝入選者中低點當日成交值最大；成交值名次＝在整個類股中的名次。")
            add("")
            rows = []
            last_sec = None
            for _, r in lead.sort_values(["sector_rank", "rank_in_sector"]).iterrows():
                sec_label = f"**{r['sector']}**" if r["sector"] != last_sec else ""
                last_sec = r["sector"]
                rows.append([
                    sec_label, str(int(r["rank_in_sector"])), f"{r['stock_id']} {r['stock_name']}",
                    num(r["market_cap_bn"]), num(r["close_trough"], 2), num(r["turnover_trough_100m"]),
                    str(int(r["turnover_rank_sector"])), r["top_turnover"] if str(r["top_turnover"]).strip() not in ("", "nan") else "",
                    pct(r["tail_return_pct"]), pct(r["episode_return_pct"]),
                    pct(r["post_trough_return_pct"]), pct(r["to_latest_return_pct"]),
                    r["leader_badge"] if str(r["leader_badge"]).strip() not in ("", "nan") else "落後",
                ])
            add(md_table(["類股", "排名", "代號 名稱", "市值(十億)", "低點收盤", "成交值(億)", "成交值名次", "★",
                          "尾段報酬", "波段報酬", f"低點後{post_n}日", f"至 {_dates_cn(end_date)}", "個股標籤"], rows))
            add("")
            add("> 個股標籤：**逆勢上漲**＝尾段報酬 > 0；**抗跌**＝尾段跌幅小於大盤尾段跌幅×"
                f"{C.RESILIENT_TAIL_LOSS_RATIO:g} 且 波段跌幅小於大盤；其餘為「落後」。")
            add("")
            miss = [s for s in q["sector"].tolist() if s not in set(lead["sector"])]
            if miss:
                add(f"> 註：類股 {'、'.join(miss)} 無對應上市公司個股清單（證交所產業別無對應代碼），故無龍頭股。")
                add("")

        # ── 全部類股排名（精簡版放在各段，完整版在附錄）──
        # （略；見附錄）

    # ══════════════════════════════════════════════════════════════
    # 附錄
    # ══════════════════════════════════════════════════════════════
    add("## 附錄 A：觸發波段全市場 33 類股排名")
    add("")
    if sec_all is None or sec_all.empty:
        add("無觸發波段。")
    else:
        for _, e in trig.iterrows():
            eid = str(int(e["episode_id"]))
            post_d, post_n = post_info(e["trough_date"])
            s = sec_all[sec_all["episode_id"] == eid].copy()
            if s.empty:
                continue
            s["_q"] = s["qualified"].map(_b)
            s["_rank"] = pd.to_numeric(s["rank"], errors="coerce").fillna(9999)
            s = s.sort_values(["_q", "_rank", "rel_tail_pct"], ascending=[False, True, False])
            add(f"**E{eid}（{e['peak_date']} → {e['trough_date']}；尾段 {e['tail_start']}～{e['tail_end']}，大盤尾段 {pct(e['tail_return_pct'])}）**")
            add("")
            rows = []
            for _, r in s.iterrows():
                rows.append([
                    str(int(r["_rank"])) if _b(r["qualified"]) else DASH,
                    r["sector"],
                    ("**" + r["badge"] + "**") if _b(r["qualified"]) else (r["badge"] if str(r["badge"]).strip() not in ("", "nan") else DASH),
                    pct(r["tail_return_pct"]), pp(r["rel_tail_pct"]),
                    pct(r["episode_return_pct"]), pp(r["rel_episode_pct"]),
                    pct(r["post_trough_return_pct"]), pct(r["to_latest_return_pct"]),
                    "✓" if _b(r["qualified"]) else "",
                ])
            add(md_table(["排名", "類股", "類型", "尾段報酬", "相對大盤(pp)", "波段報酬", "相對大盤(pp)",
                          f"低點後{post_n}日", f"至 {_dates_cn(end_date)}", "入選"], rows))
            add("")

    # ══════════════════════════════════════════════════════════════
    # 資料來源與注意事項
    # ══════════════════════════════════════════════════════════════
    add("## 附錄 B：資料來源與注意事項")
    add("")
    add(md_table(["資料", "來源", "最新日期", "用途／備註"], [
        ["加權指數日收盤", "Yahoo Finance Chart API（^TWII；不足時以證交所 MI_INDEX 補齊）", end_date, "大盤走勢、zigzag 波段、條件 A 的大盤跌幅"],
        ["大盤融資維持率、融資餘額（扣除 ETF）", "玩股網「扣除ETF資券進出行情」歷史資料（直連受阻時經代理備援）", margin_latest_date,
         f"條件 B 與條件 A 的融資餘額；配合 ETF 除息／申贖，平台以扣除 ETF 計算" + (f"；{end_date} 當日尚未更新" if margin_latest_date != end_date else "")],
        ["全市場融資餘額（含 ETF）", "FinMind TaiwanStockTotalMarginPurchaseShortSale", end_date, "僅作對照（第 3 節「對照：含ETF融資減幅」），不參與判定"],
        ["官方全市場擔保維持率", "證交所「臺股儀表板」BFIJ3U_TREND（上市）", end_date,
         f"僅作對照：測試區間最低 {pct(off_min, sign=False)}（{off_min_date}），整段未低於 140%"],
        ["33 個上市類股指數", "證交所 MI_INDEX（type=IND，排除 4 個綜合類指數）", end_date, "類股篩選（尾段報酬、波段報酬）"],
        ["個股收盤價、成交值", "證交所 MI_INDEX（type=ALL）", end_date, "龍頭股報酬與成交值"],
        ["上市公司產業別、已發行股數", "證交所 OpenAPI t187ap03_L", DASH, "個股對應類股、市值計算（最新股本快照）"],
    ]))
    add("")
    add("**注意事項**")
    add("")
    add(f"1. **事後驗證**：尾段（{tail_inline}）與類股／龍頭判定皆以已出現的低點為準；實務上訊號是在尾段內逐日出現"
        "（見各波段「條件逐日檢查」），但「這裡是尾段」需待低點確立後才能確認。低點暫定的波段（尚未反轉達 zigzag 確認幅度）若後續再破低，結果會改變。")
    add("2. **維持率口徑**：條件 B 使用所選定的玩股網「扣除 ETF」大盤融資維持率；證交所官方全市場擔保維持率因含 ETF 且計算方式不同，數字明顯較高"
        f"（同期最低 {pct(off_min, sign=False)}），兩者不可混用。")
    add("3. **條件 A 基準**："
        + (f"採「本波高點」（當日往前 {C.CYCLE_LOOKBACK_DAYS} 個交易日內最高收盤）起算，同一波跌勢中的反彈段仍共用本波高點與融資高點；"
           "若改以各波段自身高點起算（`--reference episode`），反彈後再破底的波段會因融資減幅未超過自身波段跌幅而不觸發，結果可能不同。"
           if C.REFERENCE_MODE == "cycle" else
           "採各下跌波段自身高點起算；若改以本波高點起算（`--reference cycle`），反彈後再破底的波段可能改列為觸發，結果可能不同。"))
    add("4. **市值快照**：龍頭股市值以低點當日收盤 × 證交所 OpenAPI 最新「已發行普通股數」計算，非低點當日之歷史股數；"
        "上市未滿或當日無成交／停牌個股（收盤價缺漏）不納入市值排名。")
    add("5. **類股對應**：個股依證交所「產業別代碼」對應 33 類股指數；樣本期間「化學生技醫療」類指數無對應產業別代碼 07 之上市公司，故無龍頭股清單。")
    add("6. **龍頭股≠強勢股**：龍頭指標股是各入選類股的市值前 3 大，表內同時標示其尾段／波段報酬與標籤，供判斷類股強度是否由龍頭帶動。")
    if margin_latest_date != end_date:
        add(f"7. **資料缺漏**：{end_date} 玩股網尚未更新融資餘額與維持率（最新至 {margin_latest_date}），當日條件無法判定；全市場融資餘額（FinMind）及指數則已更新至 {end_date}。")
    else:
        add(f"7. **資料更新**：融資餘額與維持率已更新至 {end_date}。")
    add("")
    add("**輸出檔案**（`output/`）")
    add("")
    add("- `report.md`：本報告")
    add("- `episodes.csv`、`episode_daily.csv`：下跌波段彙總與逐日明細（含各條件、訊號、尾段標記）")
    add("- `daily_metrics.csv`：測試區間逐日指標")
    add("- `sectors_all.csv`、`sectors_qualified.csv`：觸發波段全市場 33 類股與入選類股")
    add("- `leaders.csv`：入選類股之龍頭指標股")
    add("")

    report = "\n".join(L) + "\n"
    out = os.path.join(OUT_DIR, "report.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"[report] 已產生 {out}（{len(report):,} 字元）")
    return out


if __name__ == "__main__":
    main()
