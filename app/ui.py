"""Fita window: a WebView2 window (pywebview) showing app/web, with this module as its Python engine.

JavaScript calls the public methods of Api (window.pywebview.api.*). Work runs in a small job engine with two
lanes: "net" (downloads and component installs, a few at once) and "work" (everything heavy, one at a time).
"""
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import Condition, Event, Lock, Thread
import ctypes
import itertools
import json
import re
import os
import subprocess
import sys

import backend

backend.ensure_deps()  # app/lib (Pillow, pywebview, ...) must be importable before the imports below
import components
import converter
import downloader
import i18n
import images
import instagram
import instagram_full
import metadata
import updater
import youtube
from i18n import tr

VERSION = "1.2.7"
WEB = Path(__file__).with_name("web")
VIDEO_EXT, AUDIO_EXT = backend.VIDEO_EXTENSIONS, backend.AUDIO_EXTENSIONS
IMAGE_EXT = images.IMAGE_EXTENSIONS
FOLDER_NAMES = {"Fita - Resultados": tr("Fita - Resultados"), "Fita - Convertidos": tr("Fita - Convertidos"),
                "Fita - Imagens": tr("Fita - Imagens"), "Fita - Sem metadados": tr("Fita - Sem metadados")}
LANGUAGE_UI = [{"code": "en", "name": "English", "flags": ["us"]},
               {"code": "pt", "name": "Português", "flags": ["br", "pt"]},
               {"code": "es", "name": "Español", "flags": ["es"]}]


def downloads_folder():
    try:  # FOLDERID_Downloads
        guid = (ctypes.c_byte * 16).from_buffer_copy(bytes.fromhex("90e24d373f126545916439c4925e467b"))
        pointer = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(pointer)) == 0:
            return Path(pointer.value)
    except Exception:
        pass
    return Path.home() / "Downloads"


def human_speed(speed):
    return downloader.human_speed(speed)


# ---------------------------------------------------------------- job engine

YOUTUBE_ID = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{11})", re.IGNORECASE)


def link_key(url):
    """Same video, same key: youtu.be/ID, watch?v=ID and shorts/ID are one download."""
    match = YOUTUBE_ID.search(url)
    return "yt:" + match.group(1) if match else url.rstrip("/").lower()


class Engine:
    LANES = {"net": 3, "work": 1}

    def __init__(self):
        self.lock = Lock()
        self.wake = Condition(self.lock)
        self.units = []
        self.ids = itertools.count(1)
        self.closing = False
        for lane, count in self.LANES.items():
            for _ in range(count):
                Thread(target=self.worker, args=(lane,), daemon=True).start()

    def add(self, kind, title, run, *, lane="work", detail="", comp=None, batch=None, stop=None, folder=None, key=None):
        unit = {"id": next(self.ids), "kind": kind, "title": title, "detail": detail, "status": "queued", "key": key,
                "progress": None, "message": "", "outputs": [], "comp": comp, "lane": lane, "batch": batch,
                "run": run, "stop": stop or Event(), "folder": str(folder) if folder else ""}
        with self.wake:
            self.units.append(unit)
            self.wake.notify_all()
        return unit

    def worker(self, lane):
        while True:
            with self.wake:
                unit = None
                while unit is None and not self.closing:
                    unit = next((u for u in self.units if u["lane"] == lane and u["status"] == "queued"), None)
                    if unit is None:
                        self.wake.wait()
                if self.closing:
                    return
                group = [unit]
                if unit["batch"]:
                    group = [u for u in self.units if u["lane"] == lane and u["status"] == "queued"
                             and u["batch"] == unit["batch"]]
                for u in group:
                    u["status"] = "running"
            try:
                self.execute(group)
            except Exception as error:  # a bug here must never kill the lane: the queue would freeze (23/12/2026)
                for u in group:
                    if u["status"] == "running":
                        u["status"], u["message"] = "error", str(error) or error.__class__.__name__

    def execute(self, group):
        first = group[0]
        try:
            if len(group) > 1 or first["batch"]:
                first["run"](group)
            else:
                result = first["run"](first)
                if first["status"] == "running":
                    first["status"], first["message"] = "done", result or ""
        except backend.Cancelled:
            for u in group:
                if u["status"] == "running":
                    u["status"], u["message"] = "cancelled", tr("Cancelado.")
        except components.Cancelled:
            for u in group:
                if u["status"] == "running":
                    u["status"], u["message"] = "cancelled", tr("Cancelado.")
        except Exception as error:
            for u in group:
                if u["status"] == "running":
                    u["status"], u["message"] = "error", str(error) or error.__class__.__name__
        for u in group:
            if u["status"] == "running":
                u["status"] = "done"
            u["progress"] = 1.0 if u["status"] == "done" else u["progress"]

    def active_keys(self):
        with self.lock:
            return {u["key"] for u in self.units if u["key"] and u["status"] in ("queued", "running")}

    def snapshot(self):
        with self.lock:
            return [{k: u[k] for k in ("id", "kind", "title", "detail", "status", "progress", "message", "outputs", "comp")}
                    for u in self.units]

    def cancel(self, uid):
        with self.lock:
            for u in self.units:
                if u["id"] == uid:
                    if u["status"] == "queued":
                        u["status"], u["message"] = "cancelled", tr("Cancelado.")
                    elif u["status"] == "running":
                        u["stop"].set()

    def cancel_all(self):
        with self.lock:
            for u in self.units:
                if u["status"] == "queued":
                    u["status"], u["message"] = "cancelled", tr("Cancelado.")
                elif u["status"] == "running":
                    u["stop"].set()

    def clear_finished(self):
        with self.lock:
            self.units = [u for u in self.units if u["status"] in ("queued", "running")]

    def busy(self):
        with self.lock:
            return any(u["status"] in ("queued", "running") for u in self.units)

    def shutdown(self, wait=8.0):
        self.cancel_all()
        end = wait
        while end > 0 and any(u["status"] == "running" for u in self.units):
            Event().wait(0.2)
            end -= 0.2
        self.closing = True
        with self.wake:
            self.wake.notify_all()


# ---------------------------------------------------------------- api

def kind_of(path):
    suffix = path.suffix.lower()
    if suffix in VIDEO_EXT:
        return "video"
    if suffix in AUDIO_EXT:
        return "audio"
    if suffix in IMAGE_EXT:
        return "image"
    return "other"


def duration_text(seconds):
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


class Api:
    def __init__(self):
        self._engine = Engine()
        self._window = None
        self._estimate_stop = Event()
        self._open_files = [a for a in sys.argv[1:] if Path(a).exists()]
        self._update = None
        self._ig = None  # instagram_full.Session, set in main()
        self._yt = None  # youtube.Session, set in main()
        if i18n.load_settings().get("check_updates", True):
            Thread(target=self._check_update, daemon=True).start()

    def _check_update(self):
        found = updater.check(os.environ.get("FITA_FAKE_VERSION") or VERSION)
        if found and found["version"] != i18n.load_settings().get("update_dismissed"):
            self._update = found

    def update_dismiss(self):
        if self._update:
            i18n.save_setting("update_dismissed", self._update["version"])
        self._update = None

    def open_update(self):
        if self._update and self._update["url"].startswith(updater.PAGE_PREFIX):
            os.startfile(self._update["url"])

    # ---- setup / state
    def config(self):
        language = i18n.LANGUAGE
        table = {}
        if language != "pt":
            table = json.loads((Path(__file__).with_name("locales") / f"{language}.json").read_text(encoding="utf-8"))
        options = downloader.DownloadOptions()
        first = not i18n.load_settings().get("setup_done") and any(
            not components.installed(group) for group in components.GROUPS
            if group != "gpu" or components.nvidia_present())
        if not first:
            i18n.save_setting("setup_done", True)
        return {
            "version": VERSION, "language": language, "translations": table, "first_run": first,
            "missing_required": bool(components.missing(["base"])), "start_page": "home",
            "open_files": self._open_files, "languages_ui": LANGUAGE_UI,
            "languages": [["auto", tr("Detectar")], ["pt", tr("Português")], ["en", tr("Inglês")], ["es", tr("Espanhol")]],
            "download": {"folder": str(downloads_folder() / "Fita"),
                         "modes": list(downloader.MODES.items()), "qualities": list(downloader.QUALITIES.items()),
                         "audio_formats": list(downloader.AUDIO_FORMATS.items()), "defaults": options.__dict__},
            "compress": {"codec": "hevc_nvenc" if components.nvidia_present() else "av1",
                         "codecs": [[k, v[0]] for k, v in backend.CODECS.items()],
                         "levels": [list(backend.LEVELS[i]) for i in range(1, 6)]},
            "home": {"audio_formats": [[k, k.upper() if k != "opus" else "Opus", label]
                                       for k, (label, _) in converter.AUDIO_TARGETS.items()]},
            "convert": {"frame_formats": [["jpg", "JPG"], ["webp", "WebP"], ["avif", "AVIF"]]},
            "images": {"outputs": list(images.OUTPUTS.items()),
                       "qualities": [[k, v[0]] for k, v in images.QUALITIES.items()],
                       "widths": list(images.WIDTHS.items())},
        }

    def state(self):
        gpu_card = components.nvidia_present()
        return {"items": self._engine.snapshot(), "gpu": gpu_card and components.installed("gpu"),
                "nvidia": gpu_card, "missing_required": bool(components.missing(["base"])), "update": self._update}

    def set_language(self, code):
        if code not in i18n.LANGUAGES:
            return {"error": "language"}
        if self._engine.busy():
            return {"busy": True}
        i18n.save_setting("language", code)
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())], cwd=str(backend.ROOT),
                         creationflags=subprocess.CREATE_NO_WINDOW)
        self._engine.closing = True
        self._window.destroy()
        return {}

    def setup_done(self):
        i18n.save_setting("setup_done", True)

    def setup_apply(self, ids, use_system):
        i18n.save_setting("use_system_ffmpeg", bool(use_system))
        components.apply_tool_paths(backend)
        if ids:
            self.component_install(ids, False)

    # ---- files and folders
    def _dialog(self, mode, kind=None):
        import webview
        if mode == "folder":
            result = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        else:
            patterns = {"media": VIDEO_EXT | AUDIO_EXT, "video": VIDEO_EXT, "image": IMAGE_EXT,
                        "convert": VIDEO_EXT | IMAGE_EXT}.get(kind)
            types = (tr("Arquivos compatíveis") + " (" + ";".join(f"*{e}" for e in sorted(patterns)) + ")",
                     tr("Todos os arquivos") + " (*.*)") if patterns else (tr("Todos os arquivos") + " (*.*)",)
            result = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=types)
        return list(result) if result else []

    def pick_files(self, kind):
        return self._dialog("files", kind)

    def pick_folder(self, start=None):
        found = self._dialog("folder")
        return found[0] if found else None

    def pick_folder_files(self, kind):
        return self._dialog("folder")

    def file_info(self, paths, kind):
        wanted = {"media": {"video", "audio"}, "video": {"video"}, "image": {"image"},
                  "convert": {"video", "image"}, "any": None}[kind]
        found = []
        for raw in paths:
            path = Path(raw)
            if path.is_dir():
                found.extend(sorted(p for p in path.iterdir() if p.is_file()))
            elif path.is_file():
                found.append(path)
        result = []
        for path in found:
            file_kind = kind_of(path)
            if wanted is not None and file_kind not in wanted:
                continue
            if wanted is None and file_kind == "other" and path.suffix.lower() not in (".pdf", ".docx", ".xlsx", ".pptx"):
                continue
            meta = ""
            if file_kind in ("video", "audio") and len(result) < 80 and backend.FFPROBE.is_file():
                info = backend.probe(path)
                if info:
                    meta = (f"{info.width}×{info.height} · " if info.width else "") + duration_text(info.duration)
            elif file_kind == "image" and len(result) < 80:
                try:
                    Image, _ = images.pil()
                    with Image.open(path) as image:
                        meta = f"{image.width}×{image.height}"
                except Exception:
                    pass
            result.append({"path": str(path), "name": path.name, "size": path.stat().st_size, "kind": file_kind,
                           "meta": meta})
        return result

    def default_folder(self, name, first):
        return str(Path(first).parent / FOLDER_NAMES.get(name, name))

    def reveal(self, path):
        path = Path(path)
        try:
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                os.startfile(str(path if path.exists() else path.parent))
        except OSError:
            pass

    def clipboard_text(self):
        """Text on the Windows clipboard (Baixar: Paste button and right-click menu, Uto 14/12/2026)."""
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.GetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        for _ in range(5):  # another app may hold the clipboard for a moment
            if user32.OpenClipboard(None):
                break
            Event().wait(0.05)
        else:
            return ""
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return ""
            pointer = kernel32.GlobalLock(handle)
            try:
                return ctypes.wstring_at(pointer) if pointer else ""
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def convert_targets(self, kinds):
        if kinds and all(k == "image" for k in kinds):
            return list(images.CONVERT_TARGETS.items())
        # Audio lives on the Home page (Uto, 14/12/2026: nothing on Home is repeated on another page).
        return list(converter.VIDEO_TARGETS.items())

    # ---- requirements
    def _needs(self, groups):
        need = components.missing(groups)
        return {"needs": need} if need else None

    # ---- submissions
    def submit_download(self, text, options, folder):
        urls = downloader.extract_urls(text)
        if not urls:
            return {"error": tr("Cole pelo menos um link (começando com http).")}
        if (needs := self._needs(["base"])):
            return needs
        opts = downloader.DownloadOptions(mode=options["mode"], quality=options["quality"],
                                          audio_format=options["audio_format"], compatible=bool(options["compatible"]),
                                          playlist=bool(options["playlist"]))
        full = bool(options.get("ig_full"))
        # The same link twice at once writes the same file: the second copy failed or sat there (fixed 11/12/2026).
        busy = self._engine.active_keys()
        added = 0
        for url in urls:
            if link_key(url) in busy:
                continue
            busy.add(link_key(url))
            added += 1
            if full and instagram.is_instagram(url) and instagram.is_profile(url):
                self._add_ig_full(url, Path(folder))
            elif instagram.is_instagram(url) and instagram.is_profile(url):
                self._add_ig_picture(url, Path(folder))
            else:
                self._add_download(url, opts, Path(folder))
        if not added:
            return {"error": tr("Este link já está baixando ou na fila.")}
        return {"count": added}

    # ---- Instagram full profile (uses the Fita Instagram session only when the option is on)
    def ig_status(self):
        return self._ig.status()

    def ig_login(self):
        self._ig.open_login()
        return True

    def ig_logout(self):
        return self._ig.logout()

    # ---- YouTube account (only used when YouTube asks for a sign-in)
    def yt_status(self):
        return self._yt.status()

    def yt_login(self):
        self._yt.open_login()
        return True

    def yt_logout(self):
        return self._yt.logout()

    def _add_ig_full(self, url, folder):
        def run(unit):
            def emit(kind, value):
                if kind == "title":
                    unit["title"] = value
                elif kind == "progress":
                    unit["progress"] = value
                elif kind == "stage":
                    unit["message"] = value
            try:
                files, root, counts = instagram_full.download(url, folder, self._ig, unit["stop"], emit)
            except Exception as error:
                import traceback
                instagram_full.log("download failed: " + "".join(traceback.format_exception(error))[-1500:])
                raise
            unit["outputs"] = [str(root)]
            size = sum(f.stat().st_size for f in set(files) if f.is_file())
            return tr("Pronto · {human_size}", human_size=backend.human_size(size)) + f" · {counts}"
        self._engine.add("download", url, run, lane="net", detail="instagram.com", folder=folder, key=link_key(url))

    def _add_ig_picture(self, url, folder):
        """Profile link: the original picture through the Fita session when logged in; logged out, Instagram
        gives 150 px only, so the result says how to get HD (Uto: always HD, 14/12/2026)."""
        def run(unit):
            def emit(kind, value):
                if kind == "title":
                    unit["title"] = value
                elif kind == "progress":
                    unit["progress"] = value
                elif kind == "stage":
                    unit["message"] = value
            target = None
            try:
                target = instagram_full.profile_picture(url, folder, self._ig, unit["stop"], emit)
            except backend.Cancelled:
                raise
            except Exception as error:
                instagram_full.log(f"picture only failed: {error!r}")
            note = ""
            if target is None:
                target = instagram.download_profile_picture(url, folder, unit["stop"], emit)[0]
                note = " · " + tr("sem login o Instagram só dá a foto pequena: entre no Instagram (página Baixar) para a original")
            unit["outputs"] = [str(target)]
            return tr("Pronto · {human_size}", human_size=backend.human_size(target.stat().st_size)) + note
        self._engine.add("download", url, run, lane="net", detail="instagram.com", folder=folder, key=link_key(url))

    def _add_download(self, url, opts, folder):
        def run(unit):
            state = {"speed": "", "audio": False}

            def emit(kind, value):
                if kind == "title":
                    unit["title"] = value
                elif kind == "audio":
                    state["audio"] = value
                elif kind == "progress":
                    unit["progress"] = value
                    if value is None:
                        text = tr("Baixando…")
                    elif state["audio"]:
                        text = tr("Baixando áudio {value:.0%}", value=value)
                    else:
                        text = tr("Baixando {value:.0%}", value=value)
                    unit["message"] = text + state["speed"]
                elif kind == "speed":
                    state["speed"] = f" · {human_speed(value[0])}" if value[0] else ""
                elif kind == "stage":
                    unit["message"] = value
            files = downloader.download(url, opts, folder, unit["stop"], emit, self._yt)
            unit["outputs"] = [str(f) for f in files]
            size = sum(f.stat().st_size for f in files if f.is_file())
            text = tr("Pronto · {human_size}", human_size=backend.human_size(size))
            return text if len(files) == 1 else tr("{label} · {count} arquivos", label=text, count=len(files))
        self._engine.add("download", url, run, lane="net", detail=downloader_site(url), folder=folder, key=link_key(url))

    def _units_for_jobs(self, kind, jobs, options, batch, share_stop=False):
        """Create one engine unit per backend job; units of a batch run together (one Whisper load)."""
        stop = Event() if share_stop else None
        units = {}

        def run(group):
            group = group if isinstance(group, list) else [group]
            by_job = {u["_job"]: u for u in group}

            def emit(job, event, value):
                u = by_job.get(job)
                if u is None:
                    return
                if event == "progress":
                    u["progress"] = value
                elif event == "stage":
                    u["message"] = value
                elif event in ("ok", "error", "cancel"):
                    u["status"] = {"ok": "done", "error": "error", "cancel": "cancelled"}[event]
                    u["message"] = value or ""
                    if event == "ok":
                        u["outputs"] = [str(job.target)]
            backend.run([u["_job"] for u in group], options, group[0]["stop"], emit)
        for job in jobs:
            unit = self._engine.add(kind, job.source.name, run, lane="work", batch=batch, stop=stop,
                                    detail=job.action if kind == "convert" else "", folder=job.target.parent)
            unit["_job"] = job
            units[job] = unit
        return units

    def _plan(self, files, folder, actions):
        sources = [Path(f) for f in files]
        kinds = {p: kind_of(p) for p in sources}
        output = Path(folder)
        jobs, _ = backend.plan_jobs(sources, output, actions, kinds)
        return jobs

    def submit_home(self, files, options, folder):
        """Home page: transcript, frames and audio queued for every file, each in its own subfolder of the
        chosen folder (Transcrições, Quadros, Áudio), like the original Fita screen (Uto, 14/12/2026)."""
        tasks = [a for a in ("md", "frames", "audio") if a in (options.get("tasks") or [])]
        if not files or not tasks:
            return {"error": tr("Adicione arquivos e marque pelo menos uma tarefa.")}
        need = components.missing(["base", "transcription"] if "md" in tasks else ["base"])
        if "md" in tasks and components.nvidia_present() and not components.installed("gpu") \
                and not i18n.load_settings().get("gpu_asked") and not options.get("cpu"):
            i18n.save_setting("gpu_asked", True)
            need.append("gpu")
        if need:
            return {"needs": need}
        interval = Decimal("1")
        if "frames" in tasks:
            try:
                interval = Decimal(str(options.get("interval", "1")).replace(",", "."))
                if not Decimal("0.1") <= interval <= Decimal("60"):
                    raise ValueError
            except (InvalidOperation, ValueError):
                return {"error": tr("Escolha um intervalo entre 0,1 e 60 segundos.")}
        audio_format = options.get("audio_format", "mp3")
        if "audio" in tasks and audio_format not in converter.AUDIO_TARGETS:
            return {"error": tr("Formato de áudio desconhecido.")}
        jobs = []
        if any(t in tasks for t in ("md", "frames")):
            try:
                jobs = self._plan(files, folder, [t for t in ("md", "frames") if t in tasks])
            except ValueError as error:
                if "audio" not in tasks:
                    return {"error": str(error)}
        opts = backend.Options(language=options.get("language", "auto"), device="cpu" if options.get("cpu") else "auto",
                               interval=interval, frame_format=options.get("frame_format", "jpg"))
        transcripts = [job for job in jobs if job.action == "md"]
        if transcripts:
            self._units_for_jobs("transcribe", transcripts, opts, f"t{next(self._engine.ids)}", share_stop=True)
        for job in jobs:
            if job.action == "frames":
                self._units_for_jobs("convert", [job], opts, f"m{next(self._engine.ids)}")
        count = len(jobs)
        if "audio" in tasks:
            for raw in files:
                if kind_of(Path(raw)) in ("video", "audio"):
                    self._add_convert(Path(raw), audio_format, Path(folder) / tr("Áudio"))
                    count += 1
        return {"count": count} if count else {"error": tr("Nenhuma tarefa se aplica aos arquivos. Quadros e compressão exigem vídeo.")}

    def submit_compress(self, files, compression, folder):
        if not files:
            return {"error": tr("Adicione arquivos e marque pelo menos uma tarefa.")}
        if (needs := self._needs(["base"])):
            return needs
        try:
            jobs = self._plan(files, folder, ["compress"])
            comp = backend.Compression(level=int(compression["level"]), codec=compression["codec"],
                                       target_mb=compression["target_mb"] or None, measure=bool(compression["measure"]))
        except (ValueError, KeyError) as error:
            return {"error": str(error)}
        for job in jobs:
            batch = f"c{next(self._engine.ids)}"
            self._units_for_jobs("compress", [job], backend.Options(compression=comp), batch)
        return {"count": len(jobs)}

    def submit_convert(self, files, mode, options, folder):
        if not files:
            return {"error": tr("Adicione arquivos e marque pelo menos uma tarefa.")}
        # Own subfolder of the chosen folder, like every task (Uto, 14/12/2026). Audio and frames: Home page.
        folder = Path(folder) / tr("Convertidos")
        if mode == "format" and options["target"] in images.CONVERT_TARGETS:
            sources = [Path(f) for f in files]
            if any(kind_of(p) != "image" for p in sources):
                return {"error": tr("Converta imagens separadas de vídeos e áudios.")}
            if any(p.suffix.lower() in (".heic", ".heif") for p in sources) and (needs := self._needs(["base"])):
                return needs  # HEIC is decoded by FFmpeg
            for path in sources:
                self._add_image_convert(path, options["target"], folder)
            return {"count": len(sources)}
        if mode == "format" and any(kind_of(Path(f)) == "image" for f in files):
            return {"error": tr("Converta imagens separadas de vídeos e áudios.")}
        if (needs := self._needs(["base"])):
            return needs
        if mode == "format":
            target = options["target"]
            for raw in files:
                self._add_convert(Path(raw), target, folder)
            return {"count": len(files)}
        return {"error": tr("Use a página Início para extrair áudio ou quadros.")}

    def _add_convert(self, source, target, folder):
        def run(unit):
            info = backend.probe(source)
            if not info:
                raise RuntimeError(tr("Formato não suportado."))

            def progress(value):
                unit["progress"] = value
            destination, description = converter.convert(source, info, target, folder, unit["stop"], progress)
            unit["outputs"] = [str(destination)]
            return description
        self._engine.add("convert", source.name, run, lane="work", detail=target.upper(), folder=folder)

    def _add_image_convert(self, source, target, folder):
        def run(unit):
            destination, note = images.convert(source, folder, target)
            unit["outputs"] = [str(destination)]
            return f"{backend.human_size(source.stat().st_size)} → {backend.human_size(destination.stat().st_size)} · {note}"
        label = images.CONVERT_TARGETS[target].split(" ·")[0]
        self._engine.add("convert", source.name, run, lane="work", detail=label, folder=folder)

    def submit_images(self, files, options, folder):
        if not files:
            return {"error": tr("Adicione arquivos e marque pelo menos uma tarefa.")}
        opts = images.ImageOptions(output=options["output"], quality=options["quality"],
                                   max_width=int(options["max_width"]), png_colors=bool(options["png_colors"]))
        folder = Path(folder) / tr("Imagens")  # own subfolder, like Transcrições/Quadros
        for raw in files:
            path = Path(raw)

            def run(unit, path=path):
                destination, original, new, note = images.compress(path, folder, opts)
                unit["outputs"] = [str(destination)]
                saved = f" (−{1 - new / original:.0%})" if new < original else ""
                return f"{backend.human_size(original)} → {backend.human_size(new)}{saved} · {note}"
            self._engine.add("images", path.name, run, lane="work", folder=folder)
        return {"count": len(files)}

    def submit_metadata(self, files, options, folder):
        if not files:
            return {"error": tr("Adicione arquivos e marque pelo menos uma tarefa.")}
        if (needs := self._needs(["base"])):
            return needs
        folder = Path(folder) / tr("Sem metadados")  # own subfolder, like Transcrições/Quadros
        for raw in files:
            path = Path(raw)

            def run(unit, path=path):
                destination, before, after, method = metadata.clean(path, folder, unit["stop"],
                                                                    bool(options["keep_orientation"]))
                unit["outputs"] = [str(destination)]
                return tr("Campos pessoais: {before} → {after} · {method}", before=before, after=after, method=method)
            self._engine.add("metadata", path.name, run, lane="work", folder=folder)
        return {"count": len(files)}

    def read_metadata(self, path):
        if components.missing(["exiftool"]):
            return {"error": tr("Instale o ExifTool em Componentes para ver os metadados.")}
        try:
            return {"rows": [list(row) for row in metadata.read(path)]}
        except Exception as error:
            return {"error": str(error)}

    def estimate(self, path, compression):
        if components.missing(["base"]):
            return {"error": tr("Instale o FFmpeg em Componentes para estimar.")}
        self._estimate_stop.clear()
        try:
            comp = backend.Compression(level=int(compression["level"]), codec=compression["codec"],
                                       target_mb=compression["target_mb"] or None, measure=bool(compression["measure"]))
            result = backend.estimate(Path(path), comp, self._estimate_stop)
        except backend.Cancelled:
            return {"error": tr("Cancelado.")}
        except Exception as error:
            return {"error": str(error)}
        saved = 1 - result["size"] / result["original"] if result["original"] else 0
        text = tr("Tamanho estimado: {size} (−{saved:.0%}).", size=backend.human_size(result["size"]), saved=max(saved, 0))
        if result["vmaf"]:
            text += " " + tr("Qualidade (VMAF) {score:.1f}/100.", score=result["vmaf"]).replace(".", ",")
        return {"text": text}

    def estimate_cancel(self):
        self._estimate_stop.set()

    # ---- jobs
    def cancel(self, uid):
        self._engine.cancel(uid)

    def cancel_all(self):
        self._engine.cancel_all()

    def clear_finished(self):
        self._engine.clear_finished()

    # ---- components
    def components(self, fast=False):
        return components.status(bool(fast))

    def component_install(self, ids, update=False):
        for group in components.expand(ids):
            if any(u["comp"] == group and u["status"] in ("queued", "running") for u in self._engine.snapshot()):
                continue
            self._add_component(group)
        return {}

    def _add_component(self, group):
        def run(unit):
            def callback(fraction, text):
                unit["progress"], unit["message"] = fraction, text
            components.install(group, callback, unit["stop"])
            components.apply_tool_paths(backend)
            return tr("Instalado.")
        self._engine.add("component", components.GROUPS[group]["title"], run, lane="net", comp=group)

    def component_remove(self, group):
        try:
            components.remove(group)
            components.apply_tool_paths(backend)
            return {}
        except Exception as error:
            return {"error": str(error)}

    def set_use_system_ffmpeg(self, on):
        i18n.save_setting("use_system_ffmpeg", bool(on))
        components.system_ffmpeg(fresh=True)
        components.apply_tool_paths(backend)


def downloader_site(url):
    from urllib.parse import urlparse
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


# ---------------------------------------------------------------- window

def window_chrome(hwnd):
    """Dark Windows 11 title bar and the Fita icon on the window (silently ignored where unsupported)."""
    try:
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))
        for attribute, colour in ((35, 0x0B1418), (34, 0x1F2A2E)):  # caption and border (0xRRGGBB below)
            ref = ctypes.c_int(((colour & 255) << 16) | (colour & 0xFF00) | (colour >> 16))
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(ref), ctypes.sizeof(ref))
        icon = backend.ROOT / "Fita.ico"
        if icon.is_file():
            user32 = ctypes.windll.user32
            for size, which in ((16, 0), (32, 1)):
                handle = user32.LoadImageW(None, str(icon), 1, size, size, 0x10)
                user32.SendMessageW(hwnd, 0x80, which, handle)
    except Exception:
        pass


def fresh_interface():
    """Never show an old copy of the interface after an update.

    The WebView profile is persistent since 1.2.2 (it keeps the Instagram session), so its HTTP cache survives
    between runs. pywebview sets Cache-Control on app/web files, but bottle.static_file returns its own
    response and the header is lost: WebView2 then reused a stale app.js (seen 10/12/2026). Fix both ways:
    the header is put back, and the HTTP cache (not cookies or storage) is dropped when app/web changes."""
    import bottle
    import shutil
    original = bottle.static_file
    if not getattr(original, "_fita", False):
        def static_file(*args, **kwargs):
            response = original(*args, **kwargs)
            response.set_header("Cache-Control", "no-cache, no-store, must-revalidate")
            return response
        static_file._fita = True
        bottle.static_file = static_file
    stamp = f"{VERSION}:" + str(max((f.stat().st_mtime_ns for f in WEB.rglob("*") if f.is_file()), default=0))
    if i18n.load_settings().get("web_stamp") != stamp:
        profile = instagram_full.data_dir() / "EBWebView" / "Default"
        for name in ("Cache", "Code Cache"):
            shutil.rmtree(profile / name, ignore_errors=True)
        i18n.save_setting("web_stamp", stamp)


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Fita.App")
    components.apply_tool_paths(backend)
    import webview
    from webview.dom import DOMEventHandler
    fresh_interface()
    api = Api()
    window = webview.create_window("Fita", url=str(WEB / "index.html"), js_api=api, width=1180, height=760,
                                   min_size=(940, 600), background_color="#0A1114")
    api._window = window
    api._ig = instagram_full.Session(webview)
    api._yt = youtube.Session(webview)

    def on_drop(event):
        paths = [f.get("pywebviewFullPath") for f in event["dataTransfer"].get("files", []) if f.get("pywebviewFullPath")]
        if paths:
            window.evaluate_js(f"window.fita && window.fita.files({json.dumps(paths)})")

    def on_loaded():
        if not getattr(window, "_fita_ready", False):
            window._fita_ready = True
            window.dom.document.events.drop += DOMEventHandler(on_drop, True, False)

    def on_shown():
        try:
            window_chrome(window.native.Handle.ToInt32())
        except Exception:
            pass

    def on_closing():
        if api._engine.busy():
            answer = ctypes.windll.user32.MessageBoxW(
                None, tr("Há tarefas em andamento. Cancelar tudo e fechar?"), "Fita", 0x24)
            if answer != 6:
                return False
        api._engine.shutdown()
        for extra in list(webview.windows):
            if extra is not window:
                try:
                    extra.destroy()
                except Exception:
                    pass
        return True

    def test_hook():
        # Dev only: FITA_TEST_DIR/in.js is run in the page and its result lands in out.json (used by the e2e tests).
        folder = Path(os.environ["FITA_TEST_DIR"])
        while True:
            script = folder / "in.js"
            if script.is_file():
                code = script.read_text(encoding="utf-8")
                script.unlink()
                try:
                    result = window.evaluate_js(code)
                except Exception as error:
                    result = {"exception": str(error)}
                (folder / "out.json").write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
            Event().wait(0.2)

    if os.environ.get("FITA_TEST_DIR"):
        Thread(target=test_hook, daemon=True).start()
    window.events.loaded += on_loaded
    window.events.shown += on_shown
    window.events.closing += on_closing
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(instagram_full.data_dir()))
    os._exit(0)  # worker threads are daemons; make sure nothing keeps the process alive


if __name__ == "__main__":
    main()
