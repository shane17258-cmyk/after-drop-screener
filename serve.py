# -*- coding: utf-8 -*-
"""
本機靜態伺服器：提供 output/ 的儀表板網頁與 CSV 下載。

用法：
  python serve.py                              # http://127.0.0.1:8765/
  python serve.py --port 9000 --bind 0.0.0.0   # 開放同網段裝置連線（請留意防火牆）

- 只讀取 output/，每次請求直接讀檔（Cache-Control: no-store），
  run_all.py / webpage.py 重新產生 index.html 後重新整理即可看到新版。
- 按 Ctrl+C 停止。
"""
import argparse
import functools
import http.server
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output")


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, fmt, *args):
        try:
            sys.stderr.write("[serve] %s - %s\n" % (self.address_string(), fmt % args))
        except Exception:
            pass


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="大跌後選股：本機網頁伺服器")
    ap.add_argument("--port", type=int, default=8765, help="連接埠（預設 8765）")
    ap.add_argument("--bind", default="127.0.0.1", help="綁定位址（預設 127.0.0.1，僅本機可連）")
    args = ap.parse_args(argv)
    if not os.path.exists(os.path.join(OUT_DIR, "index.html")):
        print("[serve] 找不到 output/index.html，請先執行 python run_all.py")
        return 1
    handler = functools.partial(Handler, directory=OUT_DIR)
    try:
        with http.server.ThreadingHTTPServer((args.bind, args.port), handler) as srv:
            host = "127.0.0.1" if args.bind in ("0.0.0.0", "::") else args.bind
            print(f"[serve] 網頁：http://{host}:{args.port}/  （Ctrl+C 停止）", flush=True)
            srv.serve_forever()
    except OSError as e:
        print(f"[serve] 無法啟動（{e}）")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
