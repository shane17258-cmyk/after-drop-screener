# -*- coding: utf-8 -*-
"""
步驟 5：讀取 output/ 下的 CSV，產生單一檔案互動網頁 output/index.html。

- 無外部 CDN 相依：CSS / JS 由 web/style.css、web/app.js 內嵌，資料以 JSON 內嵌。
- 可直接雙擊 output/index.html 開啟，或放到任何靜態伺服器。
- 只重讀既有輸出，不重新抓資料或計算；可獨立執行（python webpage.py）。
"""
import html
import json
import math
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

import config as C
import fetch_data as F

BASE_DIR = F.BASE_DIR
OUT_DIR = os.path.join(BASE_DIR, "output")
WEB_DIR = os.path.join(BASE_DIR, "web")
DASH = "—"


# ──────────────────────────────────────────────────────────────────
# 基本工具
# ──────────────────────────────────────────────────────────────────
def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def _b(v):
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    return str(v).strip().lower() in ("true", "1", "yes")


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(v) or math.isinf(v)) else v


def _sn(v):
    """排序用的數值字串（JSON / data-sort）。"""
    x = _f(v)
    return "" if x is None else f"{x:.6f}"


def _s(v):
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def md_(d):
    """'2026-11-20' -> '11/20'。"""
    s = _s(d)
    return f"{s[5:7]}/{s[8:10]}" if len(s) >= 10 else DASH


def _pct_txt(v, digits=2, sign=True):
    x = _f(v)
    if x is None:
        return DASH
    return f"{x:+.{digits}f}%" if sign else f"{x:.{digits}f}%"


def _ratio_txt(v, digits=2):
    x = _f(v)
    return DASH if x is None else f"{x:.{digits}f}%"


def _pct_span(v, digits=2, sign=True):
    x = _f(v)
    if x is None:
        return f'<span class="muted">{DASH}</span>'
    cls = "pos" if x > 0 else ("neg" if x < 0 else "flat")
    return f'<span class="{cls}">{_pct_txt(x, digits, sign)}</span>'


def _pp_span(v, digits=2):
    x = _f(v)
    if x is None:
        return f'<span class="muted">{DASH}</span>'
    cls = "pos" if x > 0 else ("neg" if x < 0 else "flat")
    s = f"{x:+.{digits}f}" if x != 0 else f"{0:.{digits}f}"
    return f'<span class="{cls}">{s}</span>'


def _num(v, digits=1):
    x = _f(v)
    return DASH if x is None else f"{x:,.{digits}f}"


def _yi(v, digits=1):
    x = _f(v)
    return DASH if x is None else f"{x / 1e5:,.{digits}f}"


def _yi_span(v, digits=1):
    """億元，星號與括號保留在字串外時使用。"""
    return _yi(v, digits)


BADGE_CLS = {
    "逆勢上漲": "b-up", "抗跌": "b-res", "觸發": "b-trig", "未觸發": "b-no",
    "落後": "b-no", "未入選": "b-no", "低點暫定": "b-warn", "已確認": "b-info",
    "確認": "b-info", "成立": "b-res", "不成立": "b-no",
}


def badge(text, cls=None, sm=False):
    t = _s(text) or DASH
    k = cls or BADGE_CLS.get(t, "b-no")
    return f'<span class="badge {k}{" sm" if sm else ""}">{esc(t)}</span>'


def tick(v):
    return '<span class="ok">✓</span>' if _b(v) else '<span class="ng">✗</span>'


def _ck(v):
    """條件欄：缺資料時顯示 —。"""
    return tick(v) if v is not None else DASH


def _clean_json(o):
    if isinstance(o, dict):
        return {k: _clean_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean_json(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        v = float(o)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if o is pd.NA or o is pd.NaT:
        return None
    return o


def _read_csv(name, **kw):
    path = os.path.join(OUT_DIR, name)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    try:
        return pd.read_csv(path, **kw)
    except pd.errors.EmptyDataError:
        return None


# ──────────────────────────────────────────────────────────────────
# HTML 片段工具
# ──────────────────────────────────────────────────────────────────
def td(html_, sort=None, cls="", attrs=""):
    return {"html": html_, "sort": sort, "cls": cls, "attrs": attrs}


def th(html_, cls="", attrs=""):
    return {"html": html_, "cls": cls, "attrs": attrs}


def sort_th(label, col, typ="num", first="desc", cls="r"):
    c = ("sortable " + cls).strip()
    return {"html": label, "cls": c, "attrs": f'data-col="{col}" data-type="{typ}" data-first="{first}"'}


def render_table(headers, rows, *, table_cls="tbl", wrap_cls="", table_attrs="", row_attrs=None, foot=""):
    wrap = "tbl-wrap" + (" " + wrap_cls if wrap_cls else "")
    out = [f'<div class="{wrap}">',
           f'<table class="{table_cls}"{" " + table_attrs if table_attrs else ""}>',
           "<thead><tr>"]
    for h in headers:
        if isinstance(h, dict):
            out.append(f'<th{" class=" + chr(34) + h["cls"] + chr(34) if h.get("cls") else ""}'
                       f'{" " + h["attrs"] if h.get("attrs") else ""}>{h.get("html", "")}</th>')
        else:
            out.append(f"<th>{h}</th>")
    out.append("</tr></thead><tbody>")
    for i, row in enumerate(rows):
        ra = ""
        if row_attrs is not None:
            ra = row_attrs[i] if isinstance(row_attrs, list) else row_attrs
        out.append(f"<tr{' ' + ra if ra else ''}>")
        for c in row:
            if isinstance(c, dict):
                cl = f' class="{c["cls"]}"' if c.get("cls") else ""
                at = ""
                if c.get("sort") is not None:
                    at += f' data-sort="{esc(c["sort"])}"'
                if c.get("attrs"):
                    at += " " + c["attrs"]
                out.append(f"<td{cl}{at}>{c.get('html', '')}</td>")
            else:
                out.append(f"<td>{c}</td>")
        out.append("</tr>")
    out.append("</tbody>")
    if foot:
        out.append("<tfoot>" + foot + "</tfoot>")
    out.append("</table></div>")
    return "".join(out)


def _load_pivots(eps):
    p = _read_csv("pivots.csv")
    if p is not None and not p.empty and {"date", "type", "price"}.issubset(p.columns):
        out = []
        for _, r in p.iterrows():
            out.append({"date": _s(r["date"]), "type": _s(r["type"]), "price": _f(r["price"]),
                        "confirmed": _b(r["confirmed"])})
        return sorted(out, key=lambda x: x["date"])
    out = []
    for _, e in eps.iterrows():
        out.append({"date": e["peak_date"], "type": "H", "price": float(e["peak_close"]), "confirmed": True})
        out.append({"date": e["trough_date"], "type": "L", "price": float(e["trough_close"]),
                    "confirmed": _b(e["trough_confirmed"])})
    return sorted(out, key=lambda x: x["date"])


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Crect width='16' height='16' rx='3' fill='%230f172a'/%3E%3Cpath d='M3 11l3-3 2 2 4-5' stroke='%2360a5fa' stroke-width='2' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E">
<title>__TITLE__</title>
<style>
__CSS__
</style>
</head>
<body>
__BODY__
<script id="report-data" type="application/json">__DATA__</script>
<script>
__JS__
</script>
</body>
</html>
"""

# ──────────────────────────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────────────────────────
def _untrig_reason(e):
    thr = C.MAINTENANCE_THRESHOLD
    a = _b(e["condA_at_trough"])
    b = _b(e["condB_at_trough"])
    m = _pct_txt(e["margin_decline_pct"])
    i = _pct_txt(e["index_decline_vs_ref_pct"])
    r = _ratio_txt(e["min_maintenance_ratio"])
    rd = md_(e["min_ratio_date"])
    if b and not a:
        return (f"尾段維持率已低於 {thr:g}%（最低 {r}，{rd}），但融資減幅 {m} 未大於大盤跌幅 {i}"
                f"（條件 A 不成立），故未觸發。")
    if a and not b:
        return (f"融資減幅 {m} 大於大盤跌幅 {i}（條件 A 成立），但維持率最低 {r} 未低於 {thr:g}%"
                f"（條件 B 不成立），故未觸發。")
    if not a and not b:
        return (f"融資減幅 {m} 未大於大盤跌幅 {i}（條件 A 不成立），且維持率最低 {r} 未低於 {thr:g}%"
                f"（條件 B 不成立），故未觸發。")
    return (f"低點日條件 A、B 皆成立（融資減幅 {m} vs 大盤 {i}；維持率最低 {r}），"
            "但尾段內無同時成立之訊號日。")


def build():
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
                "margin_peak_date", "min_ratio_date", "tail_base_date", "tail_start", "tail_end",
                "ref_peak_date_at_trough", "margin_ref_peak_date_at_trough", "peak_date", "trough_date"):
        if col in eps.columns:
            eps[col] = eps[col].map(_s)
    for df in (ed,):
        if df is not None:
            for col in ("ref_peak_date",):
                if col in df.columns:
                    df[col] = df[col].map(_s)
    pivots = _load_pivots(eps)

    dates = dm["date"].map(_s).tolist()
    start_date, end_date = dates[0], dates[-1]
    close_by_date = {d: float(v) for d, v in zip(dates, dm["index_close"])}
    last_dm = dm.iloc[-1]

    mr_valid = dm[dm["maintenance_ratio"].notna()].copy() if "maintenance_ratio" in dm.columns else pd.DataFrame()
    margin_latest_date = _s(mr_valid["date"].max()) if not mr_valid.empty else DASH
    last_mr = mr_valid.iloc[-1] if not mr_valid.empty else None

    off_min, off_min_date = None, DASH
    if "official_keep_rate" in dm.columns and dm["official_keep_rate"].notna().any():
        off_min = _f(dm["official_keep_rate"].min())
        off_min_date = _s(dm.loc[dm["official_keep_rate"].idxmin(), "date"])

    tail_inline = (f"低點前 {C.TAIL_DAYS} 個交易日（含低點當日）" if C.TAIL_INCLUDE_TROUGH
                   else f"低點前 {C.TAIL_DAYS} 個交易日（不含低點當日）")
    tail_short = f"低點前{C.TAIL_DAYS}日" + ("含低點" if C.TAIL_INCLUDE_TROUGH else "不含低點")

    def ep_rows(df, eid):
        if df is None or df.empty or "episode_id" not in df.columns:
            return pd.DataFrame()
        return df[df["episode_id"].astype(str) == str(eid)].copy()

    def post_info(trough):
        i = dates.index(trough)
        j = min(len(dates) - 1, i + C.POST_TROUGH_DAYS)
        return dates[j], j - i

    trig_rows, untrig_rows = [], []
    for _, e in eps.iterrows():
        (trig_rows if _b(e["triggered"]) else untrig_rows).append(e)

    ctx = {}
    for _, e in eps.iterrows():
        eid = str(int(e["episode_id"]))
        post_d, post_n = post_info(e["trough_date"])
        idx_post = ((close_by_date[post_d] / close_by_date[e["trough_date"]] - 1) * 100
                    if post_d != e["trough_date"] else None)
        idx_latest = (close_by_date[end_date] / close_by_date[e["trough_date"]] - 1) * 100
        q = ep_rows(sec_q, eid)
        if not q.empty:
            q["_rank"] = pd.to_numeric(q["rank"], errors="coerce")
            q = q.sort_values("_rank").reset_index(drop=True)
        lead = ep_rows(leaders, eid)
        ctx[eid] = {"e": e, "post_d": post_d, "post_n": post_n, "idx_post": idx_post,
                    "idx_latest": idx_latest, "q": q, "lead": lead}

    # ── 圖表資料 ─────────────────────────────────────────────────
    mr_ok = [_f(v) is not None for v in dm["maintenance_ratio"]]
    chart = {
        "dates": dates,
        "close": [_f(v) for v in dm["index_close"]],
        "mr": [_f(v) for v in dm["maintenance_ratio"]],
        "mb": [None if _f(v) is None else _f(v) / 1e5 for v in dm["margin_balance_exetf"]],
        "idxDecl": [_f(v) for v in dm["index_decline_pct"]],
        "mDecl": [_f(v) for v in dm["margin_decline_pct"]],
        "condA": [(_b(a) if (ok and ref) else None) for a, ok, ref in
                  zip(dm["condA"], mr_ok, [_s(v) != "" for v in dm["ref_peak_date"]])],
        "condB": [(_b(b) if (ok and ref) else None) for b, ok, ref in
                  zip(dm["condB"], mr_ok, [_s(v) != "" for v in dm["ref_peak_date"]])],
        "signal": [_b(v) for v in dm["signal"]],
        "isTail": [_b(v) for v in dm["is_tail"]],
        "episodes": [{"id": int(e["episode_id"]), "triggered": _b(e["triggered"]),
                      "tail_start": _s(e["tail_start"]), "tail_end": _s(e["tail_end"])}
                     for _, e in eps.iterrows()],
        "pivots": [p for p in pivots if start_date <= p["date"] <= end_date],
    }
    leader_sectors = {}
    for eid, cx in ctx.items():
        if _b(cx["e"]["triggered"]) and not cx["q"].empty:
            leader_sectors[eid] = [{"sector": _s(r["sector"]), "badge": _s(r["badge"]) or "入選"}
                                   for _, r in cx["q"].iterrows()]
    payload = {
        "meta": {"start": start_date, "end": end_date, "threshold": C.MAINTENANCE_THRESHOLD,
                 "marginLatest": margin_latest_date},
        "chart": chart,
        "leaderSectors": leader_sectors,
    }

    body = []
    add = body.append

    # ══════════════════════════════════════════════════════════════
    # Hero
    # ══════════════════════════════════════════════════════════════
    ref_mode_txt = "本波高點（cycle）" if C.REFERENCE_MODE == "cycle" else "各波段高點（episode）"
    add('<header class="hero"><div class="wrap">')
    add('<div class="eyebrow">大跌後選股 ｜ CB DASHBOARD</div>')
    add('<h1>融資去槓桿 × 尾段逆勢類股</h1>')
    add(f'<p class="sub">大盤下跌時，當「融資餘額減幅 &gt; 大盤跌幅」且「大盤融資維持率 &lt; {C.MAINTENANCE_THRESHOLD:g}%」，'
        '找出下跌尾段仍逆勢上漲或抗跌的類股，並列出各類股的龍頭指標股。</p>')
    add('<div class="meta">'
        f'<span>測試區間 <b>{start_date} ～ {end_date}</b></span>'
        f'<span>加權指數至 <b>{end_date}</b></span>'
        f'<span>融資資料至 <b>{margin_latest_date}</b>'
        + ('（當日尚未更新）' if margin_latest_date != end_date else '') + '</span>'
        f'<span>條件 A 基準 <b>{ref_mode_txt}</b></span>'
        f'<span>門檻 <b>維持率 &lt; {C.MAINTENANCE_THRESHOLD:g}%</b></span>'
        f'<span>產生時間 <b>{now}</b>（UTC+8）</span>'
        '</div>')
    add('</div></header>')

    # ── TOC ──────────────────────────────────────────────────────
    toc = ['<a href="#overview">總覽</a>', '<a href="#episodes">下跌波段</a>']
    for e in trig_rows:
        eid = int(e["episode_id"])
        toc.append(f'<a href="#ep-{eid}">E{eid} 明細</a>')
    toc += ['<a href="#sectors">33 類股排名</a>', '<a href="#leaders">龍頭指標股</a>',
            '<a href="#rules">規則與資料</a>']
    add('<nav class="toc" id="toc" aria-label="頁面目錄"><div class="wrap">' + "".join(toc) + '</div></nav>')

    add('<main class="wrap">')

    # ══════════════════════════════════════════════════════════════
    # 1. 結論摘要 / 總覽
    # ══════════════════════════════════════════════════════════════
    add('<section id="overview">')
    add('<h2><span class="hnum">1</span>結論摘要</h2>')
    if margin_latest_date != end_date:
        add(f'<div class="callout warn"><div><strong>資料時間差：</strong>加權指數已更新至 {end_date}，'
            f'但玩股網融資餘額與維持率最新僅至 {margin_latest_date}；{end_date} 當日條件 B 無法判定'
            f'（走勢圖的維持率與融資餘額線在 {md_(margin_latest_date)} 結束）。</div></div>')

    def kpi(label, value, sub="", tag=""):
        return (f'<div class="kpi"><div class="lab">{label}</div><div class="val">{value}</div>'
                f'<div class="sub">{sub}</div>{tag}</div>')

    # KPI 1–3
    kpis = []
    kpis.append(kpi(
        f'下跌波段（跌幅 ≥ {C.MIN_DECLINE_PCT:g}%）',
        f'{len(eps)} <small>個</small>',
        f'{len(trig_rows)} 個在尾段觸發・{len(untrig_rows)} 個未觸發'))
    last_dm_has_ref = _s(last_dm["ref_peak_date"]) != ""
    last_mr_has_ref = last_mr is not None and _s(last_mr["ref_peak_date"]) != ""
    kpis.append(kpi(
        f'加權指數（{md_(end_date)}）',
        _num(last_dm["index_close"], 2),
        (f'自基準高點 {md_(last_dm["ref_peak_date"])} {_pct_span(last_dm["index_decline_pct"])}'
         if last_dm_has_ref else "episode 模式：基準僅於各下跌波段內計算")))
    if last_mr is not None:
        kpis.append(kpi(
            f'大盤融資維持率（{md_(last_mr["date"])}）',
            _ratio_txt(last_mr["maintenance_ratio"]),
            f'門檻 {C.MAINTENANCE_THRESHOLD:g}%・玩股網扣除 ETF'
            + ("" if last_mr_has_ref else "・非波段期間不判定"),
            ('<div class="tag">' + badge("條件 B 成立" if _b(last_mr["condB"]) else "條件 B 不成立",
                                        "b-res" if _b(last_mr["condB"]) else "b-no") + '</div>')
            if last_mr_has_ref else ""))
        kpis.append(kpi(
            f'扣除 ETF 融資餘額（{md_(last_mr["date"])}）',
            f'{_yi(last_mr["margin_balance_exetf"])} <small>億</small>',
            (f'自基準高點 {md_(last_mr["ref_peak_date"])} {_pct_span(last_mr["margin_decline_pct"])}'
             if last_mr_has_ref else "episode 模式：非波段期間不計算"),
            ('<div class="tag">' + badge("條件 A 成立" if _b(last_mr["condA"]) else "條件 A 不成立",
                                        "b-res" if _b(last_mr["condA"]) else "b-no") + '</div>')
            if last_mr_has_ref else ""))
    # KPI 5：入選類股
    ns = " / ".join(str(len(ctx[str(int(e["episode_id"]))]["q"])) for e in trig_rows) if trig_rows else "0"
    ep_lbl = " / ".join(f'E{int(e["episode_id"])}' for e in trig_rows) or DASH
    bits = []
    for e in trig_rows:
        q = ctx[str(int(e["episode_id"]))]["q"]
        if q.empty:
            continue
        nu = int((q["badge"] == "逆勢上漲").sum())
        nr = int((q["badge"] == "抗跌").sum())
        bits.append(f'E{int(e["episode_id"])}：逆勢上漲 {nu}、抗跌 {nr}')
    kpis.append(kpi(f'入選類股（{ep_lbl}）', f'{ns} <small>類</small>', "；".join(bits) or "無觸發波段"))
    # KPI 6：基準高點
    ref_pk = _s(last_dm["ref_peak_date"])
    ref_pk_close = close_by_date.get(ref_pk)
    if C.REFERENCE_MODE == "cycle":
        ref_sub = f'{_num(ref_pk_close, 2) if ref_pk_close is not None else DASH}・回看 {C.CYCLE_LOOKBACK_DAYS} 個交易日'
    else:
        ref_sub = "各下跌波段自身高點"
    kpis.append(kpi('條件 A 基準高點', md_(ref_pk) if ref_pk else "各波段", ref_sub))
    add('<div class="kpis">' + "".join(kpis) + '</div>')

    # ── 走勢圖 ───────────────────────────────────────────────────
    legend = [
        '<span><i class="lg-line" style="background:#1e293b"></i>加權指數</span>',
        '<span><i style="background:rgba(217,119,6,.30);border:1px solid #fcd34d"></i>尾段（觸發）</span>',
        '<span><i style="background:rgba(100,116,139,.22);border:1px solid #cbd5e1"></i>尾段（未觸發）</span>',
        '<span><i class="lg-dot" style="background:#d97706"></i>尾段內訊號日</span>',
        '<span><i class="lg-dot" style="background:#fff;border:1.5px solid #d97706"></i>非尾段訊號日</span>',
        '<span><i class="lg-line" style="background:#2563eb"></i>融資維持率</span>',
        '<span><i class="lg-line" style="background:#0f766e"></i>融資餘額（扣 ETF）</span>',
    ]
    chart_note = (f'將滑鼠移到圖上可看逐日數值；尾段以背景色標示（琥珀＝觸發波段、灰色＝未觸發），'
                  f'虛線為維持率門檻 {C.MAINTENANCE_THRESHOLD:g}%。'
                  + (f'{md_(end_date)} 融資資料尚未更新，故維持率與融資餘額線在 {md_(margin_latest_date)} 結束。'
                     if margin_latest_date != end_date else ''))
    add('<div class="card chart-card" style="margin-top:14px">')
    add('<div class="chart-head"><div class="chart-title">大盤走勢 × 融資條件'
        '<small>上：加權指數（收盤）｜中：大盤融資維持率（%，玩股網扣除 ETF，<span style="color:#dc2626">紅區＝低於門檻</span>）'
        '｜下：扣除 ETF 融資餘額（億元）</small></div>')
    add('<div class="legend">' + "".join(legend) + '</div></div>')
    add('<div class="chart-wrap" id="chart-wrap"><div id="chart"></div>'
        '<div id="chart-tip" hidden></div></div>')
    add(f'<p class="note">{chart_note}</p>')
    add('</div>')

    # ── 結論摘要卡片 ─────────────────────────────────────────────
    def summary_card(e):
        eid = str(int(e["episode_id"]))
        cx = ctx[eid]
        trig = _b(e["triggered"])
        bds = [badge("觸發" if trig else "未觸發", "b-trig" if trig else "b-no")]
        if not _b(e["trough_confirmed"]):
            bds.append(badge("低點暫定", "b-warn"))
        n_sig = len([d for d in _s(e["tail_signal_dates"]).split(",") if d])
        dec = _f(e["decline_pct"])
        facts = [
            ("尾段", f"{md_(e['tail_start'])}～{md_(e['tail_end'])}"),
            ("尾段大盤報酬", _pct_span(e["tail_return_pct"])),
            ("融資減幅（自基準）", _pct_span(e["margin_decline_pct"])),
            ("最低維持率", _ratio_txt(e["min_maintenance_ratio"])),
            (f"尾段內訊號日（{tail_short}）", f"{n_sig} 日" if n_sig else "無"),
            ("低點確認", "已確認" if _b(e["trough_confirmed"]) else "暫定"),
        ]
        facts_html = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in facts)
        if trig:
            q = cx["q"]
            rise = [_s(s) for s in q[q["badge"] == "逆勢上漲"]["sector"].tolist()] if not q.empty else []
            res = [_s(s) for s in q[q["badge"] == "抗跌"]["sector"].tolist()] if not q.empty else []

            def chips(names, cl):
                if not names:
                    return '<span class="muted">無</span>'
                return "".join(f'<a class="chip {cl}" href="#ep-{eid}-sectors">{esc(n)}</a>' for n in names)

            extra = (f'<div class="ep-sec-row"><span class="lbl">逆勢上漲</span>{chips(rise, "up")}</div>'
                     f'<div class="ep-sec-row"><span class="lbl">抗跌</span>{chips(res, "res")}</div>')
            link = f'<a class="ep-link" href="#ep-{eid}">看 E{eid} 明細：逐日條件、類股、龍頭股 →</a>'
        else:
            extra = f'<p class="ep-note">{_untrig_reason(e)}</p>'
            link = f'<a class="ep-link" href="#untriggered">看 E{eid} 未觸發原因與尾段逐日檢查 →</a>'
        return (f'<article class="ep-card{" trig" if trig else ""}">'
                f'<div class="ep-top"><span class="ep-id">E{eid}</span>'
                f'<span style="display:flex;gap:5px;flex-wrap:wrap">{"".join(bds)}</span></div>'
                f'<div class="ep-range"><span class="dates">{e["peak_date"]} → {e["trough_date"]}</span></div>'
                f'<div class="ep-range"><span class="ep-decline {"neg" if (dec is not None and dec < 0) else "flat"}">'
                f'{_pct_txt(e["decline_pct"])}</span><span class="muted" style="font-size:12px">波段跌幅</span></div>'
                f'<dl class="ep-facts">{facts_html}</dl>{extra}{link}</article>')

    add('<div class="ep-grid">' + "".join(summary_card(e) for _, e in eps.iterrows()) + '</div>')

    # 資料截止日狀態
    if last_mr is not None:
        bA = _b(last_mr["condA"])
        bB = _b(last_mr["condB"])
        st = (f'<div class="callout note" style="margin-top:14px"><div><strong>資料截止日狀態：</strong>'
              f'加權指數 {end_date} 收 {_num(last_dm["index_close"], 2)}'
              + (f'（自基準高點 {md_(last_dm["ref_peak_date"])} {_pct_txt(last_dm["index_decline_pct"])}）。'
                 if last_dm_has_ref else '。')
              + f'最近一筆融資資料為 {last_mr["date"]}'
              + (f'（{end_date} 當日尚未更新）' if _s(last_mr["date"]) != end_date else '')
              + f'：扣除 ETF 融資餘額 {_yi(last_mr["margin_balance_exetf"])} 億元'
              + (f'（自高點 {_pct_txt(last_mr["margin_decline_pct"])}）、大盤融資維持率 {_ratio_txt(last_mr["maintenance_ratio"])} → '
                 f'條件 A {"成立" if bA else "不成立"}、條件 B {"成立" if bB else "不成立（維持率在門檻以上）"}。'
                 if last_mr_has_ref else
                 f'、大盤融資維持率 {_ratio_txt(last_mr["maintenance_ratio"])}；'
                 '此日非下跌波段期間，episode 模式下不計算基準與條件。')
              + '</div></div>')
        add(st)
    add('</section>')

    # ══════════════════════════════════════════════════════════════
    # 2. 下跌波段總覽
    # ══════════════════════════════════════════════════════════════
    DAILY_HEADERS = ["日期", th("加權收盤", "r"), th("指數自基準高點", "r"), th("融資餘額(扣ETF, 億)", "r"),
                     th("融資減幅", "r"), th("大盤融資維持率", "r"), th("官方維持率(對照)", "r"),
                     th("條件A", "c"), th("條件B", "c"), th("訊號", "c"), th("尾段", "c")]

    def daily_rows(sub):
        rows, attrs = [], []
        for _, r in sub.iterrows():
            sig = _b(r["signal"])
            tail = _b(r["is_tail"])
            has_mr = _f(r["maintenance_ratio"]) is not None
            rows.append([
                f'<strong>{r["date"]}</strong>' if sig else r["date"],
                td(_num(r["close"], 2), cls="r"),
                td(_pct_span(r["index_decline_pct"]), cls="r"),
                td(_yi(r["margin_balance_exetf"]), cls="r"),
                td(_pct_span(r["margin_decline_pct"]), cls="r"),
                td(f'<strong>{_ratio_txt(r["maintenance_ratio"])}</strong>' if sig else _ratio_txt(r["maintenance_ratio"]), cls="r"),
                td(_ratio_txt(r["official_keep_rate"]), cls="r"),
                td(_ck(_b(r["condA"]) if has_mr else None), cls="c"),
                td(_ck(_b(r["condB"]) if has_mr else None), cls="c"),
                td('<span class="ok">✓</span>' if sig else '<span class="ng">✗</span>', cls="c"),
                td('<span class="ok">✓</span>' if tail else "", cls="c"),
            ])
            cl = []
            if sig:
                cl.append("is-signal")
            if tail:
                cl.append("is-tail")
            attrs.append(f'class="{" ".join(cl)}"' if cl else "")
        return rows, attrs

    add('<section id="episodes">')
    add('<h2><span class="hnum">2</span>下跌波段總覽</h2>')
    add(f'<p class="subhead">收盤價 zigzag {C.ZIGZAG_PCT:g}% 切分下跌波段（跌幅 ≥ {C.MIN_DECLINE_PCT:g}%）；'
        f'尾段＝{tail_inline}。尾段內任一日同時滿足條件 A、B 即「觸發」；'
        f'目前資料共 {len(eps)} 個下跌波段、{len(trig_rows)} 個觸發。</p>')

    rows = []
    for _, e in eps.iterrows():
        eid = int(e["episode_id"])
        name = (f'<a href="#ep-{eid}"><strong>E{eid}</strong></a>' if _b(e["triggered"])
                else f'<a href="#untriggered"><strong>E{eid}</strong></a>')
        rows.append([
            name, e["peak_date"], td(_num(e["peak_close"], 2), cls="r"),
            e["trough_date"], td(_num(e["trough_close"], 2), cls="r"),
            badge("確認", "b-info") if _b(e["trough_confirmed"]) else badge("暫定", "b-warn"),
            td(_pct_span(e["decline_pct"]), cls="r"),
            f'{e["tail_start"]} ～ {e["tail_end"]}',
            e["tail_base_date"], td(_num(e["tail_base_close"], 2), cls="r"),
            td(_pct_span(e["tail_return_pct"]), cls="r"),
        ])
    add(render_table(["波段", "高點日", th("高點收盤", "r"), "低點日", th("低點收盤", "r"), "低點狀態",
                      th("波段跌幅", "r"), "尾段", "尾段前基準日", th("基準日收盤", "r"), th("尾段大盤報酬", "r")], rows))

    rows = []
    for _, e in eps.iterrows():
        eid = int(e["episode_id"])
        name = (f'<a href="#ep-{eid}"><strong>E{eid}</strong></a>' if _b(e["triggered"])
                else f'<a href="#untriggered"><strong>E{eid}</strong></a>')
        sig_all = "、".join(d for d in _s(e["signal_dates"]).split(",") if d) or "無"
        sig_tail = "、".join(d for d in _s(e["tail_signal_dates"]).split(",") if d) or "無"
        rows.append([
            name, e["ref_peak_date_at_trough"], td(_pct_span(e["index_decline_vs_ref_pct"]), cls="r"),
            f'<strong>{e["margin_ref_peak_date_at_trough"]}</strong>（{_yi(e["margin_ref_max_at_trough"])} 億）',
            td(_yi(e["margin_trough_balance"]), cls="r"),
            td(_pct_span(e["margin_decline_pct"]), cls="r"),
            td(_pct_span(e["margin_total_decline_pct"]), cls="r"),
            f'{_ratio_txt(e["min_maintenance_ratio"])}（{e["min_ratio_date"]}）',
            td(tick(e["condA_at_trough"]), cls="c"), td(tick(e["condB_at_trough"]), cls="c"),
            sig_all, f'<strong>{sig_tail}</strong>' if sig_tail != "無" else sig_tail,
            badge("觸發" if _b(e["triggered"]) else "未觸發", "b-trig" if _b(e["triggered"]) else "b-no"),
        ])
    add('<div style="height:10px"></div>')
    add(render_table(["波段", "條件A基準高點", th("指數自基準高點", "r"), "融資基準高點(日)", th("低點融資餘額(億)", "r"),
                      th("融資減幅", "r"), th("對照：含ETF融資減幅", "r"), "最低維持率（日）", th("條件A＠低點", "c"),
                      th("條件B＠低點", "c"), "全波段訊號日", "尾段內訊號日", "結果"], rows))
    add('<p class="note">「融資基準高點(日)」為條件 A 實際採用的最高融資餘額（扣除 ETF）及日期，'
        '融資減幅＝低點融資餘額 ÷ 融資基準高點 − 1。「全波段訊號日」為高點日至低點日之間所有訊號日；'
        '是否觸發只看「尾段內訊號日」，其中「＠低點」為波段低點當日的條件狀態。</p>')

    # ── 2.1 未觸發波段 ───────────────────────────────────────────
    if untrig_rows:
        add('<h3 id="untriggered">2.1 未觸發波段</h3>')
        for e in untrig_rows:
            eid = str(int(e["episode_id"]))
            full = ep_rows(ed, eid)
            sub = full[full["is_tail"].map(_b)] if not full.empty else pd.DataFrame()
            add('<div class="card">')
            add(f'<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="ep-id">E{eid}</span>'
                f'<strong>{e["peak_date"]} → {e["trough_date"]}</strong>{badge("未觸發", "b-no")}'
                + (badge("低點暫定", "b-warn") if not _b(e["trough_confirmed"]) else "")
                + f'<span class="muted">波段 {_pct_txt(e["decline_pct"])}</span></div>')
            add('<ul style="margin:10px 0 4px;padding-left:20px;font-size:13.5px;line-height:1.8;color:var(--ink2)">')
            add(f'<li><strong>{_untrig_reason(e)}</strong></li>')
            cb = full[full["condB"].map(_b)] if not full.empty else pd.DataFrame()
            if cb.empty:
                add(f'<li>整段期間大盤融資維持率均未低於 {C.MAINTENANCE_THRESHOLD:g}%'
                    f'（最低 {_ratio_txt(e["min_maintenance_ratio"])}，{md_(e["min_ratio_date"])}）→ 條件 B 不成立。</li>')
            else:
                parts = []
                for _, r in cb.iterrows():
                    parts.append(f'{r["date"]}（維持率 {_ratio_txt(r["maintenance_ratio"])}，'
                                 f'指數自基準高點 {_pct_txt(r["index_decline_pct"])} vs 融資減幅 {_pct_txt(r["margin_decline_pct"])}，'
                                 f'{"條件A成立" if _b(r["condA"]) else "條件A不成立"}）')
                add(f'<li>整段期間條件 B 成立日共 {len(cb)} 日：' + "；".join(parts) + '。</li>')
            add(f'<li>尾段（{e["tail_start"]}～{e["tail_end"]}）內沒有任何一日同時滿足條件 A 與條件 B → 不觸發。</li>')
            add('</ul>')
            if not sub.empty:
                rws, rats = daily_rows(sub)
                add(f'<div class="muted" style="font-size:12.5px;margin:12px 0 6px">尾段逐日檢查（E{eid}）</div>')
                add(render_table(DAILY_HEADERS, rws, row_attrs=rats))
            add('</div>')

    # ── 2.2 非尾段訊號日 ─────────────────────────────────────────
    non_tail_sig = dm[dm["signal"].map(_b) & ~dm["is_tail"].map(_b)] if not dm.empty else dm
    add('<h3>2.2 條件成立、但不在任何波段尾段的訊號日</h3>')
    if non_tail_sig is None or non_tail_sig.empty:
        add('<p class="muted">無。</p>')
    else:
        add('<p style="font-size:13px;color:var(--ink2);margin:0 0 10px">以下日期同樣滿足條件 A 且條件 B，'
            '但落在波段低點之後（反彈／整理期）或非尾段，依規則不列入「尾段觸發」：</p>')
        rows, rats = [], []
        for _, r in non_tail_sig.iterrows():
            d = r["date"]
            in_ep = eps[(eps["peak_date"] <= d) & (eps["trough_date"] >= d)]
            if not in_ep.empty:
                state = f'E{int(in_ep.iloc[0]["episode_id"])} 下跌途中（非尾段）'
            else:
                prev = eps[eps["trough_date"] < d]
                if not prev.empty:
                    p = prev.sort_values("trough_date").iloc[-1]
                    n = dates.index(d) - dates.index(p["trough_date"])
                    state = f'E{int(p["episode_id"])} 低點（{p["trough_date"]}）後第 {n} 個交易日，反彈／整理期'
                else:
                    state = "無對應下跌波段"
            rows.append([d, state, td(_num(r["index_close"], 2), cls="r"), td(_pct_span(r["index_decline_pct"]), cls="r"),
                         td(_yi(r["margin_balance_exetf"]), cls="r"), td(_pct_span(r["margin_decline_pct"]), cls="r"),
                         td(_ratio_txt(r["maintenance_ratio"]), cls="r")])
            rats.append('class="is-signal"')
        add(render_table(["日期", "所處狀態", th("加權收盤", "r"), th("指數自基準高點", "r"),
                          th("融資餘額(扣ETF, 億)", "r"), th("融資減幅", "r"), th("大盤融資維持率", "r")],
                         rows, row_attrs=rats))
    add('</section>')

    # ══════════════════════════════════════════════════════════════
    # 3+. 觸發波段明細
    # ══════════════════════════════════════════════════════════════
    def leaders_grouped(cx, eid):
        q, lead = cx["q"], cx["lead"]
        if q.empty:
            return '<p class="muted">無入選類股。</p>'
        if lead.empty:
            return '<p class="muted">入選類股無對應之上市公司個股清單。</p>'
        qmap = {}
        for _, r in q.iterrows():
            rk = r["_rank"]
            qmap[_s(r["sector"])] = (_s(r["badge"]) or "入選", int(rk) if pd.notna(rk) else None)
        ld = lead.copy()
        ld["_ri"] = pd.to_numeric(ld["rank_in_sector"], errors="coerce")
        ld["_sr"] = pd.to_numeric(ld["sector_rank"], errors="coerce")
        ld = ld.sort_values(["_sr", "sector", "_ri"])
        headers = [th("類股"), th("#", "r"), "代號 名稱", th("市值(十億)", "r"), th("低點收盤", "r"),
                   th("成交值(億)", "r"), th("成交值名次", "r"), th("★", "c"), th("尾段報酬", "r"),
                   th("波段報酬", "r"), th(f"低點後{cx['post_n']}日", "r"), th(f"至 {md_(end_date)}", "r"), "個股標籤"]
        rows, rats = [], []
        for sector, g in ld.groupby("sector", sort=False):
            g = g.sort_values("_ri")
            qb, qr = qmap.get(_s(sector), ("入選", None))
            n = len(g)
            for k, (_, r) in enumerate(g.iterrows()):
                cells = []
                if k == 0:
                    rank_txt = f'<span class="muted" style="font-size:11.5px">類股 #{qr}</span>' if qr is not None else ""
                    cells.append(f'<td class="grp-cell" rowspan="{n}"><div class="gname">{esc(_s(sector))}</div>'
                                 f'<div class="gsub">{badge(qb, sm=True)} {rank_txt}</div></td>')
                lb = _s(r.get("leader_badge")) or "落後"
                cells += [
                    td(_num(r["rank_in_sector"], 0), cls="r"),
                    f'<span class="sid">{esc(_s(r["stock_id"]))}</span><span class="sname">{esc(_s(r["stock_name"]))}</span>',
                    td(_num(r["market_cap_bn"], 1), cls="r"),
                    td(_num(r["close_trough"], 2), cls="r"),
                    td(_num(r["turnover_trough_100m"], 1), cls="r"),
                    td(_num(r["turnover_rank_sector"], 0), cls="r"),
                    td('<span class="star">★</span>' if _s(r.get("top_turnover")) == "★" else "", cls="c"),
                    td(_pct_span(r["tail_return_pct"]), cls="r"),
                    td(_pct_span(r["episode_return_pct"]), cls="r"),
                    td(_pct_span(r["post_trough_return_pct"]), cls="r"),
                    td(_pct_span(r["to_latest_return_pct"]), cls="r"),
                    td(badge(lb, sm=True), cls="c"),
                ]
                rows.append(cells)
                rats.append('class="grp-first"' if k > 0 else "")
        return render_table(headers, rows, row_attrs=rats)

    sec_no = 2
    for e in trig_rows:
        sec_no += 1
        eid = str(int(e["episode_id"]))
        cx = ctx[eid]
        q, lead = cx["q"], cx["lead"]
        post_n, post_d = cx["post_n"], cx["post_d"]

        add(f'<section id="ep-{eid}">')
        add('<div class="ep-head"><div>')
        add('<div class="eyebrow">觸發波段</div>')
        add(f'<h2><span class="hnum">{sec_no}</span><span class="ep-id lg">E{eid}</span> {e["peak_date"]} '
            f'<span class="arrow">→</span> {e["trough_date"]} '
            + (badge("低點暫定", "b-warn") if not _b(e["trough_confirmed"]) else badge("已確認", "b-info"))
            + '</h2>')
        add('</div>')
        add(f'<div class="ep-big"><div class="lab">波段跌幅（{e["peak_date"]} → {e["trough_date"]}）</div>'
            f'<div class="val neg">{_pct_txt(e["decline_pct"])}</div></div>')
        add('</div>')
        if not _b(e["trough_confirmed"]):
            need = float(e["trough_close"]) * (1 + C.ZIGZAG_PCT / 100)
            add(f'<div class="callout warn"><div><strong>低點暫定：</strong>{e["trough_date"]} 低點 {_num(e["trough_close"], 2)} 之後，'
                f'至 {end_date} 收 {_num(close_by_date[end_date], 2)}（{_pct_txt(cx["idx_latest"])}），'
                f'尚未達到 zigzag {C.ZIGZAG_PCT:g}% 反轉確認門檻 {_num(need, 2)}；若後續再破低，波段高／低點與尾段會隨之改變。</div></div>')

        # 四個重點卡
        a_ok, b_ok = _b(e["condA_at_trough"]), _b(e["condB_at_trough"])
        tail_sigs = [d for d in _s(e["tail_signal_dates"]).split(",") if d]
        facts = []
        facts.append(
            '<div class="fact"><div class="f-head"><span>條件 A｜融資減幅 &gt; 大盤跌幅</span>'
            + badge("成立" if a_ok else "不成立", "b-res" if a_ok else "b-no")
            + f'</div><div class="f-main">融資 {_pct_span(e["margin_decline_pct"])} <small>vs 大盤</small> {_pct_span(e["index_decline_vs_ref_pct"])}</div>'
            + f'<div class="f-sub">大盤基準高點 {e["ref_peak_date_at_trough"]}；融資基準 {e["margin_ref_peak_date_at_trough"]} 的 '
              f'{_yi(e["margin_ref_max_at_trough"])} 億 → 低點 {_yi(e["margin_trough_balance"])} 億</div></div>')
        facts.append(
            '<div class="fact"><div class="f-head"><span>條件 B｜維持率 &lt; 門檻</span>'
            + badge("成立" if b_ok else "不成立", "b-res" if b_ok else "b-no")
            + f'</div><div class="f-main">最低 <strong>{_ratio_txt(e["min_maintenance_ratio"])}</strong>'
              f' <small>&lt; {C.MAINTENANCE_THRESHOLD:g}%</small></div>'
            + f'<div class="f-sub">發生於 {e["min_ratio_date"]}；官方全市場擔保維持率（對照）最低 {_ratio_txt(e["official_min_keep_rate"])}</div></div>')
        tail_sig_txt = "、".join(md_(d) for d in tail_sigs) if tail_sigs else "無"
        facts.append(
            f'<div class="fact"><div class="f-head"><span>尾段</span>{badge(str(int(e["tail_days"])) + " 日", "b-info")}</div>'
            f'<div class="f-main">{md_(e["tail_start"])} ～ {md_(e["tail_end"])}</div>'
            f'<div class="f-sub">基準日 {e["tail_base_date"]} 收 {_num(e["tail_base_close"], 2)}；尾段大盤 {_pct_txt(e["tail_return_pct"])}；'
            f'訊號日 <strong>{len(tail_sigs)} 日</strong>（{tail_sig_txt}）</div></div>')
        if cx["idx_post"] is None:
            post_main = '低點後尚無交易日'
        else:
            post_main = f'低點後 {post_n} 日 {_pct_span(cx["idx_post"])}'
        facts.append(
            f'<div class="fact"><div class="f-head"><span>低點後追蹤</span></div>'
            f'<div class="f-main">{post_main}</div>'
            f'<div class="f-sub">{post_d}；至 {end_date} {_pct_span(cx["idx_latest"])}（加權指數）</div></div>')
        add('<div class="facts">' + "".join(facts) + '</div>')

        # 逐日檢查
        add(f'<h3>條件逐日檢查（E{eid} 全波段，{e["peak_date"]} → {e["trough_date"]}）</h3>')
        add('<p class="note" style="margin:0 0 8px">列底色＝訊號日（條件 A、B 同時成立）；日期左側邊條：琥珀＝訊號日、藍＝尾段。'
            f'條件 A＝融資減幅 &gt; 指數自基準高點跌幅；條件 B＝維持率 &lt; {C.MAINTENANCE_THRESHOLD:g}%。</p>')
        sub = ep_rows(ed, eid)
        if not sub.empty:
            rws, rats = daily_rows(sub)
            add(render_table(DAILY_HEADERS, rws, wrap_cls="scroll", row_attrs=rats))
        else:
            add('<p class="muted">無逐日明細。</p>')

        # 類股
        add(f'<h3 id="ep-{eid}-sectors">尾段逆勢類股（{len(q)} 類）</h3>')
        if q.empty:
            add('<p class="muted">無類股入選。</p>')
        else:
            n_rise = int((q["badge"] == "逆勢上漲").sum())
            n_res = int((q["badge"] == "抗跌").sum())
            tail_ret = _f(e["tail_return_pct"])
            thr_tail = tail_ret * C.RESILIENT_TAIL_LOSS_RATIO if tail_ret is not None else None
            add('<p class="panel-summary" style="display:block">'
                f'大盤尾段 {_pct_txt(tail_ret)}、波段 {_pct_txt(e["decline_pct"])}。入選 <strong>{len(q)} 類</strong>：'
                f'逆勢上漲 {n_rise} 類、抗跌 {n_res} 類。抗跌門檻：尾段報酬 &gt; {_pct_txt(thr_tail)} 且 '
                f'波段報酬 &gt; {_pct_txt(e["decline_pct"])}（尾段跌幅小於大盤尾段跌幅 × {C.RESILIENT_TAIL_LOSS_RATIO:g}，'
                '且整段跌幅小於大盤）。</p>')
            rows = []
            for _, r in q.iterrows():
                rows.append([
                    td(str(int(r["_rank"])), cls="r"),
                    td(f'<strong>{esc(_s(r["sector"]))}</strong>'),
                    td(badge(_s(r["badge"]), sm=True)),
                    td(_pct_span(r["tail_return_pct"]), cls="r"),
                    td(_pp_span(r["rel_tail_pct"]), cls="r"),
                    td(_pct_span(r["episode_return_pct"]), cls="r"),
                    td(_pp_span(r["rel_episode_pct"]), cls="r"),
                    td(_pct_span(r["post_trough_return_pct"]), cls="r"),
                    td(_pct_span(r["to_latest_return_pct"]), cls="r"),
                ])
            add(render_table(["排名", "類股", "類型", th("尾段報酬", "r"), th("相對大盤(尾段, pp)", "r"),
                              th("波段報酬", "r"), th("相對大盤(波段, pp)", "r"), th(f"低點後{post_n}日", "r"),
                              th(f"至 {md_(end_date)}", "r")], rows))

        # 龍頭股
        add(f'<h3 id="ep-{eid}-leaders">龍頭指標股</h3>')
        if q.empty:
            add('<p class="muted">無入選類股。</p>')
        elif lead.empty:
            add('<p class="muted">入選類股無對應之上市公司個股清單。</p>')
        else:
            add('<p class="panel-summary" style="display:block">'
                f'各入選類股取低點（{e["trough_date"]}）市值前 {C.LEADERS_PER_SECTOR} 大個股；市值＝低點收盤 × 已發行普通股數。'
                '★＝入選者中低點當日成交值最大；成交值名次＝在整個類股中的名次' +
                ('（改以低點當日成交值排序）' if C.LEADER_SORT == "turnover" else '') + '。</p>')
            add(leaders_grouped(cx, eid))
            add('<p class="note">個股標籤：<strong>逆勢上漲</strong>＝尾段報酬 &gt; 0；<strong>抗跌</strong>＝尾段跌幅小於大盤尾段跌幅×'
                f'{C.RESILIENT_TAIL_LOSS_RATIO:g} 且 波段跌幅小於大盤；其餘為「落後」。個股報酬以波段高點、尾段基準日、低點收盤計算。</p>')
            lead_secs = set(_s(x) for x in lead["sector"].tolist())
            miss = [_s(s) for s in q["sector"].tolist() if _s(s) not in lead_secs]
            if miss:
                add(f'<p class="note">註：類股 {"、".join(miss)} 無對應上市公司個股清單（證交所產業別無對應代碼），故無龍頭股。</p>')
        add('</section>')

    # ══════════════════════════════════════════════════════════════
    # 全部 33 類股排名（可切換波段 / 搜尋 / 篩選 / 排序）
    # ══════════════════════════════════════════════════════════════
    sec_no += 1
    add('<section id="sectors">')
    add(f'<h2><span class="hnum">{sec_no}</span>全部 33 類股排名</h2>')
    add('<p class="subhead">切換觸發波段、搜尋或依類型篩選；點欄位標題可排序。'
        '預設順序為入選類股依名次，其餘依尾段報酬由高到低。</p>')
    if not trig_rows:
        add('<p class="muted">無觸發波段，不產生類股排名。</p>')
    else:
        add('<div class="controls">')
        add('<div class="seg" data-seg="sectors" role="group" aria-label="選擇波段">')
        for k, e in enumerate(trig_rows):
            eid = str(int(e["episode_id"]))
            nq = len(ctx[eid]["q"])
            add(f'<button type="button" data-panel="sectors-{eid}" class="{"on" if k == 0 else ""}" '
                f'aria-pressed="{"true" if k == 0 else "false"}">E{eid}（{nq} 類入選）</button>')
        add('</div>')
        add('<input type="search" id="sec-search" placeholder="搜尋類股名稱…" aria-label="搜尋類股">')
        add('<select id="sec-badge" aria-label="依類型篩選"><option value="all">全部類型</option>'
            '<option value="qualified">入選（全部）</option><option value="逆勢上漲">逆勢上漲</option>'
            '<option value="抗跌">抗跌</option><option value="none">未入選</option></select>')
        add('</div>')
        for k, e in enumerate(trig_rows):
            eid = str(int(e["episode_id"]))
            cx = ctx[eid]
            post_n, q = cx["post_n"], cx["q"]
            s = ep_rows(sec_all, eid)
            if s.empty:
                continue
            s["_q"] = s["qualified"].map(_b)
            s["_rank"] = pd.to_numeric(s["rank"], errors="coerce")
            s = pd.concat([s[s["_q"]].sort_values("_rank"), s[~s["_q"]].sort_values("tail_return_pct", ascending=False)])
            rows, rats = [], []
            for _, r in s.iterrows():
                qual = _b(r["qualified"])
                btxt = _s(r["badge"]) if qual else "未入選"
                rk = r["_rank"]
                has_rk = qual and pd.notna(rk)
                rows.append([
                    td(str(int(rk)) if has_rk else f'<span class="muted">{DASH}</span>',
                       sort=(f"{rk:.0f}" if has_rk else ""), cls="r"),
                    td(f'<strong>{esc(_s(r["sector"]))}</strong>' if qual else esc(_s(r["sector"])), sort=_s(r["sector"])),
                    td(badge(btxt, sm=True), sort=btxt),
                    td(_pct_span(r["tail_return_pct"]), sort=_sn(r["tail_return_pct"]), cls="r"),
                    td(_pp_span(r["rel_tail_pct"]), sort=_sn(r["rel_tail_pct"]), cls="r"),
                    td(_pct_span(r["episode_return_pct"]), sort=_sn(r["episode_return_pct"]), cls="r"),
                    td(_pp_span(r["rel_episode_pct"]), sort=_sn(r["rel_episode_pct"]), cls="r"),
                    td(_pct_span(r["post_trough_return_pct"]), sort=_sn(r["post_trough_return_pct"]), cls="r"),
                    td(_pct_span(r["to_latest_return_pct"]), sort=_sn(r["to_latest_return_pct"]), cls="r"),
                ])
                rats.append(f'data-qual="{1 if qual else 0}" data-badge="{esc(_s(r["badge"]) if qual else "none")}" '
                            f'data-name="{esc(_s(r["sector"]))}"')
            headers = [
                sort_th("排名", 0, "num", "asc", "r"),
                sort_th("類股", 1, "text", "asc", ""),
                sort_th("類型", 2, "text", "asc", ""),
                sort_th("尾段報酬", 3, "num", "desc", "r"),
                sort_th("相對大盤(pp)", 4, "num", "desc", "r"),
                sort_th("波段報酬", 5, "num", "desc", "r"),
                sort_th("相對大盤(pp)", 6, "num", "desc", "r"),
                sort_th(f"低點後{post_n}日", 7, "num", "desc", "r"),
                sort_th(f"至 {md_(end_date)}", 8, "num", "desc", "r"),
            ]
            n_rise = int((q["badge"] == "逆勢上漲").sum()) if not q.empty else 0
            n_res = int((q["badge"] == "抗跌").sum()) if not q.empty else 0
            tail_ret = _f(e["tail_return_pct"])
            thr_tail = tail_ret * C.RESILIENT_TAIL_LOSS_RATIO if tail_ret is not None else None
            add(f'<div class="seg-panel" data-seg-group="sectors" data-panel="sectors-{eid}"{"" if k == 0 else " hidden"}>')
            add('<div class="panel-summary"><span>'
                f'E{eid}：尾段 {e["tail_start"]}～{e["tail_end"]}，大盤尾段 {_pct_txt(tail_ret)}、波段 {_pct_txt(e["decline_pct"])}；'
                f'入選 {len(q)} 類（逆勢上漲 {n_rise}、抗跌 {n_res}）。抗跌門檻：尾段報酬 &gt; {_pct_txt(thr_tail)} 且 '
                f'波段報酬 &gt; {_pct_txt(e["decline_pct"])}。</span>'
                f'<span class="count">顯示 {len(s)} / {len(s)} 類</span></div>')
            add(render_table(headers, rows, table_cls="tbl sortable sector-table", wrap_cls="tall", row_attrs=rats))
            add('</div>')
    add('</section>')

    # ══════════════════════════════════════════════════════════════
    # 龍頭指標股（可切換波段 / 篩選 / 搜尋 / 排序）
    # ══════════════════════════════════════════════════════════════
    sec_no += 1
    add('<section id="leaders">')
    add(f'<h2><span class="hnum">{sec_no}</span>龍頭指標股</h2>')
    add('<p class="subhead">每個入選類股取市值前 N 大個股；★＝入選者中低點當日成交值最大者。'
        '可切換波段、依類股／標籤篩選或搜尋代號與名稱；點欄位標題可排序。</p>')
    if not trig_rows:
        add('<p class="muted">無觸發波段，無龍頭股清單。</p>')
    else:
        add('<div class="controls">')
        add('<div class="seg" data-seg="leaders" role="group" aria-label="選擇波段">')
        for k, e in enumerate(trig_rows):
            eid = str(int(e["episode_id"]))
            cx = ctx[eid]
            add(f'<button type="button" data-panel="leaders-{eid}" class="{"on" if k == 0 else ""}" '
                f'aria-pressed="{"true" if k == 0 else "false"}">E{eid}（{len(cx["lead"])} 檔）</button>')
        add('</div>')
        add('<select id="lead-sector" aria-label="依類股篩選"><option value="">全部類股</option></select>')
        add('<select id="lead-badge" aria-label="依個股標籤篩選"><option value="all">全部標籤</option>'
            '<option value="逆勢上漲">逆勢上漲</option><option value="抗跌">抗跌</option>'
            '<option value="落後">落後</option></select>')
        add('<input type="search" id="lead-search" placeholder="搜尋類股、代號或名稱…" aria-label="搜尋龍頭股">')
        add('</div>')
        for k, e in enumerate(trig_rows):
            eid = str(int(e["episode_id"]))
            cx = ctx[eid]
            post_n, lead, q = cx["post_n"], cx["lead"], cx["q"]
            add(f'<div class="seg-panel" data-seg-group="leaders" data-panel="leaders-{eid}"{"" if k == 0 else " hidden"}>')
            add('<div class="panel-summary"><span>'
                f'E{eid}：低點 {e["trough_date"]}，入選 {len(q)} 類 → 龍頭股 {len(lead)} 檔'
                f'（每類市值前 {C.LEADERS_PER_SECTOR} 大；市值＝低點收盤 × 已發行股數）。</span>'
                f'<span class="count">顯示 {len(lead)} / {len(lead)} 檔</span></div>')
            if lead.empty:
                add('<p class="muted">無對應龍頭股。</p></div>')
                continue
            ld = lead.copy()
            ld["_ri"] = pd.to_numeric(ld["rank_in_sector"], errors="coerce")
            ld["_sr"] = pd.to_numeric(ld["sector_rank"], errors="coerce")
            ld = ld.sort_values(["_sr", "sector", "_ri"])
            headers = [
                sort_th("類股", 0, "text", "asc", ""),
                sort_th("#", 1, "num", "asc", "r"),
                th("代號 名稱"),
                sort_th("市值(十億)", 3, "num", "desc", "r"),
                sort_th("低點收盤", 4, "num", "desc", "r"),
                sort_th("成交值(億)", 5, "num", "desc", "r"),
                sort_th("成交值名次", 6, "num", "asc", "r"),
                sort_th("★", 7, "num", "desc", "c"),
                sort_th("尾段報酬", 8, "num", "desc", "r"),
                sort_th("波段報酬", 9, "num", "desc", "r"),
                sort_th(f"低點後{post_n}日", 10, "num", "desc", "r"),
                sort_th(f"至 {md_(end_date)}", 11, "num", "desc", "r"),
                th("個股標籤", "c"),
            ]
            rows, rats = [], []
            for _, r in ld.iterrows():
                sec = _s(r["sector"])
                lb = _s(r.get("leader_badge")) or "落後"
                is_top = _s(r.get("top_turnover")) == "★"
                dname = f'{sec} {_s(r["stock_id"])} {_s(r["stock_name"])}'
                rows.append([
                    td(f'<span class="lt-sector">{esc(sec)}</span>', sort=sec),
                    td(_num(r["rank_in_sector"], 0), sort=_sn(r["rank_in_sector"]), cls="r"),
                    f'<span class="sid">{esc(_s(r["stock_id"]))}</span><span class="sname">{esc(_s(r["stock_name"]))}</span>',
                    td(_num(r["market_cap_bn"], 1), sort=_sn(r["market_cap_bn"]), cls="r"),
                    td(_num(r["close_trough"], 2), sort=_sn(r["close_trough"]), cls="r"),
                    td(_num(r["turnover_trough_100m"], 1), sort=_sn(r["turnover_trough_100m"]), cls="r"),
                    td(_num(r["turnover_rank_sector"], 0), sort=_sn(r["turnover_rank_sector"]), cls="r"),
                    td('<span class="star">★</span>' if is_top else "", sort=("1" if is_top else "0"), cls="c"),
                    td(_pct_span(r["tail_return_pct"]), sort=_sn(r["tail_return_pct"]), cls="r"),
                    td(_pct_span(r["episode_return_pct"]), sort=_sn(r["episode_return_pct"]), cls="r"),
                    td(_pct_span(r["post_trough_return_pct"]), sort=_sn(r["post_trough_return_pct"]), cls="r"),
                    td(_pct_span(r["to_latest_return_pct"]), sort=_sn(r["to_latest_return_pct"]), cls="r"),
                    td(badge(lb, sm=True), cls="c"),
                ])
                rats.append(f'data-sector="{esc(sec)}" data-badge="{esc(lb)}" data-name="{esc(dname)}"')
            add(render_table(headers, rows, table_cls="tbl sortable leader-table", wrap_cls="tall", row_attrs=rats))
            add('</div>')
        add('<p class="note">★ 為入選者中低點當日成交值最大者；成交值名次為該股在整個類股當日成交值的排名。'
            '「落後」＝尾段報酬 ≤ 0 或未同時符合抗跌條件。市值以低點當日收盤 × 證交所 OpenAPI 最新已發行普通股數計算（非歷史股數）；'
            '當日無成交／停牌（收盤缺漏）者不納入排名。</p>')
    add('</section>')

    # ══════════════════════════════════════════════════════════════
    # 規則、參數與資料來源
    # ══════════════════════════════════════════════════════════════
    sec_no += 1
    add('<section id="rules">')
    add(f'<h2><span class="hnum">{sec_no}</span>規則、參數與資料來源</h2>')

    def ci(s):
        return f'<code class="inline">{esc(s)}</code>'

    ref_rule = (
        f'基準日＝當日往前 {C.CYCLE_LOOKBACK_DAYS} 個交易日內的最高收盤日（本波高點）；融資基準＝該日起最高之扣除 ETF 融資餘額。'
        if C.REFERENCE_MODE == "cycle" else
        '基準日＝所屬下跌波段的 zigzag 高點；融資基準＝波段內最高之扣除 ETF 融資餘額。')
    wantgoo_link = ('<a href="https://www.wantgoo.com/stock/margin-trading/exclude-etf/taiex" target="_blank" rel="noopener">'
                    '玩股網「扣除 ETF 資券進出行情」</a>')
    leader_rule = f'於每個入選類股中，以「低點當日收盤 × 已發行普通股數」計算市值，取前 {C.LEADERS_PER_SECTOR} 大' + \
                  ('（改以低點當日成交值排序）' if C.LEADER_SORT == "turnover" else '') + '。'

    add('<div class="rules-grid">')
    add('<div class="rule-card"><h3><span class="dot">1</span>條件（逐日評估）</h3><ul>'
        f'<li><strong>條件 A｜融資減少幅度 &gt; 大盤跌幅</strong>：同一基準日起算，{ci("－融資餘額變動% > －大盤跌幅%")}'
        f'（兩者皆為負值時，即融資減得比指數多）。{ref_rule}</li>'
        f'<li><strong>條件 B｜大盤融資維持率 &lt; {C.MAINTENANCE_THRESHOLD:g}%</strong>：採{ci("玩股網扣除 ETF")}的維持率'
        f'（{wantgoo_link}）。</li>'
        '<li><strong>訊號日</strong>：條件 A 且 條件 B 同時成立。</li></ul></div>')
    add('<div class="rule-card"><h3><span class="dot">2</span>下跌波段與尾段</h3><ul>'
        f'<li>加權指數收盤價 <strong>zigzag {C.ZIGZAG_PCT:g}%</strong>：自極值反轉 ≥ {C.ZIGZAG_PCT:g}% 確認一個高／低點；'
        f'相鄰「高點 → 低點」且跌幅 ≥ {C.MIN_DECLINE_PCT:g}% 者為一個下跌波段。</li>'
        f'<li><strong>尾段</strong>＝波段{tail_inline}。尾段內任一日為訊號日 → 該波段「觸發」。</li>'
        '<li>最後一個低點若尚未反轉達確認幅度，標記「低點暫定」並照常檢驗，於報告中註明。</li></ul></div>')
    add('<div class="rule-card"><h3><span class="dot">3</span>類股篩選（低點收盤事後驗證）</h3><ul>'
        '<li>尾段報酬 ＝ 類股指數低點收盤 ÷ 尾段前一日收盤 − 1；波段報酬 ＝ 類股指數低點收盤 ÷ 波段高點收盤 − 1。</li>'
        '<li><strong>逆勢上漲</strong>：尾段報酬 &gt; 0。</li>'
        f'<li><strong>抗跌</strong>：尾段跌幅 &lt; 大盤尾段跌幅 × {C.RESILIENT_TAIL_LOSS_RATIO:g}'
        f'（即尾段報酬 &gt; {C.RESILIENT_TAIL_LOSS_RATIO:g} × 大盤尾段報酬），且 波段報酬 &gt; 大盤波段報酬（整段跌幅小於大盤）。</li>'
        '<li>範圍：證交所 33 個上市類股指數（排除水泥窯製、塑膠化工、機電、電子工業等 4 個綜合類）。</li></ul></div>')
    add('<div class="rule-card"><h3><span class="dot">4</span>龍頭指標股</h3><ul>'
        f'<li>{leader_rule}</li>'
        '<li><strong>★</strong>＝入選者中低點當日成交值最大者；「成交值名次」＝該股在整個類股當日成交值的名次。</li>'
        '<li>個股標籤規則同類股，以波段高點、尾段基準日、低點收盤計算。</li></ul></div>')
    add('</div>')

    param_rows = [
        [ci("ZIGZAG_PCT"), f"{C.ZIGZAG_PCT:g}%", "zigzag 反轉確認幅度"],
        [ci("MIN_DECLINE_PCT"), f"{C.MIN_DECLINE_PCT:g}%", "列入下跌波段的最小跌幅"],
        [ci("REFERENCE_MODE"), esc(C.REFERENCE_MODE), "cycle＝本波高點起算；episode＝各波段高點起算"],
        [ci("CYCLE_LOOKBACK_DAYS"), str(C.CYCLE_LOOKBACK_DAYS), "cycle 模式回看交易日數"],
        [ci("MAINTENANCE_THRESHOLD"), f"&lt; {C.MAINTENANCE_THRESHOLD:g}%", "條件 B 門檻"],
        [ci("TAIL_DAYS"), str(C.TAIL_DAYS), "尾段長度（交易日）"],
        [ci("TAIL_INCLUDE_TROUGH"), esc(str(C.TAIL_INCLUDE_TROUGH)), "True＝尾段含低點當日；False＝不含低點當日"],
        [ci("RESILIENT_TAIL_LOSS_RATIO"), f"{C.RESILIENT_TAIL_LOSS_RATIO:g}", "抗跌：尾段跌幅須小於大盤尾段跌幅的此倍數"],
        [ci("MIN_ABS_TAIL_RETURN"), "無" if C.MIN_ABS_TAIL_RETURN is None else f"{C.MIN_ABS_TAIL_RETURN:g}%",
         "不額外限制尾段報酬下限" if C.MIN_ABS_TAIL_RETURN is None else "尾段報酬須達此下限"],
        [ci("POST_TROUGH_DAYS"), str(C.POST_TROUGH_DAYS), "低點後追蹤交易日數"],
        [ci("LEADERS_PER_SECTOR"), str(C.LEADERS_PER_SECTOR), "每類股龍頭股檔數"],
        [ci("LEADER_SORT"), esc(C.LEADER_SORT), "龍頭股排序依據（market_cap／turnover）"],
    ]
    add('<h3>參數設定</h3>')
    add(render_table(["參數", "設定", "說明"], param_rows))

    off_note = ""
    if off_min is not None:
        off_note = (f'僅作對照：測試區間最低 {_ratio_txt(off_min)}（{off_min_date}），'
                    + (f'整段未低於 {C.MAINTENANCE_THRESHOLD:g}%' if off_min >= C.MAINTENANCE_THRESHOLD
                       else f'曾低於 {C.MAINTENANCE_THRESHOLD:g}%'))
    src_rows = [
        ["加權指數日收盤", 'Yahoo Finance Chart API（<code class="inline">^TWII</code>；不足時以證交所 <code class="inline">MI_INDEX</code> 補齊）', end_date,
         "大盤走勢、zigzag 波段、條件 A 的大盤跌幅"],
        ["大盤融資維持率、融資餘額（扣除 ETF）",
         wantgoo_link + '（頁面後端 JSON：<code class="inline">/stock/-ETFA/margin-trading/historical-lending-balance</code>；直連受阻時經代理備援）',
         margin_latest_date,
         "條件 B 與條件 A 的融資餘額；平台以扣除 ETF 計算"
         + (f'；{end_date} 當日尚未更新' if margin_latest_date != end_date else '')],
        ["全市場融資餘額（含 ETF）",
         '<a href="https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockTotalMarginPurchaseShortSale" target="_blank" rel="noopener">FinMind TaiwanStockTotalMarginPurchaseShortSale</a>',
         end_date, "僅作對照（第 2 節「對照：含ETF融資減幅」），不參與判定"],
        ["官方全市場擔保維持率", '證交所「臺股儀表板」<code class="inline">BFIJ3U_TREND</code>（上市）', end_date,
         "僅作對照；含 ETF 且計算方式不同，與玩股網扣除 ETF 之維持率不可混用" + ("：" + off_note if off_note else "")],
        ["33 個上市類股指數", '證交所 <code class="inline">MI_INDEX?type=IND</code>（排除 4 個綜合類指數）', end_date,
         "類股篩選（尾段報酬、波段報酬）"],
        ["個股收盤價、成交值", '證交所 <code class="inline">MI_INDEX?type=ALL</code>', end_date, "龍頭股報酬與成交值"],
        ["上市公司產業別、已發行股數", '證交所 OpenAPI <code class="inline">t187ap03_L</code>', DASH,
         "個股對應類股、市值計算（最新股本快照）"],
    ]
    add('<h3>資料來源</h3>')
    add(render_table(["資料", "來源", "最新日期", "用途／備註"], src_rows))

    add('<h3>注意事項與限制</h3>')
    add('<ol class="caveats">')
    add(f'<li><strong>事後驗證</strong>：尾段（{tail_inline}）與類股／龍頭判定皆以已出現的低點為準；實務上訊號是在尾段內逐日出現'
        '（見各波段「條件逐日檢查」），但「這裡是尾段」需待低點確立後才能確認。'
        '低點暫定的波段（尚未反轉達 zigzag 確認幅度）若後續再破低，結果會改變。</li>')
    if off_min is not None:
        add(f'<li><strong>維持率口徑</strong>：條件 B 使用玩股網「扣除 ETF」大盤融資維持率；證交所官方全市場擔保維持率因含 ETF '
            f'且計算方式不同，數字明顯較高（同期最低 {_ratio_txt(off_min)}），兩者不可混用。</li>')
    if C.REFERENCE_MODE == "cycle":
        add(f'<li><strong>條件 A 基準</strong>：採「本波高點」（當日往前 {C.CYCLE_LOOKBACK_DAYS} 個交易日內最高收盤）起算，'
            '同一波跌勢中的反彈段仍共用本波高點與融資高點；若改以各波段自身高點起算（<code class="inline">--reference episode</code>），'
            '反彈後再破底的波段會因融資減幅未超過自身波段跌幅而不觸發，結果可能不同。</li>')
    else:
        add('<li><strong>條件 A 基準</strong>：採各下跌波段自身高點起算；若改以本波高點起算（<code class="inline">--reference cycle</code>），'
            '反彈後再破底的波段可能改列為觸發，結果可能不同。</li>')
    add('<li><strong>市值快照</strong>：龍頭股市值以低點當日收盤 × 證交所 OpenAPI 最新「已發行普通股數」計算，非低點當日之歷史股數；'
        '上市未滿或當日無成交／停牌個股（收盤價缺漏）不納入市值排名。</li>')
    add('<li><strong>類股對應</strong>：個股依證交所「產業別代碼」對應 33 類股指數；樣本期間「化學生技醫療」類指數'
        '無對應產業別代碼 07 之上市公司，故無龍頭股清單。</li>')
    add('<li><strong>龍頭股 ≠ 強勢股</strong>：龍頭指標股是各入選類股的市值前 '
        f'{C.LEADERS_PER_SECTOR} 大，表內同時標示其尾段／波段報酬與標籤，供判斷類股強度是否由龍頭帶動。</li>')
    if margin_latest_date != end_date:
        add(f'<li><strong>資料缺漏</strong>：{end_date} 玩股網尚未更新融資餘額與維持率（最新至 {margin_latest_date}），'
            f'當日條件無法判定；全市場融資餘額（FinMind）及指數則已更新至 {end_date}。</li>')
    else:
        add(f'<li><strong>資料更新</strong>：融資餘額與維持率已更新至 {end_date}。</li>')
    add('</ol>')

    # 重新產生
    add('<div class="card" style="margin-top:16px">')
    add('<h3 style="margin-top:0">重新產生</h3>')
    add('<pre class="code">python run_all.py                      # 抓資料 → 計算 → 篩選 → 產生 report.md 與 index.html\n'
        'python run_all.py --reference episode  # 條件 A 改以各波段自身高點起算\n'
        'python run_all.py --threshold 145 --tail-days 5 --resilient-ratio 0.5\n'
        'python webpage.py                      # 只重讀 output/ 的 CSV 重新產生本網頁\n'
        'python report.py                       # 只重讀 output/ 的 CSV 重新產生 report.md</pre>')
    add('<p class="note" style="margin-top:8px">參數定義在 <code class="inline">config.py</code>；'
        '多數可用 <code class="inline">run_all.py</code> 命令列參數覆蓋（<code class="inline">--start</code>、<code class="inline">--end</code>、'
        '<code class="inline">--reference</code>、<code class="inline">--threshold</code>、<code class="inline">--tail-days</code>、'
        '<code class="inline">--resilient-ratio</code>、<code class="inline">--leaders</code>、<code class="inline">--leader-sort</code>、'
        '<code class="inline">--refresh</code>）。完整說明見 <code class="inline">README.md</code>。</p>')
    files = [("report.md", "文字報告"), ("index.html", "本網頁"), ("episodes.csv", "波段彙總"),
             ("episode_daily.csv", "波段逐日明細"), ("daily_metrics.csv", "分析區間逐日指標"),
             ("pivots.csv", "zigzag 轉折點"), ("sectors_all.csv", "33 類股排名"),
             ("sectors_qualified.csv", "入選類股"), ("leaders.csv", "龍頭指標股")]
    add('<div class="file-chips">' + "".join(
        f'<a href="{fname}" download>{esc(fname)}<span class="muted" style="font-weight:500">（{esc(lbl)}）</span></a>'
        for fname, lbl in files) + '</div>')
    add('</div>')
    add('</section>')
    add('</main>')

    add('<footer><div class="wrap">'
        f'<b>大跌後選股：融資去槓桿 × 尾段逆勢類股</b>｜網頁由 <code class="inline">webpage.py</code> 依 <code class="inline">output/</code> 資料自動產生'
        f'（{now} UTC+8）。<br>資料來源：Yahoo Finance（^TWII）、玩股網（-ETFA 扣除 ETF 融資）、臺灣證券交易所、FinMind。'
        '本頁僅供研究參考，不構成投資建議；規則為事後驗證，資料限制請見「規則與資料」。</div></footer>')

    # ── 內嵌 CSS / JS / JSON，輸出單一 HTML ─────────────────────
    with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
        css = f.read()
    with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
        js = f.read()
    data_json = json.dumps(_clean_json(payload), ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    title = f"大跌後選股｜融資去槓桿 × 尾段逆勢類股（{start_date}～{end_date}）"
    page = (TEMPLATE.replace("__TITLE__", esc(title))
            .replace("__CSS__", css)
            .replace("__BODY__", "\n".join(body))
            .replace("__DATA__", data_json)
            .replace("__JS__", js))
    out = os.path.join(OUT_DIR, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"[webpage] 已產生 {out}（{len(page):,} 字元，資料 {len(data_json):,} 字元）")
    return out


def main():
    return build()


if __name__ == "__main__":
    main()





