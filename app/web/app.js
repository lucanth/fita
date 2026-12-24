/* Fita 1.2 front end. Texts go through t("português") and are translated by app/locales/*.json (tools/i18n_check.py). */
"use strict";

// ------------------------------------------------------------------ helpers
let TR = {};
const t = (pt, fields) => {
  let s = TR[pt] || pt;
  if (fields) for (const k in fields) s = s.split("{" + k + "}").join(fields[k]);
  return s;
};
const $ = (sel, root = document) => root.querySelector(sel);
const h = (tag, props, ...kids) => {
  const el = document.createElement(tag);
  for (const k in props || {}) {
    const v = props[k];
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(kid));
  return el;
};
const ICONS = {
  clipboard: '<rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>',
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/>',
  music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  chev: '<path d="m6 9 6 6 6-6"/>',
  download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  audio: '<path d="M2 10v3"/><path d="M6 6v11"/><path d="M10 3v18"/><path d="M14 8v7"/><path d="M18 5v13"/><path d="M22 10v3"/>',
  compress: '<path d="M8 3v3a2 2 0 0 1-2 2H3"/><path d="M21 8h-3a2 2 0 0 1-2-2V3"/><path d="M3 16h3a2 2 0 0 1 2 2v3"/><path d="M16 21v-3a2 2 0 0 1 2-2h3"/>',
  convert: '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
  image: '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
  tag: '<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6-6.6a2.4 2.4 0 0 0 0-3.4z"/><circle cx="7.5" cy="7.5" r=".6"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  package: '<path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  upload: '<path d="M12 15V3"/><path d="m7 8 5-5 5 5"/><path d="M5 21h14"/>',
  video: '<path d="m16 13 5.2 3.5a.5.5 0 0 0 .8-.4V7.9a.5.5 0 0 0-.8-.4L16 11"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
  file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  play: '<path d="M6 3 20 12 6 21Z"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
};
const svg = (name) => { const s = h("span", { html: '<svg viewBox="0 0 24 24">' + ICONS[name] + "</svg>" }); return s.firstChild; };
const FLAGS = { us: "flags/us.png", br: "flags/br.png", pt: "flags/pt.png", es: "flags/es.png" };
const flagImgs = (list) => h("span", { class: "flags" }, list.map((f) => h("img", { src: FLAGS[f], alt: "" })));
const fmtSize = (b) => {
  if (b >= 1e9) return (b / 1e9).toFixed(b >= 1e10 ? 0 : 1).replace(".", CFG && CFG.language === "en" ? "." : ",") + " GB";
  if (b >= 1e6) return Math.round(b / 1e6) + " MB";
  if (b >= 1e3) return Math.round(b / 1e3) + " KB";
  return b + " B";
};
const api = new Proxy({}, { get: (_, name) => (...a) => (window.pywebview && window.pywebview.api ? window.pywebview.api[name](...a) : Promise.reject(new Error("api"))) });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function toast(text, kind) {
  const el = h("div", { class: "toast " + (kind || "") }, text);
  $("#toasts").append(el);
  setTimeout(() => { el.style.transition = "opacity .25s, transform .25s"; el.style.opacity = "0"; el.style.transform = "translateY(6px)"; setTimeout(() => el.remove(), 260); }, kind === "err" ? 7000 : 3600);
}

// ------------------------------------------------------------------ form controls
function seg(options, value, onchange) {
  const el = h("div", { class: "seg" });
  el.value = value;
  const buttons = options.map(([val, label]) => h("button", { type: "button", "data-v": val, onclick: () => set(val) }, label));
  const set = (val) => { el.value = val; buttons.forEach((b) => b.classList.toggle("on", b.dataset.v === String(val))); if (onchange) onchange(val); };
  el.append(...buttons);
  el.set = set;
  buttons.forEach((b) => b.classList.toggle("on", b.dataset.v === String(value)));
  return el;
}
function select(options, value) {
  const el = h("select", null, options.map(([v, l]) => h("option", { value: v }, l)));
  el.value = value != null ? value : options[0][0];
  return el;
}
function toggle(label, checked, onchange) {
  const input = h("input", { type: "checkbox" });
  input.checked = !!checked;
  if (onchange) input.addEventListener("change", () => onchange(input.checked));
  const el = h("label", { class: "check" }, input, h("span", { class: "box" }), label ? h("span", null, label) : null);
  el.input = input;
  return el;
}
function field(label, hint, ...controls) {
  return h("div", { class: "field" }, h("div", { class: "lbl" }, label), hint ? h("div", { class: "hint" }, hint) : null, h("div", { class: "ctl" }, controls));
}
const card = (...kids) => h("div", { class: "card opts" }, kids);

function folderRow(initial) {
  const path = h("span", { class: "path selectable" });
  const el = h("div", { class: "card folder" }, svg("folder"), h("div", { class: "hint", style: "color:var(--muted);font-size:12.5px;flex:none" }, t("Salvar em")), path,
    h("button", { class: "btn sm", type: "button", onclick: async () => { const p = await api.pick_folder(el.value); if (p) { el.custom = true; el.set(p); } } }, t("Mudar")),
    h("button", { class: "btn sm ghost", type: "button", onclick: () => el.value && api.reveal(el.value) }, t("Abrir")));
  el.set = (p) => { el.value = p; path.replaceChildren(h("bdi", null, p)); path.title = p; };
  el.suggest = (p) => { if (!el.custom) el.set(p); };
  el.set(initial || "");
  return el;
}

// ------------------------------------------------------------------ file box (drop + list)
const KIND_ICON = { video: "video", audio: "audio", image: "image", other: "file" };
function fileBox(opts) {
  const box = h("div");
  box.items = [];
  const list = h("div", { class: "files" });
  const drop = h("div", { class: "drop" },
    svg("upload"),
    h("b", null, opts.title || t("Solte os arquivos aqui")),
    h("div", null, opts.hint || ""),
    h("div", { class: "btns" },
      h("button", { class: "btn", type: "button", onclick: () => pick(false) }, t("Escolher arquivos")),
      opts.folders ? h("button", { class: "btn ghost", type: "button", onclick: () => pick(true) }, t("Escolher pasta")) : null));
  drop.querySelector("svg").classList.add("big");
  box.drop = drop;
  const changed = () => { render(); if (opts.onChange) opts.onChange(box.items); };
  async function pick(folder) {
    const paths = folder ? await api.pick_folder_files(opts.kind) : await api.pick_files(opts.kind);
    if (paths && paths.length) await box.add(paths);
  }
  box.add = async (paths) => {
    let infos = [];
    try { infos = await api.file_info(paths, opts.kind); } catch (e) { return; }
    let added = 0;
    for (const info of infos) if (!box.items.some((i) => i.path === info.path)) { box.items.push(info); added++; }
    if (!infos.length) toast(t("Nenhum arquivo compatível nesta seleção."), "err");
    if (opts.single && box.items.length > 1) box.items = box.items.slice(-1);
    changed();
  };
  box.clear = () => { box.items = []; changed(); };
  function render() {
    list.replaceChildren(...box.items.map((it, idx) => {
      const row = h("div", { class: "file" + (opts.selectable ? " pick" : "") + (box.selected === it.path ? " sel" : ""), onclick: () => { if (opts.selectable) { box.selected = it.path; render(); opts.selectable(it); } } },
        h("div", { class: "ico" }, svg(KIND_ICON[it.kind] || "file")),
        h("div", { style: "min-width:0" }, h("div", { class: "nm", title: it.path }, it.name), h("div", { class: "meta" }, it.meta || "")),
        h("div", { class: "meta" }, fmtSize(it.size)),
        h("button", { class: "x", type: "button", title: t("Remover"), onclick: (e) => { e.stopPropagation(); box.items.splice(idx, 1); if (box.selected === it.path) box.selected = null; changed(); } }, svg("x")));
      return row;
    }));
    drop.querySelector("b").textContent = box.items.length ? t("Adicionar mais arquivos") : (opts.title || t("Solte os arquivos aqui"));
  }
  box.append(drop, list);
  return box;
}

// ------------------------------------------------------------------ app state
let CFG = null;
let STATE = { items: [], gpu: false };
let current = "download";
const pages = {};

// ------------------------------------------------------------------ run helper
async function submit(button, call, after) {
  button.disabled = true;
  try {
    const r = await call();
    if (r && r.needs) { button.disabled = false; return openSetup({ ids: r.needs, retry: () => submit(button, call, after), required: true }); }
    if (r && r.error) toast(r.error, "err");
    else if (r) { toast(t("Adicionado à fila: {n}", { n: r.count }), "ok"); if (after) after(r); }
  } catch (e) { toast(String(e.message || e), "err"); }
  button.disabled = false;
}

// ------------------------------------------------------------------ pages
const PAGE_DEFS = [
  { id: "home", icon: "home", label: () => t("Início"), sub: () => t("Transcrição, quadros e áudio dos seus vídeos") },
  { id: "download", icon: "download", label: () => t("Baixar"), sub: () => t("Vídeos, fotos e áudio a partir de um link") },
  { id: "compress", icon: "compress", label: () => t("Comprimir vídeo"), sub: () => t("Arquivo menor, imagem praticamente igual") },
  { id: "convert", icon: "convert", label: () => t("Converter"), sub: () => t("Vídeos e imagens em outros formatos") },
  { id: "images", icon: "image", label: () => t("Imagens"), sub: () => t("Comprimir e redimensionar fotos") },
  { id: "metadata", icon: "tag", label: () => t("Metadados"), sub: () => t("Ver e limpar dados pessoais dos arquivos") },
];
const DEF = (id) => PAGE_DEFS.find((d) => d.id === id);
function head(def, actions) {
  return h("div", { class: "head" }, h("div", null, h("h1", null, def.label()), h("div", { class: "sub" }, def.sub())), actions ? h("div", { class: "actions" }, actions) : null);
}
const runbar = (button, note) => h("div", { class: "runbar" }, h("div", { class: "note" }, note || ""), button);
const primary = (label, ic) => h("button", { class: "btn primary", type: "button" }, ic ? svg(ic) : null, label);

function buildDownload() {
  const def = DEF("download");
  const links = h("textarea", { class: "selectable", placeholder: t("Cole um ou mais links\nYouTube, Instagram, Facebook, X, TikTok e mais"), spellcheck: "false" });
  const mode = seg(CFG.download.modes, "auto", (v) => { qualityField.classList.toggle("hidden", v === "audio"); audioField.classList.toggle("hidden", v !== "audio"); });
  const quality = select(CFG.download.qualities, "best");
  const audioFmt = select(CFG.download.audio_formats, "mp3");
  const compat = toggle(null, true);
  const playlist = toggle(null, false);
  // Instagram full profile: off by default; the Fita Instagram session is used only while it is on.
  const igState = h("span", { class: "hint" });
  const igButton = h("button", { class: "btn sm", type: "button" });
  const igRow = h("div", { class: "hint ig-account hidden", style: "display:flex;align-items:center;gap:10px;margin-top:8px" }, igState, igButton);
  let igLogged = false, igPoll = null;
  const igRefresh = async () => {
    const st = await api.ig_status();
    igLogged = !!(st && st.logged);
    igState.textContent = igLogged ? t("Sessão do Instagram ativa no Fita") : t("Não conectado: entre no Instagram para baixar destaques e marcados");
    igButton.textContent = igLogged ? t("Sair do Instagram") : t("Entrar no Instagram");
  };
  igButton.onclick = async () => {
    if (igLogged) { await api.ig_logout(); igRefresh(); return; }
    await api.ig_login();
    toast(t("Faça o login na janela do Instagram e feche a janela quando terminar."));
    clearInterval(igPoll);
    igPoll = setInterval(async () => { await igRefresh(); if (igLogged) { clearInterval(igPoll); toast(t("Instagram conectado."), "ok"); } }, 4000);
  };
  const igFull = toggle(null, false, (on) => { igRow.classList.toggle("hidden", !on); if (on) igRefresh(); });
  // YouTube account: always on screen, since some connections only download when signed in.
  const ytState = h("span", null, t("Verificando a conta do YouTube…"));
  const ytButton = h("button", { class: "btn sm", type: "button" }, t("Entrar no YouTube"));
  const ytRow = h("div", { class: "yt-account", style: "display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 4px;color:var(--muted);font-size:12.5px" }, ytState, ytButton);
  let ytLogged = false, ytPoll = null;
  const ytRefresh = async () => {
    const st = await api.yt_status();
    ytLogged = !!(st && st.logged);
    ytState.textContent = ytLogged ? t("Sessão do YouTube ativa no Fita") : t("YouTube sem conta: entre se ele pedir login para baixar");
    ytButton.textContent = ytLogged ? t("Sair do YouTube") : t("Entrar no YouTube");
  };
  ytButton.onclick = async () => {
    clearInterval(ytPoll);
    if (ytLogged) { await api.yt_logout(); ytRefresh(); return; }
    await api.yt_login();
    toast(t("Faça o login na janela do YouTube e feche a janela quando terminar."));
    ytPoll = setInterval(async () => { await ytRefresh(); if (ytLogged) { clearInterval(ytPoll); toast(t("YouTube conectado."), "ok"); } }, 4000);
  };
  const qualityField = field(t("Qualidade do vídeo"), null, quality);
  const audioField = field(t("Formato do áudio"), null, audioFmt);
  audioField.classList.add("hidden");
  const folder = folderRow(CFG.download.folder);
  const go = primary(t("Baixar"), "download");
  go.onclick = () => submit(go, () => api.submit_download(links.value, { mode: mode.value, quality: quality.value, audio_format: audioFmt.value, compatible: compat.input.checked, playlist: playlist.input.checked, ig_full: igFull.input.checked }, folder.value), () => { links.value = ""; });
  // Paste: a button on the link box and a right-click menu, both read the clipboard through Python.
  const pasteIn = async () => {
    const text = ((await api.clipboard_text()) || "").trim();
    if (!text) { toast(t("A área de transferência está vazia.")); return; }
    const at = links.selectionStart ?? links.value.length, end = links.selectionEnd ?? at;
    const before = links.value.slice(0, at), after = links.value.slice(end);
    const glue = before && !/\s$/.test(before) ? "\n" : "";
    links.value = before + glue + text + (after && !/^\s/.test(after) ? "\n" : "") + after;
    links.focus();
    const pos = (before + glue + text).length;
    links.setSelectionRange(pos, pos);
  };
  const pasteBtn = h("button", { class: "btn sm paste", type: "button", title: t("Colar o que foi copiado por último") }, svg("clipboard"), h("span", null, t("Colar")));
  pasteBtn.onclick = pasteIn;
  links.addEventListener("contextmenu", (e) => { e.preventDefault(); contextMenu(e.clientX, e.clientY, [[t("Colar"), "clipboard", pasteIn]]); });
  const el = h("div", { class: "page stack" }, head(def),
    h("div", { class: "card linkbox", style: "padding:14px" }, links, pasteBtn),
    ytRow,
    card(field(t("O que baixar"), null, mode), qualityField, audioField,
      field(t("Compatível com tudo"), t("Converte para H.264 + AAC quando precisar, para abrir em qualquer aparelho"), compat),
      field(t("Playlist inteira"), t("Se o link for de uma playlist, baixa todos os vídeos"), playlist),
      h("div", null, field(t("Perfil completo (só Instagram)"), t("Com o link de um perfil, baixa posts, reels, marcados, destaques e a foto de perfil em alta, cada um na sua subpasta dentro de uma pasta com o @. Usa a sua sessão do Instagram só com esta opção ligada."), igFull), igRow)),
    folder, runbar(go, t("Instagram: posts, reels, carrosséis e foto de perfil sem login; perfil completo com a opção acima.")));
  return { el, dropText: (txt) => { links.value = (links.value.trim() + "\n" + txt).trim(); }, show: () => { links.focus(); ytRefresh(); } };
}

// Small right-click menu at the pointer; closes on any click, Escape, scroll or resize.
function contextMenu(x, y, items) {
  document.querySelectorAll(".ctxmenu").forEach((m) => m.remove());
  const m = h("div", { class: "ctxmenu", role: "menu" }, items.map(([label, ic, run]) =>
    h("button", { type: "button", role: "menuitem", onclick: () => { close(); run(); } }, svg(ic), h("span", null, label))));
  document.body.append(m);
  const r = m.getBoundingClientRect();
  m.style.left = Math.min(x, innerWidth - r.width - 8) + "px";
  m.style.top = Math.min(y, innerHeight - r.height - 8) + "px";
  const close = () => { m.remove(); removeEventListener("mousedown", outside, true); removeEventListener("keydown", esc, true); removeEventListener("blur", close); removeEventListener("resize", close); document.removeEventListener("scroll", close, true); };
  const outside = (e) => { if (!m.contains(e.target)) close(); };
  const esc = (e) => { if (e.key === "Escape") close(); };
  addEventListener("mousedown", outside, true); addEventListener("keydown", esc, true); addEventListener("blur", close); addEventListener("resize", close);
  document.addEventListener("scroll", close, true);
  m.querySelector("button").focus();
}

// Expandable task block: click the header to select it; selected blocks open their options.
function taskBlock(icon, title, hint, body, summary, onchange) {
  const sum = h("span", { class: "tb-sum" });
  const el = h("div", { class: "card tblock" });
  const headBtn = h("button", { class: "tb-head", type: "button", "aria-expanded": "false" },
    h("span", { class: "tb-tick" }, svg("check")), h("span", { class: "tb-ico" }, svg(icon)),
    h("span", { class: "tb-txt" }, h("b", null, title), h("span", null, hint)), sum, h("span", { class: "tb-chev" }, svg("chev")));
  el.append(headBtn, h("div", { class: "tb-body" }, body));
  el.refresh = () => { sum.textContent = el.on && summary ? summary() : ""; };
  el.set = (on) => { el.on = on; el.classList.toggle("on", on); headBtn.setAttribute("aria-expanded", String(on)); el.refresh(); if (onchange) onchange(); };
  headBtn.onclick = () => el.set(!el.on);
  el.on = false;
  return el;
}

function buildHome() {
  const def = DEF("home");
  const folder = folderRow("");
  const box = fileBox({ kind: "media", hint: t("Vídeos ou áudios, por exemplo os baixados na página Baixar"), folders: true, onChange: (items) => items.length && api.default_folder("Fita - Resultados", items[0].path).then(folder.suggest) });
  const go = primary(t("Começar"), "play");
  const lang = select(CFG.languages, "auto");
  const cpu = toggle(null, false);
  const interval = h("input", { type: "number", min: 0.1, max: 60, step: 0.1, value: 1 });
  const fmtSeg = seg(CFG.convert.frame_formats, "jpg", () => frames.refresh());
  const audioHint = h("div", { class: "hint" });
  const audioSeg = seg(CFG.home.audio_formats.map(([k, s]) => [k, s]), "mp3", () => { audioInfo(); audio.refresh(); });
  const audioInfo = () => { const f = CFG.home.audio_formats.find(([k]) => k === audioSeg.value); audioHint.textContent = f[2]; };
  const update = () => {
    const n = blocks.filter((b) => b.on).length;
    go.disabled = n === 0;
    go.lastChild.textContent = n === 1 && md.on ? t("Transcrever") : t("Começar");
  };
  const md = taskBlock("audio", t("Transcrição"), t("Fala em texto com marcações de tempo, sem internet"), [
    field(t("Idioma da fala"), t("Detectar funciona bem na maioria dos casos"), lang),
    field(t("Usar só a CPU"), t("Mais lento; use se a placa de vídeo estiver ocupada"), cpu)],
    () => lang.selectedOptions[0] ? lang.selectedOptions[0].textContent : "", update);
  const frames = taskBlock("image", t("Quadros"), t("Imagens do vídeo a cada intervalo"), [
    field(t("Um quadro a cada"), t("Entre 0,1 e 60 segundos."), interval, h("span", { style: "color:var(--muted)" }, t("segundos"))),
    field(t("Formato das imagens"), t("JPG: máxima qualidade e compatibilidade. WebP e AVIF geram arquivos bem menores."), fmtSeg)],
    () => `${String(interval.value).replace(".", ",")} s · ${fmtSeg.value.toUpperCase()}`, update);
  const audio = taskBlock("music", t("Áudio"), t("A faixa de áudio em arquivo separado"), [
    h("div", { class: "field" }, h("div", { class: "lbl" }, t("Formato")), audioHint, h("div", { class: "ctl" }, audioSeg))],
    () => audioSeg.value.toUpperCase(), update);
  const blocks = [md, frames, audio];
  lang.onchange = () => md.refresh();
  interval.oninput = () => frames.refresh();
  audioInfo();
  md.set(true);
  go.onclick = () => {
    const tasks = [["md", md], ["frames", frames], ["audio", audio]].filter(([, b]) => b.on).map(([k]) => k);
    submit(go, () => api.submit_home(box.items.map((i) => i.path), { tasks, language: lang.value, cpu: cpu.input.checked, interval: interval.value, frame_format: fmtSeg.value, audio_format: audioSeg.value }, folder.value), () => box.clear());
  };
  const el = h("div", { class: "page stack" }, head(def), box,
    h("div", { class: "stack tight" }, h("div", { class: "sect" }, t("O que fazer"), h("span", null, t("Escolha uma ou mais; rodam em fila e cada uma salva numa subpasta."))), ...blocks),
    folder, runbar(go, t("Roda localmente. Nada é enviado para a internet.")));
  return { el, box };
}

function buildCompress() {
  const def = DEF("compress");
  const folder = folderRow("");
  const box = fileBox({ kind: "video", hint: t("Vídeos para reduzir de tamanho"), folders: true, onChange: (items) => { items.length && api.default_folder("Fita - Resultados", items[0].path).then(folder.suggest); est.hidden = true; estBtn.disabled = items.length !== 1; } });
  const codec = select(CFG.compress.codecs, CFG.compress.codec);
  const lvlLabel = h("span", { style: "min-width:150px;text-align:right;color:var(--accent-2);font-weight:600" });
  const lvl = h("input", { type: "range", min: 1, max: 5, step: 1, value: 1 });
  const levelHint = h("div", { class: "hint" });
  const target = h("input", { type: "number", min: 1, step: 1, value: 100 });
  const sizeMode = seg([["level", t("Nível de qualidade")], ["size", t("Tamanho final")]], "level", (v) => { levelField.classList.toggle("hidden", v !== "level"); sizeField.classList.toggle("hidden", v !== "size"); est.hidden = true; });
  const levelField = h("div", { class: "field" }, h("div", { class: "lbl" }, t("Nível")), levelHint, h("div", { class: "ctl" }, lvl, lvlLabel));
  const sizeField = field(t("Tamanho máximo do arquivo"), t("Fica no alvo ou abaixo. Vídeos curtos ou leves podem sair bem menores."), target, h("span", { style: "color:var(--muted)" }, "MB"));
  sizeField.classList.add("hidden");
  const upd = () => { const L = CFG.compress.levels[lvl.value - 1]; lvlLabel.textContent = L[0]; levelHint.textContent = L[1]; };
  lvl.oninput = upd; upd();
  const measure = toggle(null, true);
  const est = h("div", { class: "estimate", hidden: true });
  const estBtn = h("button", { class: "btn", type: "button", disabled: true }, t("Estimar resultado"));
  let estimating = false;
  estBtn.onclick = async () => {
    if (estimating) { api.estimate_cancel(); return; }
    estimating = true; estBtn.textContent = t("Cancelar estimativa"); est.hidden = false; est.textContent = t("Estimando com trechos curtos do vídeo…");
    try {
      const r = await api.estimate(box.items[0].path, compression());
      est.textContent = r.error ? r.error : r.text;
    } catch (e) { est.textContent = String(e.message || e); }
    estimating = false; estBtn.textContent = t("Estimar resultado");
  };
  const compression = () => ({ codec: codec.value, level: +lvl.value, target_mb: sizeMode.value === "size" ? +target.value : null, measure: measure.input.checked });
  const go = primary(t("Comprimir"), "compress");
  go.onclick = () => submit(go, () => api.submit_compress(box.items.map((i) => i.path), compression(), folder.value), () => box.clear());
  const el = h("div", { class: "page stack" }, head(def), box,
    card(field(t("Formato de saída"), t("AV1 gera o menor arquivo; H.265 e H.264 usam a placa NVIDIA e são bem mais rápidos."), codec),
      field(t("Como definir o tamanho"), null, sizeMode), levelField, sizeField,
      field(t("Medir a perda de qualidade"), t("Compara com o original (VMAF) ao terminar. Leva mais tempo."), measure)),
    h("div", null, estBtn, est), folder, runbar(go, t("Resolução, quadros por segundo e áudio são preservados.")));
  return { el, box };
}

function buildConvert() {
  const def = DEF("convert");
  const folder = folderRow("");
  const box = fileBox({ kind: "convert", hint: t("Vídeo ou imagem (PNG, JPG, WebP, AVIF, HEIC, GIF…)"), folders: true,
    onChange: (items) => { items.length && api.default_folder("Fita - Resultados", items[0].path).then(folder.suggest); loadTargets(); } });
  const target = select([["mp4", "MP4"]], "mp4");
  const fmtHint = h("div", { class: "hint" });
  const fmtCard = card(h("div", { class: "field" }, h("div", { class: "lbl" }, t("Converter para")), fmtHint, h("div", { class: "ctl" }, target)));
  const go = primary(t("Converter"), "convert");
  async function loadTargets() {
    const kinds = box.items.map((i) => i.kind);
    const imagesOnly = kinds.length > 0 && kinds.every((k) => k === "image");
    fmtHint.textContent = imagesOnly ? t("Imagens em qualidade alta; a transparência é mantida onde o formato aceita (JPG fica com fundo branco).")
      : kinds.includes("image") ? t("Converta imagens separadas de vídeos e áudios.") : t("Para extrair o áudio de um vídeo, use a página Início.");
    const opts = await api.convert_targets(kinds);
    const old = target.value;
    target.replaceChildren(...opts.map(([v, l]) => h("option", { value: v }, l)));
    target.value = opts.some((o) => o[0] === old) ? old : opts[0][0];
  }
  go.onclick = () => submit(go, () => api.submit_convert(box.items.map((i) => i.path), "format", { target: target.value }, folder.value), () => box.clear());
  const el = h("div", { class: "page stack" }, head(def), box, fmtCard, folder, runbar(go, t("Nada é regravado por cima: se o nome já existir, o Fita cria (2), (3)…")));
  loadTargets();
  return { el, box };
}

function buildImages() {
  const def = DEF("images");
  const folder = folderRow("");
  const box = fileBox({ kind: "image", hint: t("JPG, PNG, WebP, AVIF, HEIC, GIF, TIFF…"), folders: true, onChange: (items) => items.length && api.default_folder("Fita - Resultados", items[0].path).then(folder.suggest) });
  const out = select(CFG.images.outputs, "keep");
  const quality = seg(CFG.images.qualities, "balanced");
  const width = select(CFG.images.widths, "0");
  const colors = toggle(null, false);
  const go = primary(t("Comprimir imagens"), "image");
  go.onclick = () => submit(go, () => api.submit_images(box.items.map((i) => i.path), { output: out.value, quality: quality.value, max_width: +width.value, png_colors: colors.input.checked }, folder.value), () => box.clear());
  const el = h("div", { class: "page stack" }, head(def), box,
    card(field(t("Formato de saída"), t("Manter o formato nunca piora a imagem; WebP e AVIF costumam ficar bem menores."), out), field(t("Qualidade"), null, quality),
      field(t("Largura máxima"), t("Só reduz, nunca amplia."), width),
      field(t("PNG com menos cores"), t("Reduz PNGs grandes sem diferença visível na maioria das imagens."), colors)),
    folder, runbar(go, t("A imagem nunca fica maior que a original.")));
  return { el, box };
}

function buildMetadata() {
  const def = DEF("metadata");
  const folder = folderRow("");
  const view = h("div", { class: "card hidden", style: "padding:6px 10px" });
  const box = fileBox({ kind: "any", hint: t("Fotos, vídeos, áudios e PDFs"), folders: true,
    selectable: async (it) => {
      view.classList.remove("hidden"); view.replaceChildren(h("div", { class: "empty", style: "padding:20px" }, t("Lendo…")));
      try {
        const rows = await api.read_metadata(it.path);
        if (rows.error) { view.replaceChildren(h("div", { class: "empty", style: "padding:20px" }, rows.error)); return; }
        const personal = rows.rows.filter((r) => r[3]).length;
        view.replaceChildren(h("div", { style: "padding:10px 10px 6px;display:flex;gap:8px;align-items:center" }, h("b", null, it.name), h("span", { class: "chip " + (personal ? "warn" : "accent") }, personal ? t("{n} campos pessoais", { n: personal }) : t("Sem dados pessoais"))),
          h("div", { class: "mscroll" }, h("table", { class: "mtable selectable" }, rows.rows.map((r) => h("tr", { class: r[3] ? "personal" : "" }, h("td", null, r[0] + " · " + r[1]), h("td", null, r[2]))))));
      } catch (e) { view.replaceChildren(h("div", { class: "empty" }, String(e.message || e))); }
    },
    onChange: (items) => { items.length && api.default_folder("Fita - Resultados", items[0].path).then(folder.suggest); if (!items.length) view.classList.add("hidden"); } });
  const keep = toggle(null, true);
  const go = primary(t("Limpar metadados"), "tag");
  go.onclick = () => submit(go, () => api.submit_metadata(box.items.map((i) => i.path), { keep_orientation: keep.input.checked }, folder.value), () => box.clear());
  const el = h("div", { class: "page stack" }, head(def), box, view,
    card(field(t("Manter orientação e perfil de cor"), t("A foto continua girada do jeito certo e com as cores corretas."), keep)),
    folder, runbar(go, t("Cria cópias limpas. Os originais não são alterados.")));
  return { el, box };
}

// ---- activity
const KIND_LABEL = () => ({ download: t("Baixar"), transcribe: t("Transcrição"), compress: t("Comprimir vídeo"), convert: t("Converter"), images: t("Imagens"), metadata: t("Metadados"), component: t("Componentes") });
const KIND_ICON2 = { download: "download", transcribe: "audio", compress: "compress", convert: "convert", images: "image", metadata: "tag", component: "package" };
function buildActivity() {
  const def = { label: () => t("Atividade"), sub: () => t("Tudo o que está na fila, em andamento e pronto") };
  let tab = "run";
  const grid = h("div", { class: "grid" });
  const empty = h("div", { class: "card empty hidden" }, svg("activity"), h("b", null, ""), h("div", null, ""));
  const mk = (id, label) => { const n = h("span", { class: "n" }, "0"); const b = h("button", { class: "tab", type: "button", onclick: () => { tab = id; draw(); } }, label, n); b.n = n; return b; };
  const tabRun = mk("run", t("Fazendo")), tabQ = mk("queue", t("Na fila")), tabDone = mk("done", t("Prontos"));
  const clear = h("button", { class: "btn sm ghost", type: "button", onclick: () => api.clear_finished().then(refresh) }, t("Limpar prontos"));
  const stop = h("button", { class: "btn sm danger", type: "button", onclick: () => api.cancel_all().then(refresh) }, t("Cancelar tudo"));
  const cards = new Map();
  function group(it) { return it.status === "running" ? "run" : it.status === "queued" ? "queue" : "done"; }
  function cardFor(it) {
    let c = cards.get(it.id);
    if (!c) {
      c = { el: h("div", { class: "card acard" }) };
      c.ttl = h("div", { class: "ttl", title: "" }); c.chip = h("span", { class: "chip" }); c.det = h("div", { class: "det selectable" });
      c.bar = h("div", { class: "bar" }, h("i")); c.acts = h("div", { class: "acts" });
      c.kico = h("div", { class: "kico" });
      c.el.append(h("div", { class: "top" }, c.kico, c.ttl, c.chip), c.det, c.bar, c.acts);
      cards.set(it.id, c);
    }
    c.el.classList.toggle("running", it.status === "running");
    if (c.kind !== it.kind) { c.kico.replaceChildren(svg(KIND_ICON2[it.kind] || "file")); c.kind = it.kind; }
    c.ttl.textContent = it.title; c.ttl.title = it.title;
    const labels = { queued: t("Na fila"), running: t("Fazendo"), done: t("Pronto"), error: t("Erro"), cancelled: t("Cancelado") };
    c.chip.textContent = labels[it.status]; c.chip.className = "chip " + (it.status === "done" ? "accent" : it.status === "error" ? "err" : it.status === "cancelled" ? "warn" : "");
    c.det.textContent = it.message || it.detail || "";
    c.bar.classList.toggle("hidden", it.status !== "running" && it.status !== "queued");
    c.bar.classList.toggle("ind", it.status === "running" && it.progress == null || it.status === "queued");
    c.bar.firstChild.style.width = it.status === "running" && it.progress != null ? Math.round(it.progress * 100) + "%" : "0";
    const sig = it.status + (it.outputs || []).length;
    if (c.sig !== sig) {
      c.sig = sig;
      c.acts.replaceChildren(...[
        it.status === "running" || it.status === "queued" ? h("button", { class: "btn sm", type: "button", onclick: () => api.cancel(it.id).then(refresh) }, t("Cancelar")) : null,
        it.outputs && it.outputs.length ? h("button", { class: "btn sm", type: "button", onclick: () => api.reveal(it.outputs[0]) }, svg("folder"), t("Mostrar")) : null].filter(Boolean));
    }
    return c.el;
  }
  function draw() {
    const items = STATE.items.slice().reverse();
    const counts = { run: 0, queue: 0, done: 0 };
    items.forEach((i) => counts[group(i)]++);
    tabRun.n.textContent = counts.run; tabQ.n.textContent = counts.queue; tabDone.n.textContent = counts.done;
    [[tabRun, "run"], [tabQ, "queue"], [tabDone, "done"]].forEach(([b, k]) => b.classList.toggle("on", tab === k));
    const shown = items.filter((i) => group(i) === tab);
    const alive = new Set(items.map((i) => i.id));
    for (const id of [...cards.keys()]) if (!alive.has(id)) cards.delete(id);
    grid.replaceChildren(...shown.map(cardFor));
    empty.classList.toggle("hidden", shown.length > 0);
    grid.classList.toggle("hidden", shown.length === 0);
    const msgs = { run: [t("Nada em andamento"), t("Comece por qualquer ferramenta no menu.")], queue: [t("A fila está vazia"), t("Os trabalhos seguintes aparecem aqui.")], done: [t("Nada pronto ainda"), t("Os resultados ficam aqui até você limpar.")] };
    empty.children[1].textContent = msgs[tab][0]; empty.children[2].textContent = msgs[tab][1];
    clear.classList.toggle("hidden", counts.done === 0); stop.classList.toggle("hidden", counts.run + counts.queue === 0);
  }
  const el = h("div", { class: "page stack" }, head(def, [stop, clear]), h("div", null, h("div", { class: "tabs" }, tabRun, tabQ, tabDone)), grid, empty);
  return { el, draw };
}

// ---- components page
function compIcon(id) { return { ffmpeg: "video", ytdlp: "download", exiftool: "tag", transcription: "audio", gpu: "activity", deno: "package" }[id] || "package"; }
function buildComponents() {
  const def = { label: () => t("Componentes"), sub: () => t("O que o Fita usa por baixo dos panos. Instale, atualize ou remova.") };
  const list = h("div", { class: "card" });
  const optList = h("div", { class: "card" });
  const wrap = h("div", { class: "page stack" }, head(def, h("button", { class: "btn", type: "button", onclick: () => load() }, svg("refresh"), t("Verificar de novo"))),
    h("div", { class: "section-t", style: "margin-top:0" }, t("Obrigatórios")), list, h("div", { class: "section-t" }, t("Opcionais")), optList);
  let rows = [];
  async function load() {
    try { rows = await api.components(true); } catch (e) { return; }
    draw();
    try { rows = await api.components(); } catch (e) { return; }
    draw();
  }
  function jobFor(id) { return STATE.items.find((i) => i.comp === id && (i.status === "running" || i.status === "queued")); }
  function row(c) {
    const job = jobFor(c.id);
    const chips = [];
    chips.push(h("span", { class: "chip" }, c.required ? t("Obrigatório") : t("Opcional")));
    if (c.installed) chips.push(h("span", { class: "chip accent" }, c.where === "system" ? t("Encontrado no PC") : t("Instalado")));
    else if (!c.available) chips.push(h("span", { class: "chip warn" }, t("Indisponível")));
    else chips.push(h("span", { class: "chip warn" }, t("Não instalado")));
    const bits = [c.why];
    if (c.installed && c.version) bits.push(t("versão {v}", { v: c.version }));
    if (c.installed && c.disk) bits.push(fmtSize(c.disk) + " " + t("em disco"));
    if (!c.installed && c.available) bits.push(t("download de {s}", { s: fmtSize(c.size) }));
    if (c.note) bits.push(c.note);
    const acts = h("div", { class: "acts" });
    if (job) acts.append(h("button", { class: "btn sm", type: "button", onclick: () => api.cancel(job.id).then(refresh) }, t("Cancelar")));
    else {
      if (!c.installed && c.available) acts.append(h("button", { class: "btn sm primary", type: "button", onclick: () => doInstall([c.id]) }, t("Instalar")));
      if (c.installed && c.where === "local" && ["ffmpeg", "ytdlp", "exiftool", "deno"].includes(c.id)) acts.append(h("button", { class: "btn sm", type: "button", onclick: () => doInstall([c.id], true) }, svg("refresh"), t("Atualizar")));
      if (c.installed && c.where === "local") acts.append(h("button", { class: "btn sm danger", type: "button", onclick: () => doRemove(c) }, svg("trash"), t("Remover")));
    }
    const extra = [];
    if (c.id === "ffmpeg" && c.system && c.where !== "local") {
      extra.push(h("div", { class: "d", style: "margin-top:6px" }, c.system.usable ? t("FFmpeg do PC: {v}", { v: c.system.version }) : t("O FFmpeg do PC ({v}) não tem: {m}. O Fita usa o próprio.", { v: c.system.version, m: c.system.missing.join(", ") })));
      if (c.system.usable) extra.push(h("div", { style: "margin-top:8px" }, toggle(t("Usar o FFmpeg do PC em vez de baixar"), c.system.chosen, async (on) => { await api.set_use_system_ffmpeg(on); load(); })));
    }
    return h("div", { class: "comp" }, h("div", { class: "kico" }, svg(compIcon(c.id))),
      h("div", { style: "min-width:0" }, h("div", { class: "t" }, c.title, chips), h("div", { class: "d" }, bits.join(" · ")), extra,
        job ? h("div", { class: "bar" + (job.progress == null ? " ind" : "") }, h("i", { style: "width:" + Math.round((job.progress || 0) * 100) + "%" })) : null,
        job ? h("div", { class: "d" }, job.message || "") : null),
      acts);
  }
  function draw() {
    list.replaceChildren(...rows.filter((c) => c.required).map(row));
    optList.replaceChildren(...rows.filter((c) => !c.required).map(row));
  }
  async function doInstall(ids, update) {
    const r = await api.component_install(ids, !!update);
    if (r && r.error) toast(r.error, "err"); else { toast(t("Instalando… acompanhe em Atividade."), "ok"); refresh(); }
  }
  async function doRemove(c) {
    if (!(await confirmBox(t("Remover {title}?", { title: c.title }), t("Os arquivos vão para a Lixeira do Windows; dá para restaurar de lá. Você pode reinstalar quando quiser."), t("Remover")))) return;
    const r = await api.component_remove(c.id);
    if (r && r.error) toast(r.error, "err"); else toast(t("Movido para a Lixeira."), "ok");
    load();
  }
  return { el: wrap, show: load, draw };
}

function confirmBox(title, text, okLabel) {
  return new Promise((resolve) => {
    const done = (v) => { ov.remove(); resolve(v); };
    const ov = h("div", { class: "overlay", onclick: (e) => e.target === ov && done(false) },
      h("div", { class: "modal", style: "width:min(440px,100%)" }, h("h2", null, title), h("p", { class: "lead" }, text),
        h("div", { class: "foot", style: "justify-content:flex-end" }, h("button", { class: "btn ghost", type: "button", onclick: () => done(false) }, t("Cancelar")), h("button", { class: "btn danger", type: "button", onclick: () => done(true) }, okLabel))));
    $("#layer").append(ov);
  });
}

// ------------------------------------------------------------------ setup assistant (also used when a tool needs a component)
async function openSetup({ ids, retry, required } = {}) {
  let rows;
  try { rows = await api.components(true); } catch (e) { return; }
  const first = !ids;
  const show = rows.filter((c) => (ids ? ids.includes(c.id) : true));
  const picks = new Map();
  const sysRow = rows.find((c) => c.id === "ffmpeg");
  let useSystem = !!(sysRow && sysRow.system && sysRow.system.usable && !sysRow.installed);
  const list = h("div");
  const total = h("span", { class: "note" });
  const go = h("button", { class: "btn primary", type: "button" }, t("Instalar o necessário"));
  const skip = h("button", { class: "btn ghost", type: "button" }, first ? t("Pular por agora") : t("Cancelar"));
  const ov = h("div", { class: "overlay" });
  const modal = h("div", { class: "modal" });
  ov.append(modal);
  const lead = first ? t("Vou olhar o que o seu PC já tem e baixar só o que falta, das fontes oficiais. Tudo fica na pasta do Fita.") : t("Para fazer isso o Fita precisa baixar alguns componentes, das fontes oficiais. É feito uma vez só.");
  const rowsEl = new Map();
  show.forEach((c) => {
    const have = c.installed || (c.id === "ffmpeg" && useSystem);
    const canPick = !have && c.available;
    picks.set(c.id, canPick && (c.required || !!ids));
    const input = h("input", { type: "checkbox" });
    input.checked = picks.get(c.id);
    input.disabled = !canPick || (c.required && !!first);
    input.onchange = () => { picks.set(c.id, input.checked); recalc(); };
    const chips = [h("span", { class: "chip" }, c.required ? t("Obrigatório") : t("Opcional"))];
    let note = c.why;
    if (have) chips.push(h("span", { class: "chip accent" }, c.id === "ffmpeg" && useSystem && !c.installed ? t("Encontrado no PC") : c.where === "system" ? t("Encontrado no PC") : t("Já instalado")));
    if (!c.available) { chips.push(h("span", { class: "chip warn" }, t("Indisponível"))); note = c.note; }
    const sub = [h("div", { class: "d" }, note)];
    if (c.id === "ffmpeg" && c.system && !c.installed) {
      if (c.system.usable) sub.push(h("div", { style: "margin-top:8px" }, toggle(t("Usar o FFmpeg do PC ({v}) em vez de baixar", { v: c.system.version }), useSystem, (on) => { useSystem = on; recheck(); })));
      else sub.push(h("div", { class: "d" }, t("O FFmpeg do PC não tem: {m}. O Fita baixa o próprio.", { m: c.system.missing.join(", ") })));
    }
    const bar = h("div", { class: "bar hidden" }, h("i"));
    const state = h("div", { class: "d" });
    const row = h("div", { class: "pickrow" }, h("label", { class: "check" }, input, h("span", { class: "box" })), h("div", { style: "min-width:0" }, h("div", { class: "t" }, c.title, chips), sub, bar, state),
      h("div", { class: "sz" }, have || !c.available ? "" : fmtSize(c.size)));
    rowsEl.set(c.id, { input, bar, state, row, c });
    list.append(row);
  });
  function recheck() {
    show.forEach((c) => {
      if (c.id !== "ffmpeg") return;
      const r = rowsEl.get(c.id);
      const canPick = !useSystem && c.available && !c.installed;
      r.input.disabled = !canPick || (c.required && first);
      r.input.checked = picks.set(c.id, canPick).get(c.id);
      r.row.lastChild.textContent = useSystem || c.installed ? "" : fmtSize(c.size);
    });
    recalc();
  }
  function recalc() {
    const chosen = show.filter((c) => picks.get(c.id));
    const size = chosen.reduce((s, c) => s + c.size, 0);
    total.textContent = chosen.length ? t("Download total: {s}", { s: fmtSize(size) }) : t("Nada para baixar.");
    go.textContent = chosen.length ? t("Instalar selecionados") : t("Continuar");
  }
  const close = (finished) => { ov.remove(); if (first) api.setup_done(); if (finished && retry) retry(); };
  skip.onclick = () => close(false);
  go.onclick = async () => {
    const chosen = show.filter((c) => picks.get(c.id)).map((c) => c.id);
    await api.setup_apply(chosen, useSystem);
    if (!chosen.length) { close(true); return; }
    go.disabled = true; skip.classList.add("hidden");
    go.textContent = t("Instalando…");
    const poll = async () => {
      await refresh();
      let pending = 0, failed = null;
      for (const id of chosen) {
        const r = rowsEl.get(id);
        const jobs = STATE.items.filter((i) => i.comp === id);
        const job = jobs[jobs.length - 1];
        r.bar.classList.remove("hidden");
        if (!job) continue;
        r.bar.classList.toggle("ind", job.status === "running" && job.progress == null);
        r.bar.firstChild.style.width = Math.round((job.progress || (job.status === "done" ? 1 : 0)) * 100) + "%";
        r.state.textContent = job.status === "done" ? t("Pronto") : job.status === "error" ? job.message : job.status === "cancelled" ? t("Cancelado") : (job.message || t("Na fila"));
        if (job.status === "queued" || job.status === "running") pending++;
        if (job.status === "error" || job.status === "cancelled") failed = job;
      }
      if (pending) { setTimeout(poll, 400); return; }
      if (failed) { go.disabled = false; go.textContent = t("Tentar de novo"); skip.classList.remove("hidden"); skip.textContent = t("Fechar"); return; }
      go.disabled = false; go.textContent = first ? t("Começar a usar") : t("Continuar");
      go.onclick = () => close(true);
    };
    poll();
  };
  modal.append(h("h2", null, first ? t("Bem-vindo ao Fita") : t("Faltam componentes")), h("p", { class: "lead" }, lead), list, h("div", { class: "foot" }, total, h("div", { style: "display:flex;gap:8px" }, skip, go)));
  $("#layer").append(ov);
  recalc();
}

// ------------------------------------------------------------------ shell
function buildSide() {
  const side = $("#side");
  side.replaceChildren();
  side.append(h("div", { class: "brand" }, h("img", { src: "logo.png", alt: "" }), h("div", null, h("b", null, "Fita"), h("span", null, t("mídia no seu PC")))));
  side.append(h("div", { class: "nav-label" }, t("Ferramentas")));
  for (const d of PAGE_DEFS) side.append(navBtn(d.id, d.icon, d.label()));
  side.append(h("div", { class: "nav-label", style: "margin-top:8px" }, t("Acompanhar")));
  const act = navBtn("activity", "activity", t("Atividade"));
  act.append(h("span", { class: "badge hidden", id: "actbadge" }, "0"));
  side.append(act, h("div", { class: "spacer" }));
  const gpu = h("div", { class: "pill", id: "gpupill" }, h("span", { class: "dot" }), h("span", { class: "txt", id: "gputxt" }, ""));
  const run = h("div", { class: "pill run hidden", id: "runpill" }, h("span", { class: "dot" }), h("span", { class: "txt", id: "runtxt" }, ""));
  const langs = CFG.languages_ui;
  const curr = langs.find((l) => l.code === CFG.language) || langs[0];
  const lang = h("button", { class: "btn-foot", type: "button", id: "langbtn", onclick: (e) => { e.stopPropagation(); langMenu(); } }, flagImgs(curr.flags), h("span", null, curr.code.toUpperCase()));
  const comps = h("button", { class: "btn-foot", type: "button", id: "compbtn", onclick: () => go("components") }, svg("package"), h("span", null, t("Componentes")), h("span", { class: "warn-dot hidden", id: "compwarn" }));
  const upd = h("div", { class: "pill upd hidden", id: "updpill" }, h("button", { class: "upd-main", type: "button", onclick: () => api.open_update() }, svg("download"), h("span", { class: "txt", id: "updtxt" }, "")),
    h("button", { class: "upd-x", type: "button", title: t("Dispensar"), "aria-label": t("Dispensar"), onclick: () => { api.update_dismiss(); $("#updpill").classList.add("hidden"); } }, "×"));
  side.append(h("div", { class: "side-foot" }, upd, run, gpu, h("div", { class: "foot-row" }, lang, comps)));
}
function navBtn(id, ic, label) {
  return h("button", { class: "nav", type: "button", "data-id": id, onclick: () => go(id) }, svg(ic), h("span", null, label));
}
function langMenu() {
  const old = $(".menu");
  if (old) { old.remove(); return; }
  const m = h("div", { class: "menu" }, CFG.languages_ui.map((l) => h("button", { class: l.code === CFG.language ? "on" : "", type: "button", onclick: async () => {
    if (l.code === CFG.language) return m.remove();
    const r = await api.set_language(l.code);
    if (r && r.busy) { toast(t("Termine ou cancele as tarefas antes de trocar o idioma."), "err"); m.remove(); }
  } }, flagImgs(l.flags), h("span", null, l.name), h("small", null, l.code.toUpperCase()))));
  $("#side").append(m);
  setTimeout(() => document.addEventListener("click", function once() { m.remove(); document.removeEventListener("click", once); }), 0);
}
function go(id) {
  if (!pages[id]) return;
  current = id;
  const main = $("#main");
  main.replaceChildren(pages[id].el);
  main.scrollTop = 0;
  document.querySelectorAll(".nav").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
  if (pages[id].show) pages[id].show();
  if (id === "activity") pages.activity.draw();
}
async function refresh() {
  let s;
  try { s = await api.state(); } catch (e) { return; }
  STATE = s;
  const live = s.items.filter((i) => i.status === "running" || i.status === "queued");
  const running = s.items.filter((i) => i.status === "running");
  const badge = $("#actbadge");
  if (badge) { badge.textContent = live.length; badge.classList.toggle("hidden", !live.length); }
  const pill = $("#runpill");
  if (pill) { pill.classList.toggle("hidden", !running.length); $("#runtxt").textContent = running.length ? (running[0].title + (running.length > 1 ? " +" + (running.length - 1) : "")) : ""; }
  const g = $("#gpupill");
  if (g) { g.classList.toggle("on", s.gpu); $("#gputxt").textContent = s.gpu ? t("GPU NVIDIA pronta") : (s.nvidia ? t("GPU: instale a aceleração") : t("Sem GPU NVIDIA · usando CPU")); }
  const up = $("#updpill");
  if (up) { up.classList.toggle("hidden", !s.update); if (s.update) $("#updtxt").textContent = t("Nova versão {version}", { version: s.update.version }); }
  const warn = $("#compwarn");
  if (warn) warn.classList.toggle("hidden", !s.missing_required);
  if (current === "activity") pages.activity.draw();
  if (current === "components") pages.components.draw();
}

// ------------------------------------------------------------------ boot
function wireDrop() {
  let depth = 0;
  const target = () => { const p = pages[current]; return p && p.box ? p.box : null; };
  document.addEventListener("dragenter", (e) => { e.preventDefault(); depth++; const b = target(); if (b) b.drop.classList.add("over"); });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) { const b = target(); if (b) b.drop.classList.remove("over"); } });
  document.addEventListener("drop", (e) => {
    e.preventDefault(); depth = 0;
    const b = target(); if (b) b.drop.classList.remove("over");
    if (current === "download") {
      const text = e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain");
      if (text) pages.download.dropText(text);
    }
  });
  window.fita = {
    files: (paths) => { const b = target(); if (b) b.add(paths); else if (pages.download && current !== "download") { go("home"); pages.home.box.add(paths); } },
  };
}

async function boot() {
  CFG = await api.config();
  TR = CFG.translations || {};
  document.documentElement.lang = CFG.language === "pt" ? "pt-BR" : CFG.language;
  document.title = "Fita";
  buildSide();
  pages.download = buildDownload();
  pages.home = buildHome();
  pages.compress = buildCompress();
  pages.convert = buildConvert();
  pages.images = buildImages();
  pages.metadata = buildMetadata();
  pages.activity = buildActivity();
  pages.components = buildComponents();
  wireDrop();
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && /^[1-8]$/.test(e.key)) { const order = [...PAGE_DEFS.map((d) => d.id), "activity"]; go(order[+e.key - 1]); e.preventDefault(); }
  });
  go(CFG.start_page || "download");
  await refresh();
  setInterval(refresh, 500);
  if (CFG.first_run) openSetup();
  else if (CFG.missing_required) toast(t("Faltam componentes obrigatórios. Abra Componentes para instalar."), "err");
  if (CFG.open_files && CFG.open_files.length) window.fita.files(CFG.open_files);
}
if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener("pywebviewready", boot);
