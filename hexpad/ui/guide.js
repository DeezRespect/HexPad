/* Guía rápida: seis páginas con dibujos. Se abre sola la primera vez (después del aviso) y con el "?" de arriba.
   Los botones salen de la configuración real, así que sirve igual con PlayStation, Xbox, una mano o botones cambiados. */
"use strict";

let guidePage = 0, guideTimer = null;
const STILL = window.matchMedia("(prefers-reduced-motion: reduce)");

/* ---------------- qué botón hace qué ---------------- */
/* Botones para una acción ("key:reroll"): ["X"], ["LB", "DPAD_UP"] si está en la segunda capa, o null si no tiene. */
function comboFor(value) {
  const find = (items, own) => items && Object.keys(items).find((b) => !items[b].fixed && items[b].value === value && !(own && items[b].inherited));
  const base = find(C.diagram.base);
  if (base) return [base];
  const layer = find(C.diagram.layer, true);
  return layer ? [C.modifier, layer] : null;
}

const chipName = (b) => ({ LSTICK: "Stick L", RSTICK: "Stick R", DPAD: t("btn.dpad") }[b] || ARROWS[b] || labels()[b] || b);
const comboText = (combo) => (combo || []).map(chipName).join(" + ");

function guideButtons() {
  const dirs = Object.fromEntries(["up", "down", "left", "right"].map((d) => [d, comboFor(`snap:${d}`)]));
  const all = Object.values(dirs).filter(Boolean);
  const grab = comboFor("grab");
  const click = comboFor("mouse:left");
  return {
    dirs, click, grab,
    // Un solo cartel "D-pad" si las cuatro direcciones están ahí; si no (mano derecha), los cuatro botones.
    jump: all.length === 4 && all.every((c) => c.length === 1 && c[0].startsWith("DPAD")) ? [["DPAD"]] : all,
    // Con qué se arrastra: un toque agarra y otro suelta, o mantener el clic.
    drag: grab || (C.settings.drag && C.settings.one_hand === "off" ? ["RT"] : click),
    tap: !!grab || (C.settings.drag && C.settings.one_hand === "off"),
    stick: C.settings.one_hand === "right" ? "RSTICK" : "LSTICK",
    fine: C.settings.one_hand === "off" ? ["RSTICK"] : [C.modifier, C.settings.one_hand === "right" ? "RSTICK" : "LSTICK"],
  };
}

/* ---------------- dibujos ---------------- */
const SLOT = {
  board: (r, c) => [226 + c * 27 + (r % 2 ? 13.5 : 0), 24 + r * 23],
  bench: (i) => [228 + i * 22, 126],
  shop: (i) => [235 + i * 43, 176],
  items: (i) => [194, 32 + i * 21],
  players: (i) => [444, 26 + i * 25],
};

function hexPath(x, y, r) {
  return "M" + [0, 1, 2, 3, 4, 5].map((k) => {
    const a = Math.PI / 3 * k + Math.PI / 6;
    return `${(x + r * Math.cos(a)).toFixed(1)} ${(y + r * Math.sin(a)).toFixed(1)}`;
  }).join("L") + "Z";
}

/* Tablero esquemático: hexágonos, banco, tienda, objetos y jugadores. Dibujo propio, sin nada del juego. */
function drawBoard(svg) {
  const g = el("g", { class: "gb" }, svg);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 7; c++) el("path", { d: hexPath(...SLOT.board(r, c), 13.5) }, g);
  for (let i = 0; i < 9; i++) { const [x, y] = SLOT.bench(i); el("rect", { x: x - 9, y: y - 9, width: 18, height: 18, rx: 3 }, g); }
  for (let i = 0; i < 5; i++) {
    const [x, y] = SLOT.shop(i);
    el("rect", { x: x - 19, y: y - 16, width: 38, height: 32, rx: 3, class: "card-slot" }, g);
    el("circle", { cx: x, cy: y - 4, r: 6, class: "card-face", "data-card": i }, g);
    el("rect", { x: x - 12, y: y + 7, width: 24, height: 3, rx: 1.5, class: "card-line" }, g);
  }
  for (let i = 0; i < 4; i++) { const [x, y] = SLOT.items(i); el("rect", { x: x - 7, y: y - 7, width: 14, height: 14, rx: 3 }, g); }
  for (let i = 0; i < 5; i++) { const [x, y] = SLOT.players(i); el("circle", { cx: x, cy: y, r: 8 }, g); }
}

function drawCursor(svg) {
  const g = el("g", { class: "gcur" }, svg);
  el("circle", { r: 14, class: "gring" }, g);
  el("path", { d: "M0 0 L0 15 L4 11.4 L6.6 17 L9.4 15.7 L6.8 10.3 L12 10 Z", class: "garrow" }, g);
  return (x, y) => { g.style.transform = `translate(${x}px, ${y}px)`; };
}

function drawMiniPad(svg, x, y, w) {
  const pad = el("svg", { id: "guide-pad", x, y, width: w, height: w * 0.76, viewBox: "0 0 200 152", overflow: "visible" }, svg);
  drawController(pad, family(), 184, 76, 200);
  return pad;
}

/* Repite los pasos: prende los botones en el joystick, los nombra abajo y mueve el dibujo.
   paso = { press: combo, hold: true si sigue apretado, go: función, ms }. Sin animaciones queda el paso `still`. */
function playSteps(svg, pad, steps, still) {
  const tag = el("rect", { y: 168, height: 26, rx: 5, class: "gtag" }, svg);
  const label = el("text", { x: 88, y: 186.5, class: "gpress", "text-anchor": "middle" }, svg);
  let held = [];
  const run = (i) => {
    const s = steps[i], press = s.press || [];
    held = s.hold === undefined ? held : s.hold ? press : [];
    setPressed(pad, new Set([...held, ...press]));
    label.textContent = comboText(press);
    const w = Math.max(30, textWidth(label.textContent, 15) + 20);
    Object.entries({ x: 88 - w / 2, width: w, opacity: press.length ? 1 : 0 }).forEach(([k, v]) => tag.setAttribute(k, v));
    if (s.go) s.go();
    if (STILL.matches) return;
    const ms = s.ms || 950;
    guideTimer = setTimeout(() => {
      setPressed(pad, new Set(held));                      // soltar un instante: dos toques iguales se distinguen
      guideTimer = setTimeout(() => run((i + 1) % steps.length), ms * 0.35);
    }, ms * 0.65);
  };
  if (STILL.matches) steps.slice(0, still).forEach((s) => s.go && s.go());
  run(STILL.matches ? still : 0);
}

const SCENES = {
  start(svg) {
    drawMiniPad(svg, 4, 40, 150);
    el("path", { d: "M160 97 H196 M262 97 H298", class: "gflow" }, svg);
    el("image", { href: "img/icon.png", x: 199, y: 67, width: 60, height: 60 }, svg);
    el("rect", { x: 304, y: 48, width: 148, height: 92, rx: 6, class: "gscreen" }, svg);
    el("path", { d: "M378 140 V154 M350 154 H406", class: "gscreen" }, svg);
    const g = el("g", { class: "gb" }, svg);
    for (let r = 0; r < 3; r++) for (let c = 0; c < 6; c++) el("path", { d: hexPath(326 + c * 19 + (r % 2 ? 9.5 : 0), 68 + r * 16.5, 9.6) }, g);
    for (let i = 0; i < 5; i++) el("rect", { x: 323 + i * 23, y: 118, width: 19, height: 14, rx: 2 }, g);
    el("path", { d: "M0 0 L0 15 L4 11.4 L6.6 17 L9.4 15.7 L6.8 10.3 L12 10 Z", class: "garrow", transform: "translate(383 82) scale(1.3)" }, svg);
    for (const [x, key] of [[79, "g.start.pad"], [229, "HexPad"], [378, "g.start.pc"]]) {
      el("text", { x, y: 180, class: "gcap", "text-anchor": "middle" }, svg).textContent = t(key);
    }
  },

  move(svg, b) {
    drawBoard(svg);
    const pad = drawMiniPad(svg, 10, 34, 156), go = drawCursor(svg);
    const at = (p) => () => go(...p);
    playSteps(svg, pad, [
      { go: at(SLOT.board(1, 2)), ms: 700 },
      { press: b.dirs.right, go: at(SLOT.board(1, 3)) },
      { press: b.dirs.down, go: at(SLOT.board(2, 3)) },
      { press: b.dirs.down, go: at(SLOT.board(3, 3)) },
      { press: b.dirs.down, go: at(SLOT.bench(4)) },
      { press: b.dirs.down, go: at(SLOT.shop(2)) },
      { press: b.dirs.left, go: at(SLOT.shop(1)) },
      { press: [b.stick], go: at([330, 104]), ms: 1300 },
    ], 5);
  },

  units(svg, b) {
    drawBoard(svg);
    const unit = el("circle", { r: 8, class: "gunit" }, svg);
    const pad = drawMiniPad(svg, 10, 34, 156), go = drawCursor(svg);
    const face = svg.querySelector('[data-card="1"]');
    const put = (p, visible = true) => { unit.style.transform = `translate(${p[0]}px, ${p[1]}px)`; unit.style.opacity = visible ? 1 : 0; };
    const [sx, sy] = SLOT.shop(1), bench = SLOT.bench(0);
    playSteps(svg, pad, [
      { hold: false, go: () => { go(sx, sy); face.style.opacity = 1; put([sx, sy - 4], false); }, ms: 900 },
      { press: b.click, go: () => { face.style.opacity = 0; put(bench); }, ms: 1200 },
      { press: b.dirs.up, go: () => go(...bench) },
      { press: b.drag, hold: !b.tap, ms: 1000 },                                              // agarrar
      { press: b.dirs.up, go: () => { go(...SLOT.board(3, 0)); put(SLOT.board(3, 0)); } },
      { press: b.dirs.up, go: () => { go(...SLOT.board(2, 1)); put(SLOT.board(2, 1)); } },
      { press: b.tap ? b.drag : [], hold: false, ms: 1500 },                                  // soltar
    ], 5);
  },

  layer(svg) {
    drawBoard(svg);
    const pad = drawMiniPad(svg, 10, 34, 156), go = drawCursor(svg);
    const jump = (zone, p) => ({ press: comboFor(`jump:${zone}`), go: () => go(...p), ms: 1200 });
    playSteps(svg, pad, [jump("shop", SLOT.shop(2)), jump("items", SLOT.items(1)), jump("board", SLOT.board(2, 3)),
      jump("players", SLOT.players(2))], 0);
  },

  screens(svg, b) {
    drawBoard(svg);
    const L = C.layer_buttons;
    const over = el("g", { class: "gover" }, svg);
    const veil = el("rect", { x: 180, y: 4, width: 276, height: 196, rx: 6, class: "gveil" }, over);
    const cards = el("g", { class: "gpop" }, over), found = el("g", { class: "gpop" }, over);
    const CARD = (i) => [258 + i * 60, 92];
    for (let i = 0; i < 3; i++) {
      const [x, y] = CARD(i);
      el("rect", { x: x - 25, y: y - 42, width: 50, height: 84, rx: 5, class: "gcard" }, cards);
      el("path", { d: hexPath(x, y - 18, 11), class: "gcard-ico" }, cards);
      el("path", { d: `M${x - 15} ${y + 10} h30 M${x - 11} ${y + 19} h22`, class: "gcard-txt" }, cards);
    }
    el("rect", { x: 258, y: 58, width: 120, height: 84, rx: 6, class: "gcard" }, found);
    el("path", { d: hexPath(318, 86, 14), class: "gcard-ico" }, found);
    el("rect", { x: 276, y: 112, width: 84, height: 20, rx: 4, class: "gaccept" }, found);
    el("text", { x: 318, y: 126, "text-anchor": "middle", class: "gaccept-t" }, found).textContent = t("g.screens.accept_btn");
    el("rect", { x: 392, y: 166, width: 56, height: 22, rx: 4, class: "gcard" }, found);
    el("text", { x: 420, y: 181, "text-anchor": "middle", class: "gcard-t" }, found).textContent = "Play";
    const pad = drawMiniPad(svg, 10, 34, 156), go = drawCursor(svg);
    const state = (which, open) => {
      veil.style.opacity = which ? 1 : 0;
      cards.style.opacity = which === "aug" ? 1 : 0;
      found.style.opacity = which === "menu" ? 1 : 0;
      over.classList.toggle("open", !!open);                // capa abierta: sus casillas quedan marcadas
    };
    const home = SLOT.board(2, 3);
    playSteps(svg, pad, [
      { go: () => { state(null); go(...home); }, ms: 700 },
      { go: () => state("aug"), ms: 1000 },
      { press: comboFor("layer:augments"), go: () => { state("aug", true); go(...CARD(1)); }, ms: 1400 },
      { press: b.dirs.right, go: () => go(...CARD(2)) },
      { press: b.click, go: () => { state(null); go(...home); }, ms: 1200 },
      { go: () => state("menu"), ms: 1000 },
      { press: comboFor("layer:menu"), go: () => { state("menu", true); go(420, 176); }, ms: 1400 },
      { press: L.accept ? [L.accept] : [], go: () => go(318, 122), ms: 1100 },
    ], 2);
  },
};

/* ---------------- páginas ---------------- */
/* rows: [combos, clave del texto]. Una fila sin botón asignado no se muestra. */
function guidePages(b) {
  const L = C.layer_buttons, one = (btn) => (btn ? [[btn]] : []), at = (v) => { const c = comboFor(v); return c ? [c] : []; };
  return [
    { id: "start", scene: "start", choose: true },
    { id: "move", scene: "move", rows: [[b.jump, "g.move.jump"], [[[b.stick]], "g.move.stick"], [[b.fine], b.fine.length > 1 ? "g.move.fine_hold" : "g.move.fine"]] },
    { id: "units", scene: "units", text: b.tap ? "g.units.text_tap" : "g.units.text", rows: [
      [at("mouse:left"), "g.units.click"], [b.drag ? [b.drag] : [], b.tap ? "g.units.grab" : "g.units.hold"],
      [at("key:reroll"), "act.key.reroll"], [at("key:buy_xp"), "act.key.buy_xp"], [at("key:sell"), "act.key.sell"], [at("key:place"), "act.key.place"]] },
    { id: "layer", scene: "layer", text: C.sticky ? "g.layer.text_tap" : "g.layer.text", rows: [
      ...["board", "shop", "items", "players"].map((z) => [at(`jump:${z}`), `act.jump.${z}`]),
      [at("key:prev_board"), "act.key.prev_board"], [at("key:next_board"), "act.key.next_board"]] },
    { id: "screens", scene: "screens", rows: [
      [at("layer:augments"), "g.screens.augments"], [at("layer:menu"), "g.screens.menu"], [one(L.accept), "g.screens.accept"],
      [one(L.cancel), "g.screens.cancel"], [one(L.exit), "g.screens.exit"]] },
    { id: "end", links: [["#t-cal", "g.end.cal", "btn.calibrate"], ["#t-ctl", "g.end.ctl", "btn.controls"], ["#t-pad", "g.end.pad", "btn.padtest"]] },
  ];
}

function chip(btn) {
  const i = document.createElement("i");
  i.className = "kchip";
  i.dataset.btn = btn;
  i.textContent = chipName(btn);
  const color = (FACE[family()] || FACE.xbox)[btn];
  if (color) i.style.color = color;
  return i;
}

function renderGuide() {
  clearTimeout(guideTimer);
  const b = guideButtons(), pages = guidePages(b), page = pages[guidePage];
  $("#guide-title").textContent = t(`g.${page.id}.title`);
  $("#guide-text").textContent = t(page.text || `g.${page.id}.text`, { mod: modLabel() });

  const scene = $("#guide-scene");
  scene.innerHTML = "";
  scene.classList.toggle("hidden", !page.scene);
  if (page.scene) SCENES[page.scene](el("svg", { viewBox: "0 0 460 206", "aria-hidden": "true" }, scene), b);

  const rows = $("#guide-rows");
  rows.innerHTML = "";
  for (const [combos, key] of page.rows || []) {
    if (!combos.length) continue;
    const row = document.createElement("div"), keys = document.createElement("span"), text = document.createElement("span");
    keys.className = "gkeys";
    combos.forEach((combo) => combo.forEach((btn, i) => { if (i) keys.append("+"); keys.append(chip(btn)); }));
    text.textContent = t(key, { mod: modLabel() });
    row.append(keys, text);
    rows.append(row);
  }
  for (const [target, key, button] of page.links || []) {
    const row = document.createElement("div"), text = document.createElement("span"), go = document.createElement("button");
    row.className = "glink";
    text.textContent = t(key);
    go.className = "pill";
    go.textContent = t(button);
    go.onclick = () => { closeGuide(); $(target).click(); };
    row.append(text, go);
    rows.append(row);
  }

  $("#guide-choose").classList.toggle("hidden", !page.choose);
  if (page.choose) {
    seg($("#seg-guide-hand"), ["off", "left", "right"].map((m) => [m, t(`g.hand.${m}`)]), C.settings.one_hand, (m) => setSetting("one_hand", m));
  }

  const last = guidePage === pages.length - 1, dots = $("#guide-dots");
  dots.innerHTML = "";
  pages.forEach((p, i) => {
    const d = document.createElement("button");
    d.classList.toggle("on", i === guidePage);
    d.setAttribute("aria-label", `${i + 1} / ${pages.length}`);
    d.onclick = () => turnGuide(i - guidePage);
    dots.append(d);
  });
  $("#guide-prev").classList.toggle("off", guidePage === 0);
  $("#guide-next").textContent = t(last ? "g.done" : "g.next");
}

function turnGuide(step) {
  const n = guidePages(guideButtons()).length;
  if (guidePage + step >= n) { closeGuide(); return; }
  guidePage = Math.max(0, guidePage + step);
  renderGuide();
  $(".guide-body").scrollTop = 0;
}

function openGuide() {
  if (S && S.mode !== "play") api().play();        // salir de probar o calibrar, como con "Volver"
  guidePage = 0;
  show("guide");
  guideFamily = family();
  renderGuide();
}

function closeGuide() {
  clearTimeout(guideTimer);
  show("main");
}

/* Se llama en cada refresco: si se aprieta un botón de verdad, se prende en la lista ("probalo"). */
let guideFamily = "";
function updateGuide(pressed) {
  if (family() !== guideFamily) { guideFamily = family(); renderGuide(); }      // conectó otro joystick
  $$("#guide-rows .kchip").forEach((c) => {
    const b = c.dataset.btn, pad = S.pad || {};
    const moved = b === "LSTICK" ? pad.left : b === "RSTICK" ? pad.right : null;
    c.classList.toggle("on", pressed.has(b) || (b === "DPAD" && DIRS.some((d) => pressed.has(d))) || !!(moved && Math.hypot(...moved) > 0.4));
  });
}

function wireGuide() {
  $("#btn-help").onclick = () => (view === "guide" ? closeGuide() : openGuide());
  $("#guide-close").onclick = closeGuide;
  $("#guide-prev").onclick = () => turnGuide(-1);
  $("#guide-next").onclick = () => turnGuide(1);
  document.addEventListener("keydown", (e) => {
    if (view !== "guide" || !$("#modal").classList.contains("hidden")) return;
    if (e.key === "ArrowRight") turnGuide(1);
    else if (e.key === "ArrowLeft") turnGuide(-1);
    else if (e.key === "Escape") closeGuide();
  });
}
