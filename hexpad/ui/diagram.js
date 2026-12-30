/* Dibujo del joystick en SVG: nítido a cualquier escala, con brillo en lo que se aprieta. */
"use strict";

const SVGNS = "http://www.w3.org/2000/svg";
const ART = {
  ps: {
    size: [990, 658],
    points: { DPAD: [192, 192], DPAD_UP: [192, 139], DPAD_DOWN: [192, 241], DPAD_LEFT: [140, 192], DPAD_RIGHT: [245, 192],
      Y: [796, 124], X: [726, 193], B: [865, 193], A: [796, 263], BACK: [270, 89], START: [720, 89],
      LB: [191, 35], RB: [798, 35], LT: [191, 15], RT: [798, 15], LSTICK: [338, 325], RSTICK: [648, 325] },
    radius: { face: 33, dpad: 28, stick: 66, small: 16, bumper: 40 },
    led: { kind: "bar", x: 495, y: 232, rx: 175, ry: 5 },
  },
  xbox: {
    size: [990, 693],
    points: { DPAD: [365, 365], DPAD_UP: [365, 321], DPAD_DOWN: [365, 412], DPAD_LEFT: [318, 365], DPAD_RIGHT: [413, 365],
      Y: [751, 137], X: [683, 205], B: [821, 207], A: [751, 272], BACK: [420, 203], START: [568, 203],
      LB: [241, 40], RB: [749, 40], LT: [273, 17], RT: [717, 17], LSTICK: [238, 205], RSTICK: [625, 353] },
    radius: { face: 36, dpad: 24, stick: 72, small: 22, bumper: 44 },
    led: { kind: "ring", x: 495, y: 107, r: 40 },
  },
  // HexPad nombra los botones por posición: "A" es el de abajo, que acá tiene impresa la B.
  nintendo: {
    size: [950, 680],
    points: { DPAD: [339, 337], DPAD_UP: [339, 290], DPAD_DOWN: [339, 385], DPAD_LEFT: [291, 337], DPAD_RIGHT: [387, 337],
      Y: [714, 141], X: [640, 206], B: [789, 206], A: [714, 271], BACK: [363, 134], START: [586, 134],
      LB: [205, 47], RB: [745, 47], LT: [255, 19], RT: [695, 19], LSTICK: [223, 203], RSTICK: [588, 337] },
    radius: { face: 37, dpad: 24, stick: 62, small: 22, bumper: 44 },
    led: { kind: "ring", x: 531, y: 206, r: 24 },
  },
};

const FACE = {
  ps: { A: "#6aa8ff", B: "#ff5c7a", X: "#ff7ad9", Y: "#3fe0b0" },
  xbox: { A: "#4cd964", B: "#ff5c5c", X: "#4a9dff", Y: "#ffcc33" },
  nintendo: { A: "#dfe5f5", B: "#dfe5f5", X: "#dfe5f5", Y: "#dfe5f5" },     // en estos controles no tienen color
};
const ARROWS = { DPAD_UP: "↑", DPAD_DOWN: "↓", DPAD_LEFT: "←", DPAD_RIGHT: "→" };
const CAT = { nav: "#0ac8b9", game: "#c8aa6e", system: "#8fa2c8", layer: "#0ac8b9", none: "#5d6984" };

function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

const measureCtx = document.createElement("canvas").getContext("2d");
function textWidth(text, size, weight = 700) {
  measureCtx.font = `${weight} ${size}px "Segoe UI", system-ui, "DejaVu Sans", sans-serif`;
  return measureCtx.measureText(text).width;
}

function kindOf(btn) {
  if (["A", "B", "X", "Y"].includes(btn)) return "face";
  if (btn.startsWith("DPAD")) return "dpad";
  if (["LSTICK", "RSTICK", "L3", "R3"].includes(btn)) return "stick";
  if (["LB", "RB", "LT", "RT"].includes(btn)) return "bumper";
  return "small";
}

/* Defs compartidos (degradés, filtros, máscaras) */
function themeColor(name, fallback) {
  return getComputedStyle(document.body).getPropertyValue(name).trim() || fallback;
}

function hexToRgb01(hex) {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => (parseInt(h.substr(i, 2), 16) / 255).toFixed(3));
}

function defs(svg, fam, box, p) {
  const accent = themeColor("--accent", "#0ac8b9");
  const [ar, ag, ab] = hexToRgb01(accent);
  const d = el("defs", {}, svg);
  const g = el("linearGradient", { id: `${p}-bodyGrad`, x1: 0, y1: 0, x2: 0, y2: 1 }, d);
  el("stop", { offset: "0", "stop-color": "#2c3f66" }, g);
  el("stop", { offset: "1", "stop-color": "#162238" }, g);
  const halo = el("radialGradient", { id: `${p}-halo` }, d);
  el("stop", { offset: "0", "stop-color": accent, "stop-opacity": ".30" }, halo);
  el("stop", { offset: ".55", "stop-color": accent, "stop-opacity": ".08" }, halo);
  el("stop", { offset: "1", "stop-color": accent, "stop-opacity": "0" }, halo);
  const sh = el("filter", { id: `${p}-shadow`, x: "-20%", y: "-20%", width: "140%", height: "150%" }, d);
  el("feDropShadow", { dx: 0, dy: 5, stdDeviation: 7, "flood-color": "#000", "flood-opacity": ".55" }, sh);
  // líneas: celeste claro con un halo turquesa muy suave
  const ink = el("filter", { id: `${p}-ink`, x: "-5%", y: "-5%", width: "110%", height: "110%" }, d);
  el("feColorMatrix", { in: "SourceGraphic", type: "matrix", result: "t",
    values: `0 0 0 0 ${ar}  0 0 0 0 ${ag}  0 0 0 0 ${ab}  0 0 0 .55 0` }, ink);
  el("feGaussianBlur", { in: "t", stdDeviation: 1.4, result: "b" }, ink);
  el("feColorMatrix", { in: "SourceGraphic", type: "matrix", result: "l",
    values: ".74 0 0 0 0  0 .8 0 0 0  0 0 .94 0 0  0 0 0 1 0" }, ink);
  const mg = el("feMerge", {}, ink);
  el("feMergeNode", { in: "b" }, mg);
  el("feMergeNode", { in: "l" }, mg);
  const blur = el("filter", { id: `${p}-soft`, x: "-50%", y: "-50%", width: "200%", height: "200%" }, d);
  el("feGaussianBlur", { stdDeviation: 2.2 }, blur);
  const led = el("filter", { id: `${p}-led`, x: "-50%", y: "-300%", width: "200%", height: "700%" }, d);
  el("feGaussianBlur", { stdDeviation: 2.6 }, led);
}

/* Dibuja el joystick y devuelve P(btn) -> [x, y] en coordenadas del SVG */
function drawController(svg, fam, aw, cy, vbw) {
  const art = ART[fam] || ART.xbox;
  const s = aw / art.size[0];
  const ah = art.size[1] * s;
  const box = { x: (vbw - aw) / 2, y: cy - ah / 2, w: aw, h: ah };
  const p = svg.id;
  const famFile = ART[fam] ? fam : "xbox";
  defs(svg, famFile, box, p);
  const P = (btn) => {
    const k = { L3: "LSTICK", R3: "RSTICK" }[btn] || btn;
    const [x, y] = art.points[k];
    return [box.x + x * s, box.y + y * s];
  };
  el("ellipse", { cx: vbw / 2, cy: cy + ah * 0.08, rx: aw * 0.62, ry: ah * 0.62, fill: `url(#${p}-halo)` }, svg);
  const bodyG = el("g", { filter: `url(#${p}-shadow)` }, svg);
  el("image", { class: "body-img", href: `img/controller_${famFile}_body.png`, x: box.x, y: box.y, width: box.w,
    height: box.h }, bodyG);

  const glows = el("g", { class: "glows" }, svg);
  for (const btn of Object.keys(art.points)) {
    if (btn === "DPAD") continue;
    const [x, y] = P(btn);
    const r = art.radius[kindOf(btn)] * s;
    const col = (FACE[fam] || FACE.xbox)[btn] || "#c8aa6e";
    const attrs = { class: "glow", "data-btn": btn, fill: col, filter: `url(#${p}-soft)` };
    if (kindOf(btn) === "bumper") el("ellipse", { ...attrs, cx: x, cy: y, rx: r, ry: r * 0.42 }, glows);
    else el("circle", { ...attrs, cx: x, cy: y, r }, glows);
  }
  for (const stick of ["L3", "R3"]) {
    const [x, y] = P(stick);
    el("circle", { class: "glow ring", "data-btn": stick, cx: x, cy: y, r: art.radius.stick * s * 0.8, fill: "none",
      stroke: "#c8aa6e", "stroke-width": 3, filter: `url(#${p}-soft)` }, glows);
  }

  // LED (barra del touchpad o anillo del botón central)
  const L = art.led;
  if (L.kind === "bar") {
    el("ellipse", { cx: box.x + L.x * s, cy: box.y + L.y * s, rx: L.rx * s, ry: Math.max(L.ry * s, 1.4),
      fill: themeColor("--accent", "#0ac8b9"), opacity: .75, filter: `url(#${p}-led)` }, svg);
  }
  el("image", { href: `img/controller_${famFile}.png`, x: box.x, y: box.y, width: box.w, height: box.h, filter: `url(#${p}-ink)` }, svg);
  if (L.kind === "ring") {
    const cx = box.x + L.x * s, cy2 = box.y + L.y * s, r = L.r * s;
    el("circle", { cx, cy: cy2, r, fill: "none", stroke: themeColor("--accent", "#0ac8b9"), "stroke-width": 2.5, opacity: .7,
      filter: `url(#${p}-led)` }, svg);
    el("circle", { cx, cy: cy2, r, fill: "none", stroke: "#bccbef", "stroke-width": Math.max(4.5 * s, .9) }, svg);
  }
  return { P, s, box, art };
}

/* Pantalla "Controles": joystick + llamadas */
function renderControls(svg, ctx) {
  const { fam, labels, items, t } = ctx;
  svg.innerHTML = "";
  const VW = 420, VH = 350;
  svg.setAttribute("viewBox", `0 0 ${VW} ${VH}`);
  const { P, s, art } = drawController(svg, fam, 186, 168, VW);
  const face = FACE[fam] || FACE.xbox;
  const dirs = Object.keys(ARROWS);
  const dpadSame = new Set(dirs.map((d) => items[d].text)).size === 1;
  // Si la cruceta hace cosas distintas en cada dirección, va en UNA etiqueta con 2 renglones.
  const left = fam === "ps" ? ["LT", "LB", "BACK", "DPAD", "LSTICK", "L3"] : ["LT", "LB", "LSTICK", "L3", "BACK", "DPAD"];
  const right = fam === "ps" ? ["RT", "RB", "START", "Y", "B", "X", "A", "RSTICK", "R3"]
    : ["RT", "RB", "START", "Y", "X", "B", "A", "RSTICK", "R3"];

  const nameOf = (b) => b === "DPAD" ? t("btn.dpad") : ({ LSTICK: "Stick L", RSTICK: "Stick R" }[b] || labels[b] || b);
  const infoOf = (b) => {
    if (b !== "DPAD") return items[b] || { text: "—", cat: "none" };
    if (dpadSame) return items.DPAD_UP;
    const c = (d) => `${ARROWS[d]} ${items[d].compact || items[d].text}`;
    return { ...items.DPAD_UP, lines: [`${c("DPAD_UP")}  ${c("DPAD_DOWN")}`, `${c("DPAD_LEFT")}  ${c("DPAD_RIGHT")}`],
      inherited: dirs.every((d) => items[d].inherited) };
  };

  const calls = el("g", { class: "callouts" }, svg);
  const column = (list, side) => {
    const TOP = 12, BOTTOM = VH - 14;
    const weights = list.map((b) => (infoOf(b).lines ? 1.5 : 1));
    const total = weights.reduce((a, w) => a + w, 0);
    const unit = Math.min((BOTTOM - TOP) / total, 38);
    let y = TOP + ((BOTTOM - TOP) - unit * total) / 2;
    list.forEach((btn, i) => {
      const info = infoOf(btn);
      const cy = y + 8;                       // centro de la pastilla
      y += unit * weights[i];
      const tx = side === "L" ? 108 : VW - 108;
      const sg = side === "L" ? 1 : -1;
      const [px, py] = P(btn);
      const g = el("g", { class: `callout cat-${info.cat}${info.inherited ? " inherited" : ""}`, "data-btn": btn, tabindex: 0, role: "button" }, calls);
      if (ctx.onPick) {
        g.addEventListener("click", () => ctx.onPick(btn));
        g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ctx.onPick(btn); } });
      }
      el("path", { d: `M${tx + sg * 3} ${cy} H${tx + sg * 11} L${px} ${py}`, class: "wire" }, g);
      el("circle", { cx: px, cy: py, r: 4.6, class: "anchor-ring" }, g);
      el("circle", { cx: px, cy: py, r: 2.2, class: "anchor" }, g);
      const name = nameOf(btn);
      const w = textWidth(name, 9.5) + 13;
      const x0 = side === "L" ? tx - w : tx;
      const chip = el("g", { class: "chip" }, g);
      el("rect", { x: x0, y: cy - 7.5, width: w, height: 15, rx: 4.5 }, chip);
      const tn = el("text", { x: x0 + w / 2, y: cy + 0.5, "text-anchor": "middle", "dominant-baseline": "middle" }, chip);
      tn.textContent = name;
      if (face[btn]) tn.style.fill = face[btn];
      const lines = info.lines || [info.text];
      lines.forEach((line, k) => {
        const ta = el("text", { x: tx, y: cy + 17 + k * 13.5, class: info.lines ? "act small" : "act",
          "text-anchor": side === "L" ? "end" : "start", "dominant-baseline": "middle" }, g);
        ta.textContent = line;
        if (line === "—") ta.classList.add("dim");
      });
      if (ctx.onPick) {        // zona de clic cómoda: toda la etiqueta, y el botón en el dibujo
        const wide = Math.max(w, ...lines.map((l) => textWidth(l, info.lines ? 9.8 : 11.5, 400))) + 10;
        el("rect", { class: "hit", x: side === "L" ? tx - wide + 5 : tx - 5, y: cy - 10, width: wide,
          height: 24 + lines.length * 13.5 }, g);
        if (!["L3", "R3"].includes(btn)) el("circle", { class: "hit", cx: px, cy: py, r: Math.max(art.radius[kindOf(btn)] * s, 6) }, g);
      }
    });
  };
  column(left, "L");
  column(right, "R");
}

/* Pantalla "Probar joystick" */
function renderPadTest(svg, fam) {
  svg.innerHTML = "";
  const geo = drawController(svg, fam, 330, 165, 420);
  const live = el("g", { class: "live" }, svg);
  for (const stick of ["LSTICK", "RSTICK"]) {
    const [x, y] = geo.P(stick);
    el("line", { x1: x, y1: y, x2: x, y2: y, class: "stick-line", "data-stick": stick }, live);
    el("circle", { cx: x, cy: y, r: 5, class: "stick-dot", "data-stick": stick }, live);
  }
  for (const tr of ["LT", "RT"]) {
    const [x, y] = geo.P(tr);
    el("rect", { x: x - 26, y: y - 22, width: 52, height: 6, rx: 3, class: "trig-bg" }, live);
    el("rect", { x: x - 26, y: y - 22, width: 0, height: 6, rx: 3, class: "trig", "data-trig": tr }, live);
  }
  return geo;
}

function updatePadTest(svg, geo, pad) {
  const p = pad || { left: [0, 0], right: [0, 0], lt: 0, rt: 0, buttons: [] };
  const r = geo.art.radius.stick * geo.s * 0.72;
  for (const [stick, v] of [["LSTICK", p.left], ["RSTICK", p.right]]) {
    const [x, y] = geo.P(stick);
    const dx = x + v[0] * r, dy = y + v[1] * r;
    svg.querySelector(`line[data-stick=${stick}]`).setAttribute("x2", dx);
    svg.querySelector(`line[data-stick=${stick}]`).setAttribute("y2", dy);
    const c = svg.querySelector(`circle[data-stick=${stick}]`);
    c.setAttribute("cx", dx);
    c.setAttribute("cy", dy);
  }
  for (const [tr, v] of [["LT", p.lt], ["RT", p.rt]]) {
    const bar = svg.querySelector(`rect[data-trig=${tr}]`);
    bar.setAttribute("width", 52 * Math.min(Math.max(v, 0), 1));
    bar.classList.toggle("full", p.buttons.includes(tr));
  }
}

function setPressed(svg, pressed) {
  svg.querySelectorAll("[data-btn]").forEach((e) => {
    const b = e.dataset.btn;
    const on = pressed.has(b) || (b === "DPAD" && ["DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"].some((d) => pressed.has(d)));
    e.classList.toggle("on", on);
  });
}
