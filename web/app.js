/* 大跌後選股｜互動網頁腳本（無外部相依，由 webpage.py 內嵌到 output/index.html） */
(function () {
  "use strict";

  var dataEl = document.getElementById("report-data");
  if (!dataEl) return;
  var DATA = JSON.parse(dataEl.textContent);
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  var clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };
  var mmdd = function (d) { return d ? d.slice(5, 7) + "/" + d.slice(8, 10) : "—"; };
  var escHtml = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var fmt = function (v, d) {
    if (v == null || !isFinite(v)) return "—";
    return Number(v).toLocaleString("zh-TW", { minimumFractionDigits: d == null ? 2 : d, maximumFractionDigits: d == null ? 2 : d });
  };
  var fmtInt = function (v) { return fmt(v, 0); };
  var pct = function (v, d) {
    if (v == null || !isFinite(v)) return "—";
    var s = Number(v).toFixed(d == null ? 2 : d);
    return (v > 0 ? "+" : "") + s + "%";
  };

  /* ─────────────────────────────────────────────────────────
     1. 目錄 scrollspy
     ───────────────────────────────────────────────────────── */
  function initNav() {
    var links = $$("#toc a[href^='#']");
    var secs = links.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); }).filter(Boolean);
    if (!secs.length) return;
    function spy() {
      var y = window.scrollY + 120;
      var cur = secs[0];
      secs.forEach(function (s) { if (s.offsetTop <= y) cur = s; });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) cur = secs[secs.length - 1];
      links.forEach(function (a) { a.classList.toggle("active", a.getAttribute("href") === "#" + cur.id); });
    }
    window.addEventListener("scroll", spy, { passive: true });
    window.addEventListener("resize", spy);
    spy();
  }

  /* ─────────────────────────────────────────────────────────
     2. 走勢圖（SVG，無外部函式庫）
     ───────────────────────────────────────────────────────── */
  function initChart() {
    var host = document.getElementById("chart");
    var tip = document.getElementById("chart-tip");
    if (!host || !tip || !DATA.chart) return;
    var D = DATA.chart;
    var meta = DATA.meta || {};
    var dates = D.dates || [];
    var n = dates.length;
    if (!n) { host.innerHTML = '<p class="muted">無走勢資料</p>'; return; }
    var NS = "http://www.w3.org/2000/svg";
    var lastW = -1;

    function el(tag, attrs, parent) {
      var e = document.createElementNS(NS, tag);
      if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      if (parent) parent.appendChild(e);
      return e;
    }
    function txt(parent, x, y, str, attrs) {
      var t = el("text", Object.assign({ x: x, y: y }, attrs || {}), parent);
      t.textContent = str;
      return t;
    }
    function extent(arr) {
      var lo = Infinity, hi = -Infinity;
      arr.forEach(function (v) { if (v != null && isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
      if (!isFinite(lo)) return [0, 1];
      if (lo === hi) { lo -= 1; hi += 1; }
      return [lo, hi];
    }
    function niceScale(lo, hi, count) {
      if (!isFinite(lo) || !isFinite(hi)) return { lo: 0, hi: 1, step: 1 };
      if (lo === hi) { lo -= 1; hi += 1; }
      var span = hi - lo;
      var raw = span / Math.max(1, count);
      var mag = Math.pow(10, Math.floor(Math.log10(raw)));
      var norm = raw / mag;
      var mult = norm <= 1 ? 1 : (norm <= 2 ? 2 : (norm <= 2.5 ? 2.5 : (norm <= 5 ? 5 : 10)));
      var step = mult * mag;
      return { lo: Math.floor(lo / step) * step, hi: Math.ceil(hi / step) * step, step: step };
    }
    function tickList(lo, hi, step) {
      var out = [];
      var k0 = Math.round(lo / step), k1 = Math.round(hi / step);
      for (var k = k0; k <= k1; k++) out.push(Number((k * step).toFixed(10)));
      return out;
    }
    function pathFrom(pts, parent, attrs) {
      var d = "", pen = false;
      pts.forEach(function (p) {
        if (!p) { pen = false; return; }
        d += (pen ? "L" : "M") + p[0].toFixed(2) + " " + p[1].toFixed(2);
        pen = true;
      });
      if (d) el("path", Object.assign({ d: d }, attrs || {}), parent);
    }
    function annulus(parent, cx, cy, r, cls) {
      el("circle", Object.assign({ cx: cx, cy: cy, r: r, fill: "none", "stroke-width": 1.6 }, cls || {}), parent);
    }

    function render() {
      var W = Math.max(300, Math.floor(host.clientWidth));
      if (!W || W === lastW) return;
      lastW = W;
      tip.hidden = true;
      host.innerHTML = "";
      var compact = W < 660;
      var M = { top: 20, right: 12, bottom: 26, left: compact ? 48 : 58 };
      var innerW = W - M.left - M.right;
      var PH = compact ? [175, 96, 76] : [236, 126, 96];
      var GAP = compact ? 20 : 26;
      var top = [M.top, M.top + PH[0] + GAP, M.top + PH[0] + GAP + PH[1] + GAP];
      var innerH = PH[0] + PH[1] + PH[2] + GAP * 2;
      var H = M.top + innerH + M.bottom;
      var svg = el("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H, role: "img", "aria-label": "加權指數、大盤融資維持率與扣除 ETF 融資餘額走勢圖" });
      host.appendChild(svg);

      var x = function (i) { return n > 1 ? M.left + (i / (n - 1)) * innerW : M.left + innerW / 2; };
      var stepX = n > 1 ? innerW / (n - 1) : innerW;

      /* ── 面板 1：加權指數 ── */
      var ce = extent(D.close);
      var cr = ce[1] - ce[0];
      var c1 = ce[0] - cr * 0.08, c2 = ce[1] + cr * 0.16;
      var ys1 = function (v) { return top[0] + (c2 - v) / (c2 - c1) * PH[0]; };
      var g1 = niceScale(c1, c2, compact ? 3 : 4);
      tickList(g1.lo, g1.hi, g1.step).forEach(function (v) {
        var y = ys1(v);
        if (y < top[0] - 0.5 || y > top[0] + PH[0] + 0.5) return;
        el("line", { x1: M.left, x2: M.left + innerW, y1: y, y2: y, "class": "c-grid" }, svg);
        txt(svg, M.left - 8, y + 3.5, fmtInt(v), { "text-anchor": "end", "class": "c-axis" });
      });
      txt(svg, M.left - 8, top[0] - 6, "指數", { "text-anchor": "end", "class": "c-unit" });

      /* 標籤寬度估算（CJK 約 1em、其餘約 0.58em）與已放置標籤佔位，用於避免文字重疊 */
      function estW(str, fs) {
        var w = 0;
        for (var k = 0; k < str.length; k++) w += str.charCodeAt(k) >= 0x2e80 ? fs : fs * 0.58;
        return w;
      }
      var labelBoxes = [];

      (D.episodes || []).forEach(function (ep) {
        var i0 = dates.indexOf(ep.tail_start), i1 = dates.indexOf(ep.tail_end);
        if (i0 < 0 || i1 < 0) return;
        var xa = Math.max(M.left, x(i0) - stepX / 2);
        var xb = Math.min(M.left + innerW, x(i1) + stepX / 2);
        el("rect", { x: xa, y: top[0], width: Math.max(0, xb - xa), height: PH[0], rx: 2,
          fill: ep.triggered ? "rgba(217,119,6,0.14)" : "rgba(100,116,139,0.10)" }, svg);
        if (xb - xa >= 44) {
          var bl = "E" + ep.id + " 尾段", bx = (xa + xb) / 2, bw = estW(bl, 10.5);
          txt(svg, bx, top[0] + 14, bl, { "text-anchor": "middle", "class": "c-tail-lab" + (ep.triggered ? " trig" : "") });
          labelBoxes.push({ x0: bx - bw / 2, x1: bx + bw / 2, y: top[0] + 14 });
        }
      });

      pathFrom(D.close.map(function (v, i) { return v == null ? null : [x(i), ys1(v)]; }), svg, { "class": "c-line-idx" });

      /* 訊號日：尾段內＝琥珀色實心點＋外圈；非尾段＝空心點 */
      dates.forEach(function (d, i) {
        if (!D.signal[i] || D.close[i] == null) return;
        var cx = x(i), cy = ys1(D.close[i]);
        if (D.isTail[i]) {
          el("circle", { cx: cx, cy: cy, r: 7.5, fill: "rgba(217,119,6,0.16)", stroke: "#d97706", "stroke-width": 1.5 }, svg);
          el("circle", { cx: cx, cy: cy, r: 2.6, fill: "#d97706" }, svg);
        } else {
          el("circle", { cx: cx, cy: cy, r: 4.2, fill: "#ffffff", stroke: "#d97706", "stroke-width": 1.6 }, svg);
        }
      });

      /* 轉折點 */
      (D.pivots || []).forEach(function (p) {
        var i = dates.indexOf(p.date);
        if (i < 0) return;
        var px = x(i), py = ys1(p.price), isH = p.type === "H";
        el("circle", { cx: px, cy: py, r: 4.6, fill: "#ffffff", stroke: isH ? "#b91c1c" : "#0f766e", "stroke-width": 2 }, svg);
        var label = (isH ? "高 " : "低 ") + mmdd(p.date) + (p.confirmed ? "" : "（暫定）");
        var fs = 11, lw = estW(label, fs), pad = 4;
        var anchor = "middle", lx = px, x0 = px - lw / 2, x1 = px + lw / 2;
        if (x0 < M.left + 1) { anchor = "start"; lx = Math.max(M.left + 1, px - 3); x0 = lx; x1 = lx + lw; }
        else if (x1 > M.left + innerW - 1) { anchor = "end"; lx = Math.min(M.left + innerW - 1, px + 3); x1 = lx; x0 = lx - lw; }
        /* 預設：高點標在點上方、低點標在點下方；超出面板或與已放置標籤重疊時換到另一側 */
        var cands = (isH ? [py - 10, py + 18, py + 31] : [py + 17, py - 11, py - 26]).filter(function (y) {
          return y > top[0] + 11 && y < top[0] + PH[0] - 2;
        });
        if (!cands.length) cands = [isH ? py - 10 : py + 17];
        var ly = cands[cands.length - 1];
        for (var ci = 0; ci < cands.length; ci++) {
          var cy2 = cands[ci];
          var hit = labelBoxes.some(function (b) {
            return x0 < b.x1 + pad && x1 > b.x0 - pad && Math.abs(cy2 - b.y) < 12.5;
          });
          if (!hit) { ly = cy2; break; }
        }
        txt(svg, lx, ly, label, { "text-anchor": anchor, "class": "c-piv " + (isH ? "h" : "l") });
        labelBoxes.push({ x0: x0, x1: x1, y: ly });
      });

      /* ── 面板 2：大盤融資維持率 ── */
      var mr = D.mr || [];
      var me = extent(mr);
      var lo2 = Math.min(me[0] - 4, (meta.threshold || 140) - 8);
      var hi2 = Math.max(me[1] + 4, (meta.threshold || 140) + 10);
      var g2 = niceScale(lo2, hi2, compact ? 3 : 4);
      lo2 = g2.lo; hi2 = g2.hi;
      var ys2 = function (v) { return top[1] + (hi2 - v) / (hi2 - lo2) * PH[1]; };
      tickList(lo2, hi2, g2.step).forEach(function (v) {
        var y = ys2(v);
        el("line", { x1: M.left, x2: M.left + innerW, y1: y, y2: y, "class": "c-grid" }, svg);
        txt(svg, M.left - 8, y + 3.5, fmt(v, 0) + "%", { "text-anchor": "end", "class": "c-axis" });
      });
      var yThr = clamp(ys2(meta.threshold), top[1], top[1] + PH[1]);
      el("rect", { x: M.left, y: yThr, width: innerW, height: top[1] + PH[1] - yThr, fill: "rgba(220,38,38,0.06)" }, svg);
      el("line", { x1: M.left, x2: M.left + innerW, y1: yThr, y2: yThr, stroke: "#dc2626", "stroke-width": 1.2, "stroke-dasharray": "5 4", opacity: 0.8 }, svg);
      txt(svg, M.left + 6, Math.min(yThr + 14, top[1] + PH[1] - 5), "門檻 " + fmt(meta.threshold, 0) + "%", { "class": "c-note" });
      pathFrom(mr.map(function (v, i) { return v == null ? null : [x(i), ys2(v)]; }), svg, { "class": "c-line-mr" });

      /* 最低維持率標註 */
      var mi = -1, mv = Infinity;
      mr.forEach(function (v, i) { if (v != null && isFinite(v) && v < mv) { mv = v; mi = i; } });
      if (mi >= 0) {
        var mxp = x(mi), myp = ys2(mv);
        el("circle", { cx: mxp, cy: myp, r: 3.6, fill: "#b91c1c", stroke: "#ffffff", "stroke-width": 1.5 }, svg);
        var mAnchor = mxp > M.left + innerW * 0.62 ? "end" : "start";
        var mlx = mxp + (mAnchor === "start" ? 7 : -7);
        var mly = myp + 14;
        if (mly > top[1] + PH[1] - 4) mly = myp - 8;
        txt(svg, mlx, mly, "最低 " + fmt(mv, 2) + "%（" + mmdd(dates[mi]) + "）", { "text-anchor": mAnchor, "class": "c-note" });
      }

      /* 訊號日的維持率點 */
      dates.forEach(function (d, i) {
        if (!D.signal[i] || mr[i] == null) return;
        el("circle", { cx: x(i), cy: ys2(mr[i]), r: 3.9, fill: "#d97706", stroke: "#ffffff", "stroke-width": 1.4 }, svg);
      });

      if (mr[n - 1] == null) {
        txt(svg, M.left + innerW - 2, top[1] + 12, mmdd(dates[n - 1]) + " 融資資料未更新",
          { "text-anchor": "end", "class": "c-note" });
      }

      /* ── 面板 3：扣除 ETF 融資餘額（億元） ── */
      var mb = D.mb || [];
      var be = extent(mb);
      var br = be[1] - be[0];
      var b1 = be[0] - br * 0.10, b2 = be[1] + br * 0.22;
      var ys3 = function (v) { return top[2] + (b2 - v) / (b2 - b1) * PH[2]; };
      var g3 = niceScale(b1, b2, compact ? 3 : 4);
      tickList(g3.lo, g3.hi, g3.step).forEach(function (v) {
        var y = ys3(v);
        if (y < top[2] - 0.5 || y > top[2] + PH[2] + 0.5) return;
        el("line", { x1: M.left, x2: M.left + innerW, y1: y, y2: y, "class": "c-grid" }, svg);
        txt(svg, M.left - 8, y + 3.5, fmtInt(v), { "text-anchor": "end", "class": "c-axis" });
      });
      txt(svg, M.left - 8, top[2] - 6, "億元", { "text-anchor": "end", "class": "c-unit" });
      var valid = [];
      mb.forEach(function (v, i) { if (v != null && isFinite(v)) valid.push([x(i), ys3(v)]); });
      if (valid.length > 1) {
        var dLine = valid.map(function (p, k) { return (k ? "L" : "M") + p[0].toFixed(2) + " " + p[1].toFixed(2); }).join("");
        var base = top[2] + PH[2];
        var dArea = dLine + "L" + valid[valid.length - 1][0].toFixed(2) + " " + base + "L" + valid[0][0].toFixed(2) + " " + base + "Z";
        el("path", { d: dArea, fill: "rgba(13,148,136,0.10)" }, svg);
        el("path", { d: dLine, fill: "none", "class": "c-line-mb" }, svg);
      }
      var bi = -1, bv = -Infinity;
      mb.forEach(function (v, i) { if (v != null && isFinite(v) && v > bv) { bv = v; bi = i; } });
      if (bi >= 0) {
        var bxp = x(bi), byp = ys3(bv);
        el("circle", { cx: bxp, cy: byp, r: 3.6, fill: "#0f766e", stroke: "#ffffff", "stroke-width": 1.5 }, svg);
        var bAnchor = bxp > M.left + innerW - 130 ? "end" : "start";
        txt(svg, bxp + (bAnchor === "start" ? 7 : -7), byp + 3.5,
          "最高 " + fmt(bv, 1) + " 億（" + mmdd(dates[bi]) + "）", { "text-anchor": bAnchor, "class": "c-note" });
      }

      /* ── X 軸 ── */
      var xStep = Math.max(1, Math.ceil(n / (compact ? 5 : 10)));
      var xi = [];
      for (var k = 0; k < n; k += xStep) xi.push(k);
      if (xi[xi.length - 1] !== n - 1) {
        if (n - 1 - xi[xi.length - 1] < xStep * 0.6) xi.pop();
        xi.push(n - 1);
      }
      xi.forEach(function (i) {
        var anchor = i === 0 ? "start" : (i === n - 1 ? "end" : "middle");
        txt(svg, x(i), top[2] + PH[2] + 17, mmdd(dates[i]), { "text-anchor": anchor, "class": "c-axis" });
      });

      /* ── 互動：十字線 + tooltip ── */
      var hoverG = el("g", { visibility: "hidden" }, svg);
      var hLine = el("line", { y1: top[0], y2: top[2] + PH[2], "class": "c-cross" }, hoverG);
      var hDot1 = el("circle", { r: 4.8, "class": "c-hdot" }, hoverG);
      var hDot2 = el("circle", { r: 4.8, "class": "c-hdot" }, hoverG);
      var hDot3 = el("circle", { r: 4.8, "class": "c-hdot" }, hoverG);
      var overlay = el("rect", { x: M.left, y: top[0], width: innerW, height: innerH, fill: "transparent", "pointer-events": "all", style: "cursor:crosshair;touch-action:pan-y" }, svg);

      function placeDot(dot, cx, cy) {
        if (cy == null || !isFinite(cy)) { dot.setAttribute("visibility", "hidden"); return; }
        dot.setAttribute("visibility", "visible");
        dot.setAttribute("cx", cx); dot.setAttribute("cy", cy);
      }
      function hide() {
        hoverG.setAttribute("visibility", "hidden");
        tip.hidden = true;
      }
      function showTip(i, px, py) {
        var d = dates[i];
        var head = d;
        if (D.signal[i]) head += D.isTail[i] ? " · 尾段內訊號日" : " · 非尾段訊號日";
        else if (D.isTail[i]) head += " · 尾段";
        var html = '<div class="tip-date">' + head + "</div>";
        html += '<div class="tip-row"><span>加權指數</span><b>' + fmt(D.close[i], 2) + "</b></div>";
        if (D.idxDecl[i] != null) html += '<div class="tip-row"><span>指數自基準高點</span><b>' + pct(D.idxDecl[i]) + "</b></div>";
        html += '<div class="tip-row"><span>大盤融資維持率</span><b>' + (mr[i] == null ? "未更新" : fmt(mr[i], 2) + "%") + "</b></div>";
        html += '<div class="tip-row"><span>扣除 ETF 融資餘額</span><b>' + (mb[i] == null ? "未更新" : fmt(mb[i], 1) + " 億") + "</b></div>";
        if (D.mDecl[i] != null) html += '<div class="tip-row"><span>融資減幅（自基準）</span><b>' + pct(D.mDecl[i]) + "</b></div>";
        if (mr[i] == null) {
          html += '<div class="tip-note">當日融資資料尚未更新，條件無法判定</div>';
        } else if (D.condA[i] == null && D.condB[i] == null) {
          html += '<div class="tip-note">非下跌波段期間（episode 模式不判定條件）</div>';
        } else if (D.condA[i] != null) {
          html += '<div class="tip-flags"><span class="flag ' + (D.condA[i] ? "ok" : "no") + '">條件A ' + (D.condA[i] ? "成立" : "不成立") + "</span>" +
                  '<span class="flag ' + (D.condB[i] ? "ok" : "no") + '">條件B ' + (D.condB[i] ? "成立" : "不成立") + "</span></div>";
        }
        tip.innerHTML = html;
        tip.hidden = false;
        var tw = tip.offsetWidth, th = tip.offsetHeight;
        var left = px + 16;
        if (left + tw > W - 4) left = px - tw - 16;
        left = clamp(left, 4, Math.max(4, W - tw - 4));
        var topPx = py - th - 14;
        if (topPx < 4) topPx = py + 18;
        topPx = clamp(topPx, 4, Math.max(4, H - th - 4));
        tip.style.left = left + "px";
        tip.style.top = topPx + "px";
      }
      function onMove(ev) {
        var r = svg.getBoundingClientRect();
        if (!r.width) return;
        var px = (ev.clientX - r.left) * (W / r.width);
        var py = (ev.clientY - r.top) * (H / r.height);
        if (px < M.left - 8 || px > M.left + innerW + 8) { hide(); return; }
        var i = n > 1 ? Math.round((px - M.left) / innerW * (n - 1)) : 0;
        i = clamp(i, 0, n - 1);
        var cx = x(i);
        hLine.setAttribute("x1", cx); hLine.setAttribute("x2", cx);
        placeDot(hDot1, cx, D.close[i] == null ? null : ys1(D.close[i]));
        placeDot(hDot2, cx, mr[i] == null ? null : ys2(mr[i]));
        placeDot(hDot3, cx, mb[i] == null ? null : ys3(mb[i]));
        hoverG.setAttribute("visibility", "visible");
        showTip(i, px, py);
      }
      overlay.addEventListener("pointermove", onMove);
      overlay.addEventListener("pointerdown", onMove);
      overlay.addEventListener("pointerleave", hide);
    }

    render();
    if ("ResizeObserver" in window) {
      var raf = null;
      new ResizeObserver(function () {
        if (raf) cancelAnimationFrame(raf);
        raf = requestAnimationFrame(function () { lastW = -1; render(); });
      }).observe(host);
    } else {
      window.addEventListener("resize", function () { lastW = -1; render(); });
    }
  }

  /* ─────────────────────────────────────────────────────────
     3. 分段切換（E2 / E3）
     ───────────────────────────────────────────────────────── */
  function activePanel(group) {
    return $('[data-seg-group="' + group + '"]:not([hidden])');
  }
  function initSegs() {
    $$(".seg[data-seg]").forEach(function (seg) {
      seg.addEventListener("click", function (ev) {
        var btn = ev.target.closest("button[data-panel]");
        if (!btn || !seg.contains(btn)) return;
        var group = seg.dataset.seg;
        $$("button[data-panel]", seg).forEach(function (b) {
          var on = b === btn;
          b.classList.toggle("on", on);
          b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        $$('[data-seg-group="' + group + '"]').forEach(function (p) {
          p.hidden = p.dataset.panel !== btn.dataset.panel;
        });
        if (group === "sectors") applySectorFilters();
        if (group === "leaders") { syncLeaderSectors(); applyLeaderFilters(); }
      });
    });
  }

  /* ─────────────────────────────────────────────────────────
     4. 33 類股排名：篩選 + 排序
     ───────────────────────────────────────────────────────── */
  function applySectorFilters() {
    var panel = activePanel("sectors");
    if (!panel) return;
    var q = ($("#sec-search") && $("#sec-search").value || "").trim().toLowerCase();
    var f = ($("#sec-badge") && $("#sec-badge").value) || "all";
    var rows = $$("tbody tr", panel);
    var shown = 0;
    rows.forEach(function (tr) {
      var okQ = !q || (tr.dataset.name || "").toLowerCase().indexOf(q) >= 0;
      var b = tr.dataset.badge || "none";
      var qual = tr.dataset.qual === "1";
      var okB = f === "all" || (f === "qualified" && qual) || (f === "none" && !qual) || f === b;
      var show = okQ && okB;
      tr.hidden = !show;
      if (show) shown++;
    });
    var cnt = $(".count", panel);
    if (cnt) cnt.textContent = "顯示 " + shown + " / " + rows.length + " 類";
  }
  function initSectorFilters() {
    var s = $("#sec-search"), b = $("#sec-badge");
    if (s) s.addEventListener("input", applySectorFilters);
    if (b) b.addEventListener("change", applySectorFilters);
  }

  /* ─────────────────────────────────────────────────────────
     5. 龍頭指標股：篩選
     ───────────────────────────────────────────────────────── */
  function decorateLeaderRows(panel) {
    if (!panel) return;
    var rows = $$("tbody tr", panel).filter(function (r) { return !r.hidden; });
    var prev = null;
    rows.forEach(function (r) {
      r.classList.toggle("grp-first", prev !== null && r.dataset.sector !== prev);
      prev = r.dataset.sector;
    });
  }
  function syncLeaderSectors() {
    var panel = activePanel("leaders");
    var sel = $("#lead-sector");
    if (!panel || !sel) return;
    var ep = panel.dataset.panel.split("-")[1];
    var list = (DATA.leaderSectors && DATA.leaderSectors[ep]) || [];
    var cur = sel.value;
    sel.innerHTML = '<option value="">全部類股</option>' + list.map(function (s) {
      return '<option value="' + escHtml(s.sector) + '">' + escHtml(s.sector) + "（" + escHtml(s.badge || "入選") + "）</option>";
    }).join("");
    if (list.some(function (s) { return s.sector === cur; })) sel.value = cur;
  }
  function applyLeaderFilters() {
    var panel = activePanel("leaders");
    if (!panel) return;
    var q = ($("#lead-search") && $("#lead-search").value || "").trim().toLowerCase();
    var sec = ($("#lead-sector") && $("#lead-sector").value) || "";
    var badge = ($("#lead-badge") && $("#lead-badge").value) || "all";
    var rows = $$("tbody tr", panel);
    var shown = 0;
    rows.forEach(function (tr) {
      var okQ = !q || (tr.dataset.name || "").toLowerCase().indexOf(q) >= 0;
      var okS = !sec || tr.dataset.sector === sec;
      var okB = badge === "all" || tr.dataset.badge === badge;
      var show = okQ && okS && okB;
      tr.hidden = !show;
      if (show) shown++;
    });
    decorateLeaderRows(panel);
    var cnt = $(".count", panel);
    if (cnt) cnt.textContent = "顯示 " + shown + " / " + rows.length + " 檔";
  }
  function initLeaderFilters() {
    syncLeaderSectors();
    ["lead-search", "lead-badge", "lead-sector"].forEach(function (id) {
      var e = document.getElementById(id);
      if (!e) return;
      e.addEventListener(id === "lead-search" ? "input" : "change", applyLeaderFilters);
    });
    applyLeaderFilters();
  }

  /* ─────────────────────────────────────────────────────────
     6. 表頭點擊排序（data-sort 數值或文字）
     ───────────────────────────────────────────────────────── */
  function cellVal(tr, idx) {
    var td = tr.cells[idx];
    if (!td) return "";
    return td.dataset.sort !== undefined ? td.dataset.sort : td.textContent.trim();
  }
  function initSortables() {
    $$("table.sortable").forEach(function (table) {
      var ths = $$("thead th.sortable", table);
      if (!ths.length) return;
      ths.forEach(function (th) {
        th.addEventListener("click", function () {
          var col = Number(th.dataset.col);
          var cur = th.dataset.dir || "";
          var first = th.dataset.first || "asc";
          var dir = cur === "" ? first : (cur === "asc" ? "desc" : "asc");
          ths.forEach(function (h) { h.dataset.dir = ""; h.classList.remove("asc", "desc"); h.removeAttribute("aria-sort"); });
          th.dataset.dir = dir;
          th.classList.add(dir);
          th.setAttribute("aria-sort", dir === "asc" ? "ascending" : "descending");
          var tbody = $("tbody", table);
          if (!tbody) return;
          var rows = $$("tr", tbody);
          var isNum = th.dataset.type !== "text";
          rows.sort(function (a, b) {
            var va = cellVal(a, col), vb = cellVal(b, col);
            if (isNum) {
              var na = parseFloat(va), nb = parseFloat(vb);
              var fa = isFinite(na), fb = isFinite(nb);
              if (fa && fb) return dir === "asc" ? na - nb : nb - na;
              if (fa !== fb) return fa ? -1 : 1;
              return 0;
            }
            return dir === "asc" ? va.localeCompare(vb, "zh-Hant") : vb.localeCompare(va, "zh-Hant");
          });
          rows.forEach(function (r) { tbody.appendChild(r); });
          if (table.classList.contains("leader-table")) {
            decorateLeaderRows(table.closest("[data-seg-group='leaders']"));
          }
        });
      });
    });
  }

  initNav();
  initChart();
  initSegs();
  initSectorFilters();
  initLeaderFilters();
  initSortables();
})();
