"use strict";
const data = JSON.parse(document.getElementById("data").textContent);
const $ = (id) => document.getElementById(id);
const modules = new Map(data.modules.map((m) => [m.path, m]));
const paths = [...modules.keys()];
const changed = new Set(data.changed);
const palette = {
  focus: "#65edbc",
  direct: "#6cb5ff",
  indirect: "#768eb1",
  imports: "#b19aff",
  other: "#495972",
};
const iconPaths = {
  map: "M3 5h6v6H3z M15 14h6v6h-6z M6 11v6h9 M15 4h6v6h-6z M9 8h6",
  history: "M3 12a9 9 0 1 0 2-6L3 9m0-6v6h6m3-2v5l4 2",
  rules: "m12 2 9 4v6q-1 7-9 10Q4 19 3 12V6z M8 12l3 3 5-6",
  folder: "M3 6h7l2 2h9v12H3z M3 11h18",
  file: "M14 2H5v20h14V7z M14 2v6h5 M10 12l-2 2 2 2m4-4 2 2-2 2",
  open: "m6 9 6 6 6-6",
  closed: "m9 6 6 6-6 6",
  search: "M16 16l5 5 M18 10a8 8 0 1 0-16 0 8 8 0 1 0 16 0",
  camera: "M3 7h5l2-3h4l2 3h5v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  fit: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  repo: "M4 19V5q0-2 2-2h13v18H6a2 2 0 0 1 0-4h13 M9 7h5",
};
function icon(name, size = 16) {
  const a = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24",
    width: size,
    height: size,
    fill: "none",
    stroke: "currentColor",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "stroke-width": 1.7,
    "aria-hidden": true,
  }))
    a.setAttribute(k, v);
  const p = document.createElementNS(a.namespaceURI, "path");
  p.setAttribute("d", iconPaths[name]);
  a.append(p);
  return a;
}
function el(tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls || "";
  if (text !== undefined) node.textContent = text;
  return node;
}
const leaf = (p) => p.split("/").pop();
function button(cls, fn) {
  const b = el("button", cls);
  b.onclick = fn;
  return b;
}
function save(blob, name) {
  const link = el("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}
function download() {
  save(
    new Blob([JSON.stringify(data)], { type: "application/json" }),
    "riftmap-report.json",
  );
}
const nav = [...document.querySelectorAll("nav button")];
function view(v) {
  for (const b of nav) {
    const show = b.dataset.view === v;
    b.classList.toggle("active", show);
    $(b.dataset.view).hidden = !show;
  }
  if (v === "map") requestAnimationFrame(layout);
  if (window.innerWidth <= 850) window.scrollTo(0, 0);
}
for (const b of nav) {
  b.prepend(icon(b.dataset.view));
  b.onclick = () => view(b.dataset.view);
}
for (const item of document.querySelectorAll("[data-icon]"))
  item.append(icon(item.dataset.icon));
$("project").append(icon("repo"), el("span", "ellipsis", data.project));
document.title = data.project + " · Riftmap";
$("export").prepend(icon("download"));
$("export").onclick = download;
$("help").onclick = () => $("guide").showModal();
const findings = data.violations.length + data.warnings.length;
$("flag").textContent = findings || "";
$("summary").textContent =
  paths.length +
  " modules  /  " +
  data.edges.length +
  " imports  /  " +
  data.commits.length +
  " commits  /  " +
  data.cycles.length +
  " cyclic group" +
  (data.cycles.length === 1 ? "" : "s");
const touches = new Map(paths.map((p) => [p, 0]));
for (const c of data.commits)
  for (const p of c.files) touches.set(p, touches.get(p) + 1);
let links,
  imports,
  reverse,
  ranking,
  focus,
  parents,
  related,
  tests,
  direct,
  groupBy,
  filter = "all",
  tab = "Impact",
  isolated = false;
const closed = new Set();
let visibleLimit = 400;
function index() {
  imports = new Map(paths.map((p) => [p, new Map()]));
  reverse = new Map(paths.map((p) => [p, new Set()]));
  links = [];
  for (const e of data.edges) {
    if (e.kind === "typing" && !$("typing").checked) continue;
    const out = imports.get(e.source);
    if (!out.has(e.target)) {
      out.set(e.target, e);
      reverse.get(e.target).add(e.source);
      links.push(e);
    }
  }
  ranking = [...paths].sort(
    (a, b) => score(b) - score(a) || a.localeCompare(b),
  );
  groupBy = new Map();
  for (const p of paths) {
    const k = modules.get(p).group;
    if (!groupBy.has(k)) groupBy.set(k, []);
    groupBy.get(k).push(p);
  }
}
function score(p) {
  return (
    (1 + touches.get(p)) * (modules.get(p).complexity + reverse.get(p).size)
  );
}
function trace() {
  parents = new Map([[focus, null]]);
  const queue = [focus];
  for (let i = 0; i < queue.length; i++)
    for (const p of reverse.get(queue[i])) {
      if (!parents.has(p)) {
        parents.set(p, queue[i]);
        queue.push(p);
      }
    }
  related = queue.slice(1);
  direct = reverse.get(focus);
  tests = related.filter((p) => modules.get(p).test);
}
function kind(p) {
  return p === focus
    ? "focus"
    : direct.has(p)
      ? "direct"
      : imports.get(focus).has(p)
        ? "imports"
        : parents.has(p)
          ? "indirect"
          : "other";
}
function pathTo(p) {
  const result = [p];
  while (parents.get(p)) {
    p = parents.get(p);
    result.push(p);
  }
  return result.reverse();
}
function choose(p, reset = true) {
  focus = p;
  closed.delete(modules.get(focus).group);
  trace();
  tree();
  details();
  if ($("map").hidden) view("map");
  if (reset) {
    zoom = 1;
    dx = 0;
    dy = 0;
  }
  layout();
  const row = $("tree").querySelector(".active");
  if (row && !$("query").value && innerWidth > 850)
    row.scrollIntoView({ block: "nearest" });
  if (innerWidth <= 850 && document.activeElement !== $("query"))
    window.scrollTo(0, 0);
}
function fileRow(p, indent, metric) {
  const b = button(
    "row" + (indent ? " indent" : "") + (p === focus ? " active" : ""),
    () => choose(p),
  );
  b.title = p;
  b.dataset.path = p;
  b.setAttribute("aria-label", p);
  if (p === focus) b.setAttribute("aria-current", "true");
  b.append(
    icon("file", 15),
    el("span", "ellipsis", leaf(p)),
    el("small", "", metric),
  );
  return b;
}
function tree() {
  const panel = $("tree");
  panel.replaceChildren();
  const q = $("query").value.toLowerCase().trim();
  const matches = (p) => p.toLowerCase().includes(q);
  const fragment = new DocumentFragment();
  let count = 0;
  let moreMatches = false;
  if (filter !== "all") {
    for (const p of filter === "hot" ? ranking : data.changed) {
      if (matches(p)) {
        if (count === visibleLimit) {
          moreMatches = true;
          break;
        }
        fragment.append(fileRow(p, false, filter === "hot" ? score(p) : "Δ"));
        count++;
      }
    }
  } else {
    for (const [group, items] of groupBy) {
      const files = items.filter(matches);
      if (!files.length) continue;
      const collapsed = !q && closed.has(group);
      if (count >= visibleLimit && !collapsed) {
        moreMatches = true;
        break;
      }
      const b = button("row group", () => {
        if (q) {
          $("query").value = "";
          closed.add(group);
        } else if (closed.has(group)) {
          closed.delete(group);
        } else closed.add(group);
        tree();
      });
      b.title = group;
      b.setAttribute("aria-expanded", !collapsed);
      b.append(
        icon(collapsed ? "closed" : "open"),
        icon("folder"),
        el("span", "ellipsis", group),
        el("small", "", files.length),
      );
      fragment.append(b);
      if (!collapsed)
        for (const p of files) {
          if (count >= visibleLimit) {
            moreMatches = true;
            break;
          }
          fragment.append(
            fileRow(p, true, changed.has(p) ? "Δ" : reverse.get(p).size),
          );
          count++;
        }
      if (moreMatches) break;
    }
  }
  if (!fragment.childNodes.length)
    fragment.append(
      el(
        "p",
        "empty",
        filter === "changed" && !q
          ? "No added or modified files. Supply a prior JSON snapshot with --baseline."
          : "No matching modules.",
      ),
    );
  if (moreMatches) {
    const more = button("row", () => {
      visibleLimit += 400;
      tree();
    });
    more.textContent = "Show more files";
    fragment.append(more);
  }
  panel.append(fragment);
  $("fileCount").textContent =
    q || filter !== "all"
      ? count + (moreMatches ? "+" : "") + " / " + paths.length
      : paths.length;
}
const filters = document.querySelectorAll("[data-filter]");
function setFilter(value) {
  filter = value;
  visibleLimit = 400;
  filters.forEach((b) => {
    b.classList.toggle("active", b.dataset.filter === value);
    b.setAttribute("aria-pressed", b.dataset.filter === value);
  });
  tree();
}
filters.forEach((b) => (b.onclick = () => setFilter(b.dataset.filter)));
$("query").oninput = () => {
  visibleLimit = 400;
  tree();
};
$("query").onkeydown = (e) => {
  if (e.isComposing || !["Enter", "ArrowDown"].includes(e.key)) return;
  const rows = [...$("tree").querySelectorAll("[data-path]")];
  if (!rows.length) return;
  e.preventDefault();
  if (e.key === "ArrowDown") return rows[0].focus();
  const q = e.target.value.trim().toLowerCase();
  const match =
    rows.find((b) => b.dataset.path.toLowerCase() === q) ||
    rows.find((b) => leaf(b.dataset.path).toLowerCase() === q) ||
    rows[0];
  choose(match.dataset.path);
  $("tree").querySelector(".active")?.scrollIntoView({ block: "nearest" });
};
$("tree").onkeydown = (e) => {
  if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
  const rows = [...$("tree").querySelectorAll("button")];
  const index = rows.indexOf(e.target);
  if (index < 0) return;
  e.preventDefault();
  if (index === 0 && e.key === "ArrowUp") return $("query").focus();
  rows[index + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
};
document.onkeydown = (e) => {
  if ($("guide").open) return;
  if (
    e.key === "/" &&
    !e.ctrlKey &&
    !e.metaKey &&
    document.activeElement !== $("query")
  ) {
    e.preventDefault();
    view("map");
    $("query").focus();
  }
  if (e.key === "Escape") {
    $("query").value = "";
    $("query").blur();
    closed.clear();
    setFilter("all");
    mode(false);
    view("map");
    resetView();
  }
};
function histogram(commits, p) {
  const holder = el("div", "hist");
  const bins = Array(Math.min(32, commits.length)).fill(0);
  for (const [i, c] of commits.entries())
    if (!p || c.files.includes(p))
      bins[Math.floor((i * bins.length) / commits.length)]++;
  const peak = Math.max(1, ...bins);
  for (const n of bins.reverse()) {
    const bin = el("i", n ? "" : "empty");
    bin.style.height = (100 * n) / peak + "%";
    bin.title = n + " commits";
    holder.append(bin);
  }
  return holder;
}
function details() {
  const m = modules.get(focus),
    aside = $("details");
  aside.replaceChildren();
  const intro = el("div", "block"),
    top = el("div", "line");
  top.append(
    el("span", "overline", "Inspector"),
    el("span", "badge", m.test ? "Test file" : "Python"),
  );
  const title = el("div", "title");
  title.append(icon("file", 20), el("span", "", leaf(focus)));
  const metrics = el("div", "metricstrip");
  for (const [name, value] of [
    ["Lines", m.lines],
    ["Functions", m.functions],
    ["Branch score", m.complexity],
  ]) {
    const div = el("div");
    div.append(el("b", "", value), el("span", "", name));
    metrics.append(div);
  }
  intro.append(top, title, el("p", "path", focus), metrics);
  aside.append(intro);
  const panel = el("div", "block"),
    total = el("div", "line");
  total.append(
    el("h3", "", "Change activity"),
    el("span", "count", touches.get(focus) + " commits"),
  );
  panel.append(total);
  if (data.commits.length) {
    const dates = el("div", "line hint");
    dates.append(
      el("span", "", data.commits.at(-1).day),
      el("span", "", data.commits[0].day),
    );
    panel.append(histogram(data.commits, focus), dates);
  } else
    panel.append(el("p", "empty", "No matching Git history in this snapshot."));
  aside.append(panel);
  const tabs = el("div", "tabs"),
    rows = el("div", "links");
  const sections = {
    Impact: related,
    Imports: [...imports.get(focus).keys()],
    Tests: tests,
  };
  for (const [k, items] of Object.entries(sections)) {
    const b = button(tab === k ? "active" : "", () => {
      tab = k;
      details();
      aside.querySelector(".tabs .active").focus({ preventScroll: true });
    });
    b.setAttribute("aria-pressed", tab === k);
    b.append(k, el("small", "", items.length));
    tabs.append(b);
  }
  if (tab === "Tests" && tests.length) {
    const exportTests = button("row export-tests", () => {
      save(
        new Blob([tests.join("\n") + "\n"], {
          type: "text/plain;charset=utf-8",
        }),
        "affected-tests.txt",
      );
    });
    exportTests.textContent = "Download test paths (" + tests.length + ")";
    rows.append(exportTests);
  }
  for (const p of sections[tab].slice(0, 300)) {
    const b = button("row", () => choose(p)),
      dot = el("span", "dot");
    const edge = imports.get(focus).get(p);
    dot.style.background = palette[tab === "Imports" ? "imports" : kind(p)];
    const label =
      tab === "Imports"
        ? "L" + edge.line
        : direct.has(p)
          ? "direct"
          : "indirect";
    b.title = tab === "Imports" ? p + " · " + edge.kind : pathTo(p).join(" → ");
    b.append(dot, el("span", "ellipsis", leaf(p)), el("small", "", label));
    rows.append(b);
  }
  if (!rows.childNodes.length)
    rows.append(
      el(
        "div",
        "empty",
        tab === "Tests"
          ? "No tests reached via imports. Other tests may still be relevant."
          : "No " +
              (tab === "Impact" ? "dependent modules." : "internal imports."),
      ),
    );
  if (sections[tab].length > 300)
    rows.append(
      el("p", "empty", "Showing 300 results. Use the CLI for the full list."),
    );
  aside.append(tabs, rows);
}

// The graph is a bounded projection. Reachability and counts always use the full graph.
const canvas = $("canvas"),
  ctx = canvas.getContext("2d"),
  stage = $("stage");
const TAU = Math.PI * 2;
let w = 0,
  h = 0,
  zoom = 1,
  dx = 0,
  dy = 0,
  nodes = [],
  lines = [],
  hover = null,
  drag = null;
const clamp = (x, low, high) => Math.min(high, Math.max(low, x));
function layout() {
  if (!focus || $("map").hidden) return;
  w = stage.clientWidth;
  h = stage.clientHeight;
  if (!w || !h) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const order = isolated
    ? [focus, ...related]
    : [
        ...new Set([
          focus,
          ...direct,
          ...imports.get(focus).keys(),
          ...related,
          ...ranking,
        ]),
      ];
  const subset = order.slice(0, 160);
  $("scope").textContent =
    subset.length < order.length
      ? subset.length + " of " + order.length + " nodes"
      : isolated
        ? related.length + " dependents"
        : "";
  const positions = new Map(),
    first = new Set([...direct, ...imports.get(focus).keys()]);
  const ring = subset.filter((p) => p !== focus && first.has(p)).slice(0, 11);
  const outer = subset
    .filter((p) => p !== focus && !ring.includes(p))
    .sort(
      (a, b) =>
        modules.get(a).group.localeCompare(modules.get(b).group) ||
        a.localeCompare(b),
    );
  const tight = w < 480 || h < 400;
  const rx = Math.max(60, w / 2 - (tight ? 27 : 74)),
    ry = Math.max(50, h / 2 - 62);
  function position(p, x, y) {
    const n = {
      p,
      x,
      y,
      ax: x,
      ay: y,
      r:
        p === focus
          ? 13
          : Math.min(
              11,
              4.6 + Math.sqrt(reverse.get(p).size + imports.get(p).size) * 1.6,
            ),
      kind: kind(p),
    };
    positions.set(p, n);
  }
  position(focus, 0, 0);
  function arrange(items, radius, phase) {
    items.forEach((p, i) => {
      const angle = phase + (i * TAU) / items.length;
      const spread = radius * (1 + 0.07 * Math.sin(7.6 * i + 1.9));
      position(p, Math.cos(angle) * rx * spread, Math.sin(angle) * ry * spread);
    });
  }
  arrange(ring, outer.length ? 0.5 : 0.79, -1.34);
  for (let start = 0, level = 0; start < outer.length; level++) {
    const n =
      outer.length <= 26
        ? outer.length
        : Math.min(outer.length - start, 30 + level * 9);
    arrange(
      outer.slice(start, start + n),
      1 - (level % 4) * 0.21,
      -0.37 + level * 0.33,
    );
    start += n;
  }
  nodes = [...positions.values()];
  lines = links
    .filter((e) => positions.has(e.source) && positions.has(e.target))
    .map((e) => [positions.get(e.source), positions.get(e.target), e.kind]);
  // Soft springs keep packages together. Elliptical repulsion leaves room for labels.
  const gap = Math.min(
    tight ? 72 : 125,
    Math.sqrt((w * h) / (nodes.length || 1)) * 0.94,
  );
  for (let t = 0; t < 85; t++) {
    for (const [a, b] of lines) {
      const force = a.p === focus || b.p === focus ? 0.001 : 0.008;
      const ex = (b.x - a.x) * force,
        ey = (b.y - a.y) * force;
      a.x += ex;
      a.y += ey;
      b.x -= ex;
      b.y -= ey;
    }
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      for (let j = 0; j < i; j++) {
        const b = nodes[j];
        let x = (a.x - b.x) / gap,
          y = (a.y - b.y) / (gap * 0.57);
        const dist = Math.sqrt(x * x + y * y) || 0.001;
        if (dist > 1.3) continue;
        const k = ((1.3 - dist) / dist) * 0.18 * gap;
        a.x += x * k;
        a.y += y * k * 0.6;
        b.x -= x * k;
        b.y -= y * k * 0.6;
      }
    }
    for (const n of nodes) {
      n.x = clamp(n.x + (n.ax - n.x) * 0.036, -rx, rx);
      n.y = clamp(n.y + (n.ay - n.y) * 0.038, -ry, ry);
    }
    nodes[0].x = 0;
    nodes[0].y = 0;
  }
  hover = null;
  $("tooltip").hidden = true;
  paint();
}
function point(n) {
  return [w / 2 + n.x * zoom + dx, h / 2 + n.y * zoom + dy - 10];
}
function radius(n) {
  return n.r * clamp(Math.sqrt(zoom), 0.68, 1.5);
}
function paint() {
  if (!nodes.length) return;
  $("scale").textContent = Math.round(zoom * 100) + "%";
  ctx.clearRect(0, 0, w, h);
  const occupied = [];
  for (const n of nodes) {
    const [x, y] = point(n),
      r = radius(n) + 3;
    occupied.push([x - r, y - r, x + r, y + r]);
  }
  for (const bright of [false, true])
    for (const [a, b, k] of lines) {
      const strong =
        a.p === focus || b.p === focus || a === hover || b === hover;
      if (strong !== bright) continue;
      const [x, y] = point(a),
        [u, v] = point(b);
      const midX = (x + u) / 2 - (v - y) * 0.085,
        midY = (y + v) / 2 + (u - x) * 0.085;
      const angle = Math.atan2(v - midY, u - midX);
      const ink =
        a.p === focus
          ? palette.imports
          : b.p === focus
            ? palette.direct
            : bright
              ? palette.focus
              : "#5e799e";
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.quadraticCurveTo(midX, midY, u, v);
      ctx.strokeStyle = ink;
      ctx.lineWidth = bright ? 1.55 : 1;
      ctx.globalAlpha = bright ? 0.89 : nodes.length > 85 ? 0.17 : 0.38;
      ctx.setLineDash(k === "typing" ? [4, 5] : []);
      ctx.stroke();
      ctx.setLineDash([]);
      if (bright || zoom > 1.4) {
        ctx.save();
        ctx.translate(u, v);
        ctx.rotate(angle);
        ctx.translate(-radius(b) - 4, 0);
        ctx.fillStyle = ink;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(-7, -3.3);
        ctx.lineTo(-7, 3.3);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }
    }
  ctx.globalAlpha = 1;
  for (const n of [...nodes].reverse()) {
    const [x, y] = point(n),
      r = radius(n),
      ink = palette[n.kind];
    const chosen = n.p === focus,
      glow = chosen || n === hover;
    if (glow) {
      const grad = ctx.createRadialGradient(x, y, 0, x, y, 62);
      grad.addColorStop(0, ink + "53");
      grad.addColorStop(1, ink + "00");
      ctx.fillStyle = grad;
      ctx.fillRect(x - 62, y - 62, 124, 124);
      ctx.beginPath();
      ctx.arc(x, y, r + 6, 0, TAU);
      ctx.lineWidth = 1.3;
      ctx.strokeStyle = ink + "ca";
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.fillStyle = ink;
    ctx.fill();
    ctx.strokeStyle = "#0e1621";
    ctx.lineWidth = 2;
    ctx.stroke();
    if (chosen || changed.has(n.p)) {
      ctx.beginPath();
      ctx.arc(x, y, r * 0.36, 0, TAU);
      ctx.fillStyle = chosen ? "#114a40" : "#fff";
      ctx.fill();
    }
  }
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const n of nodes) {
    const [x, y] = point(n),
      r = radius(n),
      chosen = n.p === focus;
    if (x < -30 || x > w + 30 || y < 0 || y > h) continue;
    const label = leaf(n.p),
      text = label.length > 21 ? label.slice(0, 17) + "…py" : label;
    ctx.font =
      (chosen ? "bold 13px" : w < 500 ? "10px" : "11px") +
      " ui-monospace,monospace";
    const bw = ctx.measureText(text).width + 14;
    const xx = clamp(x, bw / 2 + 2, w - bw / 2 - 2),
      yy = y + r + (chosen ? 23 : 14);
    const rect = [xx - bw / 2, yy - 10, xx + bw / 2, yy + 10];
    if (
      !chosen &&
      occupied.some(
        (q) =>
          q[0] < rect[2] && q[2] > rect[0] && q[1] < rect[3] && q[3] > rect[1],
      )
    )
      continue;
    occupied.push(rect);
    ctx.fillStyle = chosen ? "#14332f" : "#0c121bf0";
    ctx.beginPath();
    ctx.roundRect(rect[0], yy - (chosen ? 12 : 9), bw, chosen ? 24 : 18, 5);
    ctx.fill();
    if (chosen) {
      ctx.lineWidth = 1;
      ctx.strokeStyle = "#397765";
      ctx.stroke();
    }
    ctx.fillStyle = chosen
      ? palette.focus
      : n.kind === "other"
        ? "#a0afc4"
        : "#e0e7f2";
    ctx.fillText(text, xx, yy + 1);
  }
}
function hit(x, y) {
  return nodes.find((n) => {
    const [u, v] = point(n);
    return Math.hypot(u - x, v - y) < radius(n) + 6;
  });
}
function scaleTo(newZoom, x = w / 2, y = h / 2 - 10) {
  const z = clamp(newZoom, 0.3, 4),
    factor = z / zoom;
  dx = x - w / 2 - (x - w / 2 - dx) * factor;
  dy = y - h / 2 + 10 - (y - h / 2 + 10 - dy) * factor;
  zoom = z;
  paint();
}
function resetView() {
  zoom = 1;
  dx = 0;
  dy = 0;
  paint();
}
function mode(focused) {
  isolated = focused;
  $("overview").classList.toggle("active", !isolated);
  $("isolate").classList.toggle("active", isolated);
  resetView();
  layout();
}
canvas.onpointerdown = (e) => {
  canvas.setPointerCapture(e.pointerId);
  drag = { x: e.offsetX, y: e.offsetY, dx, dy };
  $("tooltip").hidden = true;
};
canvas.onpointermove = (e) => {
  const x = e.offsetX,
    y = e.offsetY;
  if (drag) {
    dx = drag.dx + x - drag.x;
    dy = drag.dy + y - drag.y;
    paint();
    return;
  }
  const found = hit(x, y),
    tt = $("tooltip");
  if (found !== hover) {
    hover = found;
    paint();
  }
  canvas.style.cursor = hover ? "pointer" : "grab";
  tt.hidden = !hover;
  if (hover) {
    tt.textContent = hover.p;
    tt.style.left = clamp(x + 12, 0, w - tt.offsetWidth - 5) + "px";
    tt.style.top = Math.max(0, y - 42) + "px";
  }
};
canvas.onpointerup = (e) => {
  const n = hit(e.offsetX, e.offsetY);
  if (drag && n && Math.hypot(e.offsetX - drag.x, e.offsetY - drag.y) < 5)
    choose(n.p);
  drag = null;
};
canvas.onpointercancel = () => {
  drag = null;
};
canvas.onpointerleave = () => {
  hover = null;
  $("tooltip").hidden = true;
  paint();
};
canvas.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    scaleTo(zoom * Math.exp(-e.deltaY * 0.0017), e.offsetX, e.offsetY);
  },
  { passive: false },
);
$("in").onclick = () => scaleTo(zoom * 1.25);
$("out").onclick = () => scaleTo(zoom / 1.25);
$("fit").onclick = $("scale").onclick = resetView;
$("overview").onclick = () => mode(false);
$("isolate").onclick = () => mode(true);
$("typing").onchange = () => {
  index();
  choose(focus);
};
$("snapshot").onclick = () => {
  const image = el("canvas");
  image.width = canvas.width;
  image.height = canvas.height;
  const g = image.getContext("2d");
  g.fillStyle = "#0b1018";
  g.fillRect(0, 0, image.width, image.height);
  g.drawImage(canvas, 0, 0);
  image.toBlob((blob) => save(blob, "riftmap.png"));
};

function page(id, title, info) {
  const main = el("div", "inner");
  main.append(el("h1", "", title), el("p", "", info));
  $(id).append(main);
  return main;
}
function section(root, title) {
  const box = el("div", "card");
  root.append(el("h2", "section", title), box);
  return box;
}
function link(p, note) {
  const b = button("bar", () => {
    tab = "Impact";
    choose(p);
  });
  b.title = p;
  b.append(icon("file"), el("span", "ellipsis", p), el("small", "", note));
  return b;
}
function timeline() {
  const root = page(
    "history",
    "Change history",
    "Explore the commits touching current files. Select any file to inspect its present-day dependencies.",
  );
  const commits = [...data.commits].reverse();
  if (!commits.length) {
    root.append(
      el(
        "div",
        "card",
        "No history captured. Scan a Git working tree with --history 300.",
      ),
    );
    return;
  }
  const box = el("div", "card"),
    heading = el("div", "line"),
    commitInfo = el("div");
  const slider = el("input", "range");
  slider.type = "range";
  slider.min = 0;
  slider.max = commits.length - 1;
  slider.value = slider.max;
  slider.setAttribute("aria-label", "Commit");
  slider.oninput = () => {
    const c = commits[+slider.value];
    heading.replaceChildren(
      el("h2", "", c.day + "  /  " + c.oid),
      el("span", "badge", +slider.value + 1 + " of " + commits.length),
    );
    commitInfo.replaceChildren(
      el("span", "muted", c.files.length + " files in this commit"),
    );
    c.files
      .slice(0, 40)
      .forEach((p) => commitInfo.append(link(p, "Inspect →")));
    if (c.files.length > 40)
      commitInfo.append(el("p", "muted", "Showing the first 40 files."));
  };
  slider.oninput();
  box.append(heading, histogram(data.commits), slider, commitInfo);
  root.append(box);
  const grid = el("div", "grid"),
    left = el("div"),
    right = el("div");
  const most = section(left, "Most frequently changed"),
    pairs = section(right, "Files that change together");
  [...paths]
    .sort((a, b) => touches.get(b) - touches.get(a))
    .filter((p) => touches.get(p))
    .slice(0, 20)
    .forEach((p) => most.append(link(p, touches.get(p) + " commits")));
  for (const pair of data.pairs.slice(0, 20)) {
    const b = button("bar", () => choose(pair.a));
    b.title = pair.a + " + " + pair.b + " · shared commits divided by union";
    b.append(
      el("span", "ellipsis", leaf(pair.a) + " + " + leaf(pair.b)),
      el(
        "small",
        "",
        pair.count + " shared · " + Math.round(pair.strength * 100) + "%",
      ),
    );
    pairs.append(b);
  }
  if (!data.pairs.length)
    pairs.append(el("p", "empty", "No pairs shared two qualifying commits."));
  grid.append(left, right);
  root.append(grid);
}
function review() {
  const root = page(
    "rules",
    "Architecture review",
    "Cycles use runtime imports, including function-local imports. Rules and size limits come from .riftmap.toml.",
  );
  const newIssues = new Set(data.new_issues);
  const policy = section(root, "Policy findings  ·  " + data.violations.length);
  for (const msg of data.violations) {
    const block = el("div", "detail");
    block.append(
      el(
        "span",
        newIssues.has(msg) ? "alert" : "muted",
        newIssues.has(msg) ? "Finding  " : "Baseline  ",
      ),
      msg,
    );
    policy.append(block);
  }
  if (!data.violations.length)
    policy.append(el("span", "soft", "No policy violations detected."));
  for (const [i, cycle] of data.cycles.entries()) {
    const box = section(root, "Cyclic group " + (i + 1));
    cycle.forEach((p) => box.append(link(p, "View →")));
  }
  if (data.warnings.length) {
    const list = section(root, "Scan warnings");
    data.warnings.forEach((msg) => list.append(el("div", "detail alert", msg)));
  }
  if (data.suggested_tests?.length) {
    const list = section(root, "Suggested tests for this change");
    for (const p of data.suggested_tests) list.append(link(p, "Inspect →"));
  }
  if (changed.size || data.removed.length) {
    const list = section(root, "Snapshot changes");
    for (const p of changed) list.append(link(p, "Added or edited"));
    for (const p of data.removed)
      list.append(el("div", "detail", "Removed  " + p));
  }
}
index();
timeline();
review();
choose(ranking[0]);
new ResizeObserver(layout).observe(stage);
