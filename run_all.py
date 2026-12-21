# -*- coding: utf-8 -*-
"""
一鍵執行：抓資料 → 計算訊號 → 類股／龍頭篩選 → 產生報告 → 產生互動網頁。

用法：
  python run_all.py                          # 以 config.py 預設值執行（測試區間 2026-10-01 ~ 最新資料日）
  python run_all.py --refresh                # 忽略快取，重新抓取所有資料
  python run_all.py --start 2026-10-01 --end 2026-12-21
  python run_all.py --reference episode      # 條件 A 改用各波段自身高點起算
  python run_all.py --threshold 160 --tail-days 10 --resilient-ratio 0.5
"""
import argparse
import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


def _utf8_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main(argv=None):
    _utf8_console()
    p = argparse.ArgumentParser(description="大跌後選股：融資去槓桿 × 尾段逆勢類股 篩選")
    p.add_argument("--start", help="分析起始日 YYYY-MM-DD（預設 config.ANALYSIS_START）")
    p.add_argument("--end", help="分析截止日 YYYY-MM-DD（預設：最新資料日）")
    p.add_argument("--reference", choices=["cycle", "episode"],
                   help="條件 A 基準：cycle=本波高點起算；episode=各下跌波段自身高點起算")
    p.add_argument("--threshold", type=float, help="條件 B：大盤融資維持率門檻（%%）")
    p.add_argument("--tail-days", type=int, help="尾段 = 低點前 N 個交易日（含低點）")
    p.add_argument("--resilient-ratio", type=float, help="抗跌：尾段跌幅須小於大盤尾段跌幅 × 此倍數")
    p.add_argument("--leaders", type=int, help="每類股取市值前 N 大龍頭股")
    p.add_argument("--leader-sort", choices=["market_cap", "turnover"], help="龍頭股排序依據")
    p.add_argument("--refresh", action="store_true", help="忽略快取，重新抓取所有資料")
    args = p.parse_args(argv)

    import config as C
    if args.start:
        C.ANALYSIS_START = args.start
    if args.end:
        C.ANALYSIS_END = args.end
    if args.reference:
        C.REFERENCE_MODE = args.reference
    if args.threshold is not None:
        C.MAINTENANCE_THRESHOLD = args.threshold
    if args.tail_days is not None:
        C.TAIL_DAYS = args.tail_days
    if args.resilient_ratio is not None:
        C.RESILIENT_TAIL_LOSS_RATIO = args.resilient_ratio
    if args.leaders is not None:
        C.LEADERS_PER_SECTOR = args.leaders
    if args.leader_sort:
        C.LEADER_SORT = args.leader_sort
    if args.refresh and "--refresh" not in sys.argv:
        sys.argv.append("--refresh")

    t0 = time.time()
    print("=" * 72)
    print(f" 大跌後選股｜分析區間 {C.ANALYSIS_START} ~ {C.ANALYSIS_END or '最新資料日'}｜"
          f"基準 {C.REFERENCE_MODE}｜維持率 < {C.MAINTENANCE_THRESHOLD:g}%｜尾段 {C.TAIL_DAYS} 日")
    print("=" * 72)

    print("\n[1/5] 抓取資料…")
    import fetch_data as F
    F.main()

    print("\n[2/5] 計算大盤條件、波段與訊號…")
    import analyze as A
    A.main()

    print("\n[3/5] 類股篩選與龍頭指標股…")
    import screen as S
    S.main()

    print("\n[4/5] 產生報告…")
    import report as R
    out = R.main()

    print("\n[5/5] 產生互動網頁…")
    import webpage as W
    html_out = W.main()

    print("\n" + "=" * 72)
    print(f"完成，用時 {time.time() - t0:.1f} 秒。")
    print(f"  報告：{out}")
    print(f"  網頁：{html_out}")
    print("=" * 72)
    return out


if __name__ == "__main__":
    main()
