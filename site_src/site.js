/* ScuseBET public site: one static script for every page. Each page loads its own data/<page>.json. No trackers. */
(function () {
  "use strict";
  var PAGE = document.body.getAttribute("data-page");
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function odds(v) { if (v == null || v === "") return "–"; v = Math.round(Number(v)); return (v > 0 ? "+" : "") + v; }
  function sgn(v, d) { if (v == null || isNaN(v)) return "–"; v = Number(v); return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d == null ? 2 : d); }
  function units(v, basis) { return v == null ? "–" : '<span class="' + (v > 0 ? "pos" : v < 0 ? "neg" : "") + '">' + sgn(v) + "u</span>" + (basis ? ' <span class="dim">' + basis + "</span>" : ""); }
  function pct(v, d) { return v == null ? "–" : Number(v).toFixed(d == null ? 1 : d) + "%"; }
  function clv(v) { return v == null ? '<span class="dim">–</span>' : '<span class="' + (v > 0 ? "pos" : v < 0 ? "neg" : "") + '">' + sgn(v, 2) + "%</span>"; }
  function evp(v) { return v == null ? "–" : sgn(100 * v, 1) + "%"; }
  function side(s, line) { return (s === "over" ? "o" : "u") + line; }
  function et(iso, withDay) {
    if (!iso) return "–";
    var d = new Date(iso);
    try { return d.toLocaleString("en-US", Object.assign({ hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }, withDay ? { month: "short", day: "numeric" } : {})) + " ET"; }
    catch (e) { return d.toISOString().slice(11, 16) + " UTC"; }
  }
  function tier(s) { return s >= 65 ? "t-good" : s >= 50 ? "t-mid" : "t-low"; }
  function info(text) { return '<button type="button" class="info" data-tip="' + esc(text) + '" aria-label="More info">i</button>'; }
  function wl(r) { return r.w + "-" + r.l + (r.p ? "-" + r.p : ""); }
  function winN(r) { var d = r.w + r.l; return d ? pct(100 * r.w / d) + ' <span class="dim">(n ' + d + ")</span>" : "–"; }

  // ---------------------------------------------------------------- theme + tips
  var root = document.documentElement;
  try { var th = localStorage.getItem("sb-theme"); if (th) root.setAttribute("data-theme", th); } catch (e) {}
  var tb = document.querySelector("button.theme");
  if (tb) tb.addEventListener("click", function () {
    var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("sb-theme", next); } catch (e) {}
  });
  var tip = document.createElement("div"); tip.id = "tip"; tip.hidden = true; tip.setAttribute("role", "tooltip"); document.body.appendChild(tip);
  var tipFor = null;
  function showTip(b) {
    tip.textContent = b.getAttribute("data-tip"); tip.hidden = false; tipFor = b; b.setAttribute("aria-expanded", "true");
    var r = b.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8), y = r.bottom + 8;
    if (y + h > window.innerHeight - 8) y = Math.max(8, r.top - h - 8);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { if (tipFor) tipFor.setAttribute("aria-expanded", "false"); tip.hidden = true; tipFor = null; }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".info");
    if (b) { e.stopPropagation(); if (tipFor === b) hideTip(); else showTip(b); return; }
    hideTip();
  });
  document.addEventListener("mouseover", function (e) { var b = e.target.closest && e.target.closest(".info"); if (b && matchMedia("(hover:hover)").matches) showTip(b); });
  document.addEventListener("mouseout", function (e) { var b = e.target.closest && e.target.closest(".info"); if (b && tipFor === b && matchMedia("(hover:hover)").matches) hideTip(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hideTip(); });
  window.addEventListener("scroll", hideTip, { passive: true });

  function card(title, note, body, extra) {
    return '<section class="card"' + (extra || "") + '><div class="card-head"><h2>' + title + "</h2>" + (note ? "<p>" + note + "</p>" : "") + "</div>" + body + "</section>";
  }
  function table(head, rows) {
    return '<div class="scroll"><table><thead><tr>' + head.map(function (h) {
      return '<th class="' + (h[1] || "") + '">' + h[0] + (h[2] ? " " + info(h[2]) : "") + "</th>";
    }).join("") + "</tr></thead><tbody>" + (rows || "") + "</tbody></table></div>";
  }

  // ---------------------------------------------------------------- charts (inline SVG, no libraries)
  function lineChart(series, lines, opts) {
    var W = 720, H = 240, L = 44, R = 28, T = 14, B = 30, xs = series.length;
    if (!xs) return '<p class="note">Nothing graded yet.</p>';
    var vals = []; lines.forEach(function (l) { series.forEach(function (s) { if (s[l.key] != null) vals.push(s[l.key]); }); });
    var lo = Math.min(0, Math.min.apply(null, vals)), hi = Math.max(0, Math.max.apply(null, vals)); if (hi === lo) hi = lo + 1;
    var X = function (i) { return L + (xs === 1 ? (W - L - R) / 2 : i * (W - L - R) / (xs - 1)); }, Y = function (v) { return T + (hi - v) * (H - T - B) / (hi - lo); };
    var g = "", ticks = 4;
    for (var k = 0; k <= ticks; k++) { var v = lo + k * (hi - lo) / ticks; g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="var(--grid)"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + (opts && opts.suffix ? v.toFixed(0) + opts.suffix : v.toFixed(1)) + "</text>"; }
    g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(0) + '" y2="' + Y(0) + '" stroke="var(--muted)" stroke-width="1"/>';
    var step = Math.max(1, Math.ceil(xs / 8));
    series.forEach(function (s, i) { if (i % step === 0 || i === xs - 1) g += '<text x="' + X(i) + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(s.date.slice(5)) + "</text>"; });
    lines.forEach(function (l) {
      var pts = series.map(function (s, i) { return s[l.key] == null ? null : X(i) + "," + Y(s[l.key]); }).filter(Boolean);
      g += '<polyline fill="none" stroke="' + l.color + '" stroke-width="2.5" points="' + pts.join(" ") + '"/>';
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

  // ---------------------------------------------------------------- shared bits
  function tilesHtml(t) {
    return '<div class="tiles">' +
      '<div class="tile"><div class="v">' + t.w + "-" + t.l + (t.p ? "-" + t.p : "") + '</div><div class="k">Staked record ' + info("Wins and losses of the model's staked list (every pick it put units on, graded from final box scores). Picks logged after tip never count.") + '</div><div class="s">win rate ' + winN(t) + "</div></div>" +
      '<div class="tile"><div class="v">' + sgn(t.kelly) + 'u</div><div class="k">Units, ¼K ' + info("Profit in units at the stakes actually used (quarter-Kelly, 1u = 1% of bankroll, capped per player, game and night). The same record at a flat 1u a pick is shown below.") + '</div><div class="s">flat 1u: ' + sgn(t.flat) + "u</div></div>" +
      '<div class="tile"><div class="v">' + (t.clv == null ? "–" : sgn(t.clv, 2) + "%") + '</div><div class="k">Average CLV ' + info("Closing-line value: the expected value of the entry price measured against the fair price at the close. Positive means the price beat the closing market, the best long-run sign of real edge.") + '</div><div class="s">n ' + (t.clv_n || 0) + " picks seen at the close</div></div>" +
      '<div class="tile"><div class="v">' + (t.beat == null ? "–" : t.beat + "%") + '</div><div class="k">Beat the close ' + info("Share of staked picks whose entry price beat the closing fair price (CLV above zero), out of the picks with a closing price.") + '</div><div class="s">of ' + (t.beat_n || 0) + " picks with a close</div></div></div>";
  }
  function load(cb) {
    fetch("data/" + PAGE + ".json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(cb).catch(function () {
      document.getElementById("app").innerHTML = '<p class="dim">Data could not load. Try again in a minute.</p>';
    });
  }
  var app = document.getElementById("app");

  // ---------------------------------------------------------------- Tonight
  function renderTonight(D) {
    var picks = D.picks || [], st = { market: "", side: "", tier: "", sort: "score" }, open = null;
    var markets = Array.from(new Set(picks.map(function (p) { return p.market; }))).sort();
    function pickHtml(p, i) {
      return '<button type="button" class="pick" data-i="' + i + '" aria-expanded="' + (open === i) + '"><div class="top"><span><span class="player">' + esc(p.player) + '</span> <span class="dim">' + esc(p.team || "") + "</span></span>" +
        '<span class="pill ' + tier(p.score) + '">' + Math.round(p.score) + "</span></div>" +
        '<div><span class="mk">' + esc(p.market) + "</span>" + esc(side(p.side, p.line)) + " · <b>" + odds(p.price) + "</b> FanDuel</div>" +
        '<div class="nums"><span>EV ' + evp(p.ev) + "</span><span>stake " + Number(p.stake).toFixed(2) + "u ¼K</span><span>logged " + et(p.logged) + (p.min_before != null ? " · " + p.min_before + " min before tip" : "") + "</span></div></button>";
    }
    function detailHtml(p) {
      var bars = (p.bars || []).map(function (b) {
        return '<div class="bar"><span>' + esc(b.label) + '</span><span class="track"><span class="fill" style="display:block;width:' + (b.max ? Math.max(0, Math.min(100, 100 * b.pts / b.max)) : 0) + '%"></span></span><span class="dim">' + b.pts + "/" + b.max + "</span></div>";
      }).join("");
      var m = p.minutes, mu = p.matchup;
      return '<div class="detail"><div><h3>Sam score ' + Math.round(p.score) + " (" + esc(p.tier) + ") " + info("ScuseBET's 0-100 rating: 13 parts, each worth up to the points shown. It ranks picks; it never changes a stake. Under 50 is tracked, not bet.") + '</h3><div class="bars" style="margin-top:8px">' + (bars || '<p class="dim">No part breakdown for this pick.</p>') + "</div></div>" +
        '<dl class="facts"><dt>EV at entry</dt><dd>' + evp(p.ev) + "</dd><dt>Fair price</dt><dd>" + odds(p.fair_odds) + (p.fair ? " (" + pct(100 * p.fair) + ")" : "") + "</dd><dt>Sources</dt><dd>" + (p.sources || "–") + " books / exchanges</dd>" +
        "<dt>FanDuel at entry</dt><dd>" + odds(p.price) + "</dd><dt>FanDuel now</dt><dd>" + odds(p.price_now) + "</dd>" +
        "<dt>Matchup Score</dt><dd>" + (mu && mu.score != null ? Math.round(mu.score) + " (" + esc(mu.tier) + ", " + esc((mu.lean || "").toLowerCase()) + ")" : "–") + "</dd>" +
        "<dt>Minutes</dt><dd>" + (m ? m.avg5 + " last 5" + (m.avg15 != null ? " · " + m.avg15 + " games 6-15" : "") + (m.pf != null ? " · " + m.pf + " fouls" : "") : "–") + "</dd>" +
        "<dt>Form (last 10)</dt><dd>" + (p.form10 ? esc(p.form10) + " cleared " + esc(side(p.side, p.line)) : "–") + "</dd>" +
        "<dt>Injury status</dt><dd>" + esc(p.injury || "active") + "</dd><dt>Logged</dt><dd>" + et(p.logged, true) + (p.min_before != null ? " (" + p.min_before + " min before tip)" : "") + "</dd>" +
        "<dt>From</dt><dd>" + esc((p.records || []).join(", ") || "–") + "</dd></dl></div>";
    }
    function draw() {
      var list = picks.map(function (p, i) { return Object.assign({ _i: i }, p); }).filter(function (p) {
        return (!st.market || p.market === st.market) && (!st.side || p.side === st.side) && (!st.tier || p.tier === st.tier);
      });
      var key = { score: function (p) { return -(p.score || 0); }, ev: function (p) { return -(p.ev || 0); }, tip: function (p) { return p.tip || ""; } }[st.sort];
      list.sort(function (a, b) { var x = key(a), y = key(b); return x < y ? -1 : x > y ? 1 : 0; });
      var byGame = {}; list.forEach(function (p) { (byGame[p.game || "Other"] = byGame[p.game || "Other"] || []).push(p); });
      var games = (D.games || []).filter(function (g) { return byGame[g.game]; });
      if (byGame.Other) games.push({ game: "Other" });
      var html = games.map(function (g) {
        var ps = byGame[g.game], body = "";
        ps.forEach(function (p) { body += pickHtml(p, p._i); if (open === p._i) body += detailHtml(p); });
        return '<section class="card"><div class="card-head"><div class="game-head"><h2>' + esc(g.game) + "</h2>" +
          (g.score != null ? '<span class="pill ' + tier(g.score) + '">' + Math.round(g.score) + "</span> " + info("Sam Matchup Score: how good this game looks for player props (closeness, total, injuries freed up, quality, rest).") : "") +
          '<span class="meta">' + [g.tip ? et(g.tip) : "", g.spread ? esc(g.spread) : "", g.total ? "total " + g.total : "", g.lean ? esc(g.lean.toLowerCase()) : ""].filter(Boolean).join(" · ") + "</span></div></div>" +
          '<div class="picks">' + body + "</div></section>";
      }).join("");
      document.getElementById("games").innerHTML = html || '<p class="dim" style="padding:16px 0">No picks with a Sam score of 50+ match these filters tonight.</p>';
    }
    var tracked = (D.tracked || []).map(function (p) {
      return '<tr><td class="l"><span class="player">' + esc(p.player) + '</span></td><td class="l"><span class="mk">' + esc(p.market) + "</span>" + esc(side(p.side, p.line)) + "</td><td>" + odds(p.price) + "</td><td>" + evp(p.ev) + "</td><td>" + Math.round(p.score) + " (" + esc(p.tier) + ")</td><td>" + et(p.logged) + "</td></tr>";
    }).join("");
    app.innerHTML = '<header class="hero"><div class="eyebrow">NBA player props · FanDuel · ' + esc(D.date) + "</div><h1>Tonight's picks</h1>" +
      '<p class="sub">The model\'s staked list for tonight: picks with a Sam score of 50 or more, grouped by game. Tap a pick for its breakdown. Updated ' + esc(D.updated || "") + ".</p></header>" +
      tilesHtml(D.tiles) +
      '<div class="controls"><label>Market <select id="f-market"><option value="">All</option>' + markets.map(function (m) { return "<option>" + esc(m) + "</option>"; }).join("") + "</select></label>" +
      '<label>Side <select id="f-side"><option value="">Both</option><option value="over">Over</option><option value="under">Under</option></select></label>' +
      '<label>Tier <select id="f-tier"><option value="">All</option><option>A</option><option>B</option><option>C</option></select></label>' +
      '<label>Sort <select id="f-sort"><option value="score">Sam score</option><option value="ev">EV</option><option value="tip">Tip time</option></select></label></div>' +
      '<div class="games" id="games"></div>' +
      card("Tracked, not bet", "Qualifying picks with a Sam score under 50: tracked on paper, no stake.", table([["Player", "l"], ["Prop", "l"], ["FD"], ["EV"], ["Sam"], ["Logged"]], tracked || '<tr><td class="l dim" colspan="6">None tonight.</td></tr>'));
    ["market", "side", "tier", "sort"].forEach(function (k) { document.getElementById("f-" + k).addEventListener("change", function (e) { st[k] = e.target.value; draw(); }); });
    document.getElementById("games").addEventListener("click", function (e) {
      var b = e.target.closest(".pick"); if (!b) return; var i = Number(b.getAttribute("data-i")); open = open === i ? null : i; draw();
    });
    draw();
  }

  // ---------------------------------------------------------------- Matchups
  function renderMatchups(D) {
    var lean = { OVERS: '<span class="pos">Overs</span>', UNDERS: '<span class="neg">Unders</span>', MIXED: '<span class="dim">Mixed</span>' };
    var rows = (D.rows || []).map(function (r, i) {
      var f = r.facts || {};
      var wp = f.win_prob ? Object.keys(f.win_prob).map(function (t) { return esc(t) + " " + f.win_prob[t] + "%"; }).join("<br>") : "–";
      var flags = (f.flags || []).map(function (x) { return '<span class="chip' + (/Mismatch|Tank/.test(x) ? " warn" : "") + '">' + esc(x) + "</span>"; }).join("");
      var outs = Object.keys(f.out || {}).map(function (t) { return (f.out[t] || []).length ? "<b>" + esc(t) + "</b>: " + esc(f.out[t].join(", ")) : ""; }).filter(Boolean).join("<br>") || "–";
      return '<tr><td class="l">' + (i + 1) + '</td><td class="l"><span class="player">' + esc(r.game) + '</span><div class="dim" style="font-size:12px">' + esc(r.status || "") + "</div>" + (flags ? "<div>" + flags + "</div>" : "") + "</td>" +
        '<td><span class="pill ' + (r.score >= 75 ? "t-good" : r.score >= 60 ? "t-mid" : "t-low") + '">' + r.score + "</span> " + esc(r.tier) + "</td><td>" + (lean[r.lean] || esc(r.lean)) + "</td><td>" + esc(f.spread || "–") + "</td><td>" + wp + "</td><td>" + (f.total == null ? "–" : f.total) +
        "</td><td>" + (f.quality == null ? "–" : f.quality) + "</td><td>" + (f.importance == null ? "–" : f.importance) + "</td><td>" + (f.ev_props || 0) + "</td><td>" + (f.freed_min || 0) + '</td><td class="l" style="white-space:normal;min-width:180px">' + outs + "</td></tr>";
    }).join("");
    app.innerHTML = '<header class="hero"><div class="eyebrow">Tonight · ' + esc(D.date) + '</div><h1>Matchups</h1><p class="sub">Tonight\'s games ranked for player-prop betting by the Sam Matchup Score (0-100). Display only: it never changes a pick or a stake.</p></header>' +
      card("Sam Matchup Score", "Competitiveness 20 (win probability from the spread) · game total 20 · +EV props found 15 · injuries 10 (minutes freed for teammates with props) · game quality 10 · importance 5 (at most 1 point through December) · rest 5; matchup defense 15 is scored but not shown publicly. A 75+ · B 60-74 · C 45-59 · D under 45. Flags marked (info) carry no points.",
        table([["#", "l"], ["Game", "l"], ["Score", "", "Sam Matchup Score, 0-100: how good this game looks for player props tonight."], ["Lean", "", "Competitiveness, game total, matchup defense and rest each vote. Overs = 3+ point to overs and at most one doesn't; Unders = at most one points to overs; Mixed = in between."],
          ["Spread", "", "Pregame point spread (DraftKings via ESPN)."], ["Win %", "", "Each team's chance to win from the spread (normal model, 12-point SD)."], ["Total", "", "Pregame over/under."],
          ["Quality", "", "FiveThirtyEight-style game quality, 0-100: each team's point differential mapped to 1-100, then the harmonic mean."], ["Importance", "", "Standings leverage (playoff / play-in lines), play-in race, playoff preview and even records, ramped up as the season goes on."],
          ["+EV props", "", "How many +EV props the model found in this game today."], ["Freed min", "", "Injuries scoring: minutes ruled-out players free for teammates with props tonight (each one's last-5 average, only if he played in the last 10 days). 60 = full marks. Prop opportunity, not team strength."], ["Out", "l", "Players ruled out (RotoWire)."]],
          rows || '<tr><td class="l dim" colspan="12">No games found.</td></tr>'));
  }

  // ---------------------------------------------------------------- Records
  function recTable(rows) {
    return table([["Record", "l"], ["W-L-P"], ["Win rate", "", "Wins / (wins + losses), with the number of decided picks."], ["Flat 1u", "", "Profit at a flat 1 unit per pick."], ["¼K", "", "Profit at the quarter-Kelly stakes the record logs (research records have none)."], ["ROI", "", "Flat profit per unit risked."], ["CLV", "", "Average closing-line value of the entry price, in % EV, over the picks seen at the close (n)."]],
      rows.map(function (r) {
        return '<tr><td class="l">' + esc(r.label) + "</td><td>" + wl(r) + "</td><td>" + winN(r) + "</td><td>" + units(r.flat) + "</td><td>" + (r.kelly == null ? '<span class="dim">–</span>' : units(r.kelly)) + "</td><td>" + pct(r.roi) + "</td><td>" + clv(r.clv) + (r.clv_n ? ' <span class="dim">(n ' + r.clv_n + ")</span>" : "") + "</td></tr>";
      }).join(""));
  }
  function renderRecords(D) {
    var R = D.records || [], ch = D.charts || {}, s = ch.series || [];
    var main = R.filter(function (r) { return r.main; }), research = R.filter(function (r) { return !r.main; });
    var calOk = (ch.calibration || []).every(function (c) { return c.n >= (ch.cal_min || 30); });
    var cal = (ch.calibration || []).map(function (c) { return { bucket: c.bucket, n: c.n, gap: Math.round((c.actual - c.pred) * 10) / 10, pred: c.pred, actual: c.actual }; });
    var calRows = cal.map(function (c) { return '<tr><td class="l">' + esc(c.bucket) + "</td><td>" + c.n + "</td><td>" + pct(c.pred) + "</td><td>" + pct(c.actual) + '</td><td class="' + (c.gap > 0 ? "pos" : c.gap < 0 ? "neg" : "") + '">' + sgn(c.gap, 1) + "</td></tr>"; }).join("");
    var L = D.live || {}, lb = L.backfilled || {}, lf = L.forward || {};
    var liveRows = [["Live (forward, from " + esc(D.live_from) + ")", lf], ["Live, backfilled research (before " + esc(D.live_from) + ")", lb]].map(function (x) {
      var r = x[1]; return '<tr><td class="l">' + x[0] + "</td><td>" + wl(r) + "</td><td>" + winN(r) + "</td><td>" + units(r.flat) + '</td><td class="dim">–</td><td>' + (r.n ? pct(100 * r.flat / r.n) : "–") + "</td><td>" + clv(r.clv) + (r.clv_n ? ' <span class="dim">(n ' + r.clv_n + ")</span>" : "") + "</td></tr>";
    }).join("");
    var c = function (v) { return "var(--" + v + ")"; };
    app.innerHTML = '<header class="hero"><div class="eyebrow">Graded every night from final box scores</div><h1>Records</h1><p class="sub">Every record, graded nightly. Picks logged after tip never count. Units are flat 1u or quarter-Kelly (¼K), labeled everywhere.</p></header>' +
      tilesHtml(D.tiles) +
      card("Main records", "The model's staked list (what it bets) and the market records it is built from.", recTable(main)) +
      '<div class="boards">' +
      card("Staked list: cumulative units", "Running profit of the model's staked list by night, at flat 1u and at the ¼K stakes used.", lineChart(s, [{ key: "cum_flat", label: "Flat 1u", color: c("c1") }, { key: "cum_kelly", label: "¼K", color: c("c2") }], { label: "cumulative units" })) +
      card("Average CLV by night", "Bars = each night's average closing-line value (% EV); dashed line = the overall average (" + (ch.clv_avg == null ? "–" : sgn(ch.clv_avg, 2) + "%") + ", n " + (ch.clv_n || 0) + ").",
        barChart(s.filter(function (x) { return x.clv != null; }).map(function (x) { return { date: x.date, n: x.clv_n, clv: x.clv }; }), "clv", "date", { ref: ch.clv_avg, fmt: function (v) { return sgn(v, 2) + "%"; }, label: "CLV by night" })) +
      card("Win rate vs. expected", "Actual win rate each night against the rate the entry fair prices expected. The gap is luck plus edge; over many nights edge shows up as actual above expected.", lineChart(s, [{ key: "win", label: "Actual win %", color: c("c1") }, { key: "exp", label: "Expected win % (entry fair)", color: c("c3") }], { suffix: "%", label: "win rate vs expected" })) +
      card("Calibration", (calOk ? "" : "<b>Small sample</b>: some buckets have fewer than " + (ch.cal_min || 30) + " picks. ") + "Picks bucketed by their fair win probability at entry: predicted vs. actual hit rate.",
        barChart(cal.map(function (x) { return { k: x.bucket, n: x.n, v: x.gap }; }), "v", "k", { fmt: function (v) { return sgn(v, 1) + " pts"; }, label: "calibration gap" }) +
        table([["Fair win %", "l"], ["n"], ["Predicted"], ["Actual"], ["Actual − predicted"]], calRows)) +
      card("By market (flat 1u)", "", barChart(ch.by_market || [], "flat", "k", { fmt: function (v) { return sgn(v) + "u"; } })) +
      card("Over vs. under (flat 1u)", "", barChart(ch.by_side || [], "flat", "k", { fmt: function (v) { return sgn(v) + "u"; } })) +
      card("By price band (flat 1u)", "", barChart(ch.by_band || [], "flat", "k", { fmt: function (v) { return sgn(v) + "u"; } })) +
      card("By EV at entry (flat 1u)", "", barChart(ch.by_ev || [], "flat", "k", { fmt: function (v) { return sgn(v) + "u"; } })) +
      "</div>" +
      card("Live (in-game) records", "Live rows from in-game price checks, flat 1u, never part of the main record. Rows before " + esc(D.live_from) + " were backfilled from saved pastes and are research only; the forward record starts " + esc(D.live_from) + ".", recTable([]).replace("<tbody></tbody>", "<tbody>" + liveRows + "</tbody>")) +
      '<details class="card research"><summary>Research and comparison records (' + research.length + ")</summary>" + recTable(research) + "</details>" +
      '<p class="dim">Before the current rules (to Nov 23): <a href="v1.html">v1 archive</a>.</p>';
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
        return '<tr><td class="l">' + esc(r.date) + '</td><td class="l"><span class="player">' + esc(r.player) + "</span>" + (r.live ? ' <span class="chip">in-game</span>' : "") + '</td><td class="l"><span class="mk">' + esc(r.market) + "</span>" + esc(side(r.side, r.line)) +
          "</td><td>" + odds(r.price) + "</td><td>" + odds(r.close) + "</td><td>" + clv(r.clv) + "</td><td>" + Number(r.stake).toFixed(2) + "u</td><td>" + units(r.units_k) + "</td><td>" + units(r.units_flat) +
          '</td><td><span class="res ' + esc(r.result) + '">' + esc(r.result) + "</span> " + esc(r.actual == null ? "" : r.actual) + "</td><td>" + et(r.logged) + "</td></tr>";
      }).join("") || '<tr><td class="l dim" colspan="11">No picks match.</td></tr>';
    }
    app.innerHTML = '<header class="hero"><div class="eyebrow">Every graded staked pick</div><h1>Pick history</h1><p class="sub">The model\'s staked list, pick by pick: entry price, closing fair price, CLV, the ¼K stake used and the units won or lost (¼K and flat 1u).</p></header>' +
      '<div class="controls"><label>Player <input type="search" id="h-q" placeholder="Search a player"></label>' +
      '<label>Date <select id="h-date"><option value="">All</option>' + dates.map(function (d) { return "<option>" + d + "</option>"; }).join("") + "</select></label>" +
      '<label>Market <select id="h-market"><option value="">All</option>' + markets.map(function (m) { return "<option>" + esc(m) + "</option>"; }).join("") + "</select></label>" +
      '<label>Result <select id="h-result"><option value="">All</option><option>W</option><option>L</option><option>P</option></select></label>' +
      '<a class="btn" href="data/history.csv" download="scusebet_history.csv">Download CSV</a></div>' +
      '<p id="h-sum" class="dim"></p>' +
      card("Graded picks", "Closing = the fair price at the close (no-vig). In-game picks were logged during the game and are part of the staked list.",
        table([["Date", "l"], ["Player", "l"], ["Prop", "l"], ["Entry"], ["Close", "", "Fair (no-vig) price at the close, in American odds."], ["CLV", "", "Expected value of the entry price at the closing fair price, in %."], ["Stake", "", "Quarter-Kelly stake used (1u = 1% of bankroll)."], ["¼K"], ["Flat 1u"], ["Result"], ["Logged"]], "").replace("<tbody></tbody>", '<tbody id="h-body"></tbody>'));
    document.getElementById("h-q").addEventListener("input", function (e) { st.q = e.target.value; draw(); });
    ["date", "market", "result"].forEach(function (k) { document.getElementById("h-" + k).addEventListener("change", function (e) { st[k] = e.target.value; draw(); }); });
    draw();
  }

  // ---------------------------------------------------------------- Methodology
  function renderMethod(D) {
    var w = (D.weights || []).map(function (x) { return '<tr><td class="l">' + esc(x.label) + "</td><td>" + (x.w == null ? "–" : x.w) + "</td></tr>"; }).join("");
    var v = (D.versions || []).slice().reverse().map(function (x) { return '<tr><td class="l">' + esc(x.v) + '</td><td class="l">' + esc(x.from === "0000-00-00" ? "start" : x.from) + '</td><td class="l" style="white-space:normal;min-width:260px">' + esc(x.note) + "</td></tr>"; }).join("");
    var f = (D.feed || []).map(function (d) { return "<li><b>" + esc(d.date) + "</b>: " + esc((d.weights || []).concat(d.notes || []).join("; ")) + "</li>"; }).join("");
    app.innerHTML = '<header class="hero"><div class="eyebrow">How it works</div><h1>Methodology</h1></header>' +
      '<div class="boards">' +
      card("Fair prices", "", '<div class="card-body prose"><p>Each prop\'s fair price comes from other markets, not from FanDuel. Prices from several sportsbooks and betting exchanges are <b>devigged</b> (the bookmaker\'s margin removed so both sides add up to 100%), and the fair probability is their median. A pick needs <b>3 or more</b> independent sources at FanDuel\'s line. Exchanges count because their prices come from bettors trading against each other. A second, deliberately cautious devig (the worst case across methods) must also show value.</p><p><b>EV</b> is how much FanDuel\'s price beats that fair price.</p></div>') +
      card("What qualifies a pick", "", '<div class="card-body prose"><p>The <b>staked list</b> is the union of: market BETs (EV +2% or more at FanDuel\'s line, 3+ sources, cautious devig above zero), alternate-line BETs (+4% or more, +300 or shorter), <b>Sam\'s rule</b> (screener +EV and the projection model agreeing), screener picks at +2% or more, and in-game picks at +2% with a live Sam score of B or better (only while that live record has 30+ graded picks). Live prices showing more than +15% EV are treated as stale and ignored.</p><p>Picks with a Sam score under 50 are tracked, not bet.</p></div>') +
      card("The Sam score", "13 parts; current weights (points out of 100). A part moves off its starting weight only when the nightly fit's 90% interval excludes zero.", table([["Part", "l"], ["Weight"]], w)) +
      card("Staking", "", '<div class="card-body prose"><p>Quarter-Kelly on the fair probability, 1 unit = 1% of bankroll, capped at <b>' + D.caps.player + "u per player</b>, <b>" + D.caps.game + "u per game</b> and <b>" + D.caps.night + 'u per night</b>; the lowest Sam scores are trimmed first. Results are also shown at a flat 1u per pick.</p></div>') +
      card("No writes after tip", "", '<div class="card-body prose"><p>A pick counts only if it was logged before its game started (in-game picks are logged during the game at the live price and marked). Nothing is changed after tip: a later re-score can\'t replace a run\'s picks, and records use the score frozen at entry.</p></div>') +
      card("Grading", "", '<div class="card-body prose"><p>Every night at 4 AM ET the day\'s picks are graded from final ESPN box scores. Closing-line value (CLV) compares the entry price with the fair price at the close; positive CLV is the best long-run sign of real edge.</p></div>') +
      "</div>" +
      card("Changelog by rule version", "", table([["Version", "l"], ["From", "l"], ["What changed", "l"]], v)) +
      card("What changed", "From the nightly learning log: score weight moves and rule notes.", '<div class="card-body prose"><ul>' + (f || "<li>No changes yet.</li>") + "</ul></div>");
  }

  function renderV1(D) {
    app.innerHTML = '<header class="hero"><div class="eyebrow">Archive</div><h1>v1 archive</h1><p class="sub">Results under the first rule set, before November 24. Kept public for the full history.</p></header>' +
      card("v1 records", "", recTable(D.records || []));
  }
  var R = { v1: renderV1, tonight: renderTonight, matchups: renderMatchups, records: renderRecords, history: renderHistory, method: renderMethod };
  if (R[PAGE]) load(function (D) { R[PAGE](D); });
})();
