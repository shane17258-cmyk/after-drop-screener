# -*- coding: utf-8 -*-
"""
步驟 2：計算大盤「融資餘額減幅 vs 指數跌幅」與融資維持率條件，
以 zigzag 切出下跌波段，判定每個波段的「尾段」是否觸發訊號。

輸出（output/）：
  episodes.csv      各下跌波段彙總（含是否觸發、訊號日、尾段區間）
  episode_daily.csv 各下跌波段逐日明細（含尾段標記、條件 A/B、訊號）
  daily_metrics.csv 分析區間逐日指標（含所屬波段與尾段標記）
"""
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

import config as C
import fetch_data as F

BASE_DIR = F.BASE_DIR
DATA_DIR = F.DATA_DIR
OUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUT_DIR, exist_ok=True)

EPS = 1e-9


def analysis_end():
    return C.ANALYSIS_END or datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


# ──────────────────────────────────────────────────────────────────
# 資料合併
# ──────────────────────────────────────────────────────────────────
def load_daily():
    """合併 TWII 收盤、玩股網(扣除ETF)融資餘額/維持率、全市場融資餘額、官方維持率。"""
    twii = pd.read_csv(os.path.join(DATA_DIR, "twii_daily.csv"))
    mg = pd.read_csv(os.path.join(DATA_DIR, "margin_exetf.csv"))
    mgt_path = os.path.join(DATA_DIR, "margin_total.csv")
    mgt = (pd.read_csv(mgt_path) if os.path.exists(mgt_path)
           else pd.DataFrame(columns=["date", "margin_balance_total"]))
    off_path = os.path.join(DATA_DIR, "official_keeprate.csv")
    off = (pd.read_csv(off_path) if os.path.exists(off_path)
           else pd.DataFrame(columns=["date", "official_keep_rate"]))

    df = twii.merge(mg, on="date", how="left")
    df = df.merge(mgt, on="date", how="left")
    df = df.merge(off[["date", "official_keep_rate"]], on="date", how="left")
    return df.sort_values("date").reset_index(drop=True)


# ──────────────────────────────────────────────────────────────────
# Zigzag 波段切分
# ──────────────────────────────────────────────────────────────────
def zigzag_pivots(dates, prices, threshold_pct):
    """收盤價 zigzag：自極值反轉 >= threshold_pct% 才確認轉折。

    回傳 list of {date, idx, price, type: 'H'/'L', confirmed}
    最後一個尚未反轉的極值 confirmed=False（低點暫定）。
    """
    th = threshold_pct / 100.0
    pivots = []
    direction = 1                      # 先往找高點
    ext, ext_i = float(prices[0]), 0
    for i in range(1, len(prices)):
        p = float(prices[i])
        if direction == 1:
            if p > ext:
                ext, ext_i = p, i
            elif p <= ext * (1 - th) + EPS:
                pivots.append({"date": dates[ext_i], "idx": ext_i, "price": ext,
                               "type": "H", "confirmed": True})
                direction, ext, ext_i = -1, p, i
        else:
            if p < ext:
                ext, ext_i = p, i
            elif p >= ext * (1 + th) - EPS:
                pivots.append({"date": dates[ext_i], "idx": ext_i, "price": ext,
                               "type": "L", "confirmed": True})
                direction, ext, ext_i = 1, p, i
    pivots.append({"date": dates[ext_i], "idx": ext_i, "price": ext,
                   "type": "H" if direction == 1 else "L", "confirmed": False})
    return pivots


# ──────────────────────────────────────────────────────────────────
# 條件 A 的比較基準
# ──────────────────────────────────────────────────────────────────
def _reference_cycle(d, lookback):
    """本波高點模式：每日往前 lookback 個交易日內最高收盤日為基準高點，
    融資基準 = 基準高點日起至當日的最高融資餘額。"""
    n = len(d)
    close = d["close"].to_numpy(float)
    bal = d["margin_balance_exetf"].to_numpy(float)
    ref_idx = np.full(n, -1, dtype=int)
    idx_dec = np.full(n, np.nan)
    ref_bal = np.full(n, np.nan)
    bal_dec = np.full(n, np.nan)
    for i in range(n):
        lo = max(0, i - lookback + 1)
        j = lo + int(np.argmax(close[lo:i + 1]))      # 視窗內最早的最高點
        ref_idx[i] = j
        idx_dec[i] = (close[i] / close[j] - 1) * 100
        if np.isfinite(bal[i]):
            seg = bal[j:i + 1]
            if np.isfinite(seg).any():
                ref_bal[i] = np.nanmax(seg)
                bal_dec[i] = (bal[i] / ref_bal[i] - 1) * 100
    return ref_idx, idx_dec, ref_bal, bal_dec


def _reference_episode(d, raw_episodes):
    """波段模式：各下跌波段自 zigzag 高點起算，融資基準 = 波段內最高融資餘額。"""
    n = len(d)
    close = d["close"].to_numpy(float)
    bal = d["margin_balance_exetf"].to_numpy(float)
    ref_idx = np.full(n, -1, dtype=int)
    idx_dec = np.full(n, np.nan)
    ref_bal = np.full(n, np.nan)
    bal_dec = np.full(n, np.nan)
    for r in raw_episodes:
        pi, ti = r["peak_idx"], r["trough_idx"]
        for i in range(pi, ti + 1):
            ref_idx[i] = pi
            idx_dec[i] = (close[i] / close[pi] - 1) * 100
            if np.isfinite(bal[i]):
                seg = bal[pi:i + 1]
                if np.isfinite(seg).any():
                    ref_bal[i] = np.nanmax(seg)
                    bal_dec[i] = (bal[i] / ref_bal[i] - 1) * 100
    return ref_idx, idx_dec, ref_bal, bal_dec


# ──────────────────────────────────────────────────────────────────
# 波段 + 條件 + 尾段
# ──────────────────────────────────────────────────────────────────
def build_episodes(daily, start_date, end_date):
    """回傳 (enriched_daily, pivots, episodes)。

    enriched_daily 欄位：ref_peak_date, index_decline_pct, margin_ref_max,
      margin_decline_pct, condA, condB, signal
    """
    d = daily[daily["date"] <= end_date].reset_index(drop=True).copy()
    pivots = zigzag_pivots(d["date"].tolist(), d["close"].tolist(), C.ZIGZAG_PCT)

    # 1) 以 zigzag 相鄰 H→L 找出下跌波段
    raw = []
    for k in range(1, len(pivots)):
        hi, lo = pivots[k - 1], pivots[k]
        if hi["type"] != "H" or lo["type"] != "L" or lo["idx"] <= hi["idx"]:
            continue
        decline = (lo["price"] / hi["price"] - 1) * 100
        if decline > -C.MIN_DECLINE_PCT + EPS:
            continue
        if lo["date"] < start_date or hi["date"] > end_date:
            continue
        raw.append({"peak_idx": hi["idx"], "peak_date": hi["date"], "peak_close": hi["price"],
                    "trough_idx": lo["idx"], "trough_date": lo["date"], "trough_close": lo["price"],
                    "confirmed": bool(lo["confirmed"]), "decline_pct": decline})

    # 2) 條件 A 的比較基準（每日）
    if C.REFERENCE_MODE == "cycle":
        ref_idx, idx_dec, ref_bal, bal_dec = _reference_cycle(d, C.CYCLE_LOOKBACK_DAYS)
    else:
        ref_idx, idx_dec, ref_bal, bal_dec = _reference_episode(d, raw)
    d["ref_peak_date"] = [d.at[j, "date"] if j >= 0 else "" for j in ref_idx]
    d["index_decline_pct"] = idx_dec
    d["margin_ref_max"] = ref_bal
    d["margin_decline_pct"] = bal_dec
    d["condA"] = d["margin_decline_pct"] < d["index_decline_pct"]     # 皆為負值：融資減幅 > 指數跌幅
    d["condB"] = d["maintenance_ratio"] < C.MAINTENANCE_THRESHOLD
    d["signal"] = d["condA"] & d["condB"]

    # 對照用：全市場融資餘額（含 ETF）自同一基準高點起算的減幅（不參與訊號判定）
    total = d["margin_balance_total"].to_numpy(float)
    tot_ref = np.full(len(d), np.nan)
    tot_dec = np.full(len(d), np.nan)
    for i, j in enumerate(ref_idx):
        if j >= 0 and np.isfinite(total[i]):
            seg = total[j:i + 1]
            if np.isfinite(seg).any():
                tot_ref[i] = np.nanmax(seg)
                tot_dec[i] = (total[i] / tot_ref[i] - 1) * 100
    d["margin_total_ref_max"] = tot_ref
    d["margin_total_decline_pct"] = tot_dec

    # 3) 逐一彙總波段
    episodes = []
    for ep_i, r in enumerate(raw, 1):
        pi, ti = r["peak_idx"], r["trough_idx"]
        sl = d.iloc[pi:ti + 1].copy().reset_index(drop=True)
        if C.TAIL_INCLUDE_TROUGH:
            tail_end_pos, tl = len(sl), max(0, len(sl) - C.TAIL_DAYS)
        else:
            tail_end_pos, tl = len(sl) - 1, max(0, len(sl) - 1 - C.TAIL_DAYS)
        sl["is_tail"] = False
        if tail_end_pos > tl:
            sl.loc[tl:tail_end_pos - 1, "is_tail"] = True
        tail = sl[sl["is_tail"]].reset_index(drop=True)

        base_date = sl.at[tl - 1, "date"] if tl > 0 else None
        base_close = float(sl.at[tl - 1, "close"]) if tl > 0 else np.nan
        tail_ret = ((r["trough_close"] / base_close - 1) * 100) if base_date else np.nan

        sig = sl[sl["signal"]]
        tail_sig = tail[tail["signal"]]
        has_mr = sl["maintenance_ratio"].notna().any()
        mr_min_row = sl.loc[sl["maintenance_ratio"].idxmin()] if has_mr else None
        bal = sl["margin_balance_exetf"]
        if bal.notna().any():
            mp = int(np.nanargmax(bal.to_numpy()))
            margin_peak_date, margin_peak_balance = sl.at[mp, "date"], float(bal.iloc[mp])
        else:
            margin_peak_date, margin_peak_balance = None, np.nan
        j_ref = int(ref_idx[ti])
        margin_ref_peak_date = None
        if j_ref >= 0:
            seg_bal = d["margin_balance_exetf"].iloc[j_ref:ti + 1].astype(float)
            if seg_bal.notna().any():
                margin_ref_peak_date = d.at[j_ref + int(np.nanargmax(seg_bal.to_numpy())), "date"]
        last = sl.iloc[-1]

        ep = {
            "episode_id": ep_i,
            "peak_date": r["peak_date"], "peak_close": r["peak_close"],
            "trough_date": r["trough_date"], "trough_close": r["trough_close"],
            "trough_confirmed": r["confirmed"],
            "decline_pct": r["decline_pct"],                        # 波段高點→低點
            # 條件 A 基準（cycle 模式 = 本波高點；episode 模式 = 波段高點）
            "ref_peak_date_at_trough": last["ref_peak_date"],
            "index_decline_vs_ref_pct": float(last["index_decline_pct"]),
            "margin_peak_date": margin_peak_date,
            "margin_peak_balance": margin_peak_balance,
            "margin_ref_peak_date_at_trough": margin_ref_peak_date,
            "margin_trough_balance": float(last["margin_balance_exetf"]),
            "margin_ref_max_at_trough": float(last["margin_ref_max"]),
            "margin_decline_pct": float(last["margin_decline_pct"]),
            "margin_total_decline_pct": float(last["margin_total_decline_pct"]),
            "condA_at_trough": bool(last["condA"]),
            "condB_at_trough": bool(last["condB"]),
            # 維持率
            "min_maintenance_ratio": float(mr_min_row["maintenance_ratio"]) if has_mr else np.nan,
            "min_ratio_date": mr_min_row["date"] if has_mr else None,
            "official_min_keep_rate": float(sl["official_keep_rate"].min()) if sl["official_keep_rate"].notna().any() else np.nan,
            # 尾段
            "tail_start": tail.at[0, "date"], "tail_end": tail.at[len(tail) - 1, "date"],
            "tail_days": len(tail), "tail_base_date": base_date, "tail_base_close": base_close,
            "tail_return_pct": tail_ret,
            "tail_condA_any": bool(tail["condA"].any()), "tail_condB_any": bool(tail["condB"].any()),
            # 訊號
            "signal_dates": sig["date"].tolist(),
            "first_signal_date": sig["date"].iloc[0] if len(sig) else None,
            "tail_signal_dates": tail_sig["date"].tolist(),
            "first_tail_signal_date": tail_sig["date"].iloc[0] if len(tail_sig) else None,
            "n_tail_signals": int(len(tail_sig)),
            "any_signal_in_episode": bool(len(sig) > 0),
            "triggered": bool(len(tail_sig) > 0),
            "daily_slice": sl, "tail_slice": tail,
        }
        episodes.append(ep)
    return d, pivots, episodes


# ──────────────────────────────────────────────────────────────────
def daily_metrics_table(d, episodes, start_date, end_date):
    cols = ["date", "close", "margin_balance_exetf", "maintenance_ratio",
            "margin_balance_total", "official_keep_rate", "ref_peak_date",
            "index_decline_pct", "margin_ref_max", "margin_decline_pct",
            "margin_total_decline_pct", "condA", "condB", "signal"]
    dm = d[(d["date"] >= start_date) & (d["date"] <= end_date)][cols].copy()
    dm = dm.rename(columns={"close": "index_close"})
    dm["episode_id"] = ""
    dm["episode_trough_date"] = ""
    dm["is_tail"] = False
    for ep in episodes:
        m = (dm["date"] >= ep["peak_date"]) & (dm["date"] <= ep["trough_date"])
        dm.loc[m, "episode_id"] = str(ep["episode_id"])
        dm.loc[m, "episode_trough_date"] = ep["trough_date"]
        t = (dm["date"] >= ep["tail_start"]) & (dm["date"] <= ep["tail_end"])
        dm.loc[t, "is_tail"] = True
    return dm.reset_index(drop=True)


def main():
    end = analysis_end()
    daily = load_daily()
    d, pivots, episodes = build_episodes(daily, C.ANALYSIS_START, end)

    daily.to_csv(os.path.join(DATA_DIR, "daily_merged.csv"), index=False, encoding="utf-8-sig")

    # 波段彙總
    eps_out = []
    for ep in episodes:
        e = {k: v for k, v in ep.items() if k not in ("daily_slice", "tail_slice")}
        e["signal_dates"] = ",".join(e["signal_dates"])
        e["tail_signal_dates"] = ",".join(e["tail_signal_dates"])
        eps_out.append(e)
    eps_df = pd.DataFrame(eps_out)
    eps_df.to_csv(os.path.join(OUT_DIR, "episodes.csv"), index=False, encoding="utf-8-sig")

    # 波段逐日明細
    sl_cols = ["date", "close", "ref_peak_date", "index_decline_pct", "margin_balance_exetf",
               "margin_ref_max", "margin_decline_pct", "margin_balance_total",
               "margin_total_decline_pct", "maintenance_ratio", "official_keep_rate",
               "condA", "condB", "signal", "is_tail"]
    slices = []
    for ep in episodes:
        s = ep["daily_slice"][sl_cols].copy()
        s.insert(0, "episode_id", ep["episode_id"])
        slices.append(s)
    if slices:
        pd.concat(slices, ignore_index=True).to_csv(
            os.path.join(OUT_DIR, "episode_daily.csv"), index=False, encoding="utf-8-sig")

    # 分析區間逐日指標
    dm = daily_metrics_table(d, episodes, C.ANALYSIS_START, end)
    dm.to_csv(os.path.join(OUT_DIR, "daily_metrics.csv"), index=False, encoding="utf-8-sig")

    # zigzag 轉折點（供網頁走勢圖標記）
    pd.DataFrame([{"date": p["date"], "type": p["type"], "price": p["price"], "confirmed": p["confirmed"]}
                  for p in pivots]).to_csv(os.path.join(OUT_DIR, "pivots.csv"), index=False, encoding="utf-8-sig")

    # 主控台摘要
    tail_lbl = f"低點前 {C.TAIL_DAYS} 日" + ("，含低點" if C.TAIL_INCLUDE_TROUGH else "，不含低點")
    print(f"[analyze] 基準模式={C.REFERENCE_MODE}"
          f"{f'（回看 {C.CYCLE_LOOKBACK_DAYS} 日）' if C.REFERENCE_MODE == 'cycle' else ''}"
          f"、zigzag={C.ZIGZAG_PCT}%、維持率<{C.MAINTENANCE_THRESHOLD}%、尾段={tail_lbl}")
    print("[analyze] zigzag 轉折點：")
    for p in pivots:
        print(f"    {p['type']} {p['date']}  {p['price']:.2f}  {'確認' if p['confirmed'] else '暫定（未反轉）'}")
    print(f"[analyze] 分析區間 {C.ANALYSIS_START} ~ {end} 的下跌波段：")
    for ep in episodes:
        print(f"    E{ep['episode_id']} {ep['peak_date']} {ep['peak_close']:.0f} -> {ep['trough_date']} {ep['trough_close']:.0f}"
              f" ({ep['decline_pct']:.2f}%) | 基準高點 {ep['ref_peak_date_at_trough']} 指數 {ep['index_decline_vs_ref_pct']:.2f}%"
              f" | 融資(扣ETF) {ep['margin_decline_pct']:.2f}% | MR最低 {ep['min_maintenance_ratio']:.2f}%({ep['min_ratio_date']})"
              f" | 尾段 {ep['tail_start']}~{ep['tail_end']} | 訊號 {ep['signal_dates'] or '無'}"
              f" | 尾段訊號 {ep['tail_signal_dates'] or '無'} | 觸發={ep['triggered']}"
              f"{'' if ep['trough_confirmed'] else ' | 低點暫定'}")
    return daily, episodes


if __name__ == "__main__":
    main()
