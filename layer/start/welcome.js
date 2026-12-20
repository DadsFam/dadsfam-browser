/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

for (const b of document.querySelectorAll("[data-open]")) {
  b.addEventListener("click", () => ask("open", b.dataset.open).then(said => {
    if (b.dataset.open != "default" || said !== "done") return;
    b.textContent = "Done";
    b.disabled = true;
    document.getElementById("default-words").textContent = "DadsFam Browser is your main browser now.";
    document.getElementById("default-words").classList.add("done");
  }).catch(() => {}));
}

const looks = [...document.querySelectorAll("[data-look]")];
function show(now) {
  for (const b of looks) {
    const on = b.dataset.look == now;
    b.setAttribute("aria-checked", String(on));
    b.tabIndex = on ? 0 : -1;
  }
}
show("auto");
ask("look").then(show).catch(() => {});
for (const b of looks) {
  b.addEventListener("click", () => { show(b.dataset.look); ask("look", b.dataset.look).catch(() => {}); });
  b.addEventListener("keydown", ev => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key];
    if (!step) return;
    ev.preventDefault();
    const next = looks[(looks.indexOf(b) + step + looks.length) % looks.length];
    next.focus();
    next.click();
  });
}
