/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The Shield report: Shield's own numbers, asked from the browser (ui/actors/DadsFamParent.sys.mjs), drawn here. */
"use strict";
const $ = id => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const KINDS = {
  advert: ["Adverts", "megaphone"], tracker: ["Trackers", "eye"], social: ["Social trackers", "thumb-up"],
  fingerprinter: ["Fingerprinters", "fingerprint"], cryptominer: ["Cryptominers", "pickaxe"], scam: ["Scam sites", "hook"],
};
const ORDER = Object.keys(KINDS);
const num = n => Number(n || 0).toLocaleString("en-ZA");
const sum = c => ORDER.reduce((n, k) => n + (c?.[k] || 0), 0);
const dayDate = d => new Date(d + "T12:00:00");
const dayWords = (d, long) => dayDate(d).toLocaleDateString("en-GB", long ? { weekday: "long", day: "numeric", month: "long" } : { weekday: "short", day: "numeric", month: "short" });
let data = null, focus = -1;

function node(tag, attrs = {}, text) {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text != null) e.textContent = text;
  return e;
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const k of kids) e.append(k);
  return e;
}

/** Clean numbers for the left edge: 0 and up to four steps of 1, 2 or 5 times a power of ten. */
function ticks(max) {
  if (max <= 0) return [0, 1];
  const raw = max / 4, p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * p).find(s => s >= raw);
  const out = [];
  for (let v = 0; v <= max + step * 0.001; v += step) out.push(v);
  if (out.at(-1) < max) out.push(out.at(-1) + step);
  return out;
}

/** A column: rounded at the top, square where it stands on the line. */
function column(x, y, w, h) {
  const r = Math.min(4, w / 2, h);
  return `M${x} ${y + h}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + h}Z`;
}

function drawChart() {
  const box = $("chart"), days = data.days;
  const W = Math.max(320, box.clientWidth), H = box.clientHeight || 260;
  const left = 44, right = 8, top = 22, bottom = 30, pw = W - left - right, ph = H - top - bottom;
  const totals = days.map(d => sum(d.counts)), max = Math.max(...totals), scale = ticks(max), top_ = scale.at(-1);
  const svg = node("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": `Stopped per day, the last ${days.length} days` });
  for (const v of scale) {
    const y = top + ph - (v / top_) * ph;
    if (v) svg.append(node("line", { class: "grid", x1: left, x2: W - right, y1: Math.round(y) + .5, y2: Math.round(y) + .5 }));
    svg.append(node("text", { class: "tick", x: left - 8, y: y + 4, "text-anchor": "end" }, v >= 10000 ? `${Math.round(v / 1000)}K` : num(v)));
  }
  svg.append(node("line", { class: "base", x1: left, x2: W - right, y1: top + ph + .5, y2: top + ph + .5 }));
  const band = pw / days.length, w = Math.min(24, Math.max(3, band * .62));
  const maxAt = totals.lastIndexOf(max), last = days.length - 1;
  days.forEach((d, i) => {
    const x = left + i * band + (band - w) / 2, h = top_ ? (totals[i] / top_) * ph : 0;
    const slot = node("g", { class: "slot", "data-i": i });
    if (totals[i]) slot.append(node("path", { class: "col", d: column(x, top + ph - h, w, h) }));
    // A number on two columns only: today, and the busiest day. The rest are in the hint and the table.
    if (totals[i] && (i == last || i == maxAt) && band >= 14) {
      slot.append(node("text", { class: "value", x: x + w / 2, y: top + ph - h - 6, "text-anchor": "middle" }, num(totals[i])));
    }
    const hit = node("rect", { class: "hit", x: left + i * band, y: top - 8, width: band, height: ph + 8, tabindex: i == (focus < 0 ? last : focus) ? "0" : "-1",
      role: "img", "aria-label": `${dayWords(d.day, true)}: ${num(totals[i])} stopped` });
    slot.append(hit);
    svg.append(slot);
    const monday = dayDate(d.day).getDay() == 1;
    if (i == last || (monday && last - i >= 3 && band * 7 >= 46)) {
      svg.append(node("text", { class: "day" + (i == last ? " today" : ""), x: x + w / 2, y: H - 8, "text-anchor": i == last ? "end" : "middle" },
        i == last ? "Today" : dayDate(d.day).toLocaleDateString("en-GB", { day: "numeric", month: "short" })));
    }
  });
  if (!max) svg.append(node("text", { class: "empty-words", x: left + pw / 2, y: top + ph / 2, "text-anchor": "middle" }, "Nothing stopped yet. Browse a little and come back."));
  box.replaceChildren(svg);
}

function showTip(i, fromKeys) {
  const d = data.days[i], tip = $("tip"), box = $("chart");
  if (!d) { tip.hidden = true; return; }
  for (const s of box.querySelectorAll(".slot")) s.classList.toggle("on", Number(s.dataset.i) == i);
  const kinds = ORDER.filter(k => d.counts[k]).map(k => el("li", {}, KINDS[k][0], el("b", {}, num(d.counts[k]))));
  tip.replaceChildren(el("div", { class: "tip-value" }, `${num(sum(d.counts))} stopped`), el("div", { class: "tip-day" }, dayWords(d.day, true)),
    ...(kinds.length ? [el("ul", {}, ...kinds)] : []));
  tip.hidden = false;
  const slot = box.querySelector(`.slot[data-i="${i}"] .hit`).getBoundingClientRect(), card = tip.parentElement.getBoundingClientRect();
  const x = slot.left + slot.width / 2 - card.left, w = tip.offsetWidth;
  tip.style.left = `${Math.min(Math.max(8, x - w / 2), card.width - w - 8)}px`;
  tip.style.top = `${box.offsetTop + 4}px`;
  if (fromKeys) box.querySelector(`.slot[data-i="${i}"] .hit`)?.focus();
}

function hideTip() {
  $("tip").hidden = true;
  for (const s of $("chart").querySelectorAll(".slot.on")) s.classList.remove("on");
}

function drawTable() {
  const head = el("tr", {}, el("th", { scope: "col" }, "Day"), ...ORDER.map(k => el("th", { scope: "col", class: "n" }, KINDS[k][0])), el("th", { scope: "col", class: "n" }, "All"));
  $("days").tHead.replaceChildren(head);
  $("days").tBodies[0].replaceChildren(...data.days.slice().reverse().map(d =>
    el("tr", {}, el("th", { scope: "row" }, dayWords(d.day)), ...ORDER.map(k => el("td", { class: "n" }, num(d.counts[k]))), el("td", { class: "n" }, num(sum(d.counts))))));
}

function drawKinds() {
  const week = data.week, max = Math.max(1, ...ORDER.map(k => week[k] || 0));
  const rows = ORDER.slice().sort((a, b) => (week[b] || 0) - (week[a] || 0)).map(k => {
    const fill = el("div", { class: "fill" });
    fill.style.width = `${((week[k] || 0) / max) * 100}%`;
    return el("li", { class: "meter" }, el("span", { class: "kind" }, el("img", { src: `icons/${KINDS[k][1]}.svg`, alt: "" })),
      el("span", { class: "name" }, KINDS[k][0]), el("span", { class: "count" }, num(week[k])), el("div", { class: "track", "aria-hidden": "true" }, fill));
  });
  $("kinds").replaceChildren(...rows);
}

function drawHosts() {
  const list = data.hosts || [];
  $("hosts").hidden = !list.length;
  $("hosts-empty").hidden = !!list.length;
  $("hosts").tBodies[0].replaceChildren(...list.map(h =>
    el("tr", {}, el("td", { title: h.host }, h.host), el("td", {}, (KINDS[h.kind] || KINDS.advert)[0].replace(/s$/, "")), el("td", { class: "n" }, num(h.n)))));
}

function drawTotals() {
  $("k-today").textContent = num(sum(data.today));
  $("k-week").textContent = num(sum(data.week));
  $("k-month").textContent = num(sum(data.month));
  $("k-ever").textContent = num(sum(data.ever));
  $("k-ever-label").textContent = `Since ${dayDate(data.since).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
}

async function load() {
  data = await ask("report");
  drawTotals();
  drawChart();
  drawTable();
  drawKinds();
  drawHosts();
}

const chart = $("chart");
chart.addEventListener("pointermove", ev => { const s = ev.target.closest?.(".slot"); if (s) showTip(Number(s.dataset.i)); });
chart.addEventListener("pointerleave", hideTip);
chart.addEventListener("focusin", ev => { const s = ev.target.closest?.(".slot"); if (s) { focus = Number(s.dataset.i); showTip(focus); } });
chart.addEventListener("focusout", hideTip);
chart.addEventListener("keydown", ev => {
  if (!data || focus < 0) return;
  const go = { ArrowRight: 1, ArrowLeft: -1, Home: -Infinity, End: Infinity }[ev.key];
  if (go == null) return;
  ev.preventDefault();
  const next = Math.min(data.days.length - 1, Math.max(0, focus + go));
  const hits = chart.querySelectorAll(".hit");
  hits[focus]?.setAttribute("tabindex", "-1");
  hits[next]?.setAttribute("tabindex", "0");
  focus = next;
  showTip(next, true);
});
new ResizeObserver(() => { if (data) drawChart(); }).observe(chart);

$("clear").addEventListener("click", async () => {
  if (!confirm("Clear all of Shield's numbers and stopped addresses? This can't be undone.")) return;
  await ask("shield-clear").catch(() => {});
  load().catch(() => {});
});

load().catch(() => { $("no-helper").hidden = false; });
document.addEventListener("DadsFam:Changed", () => { if (!document.hidden) load().catch(() => {}); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) load().catch(() => {}); });
