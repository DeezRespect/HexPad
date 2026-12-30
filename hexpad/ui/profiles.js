/* Perfiles: guardar la configuración en un archivo .hexpad y cargar la de otro, viendo antes qué cambia.
   Todo lo que viene del archivo se escribe con textContent: es texto de un desconocido. */
"use strict";

const MAX_ROWS = 7;           // cambios que se listan antes de resumir con "y N más"

function profileRow(keys, from, to) {
  const row = document.createElement("div"), k = document.createElement("span"), v = document.createElement("span");
  row.className = "prow";
  k.className = "gkeys";
  if (Array.isArray(keys)) keys.forEach((b, i) => { if (i) k.append("+"); k.append(chip(b)); });
  else k.textContent = keys;
  if (from) {
    const old = document.createElement("s");
    old.textContent = from;
    v.append(old, " → ");
  }
  const now = document.createElement("b");
  now.textContent = to;
  v.append(now);
  row.append(k, v);
  return row;
}

function profileCheck(text, checked, note = "") {
  const label = document.createElement("label"), input = document.createElement("input"), knob = document.createElement("i"), span = document.createElement("span");
  label.className = "switch";
  input.type = "checkbox";
  input.checked = checked;
  span.textContent = text;
  if (note) {
    const small = document.createElement("small");
    small.textContent = note;
    span.append(small);
  }
  label.append(input, knob, span);
  return [label, input];
}

/* Vista previa: de quién es, qué botones y ajustes cambian, y qué casillas trae. */
function profilePreview(p) {
  const box = document.createElement("div");
  box.className = "profile";
  const changes = p.buttons.length + p.settings.length;
  const made = [p.version && `HexPad ${p.version}`, t(`profile.family.${p.family || "any"}`)].filter(Boolean).join(" · ");
  const sub = document.createElement("div");
  sub.className = "muted";
  sub.textContent = made;
  box.append(sub);
  if (changes && !p.has_click) {
    const warn = document.createElement("div");
    warn.className = "pwarn";
    warn.textContent = t("edit.no_click");
    box.append(warn);
  }

  let config = null;
  if (changes) {
    const [label, input] = profileCheck(t("profile.config", { n: changes }), true);
    config = input;
    const list = document.createElement("div");
    list.className = "plist";
    const rows = [...p.settings.map((r) => profileRow(...r)), ...p.buttons.map((r) => profileRow(...r))];
    list.append(...rows.slice(0, MAX_ROWS));
    if (rows.length > MAX_ROWS) {
      const more = document.createElement("div");
      more.className = "muted";
      more.textContent = t("profile.more", { n: rows.length - MAX_ROWS });
      list.append(more);
    }
    input.onchange = () => list.classList.toggle("off", !input.checked);
    box.append(label, list);
  }
  const cals = p.cal.map((c) => {
    const [label, input] = profileCheck(t("profile.cal", { aspect: c.aspect.replace("x", ":") }), p.restore || c.kind === "new", t(`profile.cal_${c.kind}`));
    box.append(label);
    return [c.aspect, input];
  });
  return { box, config, cals };
}

async function saveProfile() {
  const r = await api().export_profile();
  if (r.file) toast(t("profile.saved", { file: r.file }), "ok", 5000);
  else if (r.error) toast(t(r.error), "bad", 6000);
}

async function openProfile() {
  const p = await api().open_profile();
  if (p.cancelled) return;
  if (p.error) { toast(t(p.error), "bad", 6000); return; }
  if (!p.buttons.length && !p.settings.length && !p.cal.length) { toast(t("profile.same"), "info", 5000); return; }
  const { box, config, cals } = profilePreview(p);
  if (!(await confirmBox("", t("profile.apply"), t("confirm.no"), p.name, box))) return;
  const aspects = cals.filter(([, input]) => input.checked).map(([aspect]) => aspect);
  if (!(config && config.checked) && !aspects.length) return;
  const r = await api().apply_profile(!!(config && config.checked), aspects);
  C = await api().config();
  applyStrings();
  if (r.error) toast(t(r.error), "bad", 6000);
  else toast(t("profile.applied", { file: r.backup }), "ok", 9000);
}

/* Un solo diálogo a la vez: con dos clics rápidos se abrían dos. */
let profileBusy = false;
const profileOnce = (fn) => async () => {
  if (profileBusy) return;
  profileBusy = true;
  try { await fn(); } catch (e) { console.error(e); toast(t("profile.err.file"), "bad", 6000); } finally { profileBusy = false; }
};

function wireProfiles() {
  $("#btn-prof-save").onclick = profileOnce(saveProfile);
  $("#btn-prof-open").onclick = profileOnce(openProfile);
}
