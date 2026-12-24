/* Mock of the Python API, to preview and screenshot the UI in a plain browser: file:///.../app/web/index.html
   (Playwright addInitScript: set window.__LANG ("pt"|"en"|"es") and window.__TR (the locale table) first). */
(function () {
  const q = new URLSearchParams(location.search);
  const lang = q.get("lang") || "pt";
  window.__TR = window["__TR_" + lang] || {};
  window.__PAGE = q.get("page") || "download";
  window.__FIRST = q.has("first");
  window.__EMPTY = q.has("empty");
  const items = window.__ITEMS || [
    { id: 1, kind: "download", title: "Como editar vídeos no celular [dQw4w9WgXcQ].mp4", detail: "youtube.com", status: "running", progress: 0.62, message: "Baixando 62% · 8,4 MB/s", outputs: [] },
    { id: 2, kind: "compress", title: "Aula 2 - roteiro.mp4", detail: "H.265 · GPU", status: "running", progress: 0.31, message: "", outputs: [] },
    { id: 3, kind: "download", title: "instagram.com/p/C8x…/", detail: "", status: "queued", progress: null, message: "", outputs: [] },
    { id: 4, kind: "transcribe", title: "entrevista.mp3", detail: "", status: "done", progress: 1, message: "Transcrição pronta · 42 min", outputs: ["C:\\Videos\\Fita\\entrevista.md"] },
    { id: 5, kind: "convert", title: "clipe.mkv", detail: "", status: "error", progress: null, message: "O arquivo não tem faixa de áudio.", outputs: [] },
  ];
  const comps = [
    { id: "ffmpeg", title: "FFmpeg + FFprobe", why: "converter, comprimir, extrair áudio e quadros", size: 105e6, required: true, installed: true, where: "local", version: "7.1", disk: 196e6, available: true, note: "" },
    { id: "ytdlp", title: "yt-dlp", why: "baixar vídeos e fotos por link", size: 20e6, required: true, installed: true, where: "local", version: "2026.12.06", disk: 23e6, available: true, note: "" },
    { id: "exiftool", title: "ExifTool", why: "ler e limpar metadados", size: 12e6, required: true, installed: false, where: "", version: "", disk: 0, available: true, note: "" },
    { id: "transcription", title: "Transcrição (Whisper large-v3-turbo)", why: "transcrever vídeo e áudio offline", size: 1.7e9, required: false, installed: false, where: "", version: "", disk: 0, available: true, note: "" },
    { id: "gpu", title: "Aceleração NVIDIA (cuBLAS e cuDNN)", why: "transcrever várias vezes mais rápido na placa NVIDIA", size: 1.25e9, required: false, installed: true, where: "local", version: "12.9", disk: 1.4e9, available: true, note: "" },
    { id: "deno", title: "Deno (JavaScript para o YouTube)", why: "o YouTube exige um motor JavaScript para liberar os vídeos", size: 45e6, required: false, installed: true, where: "system", version: "Node 24", disk: 0, available: true, note: "Encontrado no PC; não precisa baixar." },
  ];
  const T = (x) => (window.__TR && window.__TR[x]) || x;
  const info = (p) => ({ path: p, name: p.split("\\").pop(), size: 48e6, kind: /\.(mp3|wav)$/.test(p) ? "audio" : /\.(jpg|png)$/.test(p) ? "image" : "video", meta: "1920×1080 · 12:34" });
  const api = {
    config: async () => ({
      version: "1.2.0", language: lang, first_run: !!window.__FIRST, missing_required: false, start_page: window.__PAGE || "download", translations: window.__TR || {}, open_files: [],
      languages_ui: [{ code: "en", name: "English", flags: ["us"] }, { code: "pt", name: "Português", flags: ["br", "pt"] }, { code: "es", name: "Español", flags: ["es"] }],
      languages: [["auto", T("Detectar")], ["pt", T("Português")], ["en", T("Inglês")], ["es", T("Espanhol")]],
      download: { folder: "C:\\Videos\\Fita", modes: [["auto", T("Vídeo + áudio")], ["audio", T("Só áudio")], ["mute", T("Só vídeo (sem som)")]],
        qualities: [["best", T("Melhor disponível")], ["1080", "1080p"], ["720", "720p"]], audio_formats: [["mp3", "MP3 320 kbps"], ["m4a", "M4A (AAC)"]] },
      compress: { codec: "hevc_nvenc", codecs: [["av1", T("AV1 · menor arquivo (CPU)")], ["hevc_nvenc", T("H.265 · rápido (GPU NVIDIA)")], ["h264_nvenc", T("H.264 · máxima compatibilidade (GPU)")]],
        levels: [[T("Mínima perda"), T("Visualmente idêntico ao original")], [T("Leve"), T("Diferença imperceptível na maioria das cenas")], [T("Equilibrada"), T("Perda pequena em detalhes finos")], [T("Forte"), T("Perda visível em cenas com muito movimento")], [T("Máxima"), T("Arquivo mínimo, perda clara de detalhes")]] },
      convert: { frame_formats: [["jpg", "JPG"], ["webp", "WebP"], ["avif", "AVIF"]] },
      images: { outputs: [["keep", T("Manter o formato")], ["jpg", "JPG"], ["webp", "WebP"], ["avif", "AVIF"], ["png", "PNG"]], qualities: [["high", T("Alta")], ["balanced", T("Equilibrada")], ["small", T("Pequena")]],
        widths: [["0", T("Tamanho original")], ["1920", T("Até 1920 px (Full HD)")]] },
    }),
    state: async () => ({ items: window.__ITEMS === undefined && window.__EMPTY ? [] : items, gpu: true, nvidia: true, missing_required: false }),
    components: async () => comps,
    file_info: async (paths) => paths.map(info),
    pick_files: async () => ["C:\\Videos\\Fita\\Aula 2 - roteiro.mp4", "C:\\Videos\\Fita\\entrevista.mp3"],
    pick_folder_files: async () => [], pick_folder: async () => "C:\\Videos\\Fita", reveal: async () => 1,
    default_folder: async (name) => "C:\\Videos\\" + T(name),
    convert_targets: async () => [["mp4", T("MP4 · abre em tudo")], ["mkv", "MKV"], ["gif", T("GIF animado")]],
    read_metadata: async () => ({ rows: [["EXIF", "Make", "Apple", true], ["EXIF", "Model", "iPhone 14", true], ["File", "ImageSize", "4032x3024", false], ["GPS", "GPSLatitude", "-23.55", true]] }),
    ig_status: async () => ({ logged: false }), ig_login: async () => true, ig_logout: async () => ({ logged: false }),
    yt_status: async () => ({ logged: q.has("yt") }), yt_login: async () => true, yt_logout: async () => ({ logged: false }),
    submit_download: async () => ({ count: 1 }), cancel: async () => 1, cancel_all: async () => 1, clear_finished: async () => 1,
    set_language: async () => ({}), setup_done: async () => 1, setup_apply: async () => 1, set_use_system_ffmpeg: async () => 1, component_install: async () => ({}), component_remove: async () => ({}),
    estimate: async () => ({ text: "~38 MB (−62%) · VMAF 96" }), estimate_cancel: async () => 1,
  };
  window.pywebview = { api };
})();
