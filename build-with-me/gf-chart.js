/* Reason 5's chart: Google Fonts popularity, 2020–2026, 165 families (gf-popularity.json).
   The look is round 3 of the wm-primitives time-series chart (TIMELINE.md): 1px straight lines,
   dotted spans across the two holes in the record, true dates, a split log axis, Rank / Views,
   a snapping crosshair with a date pill, and an acid rollover. In dark, on an HDR screen, the
   rollover is lifted above SDR white by the only route that ships: an opaque PQ AVIF behind a
   mask of that one line (.gf-hdr in index.html). The rolled-over label eases from its slot in
   the list to its line's end while the pinned labels step aside.
   Nothing loads until the section is near the viewport; the reveal runs the first time the
   chart is on screen. Every family is a quiet line; only pins are colored and labeled. */
(function () {
  'use strict';
  var root = document.getElementById('gf');
  if (!root || !window.fetch || !('IntersectionObserver' in window)) return;

  var $ = function (s) { return root.querySelector(s); };
  var NS = 'http://www.w3.org/2000/svg';
  var zoomEl = $('.gf-zoom'), frame = $('.gf-frame'), svg = $('.gf-svg'), labs = $('.gf-labs'), hdr = $('.gf-hdr'), slot = $('.gf-slot');
  var input = $('.gf-find input'), list = $('.gf-list'), count = $('.gf-count-n'), resetB = $('.gf-reset');
  var reduced = matchMedia('(prefers-reduced-motion: reduce)'), lightMq = matchMedia('(prefers-color-scheme: light)');
  var theme = function () { return lightMq.matches ? 'light' : 'dark'; };

  // ---- pins: Mark's violet and blue ramps, alternating down the final ranking. Only steps at
  // 3:1 or better against this page's grounds (#0f0f0f, #f5faff); ten a ground. The light ground
  // has too few ramp steps that pass, so it adds three midpoints between passing neighbors.
  var RAMP = {
    dark:  { v: ['#EB548C', '#AF4BCE', '#F0A58F', '#DB4CB2', '#EA7369'], b: ['#1DE4BD', '#19AADE', '#6DF0D2', '#1AC9E6', '#C7F9EE'] },
    light: { v: ['#7D3AC1', '#DB4CB2', '#AF4BCE', '#EB548C', '#29066B', '#531FA0'], b: ['#176BA0', '#142459', '#1889BF', '#165090'] }
  };
  var CAP = 10;
  var DEFAULT_PINS = ['Roboto', 'Open Sans', 'Google Sans', 'Inter', 'Poppins', 'Geist', 'Cal Sans'];
  // the three families that gained an optical-size axis after they launched: the day the version with
  // the axis landed in google/fonts (METADATA.pb history). Their lines are plain up to that day.
  // Inter is the exception: Nov 19, 2023 is when Inter 4.0 shipped upstream with the axis (Mark's call);
  // Google Fonts did not carry that version until June 6, 2024.
  var OPSZ_FROM = { 'Nunito Sans': Date.UTC(2023, 2, 3), 'Inter': Date.UTC(2023, 10, 19), 'Merriweather': Date.UTC(2025, 0, 29) };
  var MARK = { t: Date.UTC(2025, 1, 24), label: 'Claude Code shipped, Feb 2025' };
  var GAP = 183 * 864e5, STEP = 15, MINSTEP = 13, STAGGER = 25;

  var DATES, T, N, F, FINAL, ORDER, pins = [], cur = null, mode = 'rank', lin = false, zoom = 0;
  // linear only: how far the ruler reaches. Each step cuts the range so the crowded end opens up; lines past it run off the plot.
  var ZOOM = { rank: [2000, 500, 150, 50, 10], views: [4e12, 1e12, 1e11, 1e10, 1e9] };
  var G = null, P = null, COL = {}, nameW = [], short = [], maxNameW = 0;
  var gAxis, gMark, gLines, gField, gPins, gHover, yearEls = [];
  var revealed = false, revealAt = 0, tween = null, ready = false;

  // ---- load when near; reveal when seen
  var near = new IntersectionObserver(function (es) {
    if (!es.some(function (e) { return e.isIntersecting; })) return;
    near.disconnect();
    fetch(root.getAttribute('data-src')).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(init).catch(function () { root.classList.add('gf-failed'); });
  }, { rootMargin: '900px 0px' });
  near.observe(root);
  var seen = new IntersectionObserver(function (es) {
    if (!es.some(function (e) { return e.isIntersecting; })) return;
    seen.disconnect(); revealed = true; if (ready) startReveal();
  }, { threshold: 0.3 });
  seen.observe(frame);

  // ---- formatting
  var fmtV = function (v) { var u = v >= 1e12 ? ['T', 1e12] : v >= 1e9 ? ['B', 1e9] : v >= 1e6 ? ['M', 1e6] : ['K', 1e3]; return String(+(v / u[1]).toPrecision(3)) + u[0]; };
  var fmtD = function (k, day) { return new Date(T[k]).toLocaleDateString('en-US', day ? { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' } : { month: 'short', year: 'numeric', timeZone: 'UTC' }); };
  var val = function (i, k) { return F[i][mode === 'rank' ? 'r' : 'v'][k]; };
  var esc = function (s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;'); };

  function init(data) {
    DATES = data.dates; F = data.fonts; N = DATES.length;
    T = DATES.map(function (d) { return Date.parse(d + 'T00:00:00Z'); });
    FINAL = F.map(function (f) { return f.r[N - 1]; });
    ORDER = F.map(function (_, i) { return i; }).sort(function (a, b) { return FINAL[a] - FINAL[b]; });
    pins = DEFAULT_PINS.map(function (n) { return F.findIndex(function (f) { return f.n === n; }); }).filter(function (i) { return i >= 0; });
    svg.innerHTML = '<g class="gf-axis"></g><g class="gf-markg"></g><g class="gf-lines"><g class="gf-field"></g><g class="gf-pins"></g></g><g class="gf-hover"></g><defs><clipPath id="gf-clip"><rect/></clipPath></defs>';
    gAxis = svg.children[0]; gMark = svg.children[1]; gLines = svg.children[2]; gField = gLines.children[0]; gPins = gLines.children[1]; gHover = svg.children[3];
    gField.setAttribute('clip-path', 'url(#gf-clip)'); gPins.setAttribute('clip-path', 'url(#gf-clip)');
    buildList();
    root.classList.add('is-live');
    measure(); paintCols(); layout();
    ready = true;
    if (revealed) startReveal(); else gLines.style.visibility = labs.style.visibility = 'hidden';
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { measure(); layout(); });
    new ResizeObserver(function () { if (ready) layout(); }).observe(frame);
    lightMq.addEventListener('change', function () { paintCols(); drawStatic(); drawHover(true); renderList(); });
    wire();
  }

  function startReveal() {
    gLines.style.visibility = labs.style.visibility = '';
    if (reduced.matches) return;
    revealAt = performance.now();
    gLines.classList.add('reveal'); labs.classList.add('reveal');
    setTimeout(function () { gLines.classList.remove('reveal'); labs.classList.remove('reveal'); }, 1300);
  }

  // ---- names: measured once at the loaded font; a name too long for the label column is shortened
  function measure() {
    var t = root._measureEl || document.createElementNS(NS, 'text'); t.setAttribute('class', 'gf-lab'); t.setAttribute('visibility', 'hidden'); t.setAttribute('aria-hidden', 'true'); svg.appendChild(t);
    nameW = F.map(function (f) { t.textContent = f.n; return t.getComputedTextLength(); });
    maxNameW = Math.max.apply(null, nameW);
    root._measureEl = t;
  }
  function fitName(i, avail) {
    if (nameW[i] <= avail) return F[i].n;
    var t = root._measureEl, s = F[i].n;
    while (s.length > 3) { s = s.slice(0, -1).replace(/\s+$/, ''); t.textContent = s + '…'; if (t.getComputedTextLength() <= avail) break; }
    return s + '…';
  }

  function paintCols() {
    var R = RAMP[theme()], vi = 0, bi = 0; COL = {};
    pins.slice().sort(function (a, b) { return FINAL[a] - FINAL[b]; }).forEach(function (i, n) {
      if ((n % 2 === 0 && vi < R.v.length) || bi >= R.b.length) COL[i] = R.v[vi++]; else COL[i] = R.b[bi++];
    });
  }

  // ---- geometry: the label column fits the widest name, up to a quarter of the width
  function geometry() {
    var W = Math.round(frame.clientWidth), H = Math.round(frame.clientHeight);
    var colW = Math.round(Math.min(maxNameW + 34, Math.max(118, W * 0.25)));
    var m = { l: 46, r: colW, t: 18, b: 30 }, ph = H - m.t - m.b, pw = Math.max(120, W - m.l - m.r);
    var xt = function (t) { return m.l + (t - T[0]) / (T[N - 1] - T[0]) * pw; };
    return { W: W, H: H, m: m, ph: ph, pw: pw, right: m.l + pw, base: m.t + ph, xt: xt, x: function (k) { return xt(T[k]); }, sc: scaleFor(mode, m, ph), avail: colW - 28 };
  }
  // split log axis: Rank gives the top 72% to #1–#150 (the families that are the top 150 today) and
  // the rest to #150–#2000, the artifact's floor; Views splits at 1B, with 80% above it
  function scaleFor(md, m, ph) {
    var lo, hi, B, Fr, cand, d, lab;
    // the linear view: one even ruler, no break. It is here to show why the default is logarithmic.
    if (lin) { var z = ZOOM[md][zoom], top = md === 'rank' ? 1 : z, bot = md === 'rank' ? z : 0, tk = [];
      var yl = function (v) { return m.t + ph * (v - top) / (bot - top); };
      if (md === 'rank') { tk = z <= 10 ? [1, 2, 4, 6, 8, 10] : [1, z / 5, z * 2 / 5, z * 3 / 5, z * 4 / 5, z]; } else for (var q = 0; q <= 4; q++) tk.push(z * q / 4);
      return { y: yl, ticks: tk, brk: null, lab: md === 'rank' ? function (v) { return '#' + v.toLocaleString('en-US'); } : function (v) { return v ? fmtV(v) : '0'; } }; }
    if (md === 'rank') { lo = 0.85; hi = 2000; B = 150; Fr = 0.72; d = function (v) { return Math.log(v / lo); };
      cand = [1, 2, 3, 5, 10, 20, 30, 50, 100, 150, 300, 500, 1000, 2000]; lab = function (v) { return '#' + v.toLocaleString('en-US'); }; }
    else { hi = 5e12; lo = 1e5; B = 1e9; Fr = 0.8; d = function (v) { return Math.log(hi / v); };
      cand = [1e5, 1e6, 1e7, 1e8, 1e9, 3e9, 1e10, 3e10, 1e11, 3e11, 1e12, 3e12]; lab = fmtV; }
    var D = Math.log(hi / lo), dB = d(B);
    var y = function (v) { var t = d(v); return m.t + ph * (t <= dB ? Fr * t / dB : Fr + (1 - Fr) * (t - dB) / (D - dB)); };
    var ticks = [], last = -1e9;
    cand.forEach(function (v) { var yy = y(v); if (Math.abs(yy - last) >= 18) { ticks.push(v); last = yy; } });
    return { y: y, ticks: ticks, brk: y(B), lab: lab };
  }
  function points(g, md) { var sc = md === mode ? g.sc : scaleFor(md, g.m, g.ph);
    return F.map(function (f) { return f[md === 'rank' ? 'r' : 'v'].map(function (v) { return v == null ? null : sc.y(v); }); }); }

  // one family's line cut in two at a date: [up to t, from t on]; the cut sits on the line itself
  function splitAt(i, t) {
    var row = P[i], pts = [], a = '', b = '', cut = false;
    for (var k = 0; k < N; k++) if (row[k] != null) pts.push([T[k], G.x(k), row[k]]);
    for (var j = 0; j < pts.length; j++) {
      var q = pts[j], pt = q[1].toFixed(1) + ' ' + q[2].toFixed(1);
      if (!cut && q[0] >= t) {
        cut = true; var c = pt;
        if (j && q[0] > t) { var o = pts[j - 1], f = (t - o[0]) / (q[0] - o[0]); c = (o[1] + (q[1] - o[1]) * f).toFixed(1) + ' ' + (o[2] + (q[2] - o[2]) * f).toFixed(1); }
        a += (a ? 'L' : 'M') + c; b = 'M' + c; if (c !== pt) b += 'L' + pt;
      } else if (cut) b += 'L' + pt; else a += (a ? 'L' : 'M') + pt;
    }
    return cut && a && b ? [a, b] : null;
  }
  function pathOf(i) {
    var solid = '', gap = '', prev = -1, x = G.x, row = P[i];
    for (var k = 0; k < N; k++) {
      var yy = row[k]; if (yy == null) continue;
      var p = x(k).toFixed(1) + ' ' + yy.toFixed(1);
      if (prev < 0) solid += 'M' + p;
            else solid += 'L' + p;
      prev = k;
    }
    return { solid: solid, gap: gap };
  }

  function layout() {
    G = geometry(); P = points(G, mode);
    [svg, labs].forEach(function (s) { s.setAttribute('viewBox', '0 0 ' + G.W + ' ' + G.H); });
    short = F.map(function (_, i) { return fitName(i, G.avail); });
    drawStatic(); drawHover(true);
  }

  // ---- the static layers: axes, the marker, every line. Rebuilt on layout, measure, pins, theme;
  // never on a pointer move.
  function drawStatic() {
    var cr = svg.querySelector('#gf-clip rect'); cr.setAttribute('x', G.m.l - 6); cr.setAttribute('y', G.m.t - 6); cr.setAttribute('width', G.pw + 12); cr.setAttribute('height', G.ph + 12);
    var g = G, m = g.m, right = g.right, base = g.base, sc = g.sc, o = [];
    sc.ticks.forEach(function (v) { var yy = Math.round(sc.y(v)) + 0.5;
      o.push('<line class="gf-grid" x1="' + m.l + '" x2="' + right + '" y1="' + yy + '" y2="' + yy + '"/><text x="' + (m.l - 8) + '" y="' + (yy + 4) + '" text-anchor="end">' + sc.lab(v) + '</text>'); });
    if (sc.brk != null) o.push('<rect x="' + (m.l - 4) + '" y="' + (sc.brk - 3) + '" width="8" height="6" class="gf-knock"/><path class="gf-brk" d="M' + (m.l - 4) + ' ' + (sc.brk + 1) + 'L' + (m.l + 4) + ' ' + (sc.brk - 3) + 'M' + (m.l - 4) + ' ' + (sc.brk + 4) + 'L' + (m.l + 4) + ' ' + sc.brk + '"/>');
    o.push('<line class="gf-grid" x1="' + m.l + '" x2="' + right + '" y1="' + (base + 0.5) + '" y2="' + (base + 0.5) + '"/>');
    for (var k = 0; k < N; k++) { var xx = Math.round(g.x(k)) + 0.5; o.push('<line class="gf-grid" x1="' + xx + '" x2="' + xx + '" y1="' + base + '" y2="' + (base + 3) + '"/>'); }
    var years = [], lastX = -1e9;
    for (var Y = new Date(T[0]).getUTCFullYear() + 1; Y <= new Date(T[N - 1]).getUTCFullYear(); Y++) {
      var yx = Math.round(g.xt(Date.UTC(Y, 0, 1))) + 0.5; if (yx - lastX < 34) continue; lastX = yx;
      years.push(yx); o.push('<line class="gf-grid" x1="' + yx + '" x2="' + yx + '" y1="' + base + '" y2="' + (base + 7) + '"/><text class="gf-yr" x="' + yx + '" y="' + (base + 20) + '" text-anchor="middle">' + Y + '</text>');
    }
    gAxis.innerHTML = o.join('');
    yearEls = [].slice.call(gAxis.querySelectorAll('.gf-yr')).map(function (el, n) { return { el: el, x: years[n] }; });
    var mx = Math.round(g.xt(MARK.t)) + 0.5;
    gMark.innerHTML = '<line class="gf-mark" x1="' + mx + '" x2="' + mx + '" y1="' + (m.t - 2) + '" y2="' + base + '"/><text class="gf-markt" x="' + (mx - 5) + '" y="' + (m.t - 6) + '" text-anchor="end">' + MARK.label + '</text>';
    // the field: every family not pinned, quiet; families with an optical-size axis glow (a checkbox)
    var fo = [], po = [];
    for (var i = 0; i < F.length; i++) {
      var d = pathOf(i), pc = COL[i];
      if (pc) { po.push('<g data-i="' + i + '">');
        // a pinned optical-size family keeps its flag (glow, or dashes with the box off) in its own color
        var pst = '" style="stroke:' + pc + ';color:' + pc + '"/>', psp = F[i].o && OPSZ_FROM[F[i].n] ? splitAt(i, OPSZ_FROM[F[i].n]) : null;
        if (psp) po.push('<path class="gf-ln gf-pin" d="' + psp[0] + pst + '<path class="gf-ln gf-pin o" d="' + psp[1] + pst);
        else po.push('<path class="gf-ln gf-pin' + (F[i].o ? ' o' : '') + '" d="' + d.solid + pst);
        // a dot at every capture, so the long straight runs across the two holes read as "nothing measured here"
        for (var k = 0; k < N; k++) if (P[i][k] != null) po.push('<circle class="gf-obs" cx="' + G.x(k).toFixed(1) + '" cy="' + P[i][k].toFixed(1) + '" r="2.5" style="fill:' + pc + '"/>');
        po.push('</g>'); continue; }
      var oc = F[i].o ? ' o' : '', since = F[i].o && OPSZ_FROM[F[i].n];
      if (since) { var sp = splitAt(i, since); if (sp) { fo.push('<g data-i="' + i + '"><path class="gf-ln" d="' + sp[0] + '"/><path class="gf-ln o" d="' + sp[1] + '"/></g>'); continue; } }
      fo.push('<path data-i="' + i + '" class="gf-ln' + oc + '" d="' + d.solid + '"/>');
    }
    gField.innerHTML = fo.join(''); gPins.innerHTML = po.join('');
  }

  // ---- the hover layer: crosshair, the rolled-over line in acid, dots, the date pill. Cheap.
  var lastMask = '';
  function drawHover(snapLabels) {
    var g = G, m = g.m, base = g.base, o = [], rs = cur ? cur.s : -1, px = cur ? g.x(cur.k) : 0, path = null;
    gField.classList.toggle('dim', !!cur);
    // the family's own line (and its capture dots) steps aside while the acid one stands in for it
    var was = gLines.querySelector('[data-i].gf-under'); if (was) was.classList.remove('gf-under');
    if (cur) { var und = gLines.querySelector('[data-i="' + rs + '"]'); if (und) und.classList.add('gf-under'); }
    var pillW = 0, ends = [], pillX = 0;
    if (cur) {
      var xx = Math.round(px) + 0.5;
      o.push('<line class="gf-xhair" x1="' + xx + '" x2="' + xx + '" y1="' + m.t + '" y2="' + base + '"/>');
      path = pathOf(rs);
      // an optical-size family rolls over as marching ants (from the day it got the axis, for the two late ones)
      if (F[rs].o) { var rsp = OPSZ_FROM[F[rs].n] ? splitAt(rs, OPSZ_FROM[F[rs].n]) : null; path = rsp ? { solid: rsp[0], ants: rsp[1] } : { solid: '', ants: path.solid }; }
      o.push('<g clip-path="url(#gf-clip)">' + (path.solid ? '<path class="gf-ln gf-ro" d="' + path.solid + '"/>' : '') + (path.ants ? '<path class="gf-ln gf-ro gf-ants" d="' + path.ants + '"/>' : ''));
      pins.forEach(function (i) { var yy = P[i][cur.k]; if (yy == null || i === rs) return; o.push('<circle cx="' + px + '" cy="' + yy + '" r="3.5" style="fill:' + COL[i] + '" class="gf-dot"/>'); });
      if (P[rs][cur.k] != null) o.push('<circle cx="' + px + '" cy="' + P[rs][cur.k] + '" r="5" class="gf-dot gf-rodot"/>');
      // acid start and stop points
      for (var a0 = 0; a0 < N && P[rs][a0] == null; a0++);
      for (var a1 = N - 1; a1 >= 0 && P[rs][a1] == null; a1--);
      if (a0 <= a1) [a0, a1].forEach(function (kk) { if (kk === cur.k) return; ends.push([g.x(kk), P[rs][kk]]); o.push('<circle cx="' + g.x(kk) + '" cy="' + P[rs][kk] + '" r="3.5" class="gf-roend"/>'); });
      o.push('</g>');
      var label = fmtD(cur.k); pillW = label.length * 6 + 16; pillX = Math.max(m.l, Math.min(g.right - pillW, px - pillW / 2));
      o.push('<g class="gf-pill"><rect x="' + pillX + '" y="' + (base + 6) + '" width="' + pillW + '" height="20" rx="10"/><text x="' + (pillX + pillW / 2) + '" y="' + (base + 20) + '" text-anchor="middle">' + label + '</text></g>');
    }
    gHover.innerHTML = o.join('');
    yearEls.forEach(function (y) { y.el.style.opacity = cur && y.x + 15 > pillX - 4 && y.x - 15 < pillX + pillW + 4 ? 0 : 1; });
    lift(path, cur && P[rs][cur.k] != null ? [px, P[rs][cur.k]] : null, ends);
    labTargets(snapLabels);
    readout();
  }

  function lift(path, dot, ends) {
    var on = !!path && theme() === 'dark';
    hdr.classList.toggle('on', on);
    if (!on) return;
    var mk = '<svg xmlns="' + NS + '" viewBox="0 0 ' + G.W + ' ' + G.H + '" width="' + G.W + '" height="' + G.H + '"><clipPath id="c"><rect x="' + (G.m.l - 6) + '" y="' + (G.m.t - 6) + '" width="' + (G.pw + 12) + '" height="' + (G.ph + 12) + '"/></clipPath><g clip-path="url(#c)"><g fill="none" stroke="#fff" stroke-linejoin="round" stroke-linecap="round" stroke-width="3">' + (path.solid ? '<path d="' + path.solid + '"/>' : '') + (path.ants ? '<path d="' + path.ants + '" stroke-linecap="butt" stroke-dasharray="5 3">' + (reduced.matches ? '' : '<animate attributeName="stroke-dashoffset" from="0" to="-8" dur="0.5s" repeatCount="indefinite"/>') + '</path>' : '') + '</g>' + (dot ? '<circle cx="' + dot[0] + '" cy="' + dot[1] + '" r="5" fill="#fff"/>' : '') + (ends || []).map(function (e) { return '<circle cx="' + e[0] + '" cy="' + e[1] + '" r="3.5" fill="#fff"/>'; }).join('') + '</g></svg>';
    if (mk === lastMask) return; lastMask = mk;
    var url = 'url("data:image/svg+xml,' + encodeURIComponent(mk) + '")';
    hdr.style.webkitMaskImage = url; hdr.style.maskImage = url;
  }

  // ---- labels: pins, plus the rolled-over family while it lasts. Each keeps its own state, so a
  // new target starts from where the label is now. The rolled-over label sits exactly on its line's
  // end; the others are solved around it: first into the chart's own margin, then at a 13px step,
  // and only then do the pinned labels farthest from it hide while the rollover lasts.
  var LS = {}, labRaf = 0, travelerY = null;
  function spread(items, top, bot, step) {
    items.sort(function (a, b) { return a.y0 - b.y0; });
    items.forEach(function (it, i) { it.y = Math.max(it.y0, i ? items[i - 1].y + step : top); });
    if (items.length && items[items.length - 1].y > bot) for (var i = items.length - 1; i >= 0; i--) { var lim = i === items.length - 1 ? bot : items[i + 1].y - step; items[i].y = Math.min(items[i].y, lim); }
    return items;
  }
  function labTargets(snap) {
    var g = G, top = g.m.t + 4, bot = g.base - 4, LTOP = 8, LBOT = g.H - 6, k = N - 1, rs = cur ? cur.s : -1;
    var ids = pins.slice(); if (rs >= 0 && ids.indexOf(rs) < 0) ids.push(rs);
    var clampY = function (v) { return Math.max(g.m.t, Math.min(g.base, v)); };   // a line that has run off a zoomed linear plot keeps its name at that edge
    var items = ids.map(function (i) { return { i: i, y0: P[i][k] == null ? null : clampY(P[i][k]) }; }).filter(function (e) { return e.y0 != null; });
    var ends, fixY = null;
    if (rs >= 0 && P[rs][k] != null) {
      fixY = clampY(P[rs][k]);
      var rest = items.filter(function (e) { return e.i !== rs; });
      var up = rest.filter(function (e) { return e.y0 < fixY || (e.y0 === fixY && e.i < rs); }), dn = rest.filter(function (e) { return up.indexOf(e) < 0; });
      var side = function (grp, room, place) {
        var s = grp.length ? Math.min(STEP, room / grp.length) : STEP;
        if (s < MINSTEP) { s = MINSTEP; var fit = Math.max(0, Math.floor(room / MINSTEP));
          grp.slice().sort(function (p, q) { return Math.abs(q.y0 - fixY) - Math.abs(p.y0 - fixY); }).slice(0, grp.length - fit).forEach(function (e) { e.hide = true; }); }
        place(grp.filter(function (e) { return !e.hide; }), s);
      };
      side(up, fixY - LTOP, function (gr, s) { spread(gr, LTOP, fixY - s, s); });
      side(dn, LBOT - fixY, function (gr, s) { spread(gr, fixY + s, LBOT, s); });
      ends = up.concat([{ i: rs, y0: fixY, y: fixY }], dn);
    } else ends = spread(items, top, bot, STEP);
    var now = performance.now(), moving = [], A = fixY != null ? fixY : travelerY;
    travelerY = fixY;
    snap = snap || reduced.matches || !!tween;
    var want = {};
    ends.forEach(function (e) { want[e.i] = e; });
    Object.keys(LS).forEach(function (key) { if (!want[key]) want[key] = null; });
    Object.keys(want).forEach(function (key) {
      var i = +key, e = want[key], L = LS[i];
      var to = e && e.y != null ? e.y : (L ? L.to : 0), a = e && !e.hide ? 1 : 0;
      if (!L) { L = LS[i] = { y: to, from: to, to: to, t0: now, a: 0, aFrom: 0, aTo: 0 }; if (snap) L.a = L.aTo = a; }
      L.anchor = e ? e.y0 : L.anchor; L.fill = i === rs ? 'var(--signal-text)' : (COL[i] || 'var(--text-muted)');
      if (snap) { L.y = L.from = L.to = to; L.a = L.aFrom = L.aTo = a; L.t0 = now; return; }
      if (Math.abs(to - L.to) > 0.5 || a !== L.aTo) moving.push({ i: i, to: to, a: a, d: i === rs ? -1 : Math.abs(L.y - (A == null ? L.y : A)) });
    });
    moving.sort(function (p, q) { return p.d - q.d; }).forEach(function (mv, n) { var L = LS[mv.i]; L.from = L.y; L.aFrom = L.a; L.to = mv.to; L.aTo = mv.a; L.t0 = now + n * STAGGER; });
    labStep();
  }
  var EASE = (function (x1, y1, x2, y2) { return function (t) { var a = 0, b = 1, u = t; for (var i = 0; i < 24; i++) { u = (a + b) / 2; var xu = 3 * (1 - u) * (1 - u) * u * x1 + 3 * (1 - u) * u * u * x2 + u * u * u; if (xu < t) a = u; else b = u; } return 3 * (1 - u) * (1 - u) * u * y1 + 3 * (1 - u) * u * u * y2 + u * u * u; }; })(0.2, 0.7, 0.2, 1);
  function labStep() {
    var now = performance.now(), busy = false, g = G, x0 = g.right + 4, x1 = g.right + 10, x2 = g.right + 22, o = [];
    Object.keys(LS).forEach(function (key) {
      var L = LS[key], t = Math.min(1, Math.max(0, (now - L.t0) / 240)), e = EASE(t);
      L.y = L.from + (L.to - L.from) * e; L.a = L.aFrom + (L.aTo - L.aFrom) * e; if (t < 1) busy = true;
      if (L.a < 0.01) { if (t >= 1 && pins.indexOf(+key) < 0 && (!cur || cur.s !== +key)) delete LS[key]; return; }
      o.push('<g opacity="' + L.a.toFixed(3) + '">');
      if (L.anchor != null && Math.abs(L.y - L.anchor) > 0.5) o.push('<path class="gf-lead" d="M' + x0 + ' ' + L.anchor.toFixed(1) + 'H' + x1 + 'L' + (x2 - 4) + ' ' + L.y.toFixed(1) + 'H' + (x2 - 2) + '"/>');
      o.push('<text class="gf-lab" x="' + (x2 + 2) + '" y="' + (L.y + 4).toFixed(1) + '" style="fill:' + L.fill + '">' + esc(short[key]) + '</text></g>');
    });
    labs.innerHTML = o.join('');
    if (busy && !labRaf) labRaf = requestAnimationFrame(function () { labRaf = 0; labStep(); });
  }

  // ---- the readout: one line above the chart (two on a phone), always the same height
  function readout() {
    count.textContent = pins.length;
    if (!cur) { slot.innerHTML = '<span class="gf-rest">' + (slot._msg || 'Roll over or tap a line to read it. Click a line, or find a family, to pin it.') + '</span>'; slot._msg = ''; return; }
    var s = cur.s, k = cur.k, f = F[s];
    var who = '<span class="gf-who"><i class="gf-sw gf-sw-ro"></i>' + esc(f.n) + (f.o ? ' <span class="gf-tag">opsz</span>' : '') + '</span>';
    slot.innerHTML = f.r[k] == null ? who + '<span class="gf-q">' + fmtD(k, true) + '</span><span class="gf-q">not listed yet</span>'
      : who + '<span class="gf-q">' + fmtD(k, true) + '</span><span>#' + f.r[k].toLocaleString('en-US') + '</span><span class="gf-q">' + fmtV(f.v[k]) + ' views a year</span>';
  }

  // ---- pins
  function toggle(i) {
    var j = pins.indexOf(i);
    if (j >= 0) pins.splice(j, 1);
    else if (pins.length >= CAP) { slot._msg = 'Ten pins at most: unpin one first.'; if (!cur) readout(); return; }
    else pins.push(i);
    paintCols(); drawStatic(); drawHover(false); renderList();
  }

  // ---- the find list: a combobox over all 165, name, final rank, and the opsz tag
  var act = -1, shown = [], listHover = false;
  function buildList() {
    list.innerHTML = ORDER.map(function (i) { var f = F[i];
      return '<li role="option" id="gf-o' + i + '" data-i="' + i + '" aria-selected="false"><i class="gf-sw"></i><span class="gf-nm">' + esc(f.n) + '</span>' + (f.o ? '<span class="gf-tag">opsz</span>' : '') + '<span class="gf-rk">#' + FINAL[i].toLocaleString('en-US') + '</span></li>'; }).join('');
    filter();
  }
  function filter() {
    var q = input.value.trim().toLowerCase(); shown = [];
    [].forEach.call(list.children, function (li) { var i = +li.getAttribute('data-i'), f = F[i];
      var ok = !q || (f.n.toLowerCase() + (f.o ? ' opsz' : '')).indexOf(q) >= 0; li.hidden = !ok; if (ok) shown.push(li); });
    setAct(shown.length ? 0 : -1, false); renderList();
  }
  function renderList() {
    [].forEach.call(list.children, function (li) { var i = +li.getAttribute('data-i'), on = pins.indexOf(i) >= 0;
      li.setAttribute('aria-selected', on); li.querySelector('.gf-sw').style.background = on ? COL[i] : ''; });
  }
  function setAct(n, scroll) {
    if (act >= 0 && shown[act]) shown[act].classList.remove('act');
    act = n;
    if (n >= 0 && shown[n]) { shown[n].classList.add('act'); input.setAttribute('aria-activedescendant', shown[n].id); if (scroll) shown[n].scrollIntoView({ block: 'nearest' }); }
    else input.removeAttribute('aria-activedescendant');
  }
  function openList(on) { list.hidden = !on; input.setAttribute('aria-expanded', on); }
  function rollTo(i) { cur = i == null ? null : { s: i, k: N - 1 }; drawHover(false); }

  // ---- input
  function nearest(ev, reach) {
    var b = svg.getBoundingClientRect(), px = ev.clientX - b.left, py = ev.clientY - b.top, k = 0, bd = 1e9, s = -1, sd = 1e9;
    for (var j = 0; j < N; j++) { var dd = Math.abs(G.x(j) - px); if (dd < bd) { bd = dd; k = j; } }
    for (var i = 0; i < F.length; i++) { var yy = P[i][k]; if (yy == null) continue; var d = Math.abs(yy - py); if (d < sd) { sd = d; s = i; } }
    return { s: s, k: k, close: sd <= reach && px <= G.right + 8 };
  }
  function atK(k) { return F.map(function (_, i) { return i; }).filter(function (i) { return P[i][k] != null; }).sort(function (a, b) { return P[a][k] - P[b][k]; }); }

  function wire() {
    var pend = null, raf = 0, ptype = 'mouse';
    frame.addEventListener('pointermove', function (ev) {
      if (ev.pointerType === 'touch') return;
      pend = ev; if (raf) return;
      raf = requestAnimationFrame(function () { raf = 0; var n = nearest(pend, 30);
        var next = n.close ? { s: n.s, k: n.k } : null;
        if ((next && (!cur || cur.s !== next.s || cur.k !== next.k)) || (!next && cur)) { cur = next; drawHover(false); } });
    });
    frame.addEventListener('pointerleave', function (ev) { if (ev.pointerType !== 'touch' && document.activeElement !== frame && cur) { cur = null; drawHover(false); } });
    frame.addEventListener('pointerdown', function (ev) { ptype = ev.pointerType; });
    frame.addEventListener('click', function (ev) {
      var n = nearest(ev, ptype === 'touch' ? 40 : 30);
      if (ptype === 'touch') {   // a tap reads; a second tap on the same line pins it
        if (!n.close) { cur = null; drawHover(false); return; }
        if (cur && cur.s === n.s) toggle(n.s); else { cur = { s: n.s, k: n.k }; drawHover(false); }
      } else if (n.close) { cur = { s: n.s, k: n.k }; toggle(n.s); }
    });
    frame.addEventListener('focus', function () { if (!cur) { cur = { s: atK(N - 1)[0], k: N - 1 }; drawHover(false); } });
    frame.addEventListener('blur', function () { if (cur && !frame.matches(':hover')) { cur = null; drawHover(false); } });
    frame.addEventListener('keydown', function (e) {
      if (!cur) cur = { s: atK(N - 1)[0], k: N - 1 };
      var s = cur.s, k = cur.k;
      switch (e.key) {
        case 'ArrowLeft': k = Math.max(0, k - 1); break;
        case 'ArrowRight': k = Math.min(N - 1, k + 1); break;
        case 'Home': k = 0; break;
        case 'End': k = N - 1; break;
        case 'ArrowUp': case 'ArrowDown': { var l = atK(k); if (!l.length) break; var j = l.indexOf(s);
          s = j < 0 ? l[0] : l[Math.max(0, Math.min(l.length - 1, j + (e.key === 'ArrowUp' ? -1 : 1)))]; break; }
        case 'Enter': case ' ': e.preventDefault(); toggle(s); return;
        case 'Escape': cur = null; drawHover(false); return;
        default: return;
      }
      e.preventDefault(); cur = { s: s, k: k }; drawHover(false);
    });
    [].forEach.call(root.querySelectorAll('.gf-seg button'), function (b) {
      b.addEventListener('click', function () {
        retune(b);
      });
    });
    zoomEl.addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) retune(b); });
    function zoomFill() {
      zoomEl.hidden = !lin;
      zoomEl.innerHTML = ZOOM[mode].map(function (v, n) { return '<button type="button" data-z="' + n + '" aria-pressed="' + (n === zoom) + '">' + (mode === 'rank' ? '#' + v.toLocaleString('en-US') : fmtV(v)) + '</button>'; }).join('');
      zoomEl.setAttribute('aria-label', mode === 'rank' ? 'Lowest rank shown' : 'Top of the chart');
    }
    zoomFill();
    function retune(b) {
      {
        var md = b.getAttribute('data-m'), sl = b.getAttribute('data-s'), zz = b.getAttribute('data-z');
        if (md ? md === mode : sl ? (sl === 'lin') === lin : +zz === zoom) return;
        [].forEach.call(b.parentNode.querySelectorAll('button'), function (o) { o.setAttribute('aria-pressed', o === b); });
        var from = P; if (md) { mode = md; zoom = 0; } else if (sl) { lin = sl === 'lin'; zoom = 0; } else zoom = +zz;
        if (!zz) zoomFill();
        G = geometry(); var to = points(G, mode);
        if (reduced.matches || !from) { P = to; drawStatic(); drawHover(true); return; }
        tween = { t0: performance.now() };
        (function frameStep() {
          var t = Math.min(1, (performance.now() - tween.t0) / 400), e = EASE(t);
          P = to.map(function (row, i) { return row.map(function (yy, k) { var a = from[i][k]; return yy == null || a == null ? yy : a + (yy - a) * e; }); });
          if (t >= 1) { tween = null; P = to; }
          drawStatic(); drawHover(true);
          if (tween) requestAnimationFrame(frameStep);
        })();
      }
    }
    var ozb = $('.gf-ozbox'); if (ozb) ozb.addEventListener('change', function () { root.classList.toggle('gf-oz', ozb.checked); });
    resetB.addEventListener('click', function () {
      pins = DEFAULT_PINS.map(function (n) { return F.findIndex(function (f) { return f.n === n; }); }).filter(function (i) { return i >= 0; });
      paintCols(); drawStatic(); drawHover(false); renderList();
    });
    input.addEventListener('focus', function () { openList(true); });
    input.addEventListener('input', function () { openList(true); filter();
      // typing shows the best match on the chart at once, in the rollover's acid, without pinning it
      if (input.value.trim() && shown.length) { listHover = true; rollTo(+shown[0].getAttribute('data-i')); }
      else if (listHover) { listHover = false; rollTo(null); } });
    input.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== input) { openList(false); if (listHover) { listHover = false; rollTo(null); } } }, 120); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); openList(true); if (shown.length) { setAct(Math.max(0, Math.min(shown.length - 1, act + (e.key === 'ArrowDown' ? 1 : -1))), true); rollTo(+shown[act].getAttribute('data-i')); listHover = true; } }
      else if (e.key === 'Enter') { e.preventDefault(); if (act >= 0 && shown[act]) toggle(+shown[act].getAttribute('data-i')); }
      else if (e.key === 'Escape') { if (input.value) { input.value = ''; filter(); } else { openList(false); input.blur(); } if (listHover) { listHover = false; rollTo(null); } }
    });
    list.addEventListener('mousedown', function (e) { e.preventDefault(); });
    list.addEventListener('click', function (e) { var li = e.target.closest('li'); if (li) toggle(+li.getAttribute('data-i')); });
    list.addEventListener('pointerover', function (e) { var li = e.target.closest('li'); if (!li || e.pointerType === 'touch') return; listHover = true; rollTo(+li.getAttribute('data-i')); });
    list.addEventListener('pointerleave', function () { if (listHover) { listHover = false; rollTo(null); } });
  }

  // for the tests: each line's end y, each label's state, the hover overlay
  window.__gf = { ends: function () { return !P ? [] : P.map(function (r) { return r[N - 1]; }); }, labs: function () { return Object.keys(LS).map(function (k) { return { i: +k, n: F[k].n, y: LS[k].y, to: LS[k].to, a: LS[k].a }; }); },
    names: function () { return !F ? [] : F.map(function (f) { return f.n; }); }, cur: function () { return cur; }, pins: function () { return pins.slice(); }, colors: function () { return COL; } };
})();
