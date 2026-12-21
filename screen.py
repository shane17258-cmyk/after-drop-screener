# -*- coding: utf-8 -*-
"""
步驟 3：依「尾段觸發」的下跌波段，篩選逆勢抗跌 / 逆勢上漲的類股，並找出龍頭指標股。

類股判定（以波段低點收盤為準，事後驗證）：
  ‧ 尾段報酬 = 低點收盤 / 尾段前一日收盤 - 1（尾段 = 低點前 TAIL_DAYS 個交易日，含低點）
  ‧ 波段報酬 = 低點收盤 / 波段高點收盤 - 1
  ‧ 逆勢上漲 = 尾段報酬 > 0
  ‧ 抗跌     = 尾段報酬 > 大盤尾段報酬 × RESILIENT_TAIL_LOSS_RATIO
               且 波段報酬 > 大盤波段報酬（整段跌幅小於大盤）

龍頭指標股：
  ‧ 入選類股中，以「低點當日收盤 × 已發行普通股數」市值取前 LEADERS_PER_SECTOR 大；
  ‧ ★ = 入選者中低點當日成交值最大；turnover_rank_sector = 該股在整個類股當日成交值名次。

輸出（output/）：
  sectors_all.csv       觸發波段 × 全部 33 類股（含未入選，依相對強弱排序）
  sectors_qualified.csv 觸發波段 × 入選類股
  leaders.csv           入選類股的龍頭指標股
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

SECTOR_COLS = ["episode_id", "rank", "sector", "badge", "qualified",
               "tail_return_pct", "rel_tail_pct", "episode_return_pct", "rel_episode_pct",
               "post_trough_return_pct", "to_latest_return_pct"]


def _sector_matrix():
    df = pd.read_csv(os.path.join(DATA_DIR, "sector_index.csv"))
    return df.pivot_table(index="date", columns="sector", values="close", aggfunc="last").sort_index()


def _post_trough_date(dates, trough_date, n):
    """低點後第 n 個交易日（資料不足則取最後一日）；回傳 (日期, 實際交易日數)。"""
    if trough_date not in dates:
        return None, 0
    i = dates.index(trough_date)
    j = min(len(dates) - 1, i + n)
    return (dates[j] if j > i else None), j - i


def classify(tail_ret, idx_tail, ep_ret, idx_ep):
    """類股 / 個股標籤：逆勢上漲 / 抗跌 / 落後（未入選）。"""
    if pd.isna(tail_ret) or pd.isna(idx_tail):
        return ""
    if tail_ret > 0:
        return "逆勢上漲"
    if tail_ret > idx_tail * C.RESILIENT_TAIL_LOSS_RATIO and pd.notna(ep_ret) and ep_ret > idx_ep:
        return "抗跌"
    return ""


def _passes_filter(tail_ret_pct):
    if C.MIN_ABS_TAIL_RETURN is not None and not (tail_ret_pct >= C.MIN_ABS_TAIL_RETURN):
        return False
    return True


# ──────────────────────────────────────────────────────────────────
def screen_episode(ep, daily, mat):
    dates = daily["date"].tolist()
    close = daily.set_index("date")["close"]
    peak_d, trough_d, base_d = ep["peak_date"], ep["trough_date"], ep["tail_base_date"]
    latest_d = dates[-1]
    post_d, post_days = _post_trough_date(dates, trough_d, C.POST_TROUGH_DAYS)

    idx_ep = (close[trough_d] / close[peak_d] - 1) * 100
    idx_tail = (close[trough_d] / close[base_d] - 1) * 100 if base_d else np.nan
    idx_post = (close[post_d] / close[trough_d] - 1) * 100 if post_d else np.nan
    idx_latest = (close[latest_d] / close[trough_d] - 1) * 100

    rows = []
    for s in mat.columns:
        col = mat[s].dropna()
        if trough_d not in col.index or peak_d not in col.index:
            continue
        ep_ret = (col[trough_d] / col[peak_d] - 1) * 100
        tail_ret = (col[trough_d] / col[base_d] - 1) * 100 if (base_d and base_d in col.index) else np.nan
        post_ret = (col[post_d] / col[trough_d] - 1) * 100 if (post_d and post_d in col.index) else np.nan
        latest_ret = (col[latest_d] / col[trough_d] - 1) * 100 if latest_d in col.index else np.nan
        badge = classify(tail_ret, idx_tail, ep_ret, idx_ep)
        qualified = (badge != "") and _passes_filter(tail_ret)
        rows.append({
            "episode_id": ep["episode_id"], "sector": s, "badge": badge, "qualified": qualified,
            "tail_return_pct": tail_ret,
            "rel_tail_pct": tail_ret - idx_tail if pd.notna(tail_ret) else np.nan,
            "episode_return_pct": ep_ret, "rel_episode_pct": ep_ret - idx_ep,
            "post_trough_return_pct": post_ret, "to_latest_return_pct": latest_ret,
        })
    sdf = pd.DataFrame(rows).sort_values(["qualified", "rel_tail_pct", "tail_return_pct"],
                                         ascending=[False, False, False]).reset_index(drop=True)
    sdf.insert(1, "rank", "")
    qmask = sdf["qualified"]
    sdf.loc[qmask, "rank"] = [str(i) for i in range(1, int(qmask.sum()) + 1)]
    sdf = sdf[SECTOR_COLS]

    info = {
        "episode_id": ep["episode_id"],
        "peak_date": peak_d, "trough_date": trough_d, "trough_confirmed": ep["trough_confirmed"],
        "tail_base_date": base_d, "tail_start": ep["tail_start"], "tail_end": ep["tail_end"],
        "post_trough_date": post_d, "post_days_actual": post_days, "latest_date": latest_d,
        "index_episode_pct": idx_ep, "index_tail_pct": idx_tail,
        "index_post_pct": idx_post if pd.notna(idx_post) else np.nan,
        "index_latest_pct": idx_latest,
        "n_sectors": int(len(sdf)), "n_qualified": int(qmask.sum()),
        "n_rising": int((sdf["badge"] == "逆勢上漲").sum()),
        "n_resilient": int((sdf["badge"] == "抗跌").sum()),
        "qualified_sectors": sdf.loc[qmask, "sector"].tolist(),
    }
    return sdf, info


# ──────────────────────────────────────────────────────────────────
# 龍頭指標股
# ──────────────────────────────────────────────────────────────────
def pick_leaders(ep, info, sectors, master):
    """對每個入選類股，取低點當日市值前 N 大個股，並計算各期間報酬。"""
    trough_d, base_d, peak_d = ep["trough_date"], ep["tail_base_date"], ep["peak_date"]
    post_d, latest_d = info["post_trough_date"], info["latest_date"]
    need_dates = sorted({d for d in [peak_d, base_d, trough_d, post_d, latest_d] if d})
    stock_ids = master["stock_id"].tolist()
    quotes = {}
    for d in need_dates:
        q = F.fetch_stock_quotes(d, stock_ids=stock_ids).drop_duplicates("stock_id").set_index("stock_id")
        quotes[d] = q

    q_tr = quotes[trough_d]
    rows = []
    for sec_rank, sec in enumerate(sectors, 1):
        cand = master[master["sector"] == sec].copy()
        cand["close_trough"] = cand["stock_id"].map(q_tr["close"])
        cand["turnover_trough"] = cand["stock_id"].map(q_tr["turnover"])
        cand = cand[cand["close_trough"].notna() & (cand["close_trough"] > 0)].copy()
        if cand.empty:
            continue
        cand["market_cap_twd"] = cand["close_trough"] * cand["shares"]
        sort_col = "turnover_trough" if C.LEADER_SORT == "turnover" else "market_cap_twd"
        cand = cand.sort_values([sort_col, "stock_id"], ascending=[False, True]).reset_index(drop=True)
        cand["turnover_rank_sector"] = (cand["turnover_trough"].fillna(0)
                                        .rank(ascending=False, method="min").astype(int))
        top = cand.head(C.LEADERS_PER_SECTOR).copy()

        tv = top["turnover_trough"].fillna(0)
        top["top_turnover"] = ""
        if tv.max() > 0:
            top.loc[tv[tv == tv.max()].index[0], "top_turnover"] = "★"

        for i, st in top.iterrows():
            sid = st["stock_id"]

            def px(d):
                q = quotes.get(d)
                if q is None or sid not in q.index:
                    return np.nan
                v = q.at[sid, "close"]
                return float(v) if pd.notna(v) else np.nan

            p_tr, p_base, p_peak, p_post, p_latest = (px(trough_d), px(base_d), px(peak_d),
                                                      px(post_d), px(latest_d))
            tail_ret = (p_tr / p_base - 1) * 100 if pd.notna(p_base) and p_base else np.nan
            ep_ret = (p_tr / p_peak - 1) * 100 if pd.notna(p_peak) and p_peak else np.nan
            rows.append({
                "episode_id": ep["episode_id"], "sector": sec, "sector_rank": sec_rank,
                "rank_in_sector": i + 1, "stock_id": sid, "stock_name": st["stock_name"],
                "market_cap_bn": round(st["market_cap_twd"] / 1e9, 1),
                "close_trough": p_tr,
                "turnover_trough_100m": round(st["turnover_trough"] / 1e8, 1) if pd.notna(st["turnover_trough"]) else np.nan,
                "turnover_rank_sector": int(st["turnover_rank_sector"]),
                "top_turnover": st["top_turnover"],
                "tail_return_pct": tail_ret, "episode_return_pct": ep_ret,
                "post_trough_return_pct": (p_post / p_tr - 1) * 100 if pd.notna(p_post) and p_tr else np.nan,
                "to_latest_return_pct": (p_latest / p_tr - 1) * 100 if pd.notna(p_latest) and p_tr else np.nan,
                "leader_badge": classify(tail_ret, info["index_tail_pct"], ep_ret, info["index_episode_pct"]),
                "latest_date": latest_d,
            })
    return pd.DataFrame(rows)


def main():
    import analyze as A
    end = A.analysis_end()
    daily = A.load_daily()
    daily = daily[daily["date"] <= end].reset_index(drop=True)
    d, _, episodes = A.build_episodes(daily, C.ANALYSIS_START, end)
    mat = _sector_matrix()
    master = pd.read_csv(os.path.join(DATA_DIR, "stock_master.csv"), dtype={"stock_id": str, "industry_code": str})

    results = {}
    all_sec, all_lead = [], []
    for ep in episodes:
        if not ep["triggered"]:
            continue
        sdf, info = screen_episode(ep, daily, mat)
        lead = pick_leaders(ep, info, info["qualified_sectors"], master)
        results[ep["episode_id"]] = {"sector_df": sdf, "info": info, "leaders": lead}
        all_sec.append(sdf)
        if not lead.empty:
            all_lead.append(lead)

        print(f"\n[screen] === E{ep['episode_id']} {info['peak_date']}({ep['peak_close']:.0f}) -> "
              f"{info['trough_date']}({ep['trough_close']:.0f}) "
              f"{'[低點暫定]' if not info['trough_confirmed'] else ''} ===")
        print(f"    大盤：波段 {info['index_episode_pct']:+.2f}% | 尾段 {info['tail_start']}~{info['tail_end']} "
              f"{info['index_tail_pct']:+.2f}%（基準 {info['tail_base_date']}）"
              f" | 低點後 {info['post_days_actual']} 日 {info['index_post_pct']:+.2f}%"
              f" | 至 {info['latest_date']} {info['index_latest_pct']:+.2f}%")
        q = sdf[sdf["qualified"]]
        print(f"    33 類股中入選 {info['n_qualified']} 類：逆勢上漲 {info['n_rising']}、抗跌 {info['n_resilient']}")
        if not q.empty:
            print(q.to_string(index=False))
        if lead.empty:
            print("    龍頭股：（無）")
        else:
            print("    龍頭指標股（市值前 %d 大，★=入選者中低點成交值最大）：" % C.LEADERS_PER_SECTOR)
            print(lead[["sector", "rank_in_sector", "stock_id", "stock_name", "market_cap_bn",
                        "close_trough", "turnover_trough_100m", "top_turnover",
                        "tail_return_pct", "episode_return_pct", "post_trough_return_pct",
                        "to_latest_return_pct", "leader_badge"]].round(2).to_string(index=False))

    sec_all = pd.concat(all_sec, ignore_index=True) if all_sec else pd.DataFrame(columns=SECTOR_COLS)
    sec_all.to_csv(os.path.join(OUT_DIR, "sectors_all.csv"), index=False, encoding="utf-8-sig")
    sec_all[sec_all["qualified"]].to_csv(os.path.join(OUT_DIR, "sectors_qualified.csv"), index=False, encoding="utf-8-sig")
    lead_all = pd.concat(all_lead, ignore_index=True) if all_lead else pd.DataFrame()
    lead_all.to_csv(os.path.join(OUT_DIR, "leaders.csv"), index=False, encoding="utf-8-sig")
    if not results:
        print("\n[screen] 分析區間內沒有任何下跌波段在尾段觸發（條件 A 且 條件 B）。")
    return results


if __name__ == "__main__":
    main()
