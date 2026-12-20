/* Lógica de la interfaz: pide config() y status() a Python y actualiza la pantalla. */
"use strict";

let C = null;          // config (cambia poco)
let S = null;          // estado (cambia todo el tiempo)
let updateDismissed = null;   // versión cuyo aviso se cerró en esta sesión
let view = "main";
let forcedLayer = false;
let ctlKey = "", padKey = "", padGeo = null;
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
  $("#btn-repo").textContent = `v${C.version} · GitHub`;
  $("#btn-donate").classList.toggle("hidden", !C.donate_url);
  buildSegments();
  syncSettings();
  ctlKey = ""; padKey = "";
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
  seg($("#seg-lang"), Object.entries(C.languages), C.lang, (l) => setSetting("language", l));
  seg($("#seg-theme"), C.themes.map((th) => [th, t(`theme.${th}`)]), C.settings.theme, (th) => {
    document.body.dataset.theme = th;   // cambio inmediato, se guarda en segundo plano
    setSetting("theme", th);
  });
  buildLayerTabs();
}

function buildLayerTabs() {
  const opts = [[false, t("ctl.base")]];
  if (C.modifier) opts.push([true, t("ctl.layer", { mod: modLabel() })]);
  const live = S && S.pad && C.modifier && S.pad.buttons.includes(C.modifier);
  seg($("#seg-layer"), opts, forcedLayer || !!live, (v) => { forcedLayer = v; ctlKey = ""; buildLayerTabs(); });
  $("#layer-hint").innerHTML = C.modifier ? t("ctl.layer_hint", { mod: `<b>${modLabel()}</b>` }) : "";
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
  await api().set_setting(name, value);
  C = await api().config();
  applyStrings();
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

function confirmBox(text, yes, no) {
  return new Promise((resolve) => {
    $("#modal-text").textContent = text;
    $("#modal-yes").textContent = yes;
    $("#modal-no").textContent = no;
    $("#modal").classList.remove("hidden");
    const done = (v) => { $("#modal").classList.add("hidden"); resolve(v); };
    $("#modal-yes").onclick = () => done(true);
    $("#modal-no").onclick = () => done(false);
  });
}

/* ---------------- navegación ---------------- */
function show(name) {
  view = name;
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
  setRow("pad", S.pad_name || t("pad.none"), S.pad_name ? "ok" : "bad");
  setRow("game", S.game === "none" ? t("game.none") : S.game === "focused" ? t("game.focused") : t("game.background"),
    S.game === "none" ? "bad" : S.game === "focused" ? "ok" : "warn");
  const stateCls = { active: "ok", layer_menu: "ok", layer_augments: "ok", calibrating: "ok", testing: "ok",
    waiting: "warn", paused: "warn", blocked: "bad", anticheat: "bad" };
  setRow("state", t(`state.${S.state}`), stateCls[S.state] || "");

  $("#admin").classList.toggle("hidden", !S.need_admin);
  const up = S.update && S.update.version !== updateDismissed ? S.update : null;
  $("#update").classList.toggle("hidden", !up);
  if (up) $("#update-text").textContent = t("update.text", { v: up.version });
  if (S.need_admin && !adminTried) { adminTried = true; api().restart_admin(); }

  $("#t-ov").classList.toggle("on", S.overlay);
  $("#t-ov-label").textContent = S.overlay ? t("btn.overlay_hide") : t("btn.overlay");

  if (S.error && S.error !== lastError) toast(S.error, "bad", 5000);
  lastError = S.error;

  if (lastMode === "calibrate" && S.mode === "play") {
    toast(S.cal.last === "done" ? t("cal.done") : t("cal.cancelled"), S.cal.last === "done" ? "ok" : "warn");
    if (view === "calibrate") show("main");
  }
  lastMode = S.mode;

  const pressed = new Set(S.pad ? S.pad.buttons : []);
  if (view === "controls") {
    const live = C.modifier && pressed.has(C.modifier);
    const layer = forcedLayer || live;
    const key = [family(), layer, C.lang, C.settings.theme, JSON.stringify(C.diagram)].join("|");   // cualquier cambio redibuja
    if (key !== ctlKey) {
      ctlKey = key;
      renderControls($("#diagram"), {
        fam: family(), labels: labels(), modifier: C.modifier, t,
        items: layer && C.diagram.layer ? C.diagram.layer : C.diagram.base,
      });
      buildLayerTabs();
      $("#inherit-note").classList.toggle("hidden", !layer);
    }
    setPressed($("#diagram"), pressed);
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
    $("#cal-opt").classList.toggle("hidden", !S.cal.optional);
    const L = labels();
    const keys = [[`${t("cal.click")} / ${L.A}`, t("cal.confirm")], [`${t("cal.rclick")} / ${L.B}`, t("cal.skip")],
      [`Esc / ${L.START}`, t("cal.cancel")]]
      .map(([k, v]) => `<span><i class="kchip">${k}</i>${v}</span>`).join("");
    if ($("#cal-keys").innerHTML !== keys) $("#cal-keys").innerHTML = keys;
  }
}

async function poll() {
  if (!busy) {
    busy = true;
    try { S = await api().status(); update(); } catch (e) { console.error(e); }
    busy = false;
  }
  setTimeout(poll, document.hidden ? 1000 : 50);   // en la bandeja no hace falta actualizar 20 veces por segundo
}

/* ---------------- eventos ---------------- */
function wire() {
  $("#t-cal").onclick = () => { api().calibrate(); show("calibrate"); };
  $("#t-pad").onclick = () => { api().padtest(); show("padtest"); };
  $("#t-ctl").onclick = () => show("controls");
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
  $("#btn-update-x").onclick = () => { updateDismissed = S && S.update ? S.update.version : null; $("#update").classList.add("hidden"); };
  $("#btn-admin").onclick = async () => { if (!(await api().restart_admin())) toast(t("admin.fail"), "bad"); };
  $("#btn-reset").onclick = async () => {
    if (await confirmBox(t("confirm.reset"), t("confirm.yes"), t("confirm.no"))) {
      await api().restore_defaults();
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
        else toast(t("detect.fail"), "warn", 4500);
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
  applyStrings();
  poll();
});
