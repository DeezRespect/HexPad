/* Lógica de la interfaz: pide config() y status() a Python y actualiza la pantalla. */
"use strict";

let C = null;          // config (cambia poco)
let S = null;          // estado (cambia todo el tiempo)
let updateDismissed = null;   // versión cuyo aviso se cerró en esta sesión
let lastCalEvent = null;      // para avisar una vez cuando un punto cae fuera del juego
let view = "main";
let forcedLayer = false;
let ctlKey = "", padKey = "", padGeo = null, padsKey = "";
let editing = null;           // botón elegido en el dibujo para cambiarle la acción
let lastMode = "play", lastError = null, adminTried = false, toastTimer = null, busy = false;

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const api = () => window.pywebview.api;

function t(key, params = {}) {
  let s = (C && C.strings[key]) || key;
  for (const [k, v] of Object.entries(params)) s = s.split(`{${k}}`).join(v);
  return s;
}

function family() { return (S && S.family) || "xbox"; }
function labels() { return C.families[family()] || C.families.xbox; }
function modLabel() { return C.modifier ? (labels()[C.modifier] || C.modifier) : ""; }

/* ---------------- textos ---------------- */
function applyStrings() {
  document.documentElement.lang = C.lang;
  document.body.dataset.theme = C.settings.theme;
  $$("[data-t]").forEach((e) => { e.textContent = t(e.dataset.t, { mod: modLabel() }); });
  $$("[data-title]").forEach((e) => { e.title = t(e.dataset.title); e.setAttribute("aria-label", e.title); });
  $("#btn-repo").textContent = `v${C.version} · GitHub`;
  $("#btn-donate").classList.toggle("hidden", !C.donate_url);
  buildSegments();
  syncSettings();
  $$(".two-hands").forEach((e) => e.classList.toggle("hidden", C.settings.one_hand !== "off"));   // con una mano ya vienen resueltos
  padsKey = "";
  renderEditor();
  ctlKey = ""; padKey = "";
  if (view === "guide") renderGuide();
}

function seg(container, options, current, onPick) {
  container.innerHTML = "";
  for (const [value, text] of options) {
    const b = document.createElement("button");
    b.textContent = text;
    b.classList.toggle("on", value === current);
    b.onclick = () => onPick(value);
    container.appendChild(b);
  }
}

function buildSegments() {
  seg($("#seg-mouse"), ["system", "relative", "absolute"].map((m) => [m, t(`mouse.${m}`)]),
    C.settings.mouse_mode, (m) => setSetting("mouse_mode", m));
  seg($("#seg-onehand"), ["off", "left", "right"].map((m) => [m, t(`onehand.${m}`)]), C.settings.one_hand, async (m) => {
    editing = null;
    if (!(await setSetting("one_hand", m)) || m === "off") return;
    const L = labels();
    toast(t(`onehand.on_${m}`, { lt: L.LT, lb: L.LB, l3: L.L3, back: L.BACK, rt: L.RT, rb: L.RB, r3: L.R3, start: L.START }), "info", 8000);
  });
  seg($("#seg-lang"), Object.entries(C.languages), C.lang, (l) => setSetting("language", l));
  seg($("#seg-theme"), C.themes.map((th) => [th, t(`theme.${th}`)]), C.settings.theme, (th) => {
    document.body.dataset.theme = th;   // cambio inmediato, se guarda en segundo plano
    setSetting("theme", th);
  });
  buildLayerTabs();
}

function buildLayerTabs() {
  const opts = [[false, t("ctl.base")]];
  if (C.modifier) opts.push([true, t(C.sticky ? "ctl.layer_tap" : "ctl.layer", { mod: modLabel() })]);
  seg($("#seg-layer"), opts, layerShown(), (v) => { forcedLayer = v; ctlKey = ""; buildLayerTabs(); renderEditor(); });
  $("#layer-hint").innerHTML = C.modifier ? t(C.sticky ? "ctl.layer_hint_tap" : "ctl.layer_hint", { mod: `<b>${modLabel()}</b>` }) : "";
}

/* La segunda capa se ve si se eligió la pestaña, si se mantiene el modificador o si se lo tocó una vez. */
function layerShown() {
  const live = S && C.modifier && ((S.pad && S.pad.buttons.includes(C.modifier)) || S.latched === C.modifier);
  return forcedLayer || !!live;
}

/* ---------------- editor de botones ---------------- */
const DIRS = ["DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT"];

function pickButton(btn) {
  const item = C.diagram.base[btn === "DPAD" ? "DPAD_UP" : btn];
  if (!item || item.fixed) { toast(t("edit.fixed"), "warn"); return; }
  editing = editing === btn ? null : btn;
  renderEditor();
}

function renderEditor() {
  const rows = $("#edit-rows");
  rows.innerHTML = "";
  $$("#diagram .callout").forEach((c) => c.classList.toggle("editing", c.dataset.btn === editing));
  if (!editing) return;
  const layer = layerShown() && C.diagram.layer;
  const items = layer ? C.diagram.layer : C.diagram.base;
  for (const btn of editing === "DPAD" ? DIRS : [editing]) {
    const row = document.createElement("label");
    row.className = "edit-row";
    const chip = document.createElement("i");
    chip.className = "kchip";
    chip.textContent = `${layer ? `${modLabel()} + ` : ""}${ARROWS[btn] || labels()[btn] || btn}`;
    const sel = document.createElement("select");
    sel.className = "select";
    for (const g of C.actions) {
      const og = document.createElement("optgroup");
      og.label = g.group;
      for (const [value, text] of g.items) og.appendChild(new Option(text, value, false, value === items[btn].value));
      sel.appendChild(og);
    }
    sel.onchange = () => saveButton(layer ? `${C.modifier}+${btn}` : btn, sel.value, chip.textContent);
    row.append(chip, sel);
    rows.appendChild(row);
  }
}

async function saveButton(combo, action, name) {
  try {
    await api().set_binding(combo, action);
    C = await api().config();
    applyStrings();
    if (C.has_click) toast(t("edit.saved", { btn: name }), "ok");
    else toast(t("edit.no_click"), "warn", 7000);
  } catch (e) {
    toast(t("toast.setting_fail"), "bad", 5000);
    renderEditor();
  }
}

/* ---------------- ajustes ---------------- */
function syncSettings() {
  $$("input[type=range]").forEach((inp) => {
    const name = inp.dataset.setting, r = C.sliders[name];
    Object.assign(inp, { min: r.min, max: r.max, step: r.step });
    inp.value = C.settings[name];
    paintSlider(inp);
  });
  $$(".switch input").forEach((inp) => { inp.checked = !!C.settings[inp.dataset.setting]; });
}

function paintSlider(inp) {
  const p = (inp.value - inp.min) / (inp.max - inp.min) * 100;
  inp.style.setProperty("--p", `${p}%`);
  inp.parentElement.querySelector("b").textContent = `${Math.round(p)} %`;
}

async function setSetting(name, value) {
  let ok = true;
  try {
    await api().set_setting(name, value);
  } catch (e) {
    ok = false;
    toast(t("toast.setting_fail"), "bad", 5000);
  }
  C = await api().config();
  applyStrings();                                   // si falló, el control vuelve a lo que está guardado
  return ok;
}

/* ---------------- avisos ---------------- */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (_) {
    const ta = document.createElement("textarea");   // respaldo si el portapapeles moderno no está disponible
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

function toast(text, kind = "info", ms = 3200) {
  const el = $("#toast");
  el.textContent = text;
  el.className = `toast ${kind} show`;
  clearTimeout(toastTimer);
  if (ms) toastTimer = setTimeout(() => el.classList.remove("show"), ms);
}

function confirmBox(text, yes, no, title = "", extra = null) {
  return new Promise((resolve) => {
    $("#modal-extra").replaceChildren(...(extra ? [extra] : []));
    $("#modal-title").textContent = title;
    $("#modal-title").classList.toggle("hidden", !title);
    $("#modal-text").textContent = text;
    $("#modal-yes").textContent = yes;
    $("#modal-no").textContent = no;
    $("#modal").classList.remove("hidden");
    const done = (v) => { $("#modal").classList.add("hidden"); resolve(v); };
    $("#modal-yes").onclick = () => done(true);
    $("#modal-no").onclick = () => done(false);
    $("#modal-yes").focus();
  });
}

/* Una sola vez: no es una app de Riot y se usa bajo el propio riesgo. */
async function firstNotice() {
  if (!C.notice) return;
  while (!(await confirmBox(t("notice.text"), t("notice.ok"), t("notice.more"), t("notice.title")))) api().open_url("faq");
  try { await api().set_setting("notice_seen", true); } catch (e) { console.error(e); }
  openGuide();                                      // primera vez: cómo se usa, en seis páginas
}

/* Con más de un joystick conectado se puede elegir cuál usar. */
function updatePads() {
  const pads = S.pads || [], chosen = C.settings.controller;
  const key = [pads.join("|"), S.pad_current, chosen, C.lang].join("#");
  if (key === padsKey) return;
  padsKey = key;
  const sel = $("#pad-select");
  sel.classList.toggle("hidden", pads.length < 2);
  $("#v-pad").classList.toggle("hidden", pads.length >= 2);      // la lista ya dice cuál se usa
  sel.innerHTML = "";
  sel.appendChild(new Option(`${t("controller.auto")} · ${S.pad_current || pads[0] || ""}`, "auto"));
  for (const p of pads) sel.appendChild(new Option(p, p));
  if (chosen !== "auto" && !pads.includes(chosen)) sel.appendChild(new Option(chosen, chosen));
  sel.value = chosen;
}

/* ---------------- navegación ---------------- */
function show(name) {
  view = name;
  $("#btn-help").classList.toggle("on", name === "guide");
  $$(".view").forEach((v) => v.classList.toggle("active", v.dataset.view === name));
  ctlKey = ""; padKey = "";
}

/* ---------------- refresco ---------------- */
function setRow(id, text, cls) {
  $(`#v-${id}`).textContent = text;
  $(`#dot-${id}`).className = `dot ${cls}`;
}

function update() {
  if (!S) return;
  setRow("pad", S.pad_current || S.pad_name || t("pad.none"), S.pad_name ? "ok" : "bad");
  updatePads();
  setRow("game", S.game === "none" ? t("game.none") : S.game === "focused" ? t("game.focused") : t("game.background"),
    S.game === "none" ? "bad" : S.game === "focused" ? "ok" : "warn");
  const stateCls = { active: "ok", layer_menu: "ok", layer_augments: "ok", calibrating: "ok", testing: "ok",
    waiting: "warn", paused: "warn", blocked: "bad", anticheat: "bad", stopped: "bad" };
  setRow("state", t(`state.${S.state}`), stateCls[S.state] || "");

  $("#admin").classList.toggle("hidden", !S.need_admin);
  $("#stopped").classList.toggle("hidden", S.state !== "stopped");
  const up = S.update && S.update.version !== updateDismissed ? S.update : null;
  $("#update").classList.toggle("hidden", !up);
  if (up) $("#update-text").textContent = t("update.text", { v: up.version });
  if (S.need_admin && !adminTried) { adminTried = true; api().restart_admin(); }

  $("#t-ov").classList.toggle("on", S.overlay);
  $("#t-ov-label").textContent = S.overlay ? t("btn.overlay_hide") : t("btn.overlay");

  if (S.error && S.error !== lastError) toast(S.error, "bad", 5000);
  lastError = S.error;

  if (lastMode === "calibrate" && S.mode === "play") {
    const last = S.cal.last;
    toast(last === "done" ? t("cal.done", { aspect: (S.aspect || "16x9").replace("x", ":") }) : last === "failed" ? t("cal.failed") : t("cal.cancelled"),
      last === "done" ? "ok" : last === "failed" ? "bad" : "warn", last === "failed" ? 6000 : undefined);
    if (view === "calibrate") show("main");
  }
  if (S.mode === "calibrate" && S.cal.last === "outside" && lastCalEvent !== "outside") toast(t("cal.outside"), "warn");
  lastCalEvent = S.mode === "calibrate" ? S.cal.last : null;
  lastMode = S.mode;

  const pressed = new Set(S.pad ? S.pad.buttons : []);
  if (view === "controls") {
    const layer = layerShown();
    const key = [family(), layer, C.lang, C.settings.theme, JSON.stringify(C.diagram)].join("|");   // cualquier cambio redibuja
    if (key !== ctlKey) {
      ctlKey = key;
      renderControls($("#diagram"), {
        fam: family(), labels: labels(), modifier: C.modifier, t,
        items: layer && C.diagram.layer ? C.diagram.layer : C.diagram.base, onPick: pickButton,
      });
      buildLayerTabs();
      if (document.activeElement.tagName !== "SELECT") renderEditor();   // no cerrar una lista abierta
      $("#inherit-note").classList.toggle("hidden", !layer);
    }
    setPressed($("#diagram"), pressed);
  } else if (view === "guide") {
    updateGuide(pressed);
  } else if (view === "padtest") {
    $("#pt-name").textContent = S.pad_name || t("pad.none");
    const key = family() + C.settings.theme;
    if (key !== padKey) { padKey = key; padGeo = renderPadTest($("#padsvg"), family()); }
    setPressed($("#padsvg"), pressed);
    updatePadTest($("#padsvg"), padGeo, S.pad);
  } else if (view === "calibrate") {
    const { n, total } = S.cal;
    $("#cal-n").textContent = total ? `${n} / ${total}` : "";
    $("#cal-bar").style.width = total ? `${(n - 1) / total * 100}%` : "0";
    $("#cal-prompt").textContent = S.cal.prompt;
    const [ok, skip, cancel] = C.cal_buttons.map((b) => labels()[b]);
    $("#cal-opt").classList.toggle("hidden", !S.cal.optional);
    $("#cal-opt").textContent = t("cal.optional", { b: skip });
    $("#cal-partial").classList.toggle("hidden", S.cal.set === "game");
    if (calSet !== S.cal.set && S.mode === "calibrate") buildCalTabs(S.cal.set);
    const keys = [[`${t("cal.click")} / ${ok}`, t("cal.confirm")], [`${t("cal.rclick")} / ${skip}`, t("cal.skip")],
      [`Esc / ${cancel}`, t("cal.cancel")]]
      .map(([k, v]) => `<span><i class="kchip">${k}</i>${v}</span>`).join("");
    if ($("#cal-keys").innerHTML !== keys) $("#cal-keys").innerHTML = keys;
  }
}

let calSet = "";
function buildCalTabs(current) {
  calSet = current;
  seg($("#seg-cal"), ["game", "menu", "augments"].map((k) => [k, t(`cal.set.${k}`)]), current, (k) => {
    if (k === calSet) return;
    api().calibrate(k);
    buildCalTabs(k);
  });
}

async function poll() {
  if (!busy) {
    busy = true;
    try { S = await api().status(); update(); window.hexpadReady = true; } catch (e) { console.error(e); }
    busy = false;
  }
  setTimeout(poll, document.hidden ? 1000 : 50);   // en la bandeja no hace falta actualizar 20 veces por segundo
}

/* ---------------- eventos ---------------- */
function wire() {
  const ready = () => {                        // con el servicio detenido no hay nada que calibrar ni probar
    if (S && S.state === "stopped") { toast(t("stopped.text"), "bad", 5000); return false; }
    return true;
  };
  $("#t-cal").onclick = () => { if (ready()) { api().calibrate("game"); buildCalTabs("game"); show("calibrate"); } };
  $("#t-pad").onclick = () => { if (ready()) { api().padtest(); show("padtest"); } };
  $("#t-ctl").onclick = () => { editing = null; show("controls"); renderEditor(); };
  $("#pad-select").onchange = (e) => setSetting("controller", e.target.value);
  $("#btn-edit-reset").onclick = async () => {
    if (!(await confirmBox(t("edit.reset_ask"), t("confirm.yes"), t("confirm.no")))) return;
    try { await api().reset_bindings(); } catch (e) { toast(t("toast.setting_fail"), "bad", 5000); }
    C = await api().config();
    applyStrings();
  };
  $("#t-ov").onclick = () => api().toggle_overlay();
  $$("[data-back]").forEach((b) => { b.onclick = () => { api().play(); show("main"); }; });
  $("#btn-folder").onclick = () => api().open_folder();
  $("#btn-diag").onclick = async () => {
    const text = await api().diagnostics();
    const ok = await copyText(text);
    toast(t(ok ? "toast.diag" : "toast.diag_fail"), ok ? "ok" : "bad");
  };
  $("#btn-repo").onclick = () => api().open_url("repo");
  $("#btn-donate").onclick = () => api().open_url("donate");
  $("#btn-update").onclick = () => api().open_url("update");
  $("#btn-restart").onclick = () => api().restart_service();
  $("#btn-update-x").onclick = () => { updateDismissed = S && S.update ? S.update.version : null; $("#update").classList.add("hidden"); };
  $("#btn-admin").onclick = async () => { if (!(await api().restart_admin())) toast(t("admin.fail"), "bad"); };
  $("#btn-reset").onclick = async () => {
    if (await confirmBox(t("confirm.reset"), t("confirm.yes"), t("confirm.no"))) {
      try { await api().restore_defaults(); } catch (e) { toast(t("toast.setting_fail"), "bad", 5000); }
      C = await api().config();
      applyStrings();
    }
  };
  $("#btn-detect").onclick = () => {
    const btn = $("#btn-detect");
    if (btn.disabled) return;
    btn.disabled = true;                       // una sola cuenta regresiva a la vez
    let n = 5;
    const tick = async () => {
      if (n > 0) { toast(t("detect.countdown", { n }), "info", 0); n -= 1; setTimeout(tick, 1000); return; }
      try {
        const r = await api().detect_window();
        if (r.ok) { C = await api().config(); toast(t("detect.ok", { process: r.process }), "ok"); }
        else toast(r.ignored ? t("detect.ignored", { process: r.ignored }) : t("detect.fail"), "warn", 4500);
      } catch (e) {
        toast(t("toast.setting_fail"), "bad", 5000);   // si no, la cuenta regresiva quedaba en pantalla
      } finally { btn.disabled = false; }
    };
    tick();
  };
  $$("input[type=range]").forEach((inp) => {
    inp.oninput = () => paintSlider(inp);
    inp.onchange = () => setSetting(inp.dataset.setting, Number(inp.value));
  });
  $$(".switch input").forEach((inp) => { inp.onchange = () => setSetting(inp.dataset.setting, inp.checked); });
  document.addEventListener("contextmenu", (e) => e.preventDefault());
}

window.addEventListener("pywebviewready", async () => {
  C = await api().config();
  wire();
  wireGuide();
  wireProfiles();
  applyStrings();
  poll();
  firstNotice();
});
