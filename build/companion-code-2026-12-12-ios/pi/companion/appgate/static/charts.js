/* CompAnIon 앱의 그래프. 바깥 라이브러리 없이 SVG 로 그립니다.
   규칙 (디자인 시스템 + 데이터 시각화 원칙)
   - 색은 권력: 행정 초록, 감사 보라, 판사 칩이 잰 값 흰색, 차단만 빨강. 기기마다 색을 바꾸지 않습니다 (기기는 작은 그래프 여럿으로 나눔).
   - 선 2px, 기준선(차단선, 감사 기준) 1.5px 점선 + 이름과 숫자, 격자는 1px 실선으로 흐리게.
   - 막대는 24px 이하, 끝 2px 둥글게, 붙은 칸 사이 2px 틈.
   - 마우스를 올리면 세로선과 값 상자. 같은 값은 표 보기에서도 볼 수 있습니다.
   - 빈칸(null)은 0 이 아니라 끊긴 선으로 둡니다 ("모른다").
   글자는 모두 textContent 로 넣습니다 (기기 이름 같은 값이 태그로 해석되지 않게). */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";

  function s(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs || {}) if (attrs[k] !== undefined && attrs[k] !== null) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  }
  function d(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }
  function niceMax(v) {
    if (!(v > 0)) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  function niceStep(v) {
    if (!(v > 0)) return 0.25;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.25, 2, 2.5, 5, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  function reduced() { return document.documentElement.dataset.motion === "reduced"; }

  // 값 상자: 하나를 같이 씁니다
  let tipEl = null;
  function tip() {
    if (!tipEl) { tipEl = d("div", "chart-tip"); tipEl.hidden = true; document.body.appendChild(tipEl); }
    return tipEl;
  }
  function showTip(x, y, rows, title) {
    const el = tip();
    el.replaceChildren();
    if (title) el.appendChild(d("div", "ct-title", title));
    for (const r of rows) {
      const row = d("div", "ct-row");
      const key = d("i", "ct-key " + (r.cls || ""));
      if (r.dash) key.classList.add("dash");
      row.appendChild(key);
      row.appendChild(d("b", null, r.value));
      row.appendChild(d("span", null, r.name));
      el.appendChild(row);
    }
    el.hidden = false;
    const w = el.offsetWidth, h = el.offsetHeight;
    let left = x + 14, top = y - h - 10;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top < 8) top = y + 16;
    el.style.left = left + "px";
    el.style.top = top + "px";
  }
  function hideTip() { if (tipEl) tipEl.hidden = true; }

  function frame(el, height) {
    el.replaceChildren();
    el.classList.add("chart");
    const w = Math.max(240, el.clientWidth || el.parentElement.clientWidth || 600);
    const svg = s("svg", { width: w, height: height, viewBox: `0 0 ${w} ${height}`, role: "img" }, el);
    return { svg, w, h: height };
  }

  function drawIn(path) {
    if (reduced()) return;
    const len = path.getTotalLength ? path.getTotalLength() : 0;
    if (!len) return;
    path.style.strokeDasharray = `${len} ${len}`;
    path.style.strokeDashoffset = len;
    path.getBoundingClientRect();
    path.style.transition = "stroke-dashoffset 900ms cubic-bezier(.2,.7,.2,1)";
    path.style.strokeDashoffset = 0;
    path.addEventListener("transitionend", () => { path.style.strokeDasharray = ""; path.style.transition = ""; }, { once: true });
  }

  /* 선 그래프 하나 (작은 그래프 여럿을 만들 때도 이것을 씁니다)
     opt: t[], series[{name, values[], cls, area}], ref{value,label}, markers[{t,label}], yFmt, xFmt, xTicks(t)->bool,
          height, yMax, title */
  function line(el, opt) {
    const H = opt.height || 160, padL = 52, padR = 16, padT = 14, padB = 26;
    const { svg, w } = frame(el, H);
    const n = opt.t.length;
    const pw = w - padL - padR, ph = H - padT - padB;
    let max = opt.yMax || 0;
    for (const sr of opt.series) for (const v of sr.values) if (v !== null && v > max) max = v;
    if (opt.ref && opt.ref.value > max) max = opt.ref.value;
    max = opt.yFixed || niceStep((max * 1.05) / 4) * 4;
    const x = (i) => padL + (n <= 1 ? pw / 2 : (i / (n - 1)) * pw);
    const y = (v) => padT + ph - (v / max) * ph;
    // 격자와 축
    const grid = s("g", { class: "c-grid" }, svg);
    for (let k = 0; k <= 4; k++) {
      const v = (max / 4) * k, yy = Math.round(y(v)) + 0.5;
      s("line", { x1: padL, x2: w - padR, y1: yy, y2: yy }, grid);
      const tx = s("text", { x: padL - 8, y: yy + 4, class: "c-ytick", "text-anchor": "end" }, svg);
      tx.textContent = opt.yFmt ? opt.yFmt(v) : String(v);
    }
    for (let i = 0; i < n; i++) {
      if (opt.xTicks && opt.xTicks(opt.t[i], i)) {
        const tx = s("text", { x: x(i), y: H - 8, class: "c-xtick", "text-anchor": "middle" }, svg);
        tx.textContent = opt.xFmt(opt.t[i]);
      }
    }
    // 기준선
    if (opt.ref && opt.ref.value > 0) {
      const yy = y(opt.ref.value);
      s("line", { x1: padL, x2: w - padR, y1: yy, y2: yy, class: "c-ref" }, svg);
      // 글이 선 그래프, 차단 표시와 겹치지 않는 자리에 둔다.
      // 점만 보지 않고 점과 점 사이 선분도 본다(가파른 봉우리가 글을 지나가는 경우).
      const lab = s("text", { class: "c-reflabel" }, svg);
      lab.textContent = opt.ref.label;
      let lw = 0;
      try { lw = lab.getComputedTextLength(); } catch (e) { lw = 0; }
      if (!lw) lw = opt.ref.label.length * 6.4;
      lw += 8;
      // 차단 표시(세로선)의 x 자리
      const mxs = (opt.markers || []).map((m) => { let i = 0; while (i < n - 1 && opt.t[i + 1] <= m.t) i++; return x(i); });
      const hits = (x0, x1, y0, y1) => mxs.some((mx) => mx >= x0 - 3 && mx <= x1 + 3) || opt.series.some((sr) => {
        const v = sr.values;
        for (let i = 0; i < v.length; i++) {
          if (v[i] === null || v[i] === undefined) continue;
          const a = { x: x(i), y: y(v[i]) };
          const j = i + 1 < v.length && v[i + 1] !== null && v[i + 1] !== undefined ? i + 1 : i;
          const b = { x: x(j), y: y(v[j]) };
          const lo = Math.min(a.x, b.x), hi = Math.max(a.x, b.x);
          if (hi < x0 - 3 || lo > x1 + 3) continue;
          if (Math.max(a.y, b.y) >= y0 && Math.min(a.y, b.y) <= y1) return true;
        }
        return false;
      });
      // 선 위에서 오른쪽부터 왼쪽으로 빈 자리를 찾고, 없으면 선 아래에서 같은 순서로 찾는다
      let spot = null;
      for (const up of [true, false]) {
        const y0 = up ? yy - 18 : yy + 2, y1 = up ? yy - 2 : yy + 18;
        if (!up && y1 > padT + ph) continue;
        for (let x1 = w - padR; x1 - lw >= padL + 4; x1 -= 8) {
          if (!hits(x1 - lw, x1, y0, y1)) { spot = { x1, up }; break; }
        }
        if (spot) break;
      }
      if (!spot) spot = { x1: w - padR, up: true };
      lab.setAttribute("x", spot.x1);
      lab.setAttribute("y", spot.up ? yy - 6 : yy + 14);
      lab.setAttribute("text-anchor", "end");
    }
    // 선과 옅은 면
    for (const sr of opt.series) {
      let dstr = "", area = "", started = false, segStart = 0;
      sr.values.forEach((v, i) => {
        if (v === null || v === undefined) {
          if (started && sr.area) area += `L${x(i - 1)},${y(0)}L${x(segStart)},${y(0)}Z`;
          started = false;
          return;
        }
        if (!started) { dstr += `M${x(i)},${y(v)}`; if (sr.area) area += `M${x(i)},${y(v)}`; segStart = i; started = true; }
        else { dstr += `L${x(i)},${y(v)}`; if (sr.area) area += `L${x(i)},${y(v)}`; }
      });
      if (started && sr.area) area += `L${x(n - 1)},${y(0)}L${x(segStart)},${y(0)}Z`;
      if (sr.area && area) s("path", { d: area, class: "c-area " + sr.cls }, svg);
      const p = s("path", { d: dstr, class: "c-line " + sr.cls }, svg);
      drawIn(p);
      // 마지막 점과 값
      let last = -1;
      for (let i = n - 1; i >= 0; i--) if (sr.values[i] !== null && sr.values[i] !== undefined) { last = i; break; }
      if (last >= 0 && sr.endDot !== false) {
        s("circle", { cx: x(last), cy: y(sr.values[last]), r: 4, class: "c-dot " + sr.cls }, svg);
      }
    }
    // 표시(차단 등)
    // 같은 칸(또는 10px 안)에 몰린 표시는 하나로 그린다. 네모는 그림 칸 안에 둔다
    let lastMx = -1e9;
    for (const m of (opt.markers || []).slice().sort((a, b) => a.t - b.t)) {
      let i = 0;
      while (i < n - 1 && opt.t[i + 1] <= m.t) i++;
      const mx = x(i);
      if (mx - lastMx < 10) continue;
      lastMx = mx;
      const g = s("g", { class: "c-marker" }, svg);
      s("line", { x1: mx, x2: mx, y1: padT, y2: padT + ph }, g);
      s("rect", { x: Math.min(Math.max(mx - 4, padL), w - padR - 8), y: padT - 2, width: 8, height: 8 }, g);
    }
    // 마우스: 세로선이 가장 가까운 칸을 찾습니다
    const cross = s("line", { class: "c-cross", y1: padT, y2: padT + ph, x1: 0, x2: 0, visibility: "hidden" }, svg);
    const hit = s("rect", { x: padL, y: padT, width: pw, height: ph, class: "c-hit", tabindex: 0 }, svg);
    let idx = -1;
    const fmtTip = (v) => (opt.tipFmt ? opt.tipFmt(v) : opt.yFmt ? opt.yFmt(v) : String(v));
    function at(i, cx, cy) {
      idx = Math.max(0, Math.min(n - 1, i));
      cross.setAttribute("x1", x(idx)); cross.setAttribute("x2", x(idx)); cross.setAttribute("visibility", "visible");
      const rows = opt.series.map((sr) => ({
        cls: sr.cls, name: sr.name,
        value: sr.values[idx] === null || sr.values[idx] === undefined ? opt.empty || "-" : fmtTip(sr.values[idx]),
      }));
      if (opt.ref && opt.ref.value > 0) rows.push({ cls: "ref", dash: true, name: opt.ref.name || opt.ref.label, value: fmtTip(opt.ref.value) });
      for (const m of opt.markers || []) if (m.t >= opt.t[idx] && (idx === n - 1 || m.t < opt.t[idx + 1])) rows.push({ cls: "block", name: m.label, value: "" });
      showTip(cx, cy, rows, opt.tipTitle ? opt.tipTitle(opt.t[idx]) : "");
    }
    hit.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      const i = Math.round(((e.clientX - r.left - padL) / pw) * (n - 1));
      at(i, e.clientX, e.clientY);
    });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    hit.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const r = svg.getBoundingClientRect();
      const i = (idx < 0 ? n - 1 : idx) + (e.key === "ArrowLeft" ? -1 : 1);
      const ii = Math.max(0, Math.min(n - 1, i));
      at(ii, r.left + x(ii), r.top + padT + 10);
    });
    hit.addEventListener("blur", hideTip);
    if (opt.label) svg.setAttribute("aria-label", opt.label);
    return svg;
  }

  /* 쌓은 세로 막대. opt: t[], stacks[{name, cls, values[]}], xFmt, xTicks, tipTitle, height */
  function columns(el, opt) {
    const H = opt.height || 180, padL = 40, padR = 12, padT = 12, padB = 26;
    const { svg, w } = frame(el, H);
    const n = opt.t.length, pw = w - padL - padR, ph = H - padT - padB;
    let max = 0;
    for (let i = 0; i < n; i++) { let sum = 0; for (const st of opt.stacks) sum += st.values[i] || 0; max = Math.max(max, sum); }
    max = Math.max(4, niceStep(max / 4) * 4);
    const band = pw / n, bw = Math.max(2, Math.min(24, band * 0.62));
    const y = (v) => padT + ph - (v / max) * ph;
    const grid = s("g", { class: "c-grid" }, svg);
    for (let k = 0; k <= 4; k++) {
      const v = (max / 4) * k, yy = Math.round(y(v)) + 0.5;
      s("line", { x1: padL, x2: w - padR, y1: yy, y2: yy }, grid);
      const tx = s("text", { x: padL - 8, y: yy + 4, class: "c-ytick", "text-anchor": "end" }, svg);
      tx.textContent = Number.isInteger(v) ? String(v) : v.toFixed(1);
    }
    for (let i = 0; i < n; i++) {
      const cx = padL + band * i + band / 2;
      if (opt.xTicks && opt.xTicks(opt.t[i], i)) {
        const tx = s("text", { x: cx, y: H - 8, class: "c-xtick", "text-anchor": "middle" }, svg);
        tx.textContent = opt.xFmt(opt.t[i]);
      }
      let base = 0;
      const g = s("g", { class: "c-col", tabindex: 0 }, svg);
      s("rect", { x: padL + band * i, y: padT, width: band, height: ph, class: "c-colhit" }, g);
      const parts = opt.stacks.filter((st) => (st.values[i] || 0) > 0);
      parts.forEach((st, j) => {
        const v = st.values[i];
        const top = y(base + v), bottom = y(base);
        const hgt = Math.max(1, bottom - top - (j > 0 ? 2 : 0));
        const r = s("rect", { x: cx - bw / 2, y: top, width: bw, height: hgt, rx: j === parts.length - 1 ? 2 : 0, class: "c-bar " + st.cls }, g);
        if (!reduced()) { r.style.transformOrigin = `${cx}px ${y(0)}px`; r.style.animation = `c-grow 600ms cubic-bezier(.2,.7,.2,1) ${Math.min(i * 12, 400)}ms both`; }
        base += v;
      });
      const show = (e) => {
        const rows = opt.stacks.map((st) => ({ cls: st.cls, name: st.name, value: String(st.values[i] || 0) }));
        const r = g.getBoundingClientRect();
        showTip(e && e.clientX ? e.clientX : r.left + r.width / 2, e && e.clientY ? e.clientY : r.top + 20, rows, opt.tipTitle ? opt.tipTitle(opt.t[i]) : "");
      };
      g.addEventListener("pointermove", show);
      g.addEventListener("focus", () => show(null));
      g.addEventListener("pointerleave", hideTip);
      g.addEventListener("blur", hideTip);
    }
    s("line", { x1: padL, x2: w - padR, y1: y(0) + 0.5, y2: y(0) + 0.5, class: "c-axis" }, svg);
    return svg;
  }

  /* 요일 x 시각 칸. 진할수록 많음 (행정 초록 한 가지 색의 단계) */
  function heat(el, opt) {
    el.replaceChildren();
    el.classList.add("chart", "heat");
    const max = Math.max(1, ...opt.values.flat());
    const grid = d("div", "heat-grid");
    grid.appendChild(d("span", "heat-corner"));
    for (let c = 0; c < 24; c++) grid.appendChild(d("span", "heat-col", c % 3 === 0 ? opt.colLabel(c) : ""));
    opt.values.forEach((row, r) => {
      grid.appendChild(d("span", "heat-row", opt.rowLabels[r]));
      row.forEach((v, c) => {
        const cell = d("span", "heat-cell");
        const step = v === 0 ? 0 : Math.min(5, 1 + Math.floor((v / max) * 4.999));
        cell.dataset.step = step;
        cell.tabIndex = -1;
        if (!reduced()) cell.style.animationDelay = `${(r * 24 + c) * 3}ms`;
        const show = (e) => showTip(e.clientX, e.clientY, [{ cls: "exec", name: opt.unit, value: String(v) }], `${opt.rowLabels[r]} ${opt.colLabel(c)}`);
        cell.addEventListener("pointermove", show);
        cell.addEventListener("pointerleave", hideTip);
        grid.appendChild(cell);
      });
    });
    el.appendChild(grid);
    const legend = d("div", "heat-legend");
    legend.appendChild(d("span", null, opt.lowLabel));
    for (let k = 0; k <= 5; k++) { const c = d("span", "heat-cell"); c.dataset.step = k; legend.appendChild(c); }
    legend.appendChild(d("span", null, opt.highLabel));
    el.appendChild(legend);
  }

  /* 가로 막대 (한 색). items[{label, value, note}] */
  function hbars(el, opt) {
    el.replaceChildren();
    el.classList.add("chart", "hbars");
    const max = Math.max(1, ...opt.items.map((i) => i.value));
    opt.items.forEach((it, k) => {
      const row = d("div", "hb-row");
      row.appendChild(d("span", "hb-label", it.label));
      const track = d("span", "hb-track");
      const bar = d("i", "hb-bar " + (opt.cls || ""));
      bar.style.setProperty("--w", ((it.value / max) * 100).toFixed(2) + "%");
      if (!reduced()) bar.style.animationDelay = k * 70 + "ms";
      track.appendChild(bar);
      row.appendChild(track);
      row.appendChild(d("b", "hb-value", it.valueText || String(it.value)));
      if (it.note) row.appendChild(d("span", "hb-note", it.note));
      el.appendChild(row);
    });
  }

  /* 건강 띠: 칸마다 정상 비율 (1 = 줄곧 정상). 모르는 칸은 비워 둡니다 */
  function strips(el, opt) {
    el.replaceChildren();
    el.classList.add("chart", "strips");
    for (const row of opt.rows) {
      const r = d("div", "st-row");
      const name = d("span", "st-name");
      name.appendChild(d("i", "st-key " + row.cls));
      name.appendChild(d("span", null, row.name));
      r.appendChild(name);
      const bar = d("span", "st-bar");
      // 칸이 많으면 틈을 1px 로 줄여 막대가 숫자 칸까지 밀고 나가지 않게
      if (row.values.length > 48) bar.style.gap = "1px";
      row.values.forEach((v, i) => {
        const cell = d("i", "st-cell");
        if (v === null || v === undefined) cell.dataset.state = "none";
        else if (v >= 0.999) cell.dataset.state = "ok";
        else if (v <= 0.001) cell.dataset.state = "down";
        else cell.dataset.state = "part";
        cell.classList.add(row.cls);
        const show = (e) => showTip(e.clientX, e.clientY, [{ cls: row.cls, name: row.name, value: v === null || v === undefined ? opt.unknown : Math.round(v * 100) + "%" }], opt.tipTitle(opt.t[i]));
        cell.addEventListener("pointermove", show);
        cell.addEventListener("pointerleave", hideTip);
        bar.appendChild(cell);
      });
      r.appendChild(bar);
      r.appendChild(d("b", "st-pct", row.pct));
      el.appendChild(r);
    }
  }

  /* 작은 실시간 선 (기기 표 안). values: 최근 값들 */
  function spark(el, values, max, cls) {
    el.replaceChildren();
    const w = 120, h = 28;
    const svg = s("svg", { width: w, height: h, viewBox: `0 0 ${w} ${h}`, class: "spark", "aria-hidden": "true" }, el);
    if (!values.length) return svg;
    const m = Math.max(max || 0, ...values.filter((v) => v !== null), 1);
    const n = values.length;
    let dstr = "";
    values.forEach((v, i) => {
      if (v === null) return;
      const xx = n === 1 ? w : (i / (n - 1)) * (w - 4) + 2;
      const yy = h - 3 - (v / m) * (h - 6);
      dstr += (dstr ? "L" : "M") + xx.toFixed(1) + "," + yy.toFixed(1);
    });
    if (max) {
      const yy = h - 3 - (max / m) * (h - 6);
      s("line", { x1: 0, x2: w, y1: yy, y2: yy, class: "spark-ref" }, svg);
    }
    s("path", { d: dstr, class: "spark-line " + (cls || "") }, svg);
    return svg;
  }

  /* 표 보기: 그래프와 같은 값 */
  function table(el, head, rows) {
    el.replaceChildren();
    const tbl = d("table", "data-table");
    const tr = d("tr");
    for (const hcell of head) tr.appendChild(d("th", null, hcell));
    const thead = d("thead"); thead.appendChild(tr); tbl.appendChild(thead);
    const tb = d("tbody");
    for (const r of rows) {
      const row = d("tr");
      for (const c of r) row.appendChild(d("td", null, c));
      tb.appendChild(row);
    }
    tbl.appendChild(tb);
    el.appendChild(tbl);
  }

  window.Charts = { line, columns, heat, hbars, strips, spark, table, niceMax, hideTip };
})();
