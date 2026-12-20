/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

const $ = id => document.getElementById(id);
const PRIVATE = document.documentElement.hasAttribute("private");

/* ---- time of day ---- */
function tick() {
  const now = new Date(), h = now.getHours();
  $("hello").textContent = h < 5 ? "Good night" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  $("date").textContent = now.toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" });
  $("clock").textContent = now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  setTimeout(tick, 60000 - (now.getSeconds() * 1000 + now.getMilliseconds()) + 50);
}
if (!PRIVATE) tick();

/* ---- search ---- */
$("search").addEventListener("submit", ev => {
  const text = $("q").value.trim();
  if (!text) { ev.preventDefault(); $("q").focus(); return; }
  if (!document.documentElement.hasAttribute("helper")) return;      // an ordinary form then, to DuckDuckGo
  ev.preventDefault();
  ask("search", text).catch(() => { location.href = "https://duckduckgo.com/?q=" + encodeURIComponent(text); });
});

/* ---- tiles ---- */
const COLOURS = [["#5aa2ff", "#1d5fd1"], ["#34d3ee", "#0b7fa8"], ["#8d7bff", "#5136c9"], ["#4ad2a0", "#128157"], ["#ff9a6a", "#c94f1d"],
  ["#ff7d9c", "#c12d56"], ["#f2bd3c", "#a86a00"], ["#7f95bd", "#465a84"]];
let list = [], editing = false, at = -1;

function make(what, props = {}, ...kids) {
  const [tag, ...classes] = what.split("."), e = document.createElement(tag);
  if (classes.length) e.className = classes.join(" ");
  for (const [k, v] of Object.entries(props)) if (v != null) e.setAttribute(k, v);
  e.append(...kids);
  return e;
}

function face(t) {
  if (t.picture) return make("span.face", {}, make("img", { src: t.picture, alt: "", width: 32, height: 32 }));
  const letter = [...(t.title || "?")][0].toUpperCase();
  let n = 0;
  for (const c of t.url) n = (n * 31 + c.codePointAt(0)) % 9973;
  const [a, b] = COLOURS[n % COLOURS.length], f = make("span.face.letter", { "aria-hidden": "true" }, letter);
  f.style.background = `linear-gradient(160deg, ${a}, ${b})`;
  return f;
}

function draw() {
  $("tiles").replaceChildren(...list.map((t, i) => {
    const li = make("li", { draggable: editing ? "true" : null });
    if (editing) {
      const b = make("button.tile", { type: "button", title: "Change " + t.title }, face(t), make("span.name", {}, t.title), make("img.pen", { src: "icons/pencil.svg", alt: "" }));
      b.addEventListener("click", () => change(i));
      li.append(b);
      dragging(li, i);
    } else li.append(make("a.tile", { href: t.url, title: t.title }, face(t), make("span.name", {}, t.title)));
    return li;
  }));
  if (editing || (!list.length && !$("edit").hidden)) {
    const add = make("button.tile.add", { type: "button" }, make("span.face", {}, make("img", { src: "icons/plus.svg", alt: "" })), make("span.name", {}, "Add a site"));
    add.addEventListener("click", () => change(-1));
    $("tiles").append(make("li", {}, add));
  }
  $("edit").textContent = editing ? "Done" : "Edit";
  $("reset").hidden = $("edit-words").hidden = !editing;
}

let from = -1;
function dragging(li, i) {
  li.addEventListener("dragstart", ev => { from = i; ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", list[i].url); li.classList.add("lifted"); });
  li.addEventListener("dragend", () => { from = -1; li.classList.remove("lifted"); });
  li.addEventListener("dragover", ev => { if (from >= 0) { ev.preventDefault(); li.classList.toggle("here", from != i); } });
  li.addEventListener("dragleave", () => li.classList.remove("here"));
  li.addEventListener("drop", ev => {
    ev.preventDefault();
    if (from < 0 || from == i) return;
    const [t] = list.splice(from, 1);
    list.splice(i, 0, t);
    keep();
  });
}

function keep() {
  draw();
  return ask("tiles", list.map(({ title, url }) => ({ title, url }))).then(l => { list = l; draw(); });
}

function change(i) {
  at = i;
  const t = list[i] || { title: "", url: "" };
  $("editor-title").textContent = i < 0 ? "Add a site" : "Change this site";
  $("tile-title").value = t.title;
  $("tile-url").value = t.url;
  $("editor-error").textContent = "";
  $("move").hidden = i < 0;
  $("earlier").disabled = i <= 0;
  $("later").disabled = i < 0 || i >= list.length - 1;
  $("editor").showModal();
  (i < 0 ? $("tile-url") : $("tile-title")).focus();
}

function address(text) {
  text = text.trim();
  if (!/^[a-z][a-z0-9+.-]*:/i.test(text) || /^[^/]*:\d+(\/|$)/.test(text)) text = "https://" + text;
  const u = new URL(text);
  if (!/^https?:$/.test(u.protocol) || !u.hostname) throw new Error("not a web address");
  if (!u.hostname.includes(".") && u.hostname != "localhost" && !u.hostname.startsWith("[")) throw new Error("not a web address");
  return u.href;
}

$("editor").querySelector("form").addEventListener("submit", ev => {
  let url;
  try { url = address($("tile-url").value); } catch (e) {
    ev.preventDefault();
    $("editor-error").textContent = "That doesn't look like a web address. Try something like example.co.za";
    $("tile-url").focus();
    return;
  }
  const t = { title: $("tile-title").value.trim() || new URL(url).hostname.replace(/^www\./, ""), url };
  if (at < 0) list.push(t);
  else list[at] = t;
  keep();
});
$("cancel").addEventListener("click", () => $("editor").close());
$("editor").addEventListener("click", ev => { if (ev.target == $("editor")) $("editor").close(); });
$("remove").addEventListener("click", () => { list.splice(at, 1); $("editor").close(); keep(); });
const shift = by => () => { const [t] = list.splice(at, 1); list.splice(at + by, 0, t); $("editor").close(); keep(); };
$("earlier").addEventListener("click", shift(-1));
$("later").addEventListener("click", shift(1));
$("edit").addEventListener("click", () => { editing = !editing; draw(); $("edit").focus(); });
$("reset").addEventListener("click", () => ask("tiles-reset").then(l => { list = l; draw(); }));

/* ---- Shield, as it really is right now ---- */
function shield(s) {
  const b = $("shield"), [, title, text] = s.words;
  b.hidden = !title;
  b.dataset.level = s.level;
  b.querySelector("img").src = `icons/${{ on: "shield-check", warn: "shield-alert", off: "shield-off" }[s.level] || "shield"}.svg`;
  b.querySelector("strong").textContent = title || "";
  b.querySelector(".words span").textContent = text || "";
}

/* What Shield stopped today: a number only, never which sites. */
function today(n) {
  const box = $("blocked-today");
  box.hidden = typeof n != "number";
  if (!box.hidden) box.querySelector("b").textContent = n.toLocaleString("en-ZA");
}
$("shield").addEventListener("click", () => ask("open", "shield"));

async function refresh(first) {
  const s = await ask("state");
  shield(s.shield);
  today(s.blocked?.today);
  $("edit").hidden = false;
  if (first) { list = s.tiles; draw(); }
}
refresh(true).catch(() => {
  list = [["Gmail", "https://mail.google.com/"], ["Outlook", "https://outlook.live.com/"], ["YouTube", "https://www.youtube.com/"],
    ["WhatsApp", "https://web.whatsapp.com/"], ["DadsFam", "https://www.dadsfam.co.za/"], ["AdsOff", "https://adsoff.co.za/"]].map(([title, url]) => ({ title, url }));
  draw();
});
document.addEventListener("DadsFam:Changed", () => { if (!document.hidden) refresh(false).catch(() => {}); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(!editing && !$("editor").open).catch(() => {}); });
