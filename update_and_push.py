# -*- coding: utf-8 -*-
"""
每天自動更新並發佈到 GitHub Pages。

流程：
  1. 執行 run_all.py：抓最新資料 → 重算 → 產生 output/report.md 與 output/index.html
  2. 把 output/ 同步到 docs/（GitHub Pages 發佈目錄；含 .nojekyll）
  3. git add -A；有變更就 commit 並 push 到 origin main
     → GitHub Pages 偵測到 main 分支更新後會自動重建網站

用法：
  python update_and_push.py            # 完整更新並 push
  python update_and_push.py --no-push  # 只更新並同步 docs/、commit，不 push

需求：git 已設定好可推送的 origin 與 GitHub 憑證（Windows 上的 Git Credential Manager）。
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
TPE = timezone(timedelta(hours=8))


def _utf8_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _git(args, env=None, check=False):
    cmd = [shutil.which("git") or "git"] + args
    e = os.environ.copy()
    e["GIT_TERMINAL_PROMPT"] = "0"
    e.setdefault("GCM_INTERACTIVE", "never")
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=BASE_DIR, env=e, check=check)


def run_pipeline():
    print("[update] 執行 run_all.py …", flush=True)
    r = subprocess.run([sys.executable, os.path.join(BASE_DIR, "run_all.py")], cwd=BASE_DIR)
    if r.returncode != 0:
        raise SystemExit(f"[update] run_all.py 失敗（exit {r.returncode}）")


def sync_docs():
    """把 output/ 的檔案鏡像到 docs/，並確保 .nojekyll 存在。"""
    os.makedirs(DOCS_DIR, exist_ok=True)
    for name in os.listdir(DOCS_DIR):
        p = os.path.join(DOCS_DIR, name)
        if name == ".nojekyll":
            continue
        if os.path.isdir(p):
            shutil.rmtree(p)
        else:
            os.remove(p)
    n = 0
    for name in sorted(os.listdir(OUT_DIR)):
        src = os.path.join(OUT_DIR, name)
        if not os.path.isfile(src):
            continue
        shutil.copy2(src, os.path.join(DOCS_DIR, name))
        n += 1
    with open(os.path.join(DOCS_DIR, ".nojekyll"), "w", encoding="utf-8"):
        pass
    print(f"[update] 已同步 {n} 個檔案到 docs/（GitHub Pages 發佈目錄）", flush=True)


def commit_and_push(no_push=False):
    _git(["add", "-A"])
    staged = _git(["diff", "--cached", "--quiet"])
    if staged.returncode == 0:
        print("[update] 沒有變更，略過 commit / push", flush=True)
        return
    now = datetime.now(TPE)
    msg = f"每日更新 {now.strftime('%Y-%m-%d %H:%M')}（UTC+8）"
    r = _git(["commit", "-m", msg])
    if r.returncode != 0:
        raise SystemExit("[update] git commit 失敗")
    print(f"[update] 已 commit：{msg}", flush=True)
    if no_push:
        print("[update] --no-push：略過 push", flush=True)
        return
    r = _git(["push", "origin", "HEAD:main"])
    if r.returncode != 0:
        raise SystemExit("[update] git push 失敗（請檢查網路或 GitHub 憑證）")
    print("[update] 已 push 到 origin/main；GitHub Pages 會自動重建網站", flush=True)


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(description="每天自動更新並發佈到 GitHub Pages")
    ap.add_argument("--no-push", action="store_true", help="不 push，只更新、同步 docs/ 並 commit")
    ap.add_argument("--sync-only", action="store_true", help="只重新同步 docs/ 並 commit/push（不重跑 run_all.py）")
    args = ap.parse_args(argv)
    t0 = time.time()
    if not args.sync_only:
        run_pipeline()
    sync_docs()
    commit_and_push(no_push=args.no_push)
    print(f"[update] 完成，用時 {time.time() - t0:.1f} 秒", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
