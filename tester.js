/* Tester page: the web page testers use. Plain JavaScript, no framework, no build step.
 *
 * Two halves in one file:
 *   1. Pure functions (building the report, the link, the filter, ...). Also loadable from Node
 *      for tests: `module.exports` at the bottom.
 *   2. The page itself (DOM), only started when a `document` exists.
 *
 * Safety rules the code keeps on purpose:
 *   - Every string from data.json goes in with textContent / setAttribute, never as HTML.
 *   - Links to GitHub are built only from `repo` after it passes isValidRepo().
 *   - The only thing stored in the browser is the tester's own picks, notes, build and theme.
 *   - No network calls except reading data.json from the same folder.
 */
(function (root) {
  "use strict";

  var MAX_LINK = 6000; // GitHub prefill links longer than this get a Copy fallback
  var MAX_NOTE = 300;
  var MAX_BUILD = 40;
  var DISCORD_LIMIT = 1900; // Discord stops at 2000 characters

  // ---------- pure functions ----------

  /** "Quick Test: pick moods" -> "Quick Test"; no colon -> "Other". */
  function splitArea(title) {
    var t = String(title == null ? "" : title);
    var i = t.indexOf(":");
    if (i <= 0) return "Other";
    var a = t.slice(0, i).trim();
    return a || "Other";
  }

  /** "owner/name" with only characters GitHub allows. */
  function isValidRepo(repo) {
    return typeof repo === "string" && /^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(repo) &&
      repo.split("/").every(function (p) { return p !== "." && p !== ".."; });
  }

  /** Build names: letters, digits, dots and dashes, 1..40. Anything else gives "". */
  function cleanBuild(v) {
    var s = String(v == null ? "" : v).trim();
    return /^[A-Za-z0-9.-]+$/.test(s) && s.length <= MAX_BUILD ? s : "";
  }

  /** Reads ?build=<version> from a query string such as "?build=5.1.0-test7". Bad value -> "". */
  function buildFromQuery(search) {
    var m = /(?:^|[?&])build=([^&#]*)/.exec(String(search || ""));
    if (!m) return "";
    var raw;
    try { raw = decodeURIComponent(m[1].replace(/\+/g, " ")); } catch (e) { return ""; }
    return cleanBuild(raw);
  }

  /** Keeps only well-formed items from data.json; everything is plain text. */
  function normalizeData(data) {
    var d = data && typeof data === "object" ? data : {};
    var items = Array.isArray(d.items) ? d.items : [];
    var seen = {};
    var out = [];
    items.forEach(function (it) {
      if (!it || typeof it !== "object") return;
      var id = typeof it.id === "string" ? it.id : "";
      if (!/^[A-Za-z0-9_.-]{1,60}$/.test(id) || seen[id]) return;
      var title = typeof it.title === "string" ? it.title.trim() : "";
      if (!title) return;
      seen[id] = true;
      out.push({
        id: id,
        title: title.slice(0, 300),
        look: typeof it.look === "string" ? it.look.slice(0, 600) : "",
        area: typeof it.area === "string" && it.area.trim() ? it.area.trim().slice(0, 60) : splitArea(title),
        firstIn: typeof it.firstIn === "string" ? it.firstIn.slice(0, 60) : ""
      });
    });
    var dl = typeof d.downloadUrl === "string" && /^https:\/\/[^\s]+$/.test(d.downloadUrl) ? d.downloadUrl : "";
    return {
      project: typeof d.project === "string" && d.project.trim() ? d.project.trim().slice(0, 80) : "Tester",
      repo: isValidRepo(d.repo) ? d.repo : "",
      updatedAt: typeof d.updatedAt === "string" ? d.updatedAt.slice(0, 40) : "",
      latestBuild: cleanBuild(d.latestBuild),
      downloadUrl: dl,
      items: out
    };
  }

  /** Area chips: [{ name, count }] in first-seen order. */
  function areaCounts(items) {
    var order = [];
    var map = {};
    items.forEach(function (it) {
      if (!(it.area in map)) { map[it.area] = 0; order.push(it.area); }
      map[it.area]++;
    });
    return order.map(function (n) { return { name: n, count: map[n] }; });
  }

  /** area "" = all; query matches title, the what-to-check line and the area, any case. */
  function filterItems(items, area, query) {
    var q = String(query || "").trim().toLowerCase();
    return items.filter(function (it) {
      if (area && it.area !== area) return false;
      if (!q) return true;
      return (it.title + " " + it.look + " " + it.area).toLowerCase().indexOf(q) !== -1;
    });
  }

  /** { works, off, untested } for the picks over the current items. */
  function countPicks(items, picks) {
    var c = { works: 0, off: 0, untested: 0 };
    items.forEach(function (it) {
      var p = picks && picks[it.id];
      if (p === "works") c.works++;
      else if (p === "off") c.off++;
      else c.untested++;
    });
    return c;
  }

  /** Storage key: project + build + data version, so a new data version never inherits old picks. */
  function storageKey(data) {
    return "tester:" + data.project + ":" + (data.latestBuild || "-") + ":" + (data.updatedAt || "-");
  }

  /** The two result maps the report sends. Only "works" and "off"; only known items; notes capped. */
  function reportMaps(items, picks, notes) {
    var results = {};
    var out = {};
    items.forEach(function (it) {
      var p = picks && picks[it.id];
      if (p === "works" || p === "off") results[it.id] = p;
      var n = notes && typeof notes[it.id] === "string" ? notes[it.id].trim().slice(0, MAX_NOTE) : "";
      if (n && p === "off") out[it.id] = n;
    });
    return { results: results, notes: out };
  }

  /** The issue body: one fenced json block, then a short human summary. */
  function buildReportBody(data, build, picks, notes) {
    var maps = reportMaps(data.items, picks, notes);
    var payload = { schema: 1, project: data.project, build: cleanBuild(build), results: maps.results, notes: maps.notes };
    var c = countPicks(data.items, picks);
    var lines = [];
    lines.push("```json");
    lines.push(JSON.stringify(payload, null, 2));
    lines.push("```");
    lines.push("");
    lines.push("**" + data.project + " test results, build " + (payload.build || "unknown") + "**");
    lines.push("Works " + c.works + " · Something's off " + c.off + " · Not tested " + c.untested);
    data.items.forEach(function (it) {
      if (maps.results[it.id] === "off") {
        lines.push("- Off: " + it.title + (maps.notes[it.id] ? " — " + maps.notes[it.id] : ""));
      }
    });
    return lines.join("\n");
  }

  function issueBase(repo) { return "https://github.com/" + repo + "/issues/new"; }

  function q(params) {
    return Object.keys(params).filter(function (k) { return params[k] !== "" && params[k] != null; })
      .map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(params[k]); }).join("&");
  }

  /** Link that opens the prefilled results form. { url, tooLong } ; tooLong -> show Copy results. */
  function buildReportLink(data, build, picks, notes) {
    if (!isValidRepo(data.repo)) return { url: "", tooLong: false, body: "" };
    var body = buildReportBody(data, build, picks, notes);
    var url = issueBase(data.repo) + "?" + q({
      template: "test-report.yml",
      title: "Test results: " + (cleanBuild(build) || "build"),
      report: body
    });
    return { url: url, tooLong: url.length > MAX_LINK, body: body };
  }

  /** Link that opens the bug form with the item and build filled in. */
  function buildBugLink(data, item, build, note) {
    if (!isValidRepo(data.repo)) return "";
    var params = {
      template: "bug.yml",
      title: item ? "Bug: " + item.title.slice(0, 120) : "Bug: ",
      build: cleanBuild(build)
    };
    if (item) {
      params.item = item.title + " [" + item.id + "]";
      params.first_in = item.firstIn;
      if (note && String(note).trim()) params.what_happened = String(note).trim().slice(0, MAX_NOTE);
    }
    var url = issueBase(data.repo) + "?" + q(params);
    if (url.length > MAX_LINK) {
      delete params.what_happened;
      url = issueBase(data.repo) + "?" + q(params);
    }
    return url;
  }

  function buildFeatureLink(data) {
    if (!isValidRepo(data.repo)) return "";
    return issueBase(data.repo) + "?" + q({ template: "feature.yml" });
  }

  /** Short plain summary to paste in Discord. */
  function buildDiscordSummary(data, build, picks, notes) {
    var maps = reportMaps(data.items, picks, notes);
    var c = countPicks(data.items, picks);
    var works = [];
    var off = [];
    data.items.forEach(function (it) {
      if (maps.results[it.id] === "works") works.push(it.title);
      if (maps.results[it.id] === "off") off.push("- " + it.title + (maps.notes[it.id] ? ": " + maps.notes[it.id] : ""));
    });
    var head = data.project + " test results, build " + (cleanBuild(build) || "unknown");
    var parts = [head];
    if (works.length) parts.push("Works (" + works.length + "): " + works.join("; "));
    if (off.length) parts.push("Something's off (" + off.length + "):\n" + off.join("\n"));
    parts.push("Not tested: " + c.untested);
    var text = parts.join("\n");
    if (text.length > DISCORD_LIMIT) {
      // Drop the long "works" list first, keep the problems.
      parts = [head];
      if (works.length) parts.push("Works: " + works.length + " items");
      if (off.length) parts.push("Something's off (" + off.length + "):\n" + off.join("\n"));
      parts.push("Not tested: " + c.untested);
      text = parts.join("\n");
      if (text.length > DISCORD_LIMIT) text = text.slice(0, DISCORD_LIMIT - 1) + "…";
    }
    return text;
  }

  var api = {
    splitArea: splitArea, isValidRepo: isValidRepo, cleanBuild: cleanBuild, buildFromQuery: buildFromQuery,
    normalizeData: normalizeData, areaCounts: areaCounts, filterItems: filterItems, countPicks: countPicks,
    storageKey: storageKey, reportMaps: reportMaps, buildReportBody: buildReportBody,
    buildReportLink: buildReportLink, buildBugLink: buildBugLink, buildFeatureLink: buildFeatureLink,
    buildDiscordSummary: buildDiscordSummary, MAX_LINK: MAX_LINK
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof document === "undefined") return;

  // ---------- the page ----------

  var $ = function (id) { return document.getElementById(id); };
  var store = {
    get: function (k) { try { return root.localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { root.localStorage.setItem(k, v); } catch (e) { /* private mode: picks just aren't remembered */ } }
  };

  var data = null;
  var key = "";
  var picks = {};
  var notes = {};
  var area = "";
  var query = "";
  var build = "";
  var rows = {}; // item id -> { el, update() }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    var b = $("theme");
    b.textContent = t === "dark" ? "Light" : "Dark";
    b.setAttribute("aria-label", t === "dark" ? "Switch to the light look" : "Switch to the dark look");
  }

  function initTheme() {
    var saved = store.get("tester:theme");
    setTheme(saved === "light" || saved === "dark" ? saved : "dark");
    $("theme").addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      store.set("tester:theme", next);
      setTheme(next);
    });
  }

  function savePicks() { store.set(key, JSON.stringify({ picks: picks, notes: notes })); }

  function loadPicks() {
    try {
      var o = JSON.parse(store.get(key) || "{}");
      var ids = {};
      data.items.forEach(function (it) { ids[it.id] = true; });
      Object.keys(o.picks || {}).forEach(function (k) {
        if (ids[k] && (o.picks[k] === "works" || o.picks[k] === "off")) picks[k] = o.picks[k];
      });
      Object.keys(o.notes || {}).forEach(function (k) {
        if (ids[k] && typeof o.notes[k] === "string") notes[k] = o.notes[k].slice(0, MAX_NOTE);
      });
    } catch (e) { /* ignore a damaged saved value */ }
  }

  function bugHref(it) { return buildBugLink(data, it, build, notes[it.id] || ""); }

  function makeRow(it) {
    var li = el("li", "item");
    var main = el("div", "item-main");
    main.appendChild(el("div", "item-title", it.title));
    if (it.look) main.appendChild(el("div", "item-look", it.look));
    if (it.firstIn) main.appendChild(el("div", "item-first", "First in " + it.firstIn));

    var offBox = el("div", "off-box");
    offBox.hidden = true;
    var noteLbl = el("label", "sr-or-small", "What went wrong? (optional)");
    var nid = "note-" + it.id;
    noteLbl.setAttribute("for", nid);
    var note = el("textarea", "input note");
    note.id = nid;
    note.rows = 2;
    note.maxLength = MAX_NOTE;
    note.value = notes[it.id] || "";
    var link = el("a", "btn warn-btn", "Open a prefilled bug report");
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    offBox.appendChild(noteLbl);
    offBox.appendChild(note);
    offBox.appendChild(link);
    offBox.appendChild(el("div", "tiny", "Opens a separate GitHub bug report with this item and your build filled in. Your passes still go in Send my results below."));
    main.appendChild(offBox);

    var seg = el("fieldset", "seg");
    var lg = el("legend", "sr", "Result for " + it.title);
    seg.appendChild(lg);
    var opts = [["works", "Works"], ["untested", "Not tested"], ["off", "Something's off"]];
    var inputs = {};
    opts.forEach(function (o) {
      var lab = el("label", "seg-opt seg-" + o[0]);
      var inp = document.createElement("input");
      inp.type = "radio";
      inp.name = "r-" + it.id;
      inp.value = o[0];
      inputs[o[0]] = inp;
      inp.addEventListener("change", function () {
        if (o[0] === "untested") delete picks[it.id]; else picks[it.id] = o[0];
        savePicks();
        update();
        renderBar();
      });
      lab.appendChild(inp);
      lab.appendChild(el("span", null, o[1]));
      seg.appendChild(lab);
    });

    note.addEventListener("input", function () {
      notes[it.id] = note.value;
      savePicks();
      link.href = bugHref(it);
    });

    function update() {
      var p = picks[it.id] || "untested";
      inputs[p].checked = true;
      offBox.hidden = p !== "off";
      if (p === "off") link.href = bugHref(it);
    }
    update();
    li.appendChild(main);
    li.appendChild(seg);
    rows[it.id] = { update: update };
    return li;
  }

  function renderChips() {
    var box = $("chips");
    box.textContent = "";
    var list = [{ name: "", label: "All", count: data.items.length }].concat(
      areaCounts(data.items).map(function (a) { return { name: a.name, label: a.name, count: a.count }; }));
    list.forEach(function (c) {
      var b = el("button", "chip" + (c.name === area ? " on" : ""), c.label + " " + c.count);
      b.type = "button";
      b.setAttribute("aria-pressed", c.name === area ? "true" : "false");
      b.addEventListener("click", function () { area = c.name; renderChips(); renderList(); });
      box.appendChild(b);
    });
  }

  function renderList() {
    var ul = $("list");
    ul.textContent = "";
    rows = {};
    var shown = filterItems(data.items, area, query);
    shown.forEach(function (it) { ul.appendChild(makeRow(it)); });
    $("nomatch").hidden = shown.length > 0 || data.items.length === 0;
  }

  function renderBar() {
    var c = countPicks(data.items, picks);
    $("counts").textContent = "Works " + c.works + " · Something's off " + c.off + " · Not tested " + c.untested;
  }

  function show(view) {
    $("view-list").hidden = view !== "list";
    $("view-send").hidden = view !== "send";
    $("bar").hidden = view !== "list" || data.items.length === 0;
    if (view === "send") { prepareSend(); $("send-title").focus(); }
    else root.scrollTo(0, 0);
  }

  function prepareSend() {
    var r = buildReportLink(data, build, picks, notes);
    var gh = $("open-gh");
    var copy = $("copy-results");
    var tooLong = $("too-long");
    if (!r.url) {
      gh.hidden = true;
      copy.hidden = true;
      tooLong.textContent = "This page isn't connected to a GitHub project, so use Copy results for Discord below.";
      return;
    }
    gh.hidden = r.tooLong;
    copy.hidden = !r.tooLong;
    tooLong.textContent = r.tooLong ? "Your results are too long for a link, so copy them and paste them into a new test report on GitHub." : "";
    if (!r.tooLong) gh.href = r.url;
    copy.onclick = function () { copyText(r.body, "copied-gh"); };
    $("copy-discord").onclick = function () { copyText(buildDiscordSummary(data, build, picks, notes), "copied-discord"); };
    $("copied-gh").textContent = "";
    $("copied-discord").textContent = "";
    var hasGh = !!data.repo;
    $("gh-section").hidden = !hasGh;
    $("gh-open-new").href = hasGh ? issueBase(data.repo) + "?" + q({ template: "test-report.yml" }) : "#";
    $("gh-open-new").hidden = !r.tooLong;
  }

  function copyText(text, statusId) {
    var s = $(statusId);
    function ok() { s.textContent = "Copied ✓"; }
    function fail() { s.textContent = "Couldn't copy. Select the text and copy it yourself."; fallbackShow(text, s); }
    if (root.navigator && root.navigator.clipboard && root.navigator.clipboard.writeText) {
      root.navigator.clipboard.writeText(text).then(ok, fail);
    } else fail();
  }

  function fallbackShow(text, s) {
    var ta = s.parentNode.querySelector("textarea.fallback");
    if (!ta) {
      ta = el("textarea", "input fallback");
      ta.readOnly = true;
      ta.rows = 6;
      s.parentNode.appendChild(ta);
    }
    ta.value = text;
    ta.focus();
    ta.select();
  }

  function renderBanner() {
    $("page-title").textContent = data.project + " tester page";
    document.title = data.project + " tester page";
    var n = data.items.length;
    $("latest").textContent = data.latestBuild
      ? "Latest build: " + data.latestBuild + " · " + n + (n === 1 ? " item" : " items") + " to check"
      : n + (n === 1 ? " item" : " items") + " to check";
    var dl = $("download");
    if (data.downloadUrl) { dl.href = data.downloadUrl; dl.hidden = false; } else dl.hidden = true;

    var fromUrl = buildFromQuery(root.location.search);
    var saved = cleanBuild(store.get("tester:build:" + data.project) || "");
    build = fromUrl || saved || data.latestBuild;
    var inp = $("build");
    inp.value = build;
    $("build-from").hidden = !fromUrl;
    $("build-from").textContent = "from your " + data.project;
    inp.addEventListener("input", function () {
      var v = cleanBuild(inp.value);
      build = v;
      $("build-from").hidden = true;
      inp.setAttribute("aria-invalid", v || !inp.value ? "false" : "true");
      if (v) store.set("tester:build:" + data.project, v);
      Object.keys(rows).forEach(function (id) { rows[id].update(); });
    });

    var bug = $("bug-link");
    var feat = $("feature-link");
    var bl = buildBugLink(data, null, build, "");
    var fl = buildFeatureLink(data);
    bug.hidden = !bl;
    feat.hidden = !fl;
    if (bl) bug.href = bl;
    if (fl) feat.href = fl;
    inp.addEventListener("change", function () { var b2 = buildBugLink(data, null, build, ""); if (b2) bug.href = b2; });
  }

  function start(raw) {
    data = normalizeData(raw);
    key = storageKey(data);
    loadPicks();
    renderBanner();
    var empty = data.items.length === 0;
    $("empty").hidden = !empty;
    $("has-items").hidden = empty;
    if (!empty) {
      renderChips();
      renderList();
      renderBar();
      $("search").addEventListener("input", function (e) { query = e.target.value; renderList(); });
    }
    $("send").addEventListener("click", function () { show("send"); });
    $("back").addEventListener("click", function () { show("list"); });
    show("list");
  }

  function fail() {
    $("page-title").textContent = "Tester page";
    $("has-items").hidden = true;
    $("empty").hidden = true;
    $("bar").hidden = true;
    $("load-error").hidden = false;
    $("banner").hidden = true;
  }

  initTheme();
  fetch("data.json", { cache: "no-cache" }).then(function (r) {
    if (!r.ok) throw new Error("bad status");
    return r.json();
  }).then(start, fail);
})(typeof window !== "undefined" ? window : this);
