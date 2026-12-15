/* ScuseBET public site: one static script for every page, built on the dashboard's own markup and classes (.nav, .hero,
   .stats, .tabs, .board, .seg, sortable th, expandable tr.row / tr.detail). Each page loads data/<page>.json. No trackers. */
(function () {
  "use strict";
  var PAGE = document.body.getAttribute("data-page");
  var app = document.getElementById("app");
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function odds(v) { if (v == null || v === "") return "–"; v = Math.round(Number(v)); return (v > 0 ? "+" : "") + v; }
  function sgn(v, d) { if (v == null || isNaN(v)) return "–"; v = Number(v); return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d == null ? 2 : d); }
  function units(v, basis) { return v == null ? "–" : '<span class="' + (v > 0 ? "pos" : v < 0 ? "neg" : "") + '">' + sgn(v) + "u</span>" + (basis ? ' <span class="dim">' + basis + "</span>" : ""); }
  function pct(v, d) { return v == null ? "–" : Number(v).toFixed(d == null ? 1 : d) + "%"; }
  function clv(v) { return v == null ? '<span class="dim">–</span>' : '<span class="' + (v > 0 ? "pos" : v < 0 ? "neg" : "") + '">' + sgn(v, 2) + "%</span>"; }
  function evp(v) { return v == null ? "–" : sgn(100 * v, 1) + "%"; }
  function side(s, line) { return (s === "over" ? "O " : "U ") + line; }
  function et(iso, withDay) {
    if (!iso) return "–";
    try { return new Date(iso).toLocaleString("en-US", Object.assign({ hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }, withDay ? { month: "short", day: "numeric" } : {})) + " ET"; }
    catch (e) { return String(iso).slice(11, 16) + " UTC"; }
  }
  function tierName(t) { return t === "paper" ? "Bench" : (t || ""); }
  function tone(s) { return s >= 65 ? "t-good" : s >= 50 ? "t-mid" : "t-low"; }
  function info(text) { return '<button type="button" class="info" data-tip="' + esc(text) + '" aria-label="More info">i</button>'; }
  function wl(r) { return r.w + "-" + r.l + (r.p ? "-" + r.p : ""); }
  function winN(r) { var d = r.w + r.l; return d ? pct(100 * r.w / d) + ' <span class="dim">(n ' + d + ")</span>" : "–"; }

  // ---------------------------------------------------------------- nav, theme, tips
  var root = document.documentElement;
  var tb = document.querySelector(".theme");
  if (tb) tb.addEventListener("click", function () {
    var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("sb-theme", next); } catch (e) {}
  });
  var mb = document.querySelector(".menu-btn"), menu = document.getElementById("menu");
  if (mb) {
    mb.addEventListener("click", function (e) { e.stopPropagation(); var o = menu.hidden; menu.hidden = !o; mb.setAttribute("aria-expanded", String(o)); });
    document.addEventListener("click", function (e) { if (!menu.hidden && !menu.contains(e.target)) { menu.hidden = true; mb.setAttribute("aria-expanded", "false"); } });
  }
  var VIEWS = [];
  function showView(key) {
    VIEWS.forEach(function (v) {
      var t = document.getElementById("tab-" + v[0]), el = document.getElementById("view-" + v[0]);
      if (t) t.setAttribute("aria-selected", String(v[0] === key)); if (el) el.hidden = v[0] !== key;
    });
  }
  function jump(chips) {                  // the dashboard's .nav-jump chip row: this page's sections
    var el = document.getElementById("nav-jump"); if (!el) return;
    el.innerHTML = '<span class="jump-label">Jump to</span>' + chips.map(function (c) { return '<button type="button" data-jump="' + c[0] + '">' + esc(c[1]) + "</button>"; }).join("");
    el.onclick = function (e) {
      var b = e.target.closest("[data-jump]"); if (!b) return;
      var t = document.getElementById(b.getAttribute("data-jump"));
      if (t && t.closest(".view[hidden]")) showView(t.closest(".view").id.replace("view-", ""));
      if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
    };
  }
  var tip = document.createElement("div"); tip.id = "tip"; tip.hidden = true; tip.setAttribute("role", "tooltip"); document.body.appendChild(tip);
  var tipFor = null;
  function showTip(b) {
    tip.innerHTML = "<p>" + esc(b.getAttribute("data-tip")) + "</p>"; tip.hidden = false; tipFor = b; b.setAttribute("aria-expanded", "true");
    var r = b.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8), y = r.bottom + 8;
    if (y + h > window.innerHeight - 8) y = Math.max(8, r.top - h - 8);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { if (tipFor) tipFor.setAttribute("aria-expanded", "false"); tip.hidden = true; tipFor = null; }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".info");
    if (b) { e.preventDefault(); e.stopPropagation(); if (tipFor === b) hideTip(); else showTip(b); return; }
    hideTip();
  }, true);
  document.addEventListener("mouseover", function (e) { var b = e.target.closest && e.target.closest(".info"); if (b && matchMedia("(hover:hover)").matches) showTip(b); });
  document.addEventListener("mouseout", function (e) { var b = e.target.closest && e.target.closest(".info"); if (b && tipFor === b && matchMedia("(hover:hover)").matches) hideTip(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hideTip(); });
  window.addEventListener("scroll", hideTip, { passive: true });
  document.addEventListener("click", function (e) { var t = e.target.closest && e.target.closest('.tabs [role="tab"]'); if (t) showView(t.id.replace("tab-", "")); });

  // ---------------------------------------------------------------- dashboard building blocks
  var SUB = document.body.getAttribute("data-sub") || "";
  function hero(eyebrow, title, lede, cta, stats) {
    return '<header class="hero"><div class="eyebrow">' + eyebrow + "</div><h1>" + title + '</h1><p class="lede">' + lede + "</p>" +
      (cta ? '<a class="cta" href="' + cta[0] + '">' + esc(cta[1]) + "</a>" : "") + (SUB ? '<div class="sub">' + esc(SUB) + "</div>" : "") + (stats || "") + "</header>";
  }
  function statsHtml(t) {
    if (!t) return "";
    var s = function (v, label, tipText, small) { return '<div class="stat"><b>' + v + "</b><span>" + label + info(tipText + (small ? " (" + small + ")" : "")) + "</span></div>"; };
    var n = t.w + t.l + (t.p || 0);
    return '<div class="stats">' +
      s(t.w + "-" + t.l + (t.p ? "-" + t.p : ""), "Staked record", "Wins and losses of the model's staked list (every pick it put units on, graded from final box scores). Picks logged after tip never count.", "win rate " + (t.w + t.l ? pct(100 * t.w / (t.w + t.l)) : "–")) +
      s(sgn(t.kelly) + "u", "Units ¼K", "Profit at the stakes actually used: quarter-Kelly, 1u = 1% of bankroll, capped per player, game and night.", "flat 1u " + sgn(t.flat) + "u") +
      s(t.clv == null ? "–" : sgn(t.clv, 2) + "%", "CLV on " + (t.clv_n || 0) + " of " + n + " picks", "Closing-line value: the expected value of the entry price at the closing fair price. Only picks still listed at the close have one, so it covers " + (t.clv_n || 0) + " of the " + n + " graded picks.") +
      s(t.beat == null ? "–" : t.beat + "%", "Beat the close · " + (t.beat_k || 0) + " of " + (t.beat_n || 0), "Share of staked picks whose entry price beat the closing fair price (CLV above zero): " + (t.beat_k || 0) + " of the " + (t.beat_n || 0) + " picks with a closing price.") +
      "</div>";
  }
  function board(id, title, note, body, cls) {
    var tall = ((body || "").match(/<tr/g) || []).length > 14;
    return '<section class="board' + (tall ? " tall" : "") + (cls ? " " + cls : "") + '"' + (id ? ' id="' + id + '"' : "") + '><div class="board-head"><h2>' + title + "</h2>" + (note ? "<p>" + note + "</p>" : "") + "</div>" + body + "</section>";
  }
  function tableHtml(head, rows, sortState) {
    return '<div class="scroll"><table><thead><tr>' + head.map(function (h) {
      var label = h[0], cls = h[1] || "", tipText = h[2], key = h[3];
      var aria = sortState && key ? (sortState.key === key ? (sortState.dir < 0 ? "descending" : "ascending") : "none") : null;
      var inner = key ? '<button type="button" class="sort" data-sort="' + key + '">' + label + "</button>" : label;
      return '<th class="' + cls + '"' + (aria ? ' aria-sort="' + aria + '"' : "") + ">" + inner + (tipText ? info(tipText) : "") + "</th>";
    }).join("") + "</tr></thead><tbody>" + (rows || "") + "</tbody></table></div>";
  }
  function seg(name, opts, cur) {
    return '<div class="ctl"><span class="label">' + name + '</span><div class="seg" role="group" aria-label="' + esc(name) + '">' + opts.map(function (o) {
      return '<button type="button" data-seg="' + esc(name) + '" data-v="' + esc(o[0]) + '" aria-pressed="' + (o[0] === cur) + '">' + esc(o[1]) + "</button>";
    }).join("") + "</div></div>";
  }
  function tabs(views) {
    VIEWS = views;
    return '<div class="tabs" role="tablist">' + views.map(function (v, i) { return '<button type="button" role="tab" id="tab-' + v[0] + '" aria-selected="' + (i === 0) + '" aria-controls="view-' + v[0] + '">' + esc(v[1]) + "</button>"; }).join("") + "</div>";
  }

  // ---------------------------------------------------------------- charts (inline SVG)
  function lineChart(series, lines, opts) {
    var W = 720, H = 240, L = 44, R = 28, T = 14, B = 30, xs = series.length;
    if (!xs) return '<p class="note">Nothing graded yet.</p>';
    var vals = []; lines.forEach(function (l) { series.forEach(function (s) { if (s[l.key] != null) vals.push(s[l.key]); }); });
    var lo = Math.min(0, Math.min.apply(null, vals)), hi = Math.max(0, Math.max.apply(null, vals)); if (hi === lo) hi = lo + 1;
    var X = function (i) { return L + (xs === 1 ? (W - L - R) / 2 : i * (W - L - R) / (xs - 1)); }, Y = function (v) { return T + (hi - v) * (H - T - B) / (hi - lo); };
    var g = "";
    for (var k = 0; k <= 4; k++) { var v = lo + k * (hi - lo) / 4; g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="var(--grid)"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + (opts && opts.suffix ? v.toFixed(0) + opts.suffix : v.toFixed(1)) + "</text>"; }
    g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(0) + '" y2="' + Y(0) + '" stroke="var(--muted)"/>';
    var step = Math.max(1, Math.ceil(xs / 8));
    series.forEach(function (s, i) { if (i % step === 0 || i === xs - 1) g += '<text x="' + X(i) + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(s.date.slice(5)) + "</text>"; });
    lines.forEach(function (l) {
      g += '<polyline fill="none" stroke="' + l.color + '" stroke-width="2.5" points="' + series.map(function (s, i) { return s[l.key] == null ? null : X(i) + "," + Y(s[l.key]); }).filter(Boolean).join(" ") + '"/>';
      series.forEach(function (s, i) { if (s[l.key] != null) g += '<circle cx="' + X(i) + '" cy="' + Y(s[l.key]) + '" r="3" fill="' + l.color + '"><title>' + esc(s.date + ": " + l.label + " " + s[l.key]) + "</title></circle>"; });
    });
    return '<div class="scroll chartbox"><svg class="chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(opts && opts.label || "chart") + '">' + g + "</svg></div>" +
      '<div class="legend">' + lines.map(function (l) { return '<span style="--sw:' + l.color + '">' + esc(l.label) + "</span>"; }).join("") + "</div>";
  }
  function barChart(items, valKey, labelKey, opts) {
    opts = opts || {};
    var W = 720, rowH = 26, L = 150, R = 70, H = items.length * rowH + 16;
    if (!items.length) return '<p class="note">Nothing graded yet.</p>';
    var vals = items.map(function (x) { return x[valKey] || 0; }).concat(opts.ref != null ? [opts.ref] : []);
    var lo = Math.min(0, Math.min.apply(null, vals)), hi = Math.max(0, Math.max.apply(null, vals)); if (hi === lo) hi = lo + 1;
    var X = function (v) { return L + (v - lo) * (W - L - R) / (hi - lo); };
    var g = '<line x1="' + X(0) + '" x2="' + X(0) + '" y1="4" y2="' + (H - 6) + '" stroke="var(--muted)"/>';
    items.forEach(function (x, i) {
      var v = x[valKey] || 0, y = 8 + i * rowH, a = Math.min(X(0), X(v)), w = Math.max(2, Math.abs(X(v) - X(0)));
      g += '<text x="' + (L - 8) + '" y="' + (y + 13) + '" text-anchor="end">' + esc(x[labelKey]) + (x.n != null ? " (n " + x.n + ")" : "") + "</text>" +
        '<rect x="' + a + '" y="' + y + '" width="' + w + '" height="16" rx="2" fill="' + (opts.color || (v >= 0 ? "var(--good)" : "var(--bad)")) + '"><title>' + esc(x[labelKey] + ": " + v) + "</title></rect>" +
        '<text x="' + (Math.max(X(0), X(v)) + 6) + '" y="' + (y + 13) + '">' + (opts.fmt ? opts.fmt(v) : v) + "</text>";
    });
    if (opts.ref != null) g += '<line x1="' + X(opts.ref) + '" x2="' + X(opts.ref) + '" y1="2" y2="' + (H - 4) + '" stroke="var(--c3)" stroke-dasharray="5 4" stroke-width="2"/>';
    return '<div class="scroll chartbox"><svg class="chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(opts.label || "bar chart") + '">' + g + "</svg></div>";
  }
  function load(cb) {
    fetch("data/" + PAGE + ".json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(cb).catch(function () {
      app.innerHTML = '<p class="empty">Data could not load. Try again in a minute.</p>';
    });
  }

  // ---------------------------------------------------------------- Tonight
  function renderTonight(D) {
    var picks = (D.picks || []).map(function (p, i) { return Object.assign({ _i: i }, p); });
    var st = { market: "", side: "", tier: "", sort: { key: "score", dir: -1 } }, open = {};
    var markets = Array.from(new Set(picks.map(function (p) { return p.market; }))).sort();
    var COLS = [["Player", "l", null, "player"], ["Prop", "l", null, "market"], ["FD", "", "FanDuel price when the pick was logged.", "price"], ["EV", "", "How much FanDuel's price beat the fair price at entry.", "ev"],
      ["Stake", "", "Quarter-Kelly stake (1u = 1% of bankroll).", "stake"], ["Sam", "", "Sam score 0-100 (13 parts). Tap a row for the breakdown.", "score"], ["Logged", "", "When the pick was logged, and minutes before tip.", "logged"]];
    function detail(p) {
      var parts = (p.bars || []).map(function (b) {
        return '<div class="part"><div class="top"><span>' + esc(b.label) + "</span><b>" + b.pts + " / " + b.max + '</b></div><div class="bar"><i style="width:' + (b.max ? Math.max(0, Math.min(100, 100 * b.pts / b.max)) : 0) + '%"></i></div></div>';
      }).join("");
      var m = p.minutes, mu = p.matchup, f = function (k, v) { return "<span>" + k + " <b>" + v + "</b></span>"; };
      return '<tr class="detail"><td colspan="' + COLS.length + '"><div class="parts">' + (parts || '<span class="dim">No part breakdown for this pick.</span>') + '</div><div class="facts">' +
        f("EV", evp(p.ev)) + f("Fair", odds(p.fair_odds) + (p.fair ? " (" + pct(100 * p.fair) + ")" : "")) + f("Sources", p.sources || "–") +
        f("FanDuel at entry", odds(p.price)) + f("now", odds(p.price_now)) +
        f("Matchup Score", mu && mu.score != null ? Math.round(mu.score) + " (" + esc(tierName(mu.tier)) + ", " + esc((mu.lean || "").toLowerCase()) + ")" : "–") +
        f("Minutes", m ? m.avg5 + " last 5" + (m.avg15 != null ? " · " + m.avg15 + " games 6-15" : "") + (m.pf != null ? " · " + m.pf + " fouls" : "") : "–") +
        f("Last 10", p.form10 ? esc(p.form10) + " cleared " + esc(side(p.side, p.line)) : "–") + f("Status", esc(p.injury || "active")) +
        f("Logged", et(p.logged, true) + (p.min_before != null ? " (" + p.min_before + " min before tip)" : "")) + f("From", esc((p.records || []).join(", ") || "–")) +
        "</div></td></tr>";
    }
    function row(p) {
      return '<tr class="row" tabindex="0" data-i="' + p._i + '" aria-expanded="' + !!open[p._i] + '"><td class="l"><span class="player">' + esc(p.player) + '</span><span class="team">' + esc(p.team || "") + "</span></td>" +
        '<td class="l"><span class="prop"><span class="mk">' + esc(p.market) + "</span>" + esc(side(p.side, p.line)) + "</span></td><td>" + odds(p.price) + "</td><td>" + evp(p.ev) + "</td><td>" + Number(p.stake).toFixed(2) + 'u</td><td><span class="pill ' + tone(p.score) + '">' + Math.round(p.score) + "</span> " + esc(tierName(p.tier)) +
        "</td><td>" + et(p.logged) + (p.min_before != null ? ' <span class="dim">' + p.min_before + "m</span>" : "") + "</td></tr>" + (open[p._i] ? detail(p) : "");
    }
    function draw() {
      var list = picks.filter(function (p) { return (!st.market || p.market === st.market) && (!st.side || p.side === st.side) && (!st.tier || p.tier === st.tier); });
      var k = st.sort.key, d = st.sort.dir;
      list.sort(function (a, b) { var x = a[k], y = b[k]; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * d; });
      var by = {};
      list.forEach(function (p) { (by[p.game || "Other"] = by[p.game || "Other"] || []).push(p); });
      var filtering = st.market || st.side || st.tier;
      var gl = (D.games || []).filter(function (g) { return by[g.game] || !filtering; }); if (by.Other) gl.push({ game: "Other" });
      var leanTxt = { OVERS: '<span class="pos">overs</span>', UNDERS: '<span class="neg">unders</span>', MIXED: "mixed" };
      var body = gl.map(function (g) {
        var wp = g.win_prob ? Object.keys(g.win_prob).map(function (t) { return esc(t) + " " + g.win_prob[t] + "%"; }).join(" / ") : "";
        var outs = Object.keys(g.out || {}).filter(function (t) { return (g.out[t] || []).length; }).map(function (t) { return esc(t) + " out: " + esc(g.out[t].join(", ")); }).join(" · ");
        var head = '<tr class="game"><td colspan="' + COLS.length + '"><div class="gwrap"><span class="g">' + esc(g.game) + '</span><span class="gm">' +
          [g.tip ? et(g.tip) : "", g.spread ? esc(g.spread) : "", g.total ? "total " + g.total : "", wp ? "win " + wp : "",
           g.score != null ? "Matchup Score " + Math.round(g.score) + " (" + esc(g.tier) + ", " + (leanTxt[g.lean] || esc((g.lean || "").toLowerCase())) + ")" : ""].filter(Boolean).join(" · ") +
          (g.posted ? '<br><span class="dim">' + g.posted + " FanDuel props posted, " + (g.qualify || 0) + " qualif" + ((g.qualify || 0) === 1 ? "ies" : "y") + "</span>" : "") +
          (outs ? '<br><span class="dim">' + outs + "</span>" : "") + "</span></div></td></tr>";
        return head + (by[g.game] || []).map(row).join("");
      }).join("") || '<tr><td class="l empty" colspan="' + COLS.length + '">No picks with a Sam score of 50+ match these filters tonight.</td></tr>';
      document.getElementById("t-table").innerHTML = tableHtml(COLS, body, st.sort);
      document.getElementById("t-filters").innerHTML = seg("Market", [["", "All"]].concat(markets.map(function (m) { return [m, m]; })), st.market) + seg("Side", [["", "Both"], ["over", "Over"], ["under", "Under"]], st.side) +
        seg("Tier", [["", "All"], ["A", "A"], ["B", "B"], ["C", "C"]], st.tier) + seg("Sort", [["score", "Sam score"], ["ev", "EV"], ["tip", "Tip time"]], st.sort.key);
    }
    var tracked = (D.tracked || []).map(function (p) {
      return '<tr><td class="l"><span class="player">' + esc(p.player) + '</span></td><td class="l"><span class="prop"><span class="mk">' + esc(p.market) + "</span>" + esc(side(p.side, p.line)) + "</span></td><td>" + odds(p.price) + "</td><td>" + evp(p.ev) + '</td><td><span class="pill ' + tone(p.score) + '">' + Math.round(p.score) + "</span> " + esc(tierName(p.tier)) + "</td><td>" + et(p.logged) + "</td></tr>";
    }).join("");
    app.innerHTML = hero("NBA player props · FanDuel · " + esc(D.date), "Tonight's picks", "The model's staked list for tonight: picks with a Sam score of 50 or more, grouped by game. Tap a row for its breakdown.", ["#tonight-bets", "See tonight's picks"], statsHtml(D.tiles)) +
      tabs([["picks", "Picks"], ["tracked-v", "Bench"]]) +
      '<div class="view" id="view-picks" role="tabpanel"><div id="tonight-bets"><section class="board"><div class="board-head"><h2>' + (picks.length ? "Tonight\'s picks · " + picks.length + (picks.length === 1 ? " prop · " : " props · ") + picks.reduce(function (a, p) { return a + Number(p.stake || 0); }, 0).toFixed(2) + "u" : "Tonight\'s slate · " + (D.games || []).length + " games") + "</h2>" +
      "<p>The only list the model stakes: the union of market BETs (FanDuel at +2% EV or better against the devigged fair price, 3+ independent sources, a cautious worst-case devig above zero), alternate-line BETs (+4% or better, +300 or shorter), Sam's rule (screener +EV with the projection model agreeing) and screener picks at +2% or better. Each prop appears once at its largest quarter-Kelly stake, capped at 1.5u per player and 3.5u per game, with no nightly cap (8u before 12/06). Only picks with a Sam score of 50 or more are bet; the rest go to the Bench (tracked, no stake). Every pick was logged before its game started. Tap a row for its breakdown.</p></div>" +
      (picks.length || (D.tracked || []).length ? "" : '<p class="note" style="border-bottom:1px solid var(--line);color:var(--accent)"><b style="color:var(--accent)">Picks post after the 12 PM ET run.</b> Until then, tonight\'s games with their spreads, totals, win chances, Matchup Scores and injuries.</p>') +
      '<div class="filters" id="t-filters"></div><p class="hint-sm">Game rows: tip · spread · total · Matchup Score</p><div id="t-table"></div></section></div></div>' +
      lastNight(D.last_night) +
      '<div class="view" id="view-tracked-v" role="tabpanel" hidden>' +
      board("tracked", "Bench", "Qualifying picks with a Sam score under 50: on the Bench, tracked with no stake.", tableHtml([["Player", "l"], ["Prop", "l"], ["FD"], ["EV"], ["Sam"], ["Logged"]], tracked || '<tr><td class="l empty" colspan="6">None tonight.</td></tr>')) + "</div>";
    jump([["tonight-bets", "Tonight's picks"], ["last-night", "Last night"], ["tracked", "Bench"], ["footer", "Disclaimer"]]);
    var bt = document.getElementById("tonight-bets");
    bt.addEventListener("click", function (e) {
      var s = e.target.closest("[data-seg]");
      if (s) { var n = s.getAttribute("data-seg").toLowerCase(), v = s.getAttribute("data-v"); if (n === "sort") st.sort = { key: v, dir: v === "tip" ? 1 : -1 }; else st[n] = v; draw(); return; }
      var h = e.target.closest("button.sort");
      if (h) { var key = h.getAttribute("data-sort"); st.sort = { key: key, dir: st.sort.key === key ? -st.sort.dir : (key === "player" || key === "market" || key === "logged" ? 1 : -1) }; draw(); return; }
      var r = e.target.closest("tr.row"); if (r && !e.target.closest(".info")) { var i = r.getAttribute("data-i"); open[i] = !open[i]; draw(); }
    });
    bt.addEventListener("keydown", function (e) { var r = e.target.closest && e.target.closest("tr.row"); if (r && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); r.click(); } });
    draw();
  }

  function lastNight(Y) {                // yesterday's staked list as listed (its rule version), results once graded
    if (!Y || !(Y.rows || []).length) return "";
    var d = new Date(Y.date + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
    var graded = Y.rows.every(function (r) { return r.result; });
    var rows = Y.rows.map(function (r) {
      return '<tr><td class="l"><span class="player">' + esc(r.player) + '</span><span class="chip">' + esc(r.tag) + '</span></td><td class="l"><span class="prop"><span class="mk">' + esc(r.market) + "</span>" + esc(side(r.side, r.line)) +
        "</span></td><td>" + odds(r.price) + "</td><td>" + evp(r.ev) + "</td><td>" + Number(r.stake).toFixed(2) + 'u</td><td><span class="pill ' + tone(r.score) + '">' + (r.score == null ? "–" : Math.round(r.score)) + "</span> " + esc(tierName(r.tier)) +
        "</td><td>" + et(r.logged) + ' <span class="dim">' + (r.tag === "in-game" ? "in-game" : (r.min_before != null ? r.min_before + " min before tip" : "")) + "</span></td><td>" + esc(r.version) +
        "</td><td>" + (r.result ? '<span class="res ' + esc(r.result) + '">' + esc(r.result) + "</span> " + esc(r.actual == null ? "" : r.actual) + (r.units_k != null ? " " + units(r.units_k, "¼K") : "") : '<span class="dim">pending</span>') + "</td></tr>";
    }).join("");
    return board("last-night", "Last night (" + d + ")" + (graded ? " · graded" : ""),
      "Last night's staked list exactly as it was listed: logged before each bet was placed (in-game rows were logged during the game at the live price). Stakes and Sam scores at entry under that night's rules (" + esc(Y.rows[0].version) + "; the under-50 = Bench rule starts Dec 5). Results fill in after the 4 AM grading; every row is also in Pick history.",
      tableHtml([["Player", "l"], ["Prop", "l"], ["FD"], ["EV"], ["Stake", "", "Quarter-Kelly stake as staked that night."], ["Sam", "", "Sam score at entry."], ["Logged", "", "When it was logged, and minutes before tip (or in-game)."], ["Rules"], ["Result"]], rows));
  }

  // ---------------------------------------------------------------- Matchups
  function renderMatchups(D) {
    var lean = { OVERS: '<span class="pos">Overs</span>', UNDERS: '<span class="neg">Unders</span>', MIXED: '<span class="dim">Mixed</span>' };
    var rows = (D.rows || []).map(function (r, i) {
      var f = r.facts || {};
      var wp = f.win_prob ? Object.keys(f.win_prob).map(function (t) { return esc(t) + " " + f.win_prob[t] + "%"; }).join("<br>") : "–";
      var flags = (f.flags || []).map(function (x) { return '<span class="chip"' + (/Mismatch|Tank/.test(x) ? ' style="color:var(--bad)"' : "") + ">" + esc(x) + "</span>"; }).join("");
      var outs = Object.keys(f.out || {}).map(function (t) { return (f.out[t] || []).length ? "<b>" + esc(t) + "</b>: " + esc(f.out[t].join(", ")) : ""; }).filter(Boolean).join("<br>") || "–";
      return '<tr><td class="l rk">' + (i + 1) + '</td><td class="l"><span class="player">' + esc(r.game) + '</span><div class="dim" style="font-size:12px">' + esc(r.status || "") + "</div>" + (flags ? '<div style="margin-left:-6px">' + flags + "</div>" : "") + "</td>" +
        '<td><span class="pill ' + (r.score >= 75 ? "t-good" : r.score >= 60 ? "t-mid" : "t-low") + '">' + r.score + "</span> " + esc(tierName(r.tier)) + "</td><td>" + (lean[r.lean] || esc(r.lean)) + "</td><td>" + esc(f.spread || "–") + "</td><td>" + wp + "</td><td>" + (f.total == null ? "–" : f.total) +
        "</td><td>" + (f.quality == null ? "–" : f.quality) + "</td><td>" + (f.importance == null ? "–" : f.importance) + "</td><td>" + (f.ev_props || 0) + "</td><td>" + (f.freed_min || 0) + '</td><td class="l" style="white-space:normal;min-width:180px">' + outs + "</td></tr>";
    }).join("");
    var top = (D.rows || [])[0];
    app.innerHTML = hero("Tonight · " + esc(D.date), "Matchups", "Tonight's games ranked for player-prop betting by the Sam Matchup Score (0-100). Display only: it never changes a pick or a stake.", ["#matchups", "See the games"],
      '<div class="stats"><div class="stat"><b>' + (D.rows || []).length + '</b><span>Games</span></div><div class="stat"><b>' + (top ? esc(top.game) : "–") + '</b><span>Top matchup</span></div><div class="stat"><b>' + (top ? top.score : "–") + "</b><span>Top score</span></div></div>") +
      board("matchups", "Sam Matchup Score", "Competitiveness 20 (win probability from the spread) · game total 20 · +EV props found 15 · injuries 10 (minutes freed for teammates with props) · game quality 10 · importance 5 (at most 1 point through December) · rest 5; matchup defense 15 is scored but not shown publicly. A 75+ · B 60-74 · C 45-59 · D under 45. Flags marked (info) carry no points.",
        tableHtml([["#", "l"], ["Game", "l"], ["Score", "", "Sam Matchup Score, 0-100: how good this game looks for player props tonight."], ["Lean", "", "Competitiveness, game total, matchup defense and rest each vote. Overs = 3+ point to overs and at most one doesn't; Unders = at most one points to overs; Mixed = in between."],
          ["Spread", "", "Pregame point spread (DraftKings via ESPN)."], ["Win %", "", "Each team's chance to win from the spread (normal model, 12-point SD)."], ["Total", "", "Pregame over/under."],
          ["Quality", "", "FiveThirtyEight-style game quality, 0-100: each team's point differential mapped to 1-100, then the harmonic mean."], ["Importance", "", "Standings leverage (playoff / play-in lines), play-in race, playoff preview and even records, ramped up as the season goes on."],
          ["+EV props", "", "How many +EV props the model found in this game today."], ["Freed min", "", "Injuries scoring: minutes ruled-out players free for teammates with props tonight (each one's last-5 average, only if he played in the last 10 days). 60 = full marks."], ["Out", "l", "Players ruled out (RotoWire)."]],
          rows || '<tr><td class="l empty" colspan="12">No games found.</td></tr>'));
    jump([["matchups", "Matchups"], ["footer", "Disclaimer"]]);
  }

  // ---------------------------------------------------------------- Records
  function recTable(rows) {
    return tableHtml([["Record", "l"], ["W-L-P"], ["Win rate", "", "Wins / (wins + losses), with the number of decided picks."], ["Flat 1u", "", "Profit at a flat 1 unit per pick."], ["¼K", "", "Profit at the quarter-Kelly stakes the record logs (research records have none)."], ["ROI", "", "Flat profit per unit risked."], ["CLV", "", "Average closing-line value of the entry price, in % EV, over the picks seen at the close (n)."]],
      rows.map(function (r) {
        return '<tr><td class="l">' + esc(r.label) + "</td><td>" + wl(r) + "</td><td>" + winN(r) + "</td><td>" + units(r.flat) + "</td><td>" + (r.kelly == null ? '<span class="dim">–</span>' : units(r.kelly)) + "</td><td>" + pct(r.roi) + "</td><td>" + clv(r.clv) + (r.clv_n ? ' <span class="dim">(n ' + r.clv_n + ")</span>" : "") + "</td></tr>";
      }).join(""));
  }
  function renderRecords(D) {
    var R = D.records || [], ch = D.charts || {}, s = ch.series || [];
    var main = R.filter(function (r) { return r.main; }), research = R.filter(function (r) { return !r.main; });
    var calOk = (ch.calibration || []).every(function (c) { return c.n >= (ch.cal_min || 30); });
    var cal = (ch.calibration || []).map(function (c) { return { k: c.bucket, n: c.n, v: Math.round((c.actual - c.pred) * 10) / 10, pred: c.pred, actual: c.actual }; });
    var calRows = cal.map(function (c) { return '<tr><td class="l">' + esc(c.k) + "</td><td>" + c.n + "</td><td>" + pct(c.pred) + "</td><td>" + pct(c.actual) + '</td><td class="' + (c.v > 0 ? "pos" : c.v < 0 ? "neg" : "") + '">' + sgn(c.v, 1) + "</td></tr>"; }).join("");
    var L = D.live || {};
    var liveRows = [["Live (forward, from " + esc(D.live_from) + ")", L.forward || {}], ["Live, backfilled research (before " + esc(D.live_from) + ")", L.backfilled || {}]].map(function (x) {
      var r = x[1]; return '<tr><td class="l">' + x[0] + "</td><td>" + wl(r) + "</td><td>" + winN(r) + "</td><td>" + units(r.flat) + '</td><td class="dim">–</td><td>' + (r.n ? pct(100 * r.flat / r.n) : "–") + "</td><td>" + clv(r.clv) + (r.clv_n ? ' <span class="dim">(n ' + r.clv_n + ")</span>" : "") + "</td></tr>";
    }).join("");
    var c = function (v) { return "var(--" + v + ")"; }, u = function (v) { return sgn(v) + "u"; };
    app.innerHTML = hero("Graded every night from final box scores", "Records", "Every record, graded nightly. Picks logged after tip never count. Units are flat 1u or quarter-Kelly (¼K), labeled everywhere.", ["#main-records", "See the records"], statsHtml(D.tiles)) +
      tabs([["main", "Main"], ["charts", "Charts"], ["research", "Research"]]) +
      '<div class="view" id="view-main" role="tabpanel">' +
      (D.grading_delayed ? '<p class="sub" style="text-align:center"><b>Grading delayed:</b> ' + esc(D.grading_delayed) + "</p>" : "") +
      (D.learns ? board("learns", "Latest learns", "What changed after the last night's grading. Full feed on Methodology.", '<div class="prose">' + learnsHtml(D.learns) + "</div>") : "") +
      board("main-records", "Main records", "The model's staked list (what it bets) and the market records it is built from.", recTable(main)) +
      board("live", "Live (in-game) records", "Flat 1u, never part of the main records. Rows before " + esc(D.live_from) + " were backfilled from saved pastes and are research only; the forward record starts " + esc(D.live_from) + ".", recTable([]).replace("<tbody></tbody>", "<tbody>" + liveRows + "</tbody>")) +
      '<p class="sub" style="text-align:center">Before the current rules (to Nov 23): <a href="v1.html">v1 archive</a>.</p></div>' +
      '<div class="view" id="view-charts" role="tabpanel" hidden><div class="boards2">' +
      board("cum", "Staked list: cumulative units", "Running profit by night, at flat 1u and at the ¼K stakes used.", lineChart(s, [{ key: "cum_flat", label: "Flat 1u", color: c("c1") }, { key: "cum_kelly", label: "¼K", color: c("c2") }], { label: "cumulative units" })) +
      board("clv", "Average CLV by night", "Bars = each night's average CLV (% EV); dashed line = the record's average (" + (ch.clv_avg == null ? "–" : sgn(ch.clv_avg, 2) + "%") + ", on " + (ch.clv_n || 0) + " picks).",
        barChart(s.filter(function (x) { return x.clv != null; }).map(function (x) { return { date: x.date, n: x.clv_n, clv: x.clv }; }), "clv", "date", { ref: ch.clv_avg, fmt: function (v) { return sgn(v, 2) + "%"; } })) +
      board("winexp", "Win rate vs. expected", "Actual win rate each night against the rate the entry fair prices expected: the gap is luck plus edge.", lineChart(s, [{ key: "win", label: "Actual win %", color: c("c1") }, { key: "exp", label: "Expected win % (entry fair)", color: c("c3") }], { suffix: "%" })) +
      board("calib", "Calibration", (calOk ? "" : "<b>Small sample</b>: buckets under " + (ch.cal_min || 30) + " picks. ") + "Picks bucketed by fair win probability at entry: actual minus predicted hit rate.",
        barChart(cal, "v", "k", { fmt: function (v) { return sgn(v, 1) + " pts"; } }) + tableHtml([["Fair win %", "l"], ["n"], ["Predicted"], ["Actual"], ["Actual − predicted"]], calRows)) +
      board("mkt", "By market (flat 1u)", "", barChart(ch.by_market || [], "flat", "k", { fmt: u })) +
      board("side", "Over vs. under (flat 1u)", "", barChart(ch.by_side || [], "flat", "k", { fmt: u })) +
      board("band", "By price band (flat 1u)", "", barChart(ch.by_band || [], "flat", "k", { fmt: u })) +
      board("evb", "By EV at entry (flat 1u)", "", barChart(ch.by_ev || [], "flat", "k", { fmt: u })) + "</div></div>" +
      '<div class="view" id="view-research" role="tabpanel" hidden>' + board("research-records", "Research and comparison records (" + research.length + ")", "Paper records: no stakes. Kept to test ideas against the main records.", recTable(research)) + "</div>";
    jump([["main-records", "Main records"], ["live", "Live"], ["cum", "Charts"], ["calib", "Calibration"], ["research-records", "Research"], ["footer", "Disclaimer"]]);
  }

  // ---------------------------------------------------------------- History
  function renderHistory(D) {
    var rows = D.rows || [], st = { q: "", date: "", market: "", result: "" };
    var dates = Array.from(new Set(rows.map(function (r) { return r.date; }))).sort().reverse(), markets = Array.from(new Set(rows.map(function (r) { return r.market; }))).sort();
    function draw() {
      var q = st.q.toLowerCase(), list = rows.filter(function (r) {
        return (!q || r.player.toLowerCase().indexOf(q) >= 0) && (!st.date || r.date === st.date) && (!st.market || r.market === st.market) && (!st.result || r.result === st.result);
      }).slice().reverse();
      var w = 0, l = 0, uk = 0, uf = 0; list.forEach(function (r) { w += r.result === "W"; l += r.result === "L"; uk += r.units_k; uf += r.units_flat; });
      document.getElementById("h-sum").innerHTML = list.length + " picks · " + w + "-" + l + " · " + units(uk, "¼K") + " · " + units(uf, "flat 1u");
      document.getElementById("h-body").innerHTML = list.map(function (r) {
        return '<tr><td class="l">' + esc(r.date) + '</td><td class="l"><span class="player">' + esc(r.player) + "</span>" + '<span class="chip">' + (r.live ? "in-game" : "pregame") + "</span>" + '</td><td class="l"><span class="prop"><span class="mk">' + esc(r.market) + "</span>" + esc(side(r.side, r.line)) +
          "</span></td><td>" + odds(r.price) + "</td><td>" + odds(r.close) + "</td><td>" + clv(r.clv) + "</td><td>" + Number(r.stake).toFixed(2) + "u</td><td>" + units(r.units_k) + "</td><td>" + units(r.units_flat) +
          '</td><td><span class="res ' + esc(r.result) + '">' + esc(r.result) + "</span> " + esc(r.actual == null ? "" : r.actual) + "</td><td>" + et(r.logged) + "</td></tr>";
      }).join("") || '<tr><td class="l empty" colspan="11">No picks match.</td></tr>';
    }
    var sel = function (id, label, opts) { return '<div class="ctl"><span class="label">' + label + '</span><select id="' + id + '" style="background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:var(--radius);padding:8px 10px;font:14px var(--body)"><option value="">All</option>' + opts.map(function (o) { return "<option>" + esc(o) + "</option>"; }).join("") + "</select></div>"; };
    var w = rows.filter(function (r) { return r.result === "W"; }).length;
    app.innerHTML = hero("Every graded staked pick", "Pick history", "The model's staked list, pick by pick: entry price, closing fair price, CLV, the ¼K stake used and the units won or lost (¼K and flat 1u).", ["data/history.csv", "Download CSV"],
      '<div class="stats"><div class="stat"><b>' + rows.length + '</b><span>Graded picks</span></div><div class="stat"><b>' + w + "-" + (rows.length - w) + "</b><span>W-L</span></div></div>") +
      '<section class="board tall" id="history"><div class="board-head"><h2>Graded picks</h2><p id="h-sum"></p></div>' +
      '<div class="filters"><div class="ctl"><span class="label">Player</span><input type="search" id="h-q" placeholder="Search a player"></div>' + sel("h-date", "Date", dates) + sel("h-market", "Market", markets) + sel("h-result", "Result", ["W", "L", "P"]) +
      '<a class="btn ghost" href="data/history.csv" download="scusebet_history.csv">Download CSV</a></div>' +
      tableHtml([["Date", "l"], ["Player", "l"], ["Prop", "l"], ["Entry"], ["Close", "", "Fair (no-vig) price at the close, in American odds."], ["CLV", "", "Expected value of the entry price at the closing fair price, in %."], ["Stake", "", "Quarter-Kelly stake used (1u = 1% of bankroll)."], ["¼K"], ["Flat 1u"], ["Result"], ["Logged"]], "").replace("<tbody></tbody>", '<tbody id="h-body"></tbody>') + "</section>";
    jump([["history", "Graded picks"], ["footer", "Disclaimer"]]);
    document.getElementById("h-q").addEventListener("input", function (e) { st.q = e.target.value; draw(); });
    ["date", "market", "result"].forEach(function (k) { document.getElementById("h-" + k).addEventListener("change", function (e) { st[k] = e.target.value; draw(); }); });
    draw();
  }

  // ---------------------------------------------------------------- Daily learns (owner, 12/14)
  function learnsHtml(d) {
    if (!d) return "";
    var groups = [["results", "Results"], ["weights", "Weights"], ["versions", "Rules"], ["milestones", "Milestones"], ["fixes", "Fixed"], ["notes", "Notes"]];
    var items = groups.map(function (g) { return (d[g[0]] || []).map(function (t) { return "<li><b>" + g[1] + ":</b> " + esc(t) + "</li>"; }).join(""); }).join("");
    return '<div class="learn"><p><b>' + esc(d.date) + "</b>" + (d.grading === "delayed" ? ' <span class="chip">Grading delayed</span>' : "") + "</p><ul>" + (items || "<li>Nothing changed.</li>") + "</ul></div>";
  }

  // ---------------------------------------------------------------- Methodology
  function renderMethod(D) {
    var w = (D.weights || []).map(function (x) { return '<tr><td class="l">' + esc(x.label) + "</td><td>" + (x.w == null ? "–" : x.w) + "</td></tr>"; }).join("");
    var v = (D.versions || []).slice().reverse().map(function (x) { return '<tr><td class="l">' + esc(x.v) + '</td><td class="l">' + esc(x.from === "0000-00-00" ? "start" : x.from) + '</td><td class="l" style="white-space:normal;min-width:260px">' + esc(x.note) + "</td></tr>"; }).join("");
    var f = (D.feed || []).map(learnsHtml).join("");
    var p = function (id, t, body) { return board(id, t, "", '<div class="prose">' + body + "</div>"); };
    app.innerHTML = hero("How it works", "Methodology", "How fair prices are built, what qualifies a pick, how the Sam score and stakes work, and how picks are graded.", ["#fair", "Read it"]) +
      '<div class="boards2">' +
      p("fair", "Fair prices", "<p>Each prop's fair price comes from other markets, not from FanDuel. Prices from several sportsbooks and betting exchanges are <b>devigged</b> (the bookmaker's margin removed so both sides add up to 100%), and the fair probability is their median. A pick needs <b>3 or more</b> independent sources at FanDuel's line. Exchanges count because their prices come from bettors trading against each other. A second, deliberately cautious devig (the worst case across methods) must also show value.</p><p><b>EV</b> is how much FanDuel's price beats that fair price.</p>") +
      p("qualify", "What qualifies a pick", "<p>The <b>staked list</b> is the union of: market BETs (EV +2% or more at FanDuel's line, 3+ sources, cautious devig above zero), alternate-line BETs (+4% or more, +300 or shorter), <b>Sam's rule</b> (screener +EV and the projection model agreeing), screener picks at +2% or more, and in-game picks at +2% with a live Sam score of B or better (only while that live record has 30+ graded picks). Live prices showing more than +15% EV are treated as stale and ignored.</p><p>Picks with an entry Sam score under 40 are tracked, not bet (from 12/14, provisional; it was 50 before).</p>") +
      board("sam", "The Sam score", "13 parts; current weights (points out of 100). A part moves off its starting weight only when the nightly fit's 95% interval excludes zero on 3 nights in a row.", tableHtml([["Part", "l"], ["Weight"]], w)) +
      p("staking", "Staking", "<p>Quarter-Kelly on the fair probability, 1 unit = 1% of bankroll, capped at <b>" + D.caps.player + "u per player</b>, <b>" + D.caps.game + "u per game</b> and <b>" + D.caps.night + "u per night</b>; the lowest Sam scores are trimmed first. Results are also shown at a flat 1u per pick.</p>") +
      p("tip", "No writes after tip", "<p>A pick counts only if it was logged before its game started (in-game picks are logged during the game at the live price and marked). Nothing is changed after tip: a later re-score can't replace a run's picks, and records use the score frozen at entry.</p>") +
      p("grading", "Grading", "<p>Every night at 4 AM ET the day's picks are graded from final ESPN box scores. Closing-line value (CLV) compares the entry price with the fair price at the close; positive CLV is the best long-run sign of real edge.</p>") +
      "</div>" +
      board("changelog", "Changelog by rule version", "", tableHtml([["Version", "l"], ["From", "l"], ["What changed", "l"]], v)) +
      board("changes", "What changed", "Written after each night's grading, newest first: results, weight moves, rule changes, milestones and fixes.", '<div class="prose">' + (f || "<p>No changes yet.</p>") + "</div>");
    jump([["fair", "Fair prices"], ["qualify", "Qualifying"], ["sam", "Sam score"], ["staking", "Staking"], ["changelog", "Changelog"], ["changes", "What changed"]]);
  }
  function renderV1(D) {
    app.innerHTML = hero("Archive", "v1 archive", "Results under the first rule set, before November 24. Kept public for the full history.") + board("v1", "v1 records", "", recTable(D.records || []));
    jump([["v1", "v1 records"], ["footer", "Disclaimer"]]);
  }
  var R = { v1: renderV1, tonight: renderTonight, matchups: renderMatchups, records: renderRecords, history: renderHistory, method: renderMethod };
  if (R[PAGE]) load(function (D) { R[PAGE](D); });
})();
