"""Link downloader built on the bundled yt-dlp.exe (YouTube, Instagram, Facebook, X, TikTok and ~1800 sites)."""
from dataclasses import dataclass
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import time
from threading import Thread

import backend
import facebook
import instagram
from i18n import tr

YTDLP = backend.ROOT / "media" / "yt-dlp.exe"
MODES = {"auto": tr("Vídeo + áudio"), "audio": tr("Só áudio"), "mute": tr("Só vídeo (sem som)")}
QUALITIES = {"best": tr("Melhor disponível"), "2160": "4K (2160p)", "1440": "1440p", "1080": "1080p",
             "720": "720p", "480": "480p", "360": "360p"}
AUDIO_FORMATS = {"mp3": "MP3 320 kbps", "m4a": "M4A (AAC)", "opus": "Opus", "wav": "WAV"}
PROGRESS = "FITA|"
# yt-dlp silent this long (no output line, no error text) is treated as stuck and stopped. Large downloads
# print progress every second, so only a hung extraction (JS challenge, dead connection) hits it.
STALL_SECONDS = 180
# YouTube refuses (HTTP 403) the audio or video stream now and then; a new run gets fresh links and usually works.
# Streams already complete stay in the parts folder and are reused by the next run.
FORBIDDEN = "HTTP Error 403"
RETRY_WAITS = (3, 8, 15)
# YouTube refuses some connections until a signed-in account is used ("confirm you're not a bot").
SIGN_IN = "Sign in to confirm"
# Full links, plus bare links of the common sites ("instagram.com/p/..." pasted without https://).
URL = re.compile(r"(?:https?://|(?<![\w./])(?:www\.|m\.)?(?:instagram\.com|youtube\.com|youtu\.be|facebook\.com|"
                 r"fb\.watch|x\.com|twitter\.com|tiktok\.com|vm\.tiktok\.com)/)[^\s|<>\"'\]\[(){}]+", re.IGNORECASE)


@dataclass(frozen=True)
class DownloadOptions:
    mode: str = "auto"
    quality: str = "best"
    audio_format: str = "mp3"
    compatible: bool = True
    playlist: bool = False


def extract_urls(raw):
    """Pull every http(s) link out of pasted or dropped text, keeping order and dropping repeats."""
    seen, urls = set(), []
    for match in URL.findall(raw or ""):
        url = match.rstrip(").,;:!?\"'>]")
        if not url.lower().startswith("http"):
            url = "https://" + url
        if instagram.is_instagram(url) and not instagram.is_profile(url):
            url = instagram.clean(url)
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def js_runtime_args():
    # YouTube needs a JS runtime since yt-dlp 2025.11. Deno is the default; Node works too.
    if (backend.ROOT / "media" / "deno.exe").is_file():
        return ["--js-runtimes", f"deno:{backend.ROOT / 'media' / 'deno.exe'}"]
    if shutil.which("deno"):
        return []
    if shutil.which("node"):
        return ["--js-runtimes", "node"]
    return []


def format_args(options):
    height = "" if options.quality == "best" else f"[height<={options.quality}]"
    if options.mode == "audio":
        # Converted afterwards by Fita's own FFmpeg step (yt-dlp's -x needs ffprobe, which is not bundled).
        preferred = {"m4a": "ba[ext=m4a]/", "opus": "ba[acodec^=opus]/"}.get(options.audio_format, "")
        return ["-f", f"{preferred}ba/b"]
    if options.mode == "mute":
        if options.compatible:
            selector = f"bv*[vcodec^=avc1]{height}/bv*{height}[ext=mp4]/bv*{height}/b{height}/b"
        else:
            selector = f"bv*{height}/b{height}/b"
        return ["-f", selector, "--merge-output-format", "mp4/mkv"]
    if options.compatible:
        # H.264 + AAC in MP4 opens everywhere (phones, editors, WhatsApp). Falls back to the best there is.
        selector = (f"bv*[vcodec^=avc1]{height}+ba[ext=m4a]/b[ext=mp4][vcodec^=avc1]{height}/"
                    f"bv*{height}[ext=mp4]+ba[ext=m4a]/b{height}[ext=mp4]/bv*{height}+ba/b{height}/bv*+ba/b")
        return ["-f", selector, "-S", "res,fps,vcodec:h264,acodec:aac", "--merge-output-format", "mp4"]
    selector = f"bv*{height}+ba/b{height}/bv*+ba/b"
    return ["-f", selector, "--merge-output-format", "mp4/mkv"]


def command(url, options, folder, parts, cookies=None):
    template = "%(title).90B [%(id)s].%(ext)s"
    if options.playlist:
        template = "%(playlist_title|Lista).60B/%(playlist_index|0)03d - " + template
    return [
        str(YTDLP), "--ignore-config", "--encoding", "utf-8", "--no-colors", "--newline", "--progress", "--no-simulate", "--no-mtime",
        "--windows-filenames", "--ffmpeg-location", str(backend.FFMPEG),
        "--yes-playlist" if options.playlist else "--no-playlist",
        "--progress-template",
        f"download:{PROGRESS}%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
        f"%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s|%(info.vcodec)s",
        "--print", f"before_dl:TITLE|%(title)s",
        "--print", "after_move:FILE|%(filepath)s",
        "-P", str(folder), "-P", f"temp:{parts}", "-o", template,
        *js_runtime_args(), *format_args(options),
        *(["--cookies", str(cookies)] if cookies else []),
        *(["--ignore-no-formats-error"] if instagram.is_instagram(url) else []), "--", url,
    ]


def friendly_error(lines):
    text = "\n".join(lines)
    checks = [
        ("Unsupported URL", tr("Site ou link não suportado.")),
        ("is not a valid URL", tr("Link inválido.")),
        ("Private video", tr("Vídeo privado.")),
        ("Video unavailable", tr("Vídeo indisponível ou removido.")),
        ("This video is unavailable", tr("Vídeo indisponível ou removido.")),
        (FORBIDDEN, tr("O site recusou o download (erro 403), mesmo tentando de novo. Tente mais tarde.")),
        ("HTTP Error 404", tr("Link não encontrado (404).")),
        ("HTTP Error 429", tr("O site limitou os downloads (muitas requisições). Tente de novo em alguns minutos.")),
        ("Requested format is not available", tr("Qualidade pedida não existe para este vídeo. Escolha \"Melhor disponível\".")),
        ("No video formats found", tr("Nenhum vídeo encontrado neste link.")),
        ("No video found", tr("Nenhum vídeo encontrado: post apagado, privado ou só para quem está logado.")),
        ("No video could be found", tr("Este post não tem vídeo.")),
        ("There is no video in this post", tr("Este post não tem vídeo.")),
        ("IP address is blocked", tr("O site bloqueou o acesso a este post a partir do seu IP ou país.")),
        (SIGN_IN, tr("O YouTube está barrando downloads nesta conexão. Reinicie o modem ou tente mais tarde. Entrar no YouTube, na página Baixar, é opcional.")),
        ("login required", tr("O site pediu login para este conteúdo.")),
        ("Unable to resolve", tr("Sem internet ou site fora do ar.")),
        ("getaddrinfo failed", tr("Sem internet ou site fora do ar.")),
    ]
    for needle, message in checks:
        if needle.lower() in text.lower():
            return message
    errors = [line.removeprefix("ERROR: ") for line in lines if line.startswith("ERROR")]
    return (errors[-1] if errors else (lines[-1] if lines else tr("Falha no download.")))[:300]


def kill_tree(process):
    """Stop yt-dlp and what it started (its PyInstaller child, Node/Deno for YouTube's JS challenge)."""
    try:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=15,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass
    if process.poll() is None:
        process.kill()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        pass


def strip_audio(path, stop):
    draft = path.with_name(f".fita-mudo-{path.name}")
    backend.run_ffmpeg(["-i", str(path), "-map", "0:v", "-c", "copy", "-an", str(draft)], stop, overwrite=True)
    draft.replace(path)


def download(url, options, folder, stop, emit, session=None):
    """Download one link. emit(kind, value): 'title', 'progress' (0-1 or None), 'speed', 'stage'. Returns file list.
    session (youtube.Session) is only used when YouTube asks for a sign-in."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if instagram.is_instagram(url):
        if instagram.is_profile(url):
            return instagram.download_profile_picture(url, folder, stop, emit)
        url = instagram.clean(url)
        if instagram.is_post(url):
            photos, has_video = instagram.download_photos(url, folder, YTDLP, stop, emit)
            if photos and not has_video:
                return photos
            try:
                return photos + download_media(url, options, folder, stop, emit)
            except RuntimeError:
                if photos:
                    return photos
                raise
    if facebook.is_facebook(url) and not facebook.is_video_link(url):
        # Photo or post link: yt-dlp only knows Facebook videos.
        photos = facebook.download_photos(url, folder, stop, emit)
        if photos:
            return photos
        try:
            return download_media(url, options, folder, stop, emit)
        except RuntimeError:
            raise RuntimeError(tr("Nenhuma foto ou vídeo público encontrado neste post do Facebook.")) from None
    return download_media(url, options, folder, stop, emit, session)


def download_media(url, options, folder, stop, emit, session=None):
    if options.mode != "audio":
        files = fetch(url, options, folder, stop, emit, session)
        return [make_compatible(path, stop, emit) for path in files] if options.compatible else files
    import converter
    with tempfile.TemporaryDirectory(prefix=".fita-audio-", dir=folder) as staging:
        results = []
        for path in fetch(url, options, Path(staging), stop, emit, session):
            emit("stage", tr("Convertendo para {upper}…", upper=options.audio_format.upper()))
            info = backend.probe(path)
            if not info or not info.audio:
                raise RuntimeError(tr("O link não tem faixa de áudio."))
            target = folder / path.relative_to(staging).parent
            output, _ = converter.convert(path, info, options.audio_format, target, stop)
            results.append(output)
        return results


def make_compatible(path, stop, emit):
    """Sites like Instagram only offer VP9 at full size: re-encode to H.264 so it opens everywhere."""
    info = backend.probe(path)
    if not info or info.kind != "video" or info.video_codec in ("h264", "hevc"):
        return path
    import converter
    emit("stage", tr("Convertendo para H.264 (abre em tudo)…"))
    with tempfile.TemporaryDirectory(prefix=".fita-h264-", dir=path.parent) as staging:
        output, _ = converter.convert(path, info, "mp4", Path(staging), stop)
        target = path.with_suffix(".mp4")
        output.replace(target)
    if target != path:
        path.unlink(missing_ok=True)
    return target


def existing(path, folder):
    """The printed path, or the file in the folder with the same [id] when the name came back mangled."""
    if path.exists():
        return path
    match = re.search(r"\[([^\[\]]+)\]\.\w+$", path.name)
    if match:
        found = sorted(Path(folder).rglob(f"*[[]{match.group(1)}[]].*"), key=lambda p: p.stat().st_mtime)
        if found:
            return found[-1]
    return path


class Forbidden(RuntimeError):
    """The site answered 403 for a stream: worth another run."""


class NeedsLogin(RuntimeError):
    """YouTube only answers to a signed-in account."""


def fetch(url, options, folder, stop, emit, session=None):
    if not YTDLP.is_file():
        raise RuntimeError(tr("yt-dlp.exe não encontrado na pasta media."))
    # Separate video/audio streams live here until merged: a failure leaves no soundless ".f137.mp4" behind, and
    # an old leftover in the destination is not resumed (YouTube answers 416 when that file is already complete).
    with tempfile.TemporaryDirectory(prefix=".fita-partes-", dir=folder, ignore_cleanup_errors=True) as parts:
        try:
            return fetch_retrying(url, options, folder, parts, stop, emit)
        except NeedsLogin:
            # Without an account first; the Fita session is used only when YouTube insists.
            if session is None or not session.status().get("logged"):
                raise
        refused = tr("O YouTube recusou mesmo com a sua conta. Saia e entre de novo na página Baixar, ou tente mais tarde.")
        # The cookie file lives in the system temp folder and goes away however this ends.
        with tempfile.TemporaryDirectory(prefix="fita-yt-") as private:
            cookies = Path(private) / "cookies.txt"
            if not session.export_cookies(cookies):
                raise NeedsLogin(refused)
            if stop.is_set():
                raise backend.Cancelled
            emit("stage", tr("Tentando com a sua conta do YouTube…"))
            try:
                return fetch_retrying(url, options, folder, parts, stop, emit, cookies)
            except NeedsLogin:
                raise NeedsLogin(refused) from None


def fetch_retrying(url, options, folder, parts, stop, emit, cookies=None):
    for wait in RETRY_WAITS:
        try:
            return fetch_once(url, options, folder, parts, stop, emit, cookies)
        except Forbidden:
            emit("progress", None)
            emit("stage", tr("O site recusou o download. Tentando de novo…"))
            if stop.wait(wait):
                raise backend.Cancelled
    return fetch_once(url, options, folder, parts, stop, emit, cookies)


def fetch_once(url, options, folder, parts, stop, emit, cookies=None):
    files, tail = [], []
    with tempfile.TemporaryFile() as errors:
        # UTF-8 output: with the console code page, titles with symbols (｜, emoji) came back as "?" and the
        # printed path pointed to no file, so the H.264 step was skipped (fixed 07/12/2026).
        environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        process = subprocess.Popen(command(url, options, folder, parts, cookies), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=errors, env=environment, creationflags=subprocess.CREATE_NO_WINDOW)

        activity = {"at": time.monotonic(), "errors": 0}

        def read():
            for raw in process.stdout:
                activity["at"] = time.monotonic()
                line = raw.decode("utf-8", errors="replace").strip()
                if line.startswith(PROGRESS):
                    done, total, guess, speed, eta, vcodec = (line[len(PROGRESS):].split("|") + [""] * 6)[:6]
                    size = number(total) or number(guess)
                    emit("audio", vcodec == "none")
                    emit("progress", min(1.0, number(done) / size) if size else None)
                    emit("speed", (number(speed), number(eta)))
                    # Audio is the last stream, merging comes next. yt-dlp is quiet because of --print, so its
                    # "[Merger]" line never reaches us.
                    if vcodec == "none" and size and number(done) >= size:
                        emit("stage", tr("Finalizando…"))
                elif line.startswith("TITLE|"):
                    emit("title", line[6:])
                elif line.startswith("FILE|"):
                    files.append(Path(line[5:]))
                    emit("stage", tr("Finalizando…"))
                elif line:
                    tail.append(line)
                    del tail[:-20]

        reader = Thread(target=read, daemon=True)
        reader.start()
        emit("stage", tr("Preparando…"))
        while process.poll() is None:
            if stop.wait(0.2):
                kill_tree(process)
                raise backend.Cancelled
            size = os.fstat(errors.fileno()).st_size
            if size != activity["errors"]:
                activity["errors"], activity["at"] = size, time.monotonic()
            if time.monotonic() - activity["at"] > STALL_SECONDS:
                kill_tree(process)
                raise RuntimeError(tr("O download parou de responder por 3 minutos e foi interrompido. Tente de novo."))
        reader.join(5)
        if process.returncode:
            errors.seek(0)
            lines = [line.strip() for line in errors.read(200_000).decode("utf-8", errors="replace").splitlines()
                     if line.strip() and not line.startswith("WARNING")]
            if any(FORBIDDEN in line for line in lines):
                error = Forbidden
            elif any(SIGN_IN.lower() in line.lower() for line in lines + tail):
                error = NeedsLogin
            else:
                error = RuntimeError
            raise error(friendly_error(lines + tail))
    files = [existing(path, folder) for path in files]
    if options.mode == "mute":
        for path in files:
            info = backend.probe(path)
            if info and info.audio:
                strip_audio(path, stop)
    if not files:
        raise RuntimeError(tr("O site não entregou nenhum arquivo."))
    return files


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def human_speed(speed):
    return f"{backend.human_size(speed)}/s" if speed else ""


def update_tool():
    """Run yt-dlp's self-update. Returns a short message."""
    result = subprocess.run([str(YTDLP), "-U"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=180)
    lines = [line.strip() for line in (result.stdout + result.stderr).splitlines() if line.strip()]
    for line in reversed(lines):
        if "up to date" in line.lower() or "já" in line.lower():
            return tr("O baixador já está na versão mais nova.")
        if "updated" in line.lower():
            return tr("Baixador atualizado. ") + line
    return lines[-1] if lines else tr("Atualização concluída.")


def version():
    try:
        result = subprocess.run([str(YTDLP), "--version"], capture_output=True, text=True, timeout=30,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
