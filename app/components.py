"""On-demand components: Fita ships small and downloads heavy tools from their official sources when needed.

Groups:
  base          FFmpeg + FFprobe (BtbN GPL shared build), yt-dlp, ExifTool  - needed by almost everything
  transcription faster-whisper and its Python packages (pinned wheels from PyPI) + Whisper large-v3-turbo model
  gpu           NVIDIA cuBLAS 12 / cuDNN 9 DLLs (pinned wheels from PyPI) - optional, only with an NVIDIA card

Every download goes to a staging folder, is checked (SHA-256 when pinned, otherwise by running the tool) and is
moved into place only when complete, so a cancelled or failed download never leaves a half-installed component.
"""
from pathlib import Path
import ctypes
import hashlib
import ssl
import sys
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
import os
import i18n
from i18n import tr

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "media"
LIB = Path(__file__).with_name("lib")
MODEL = ROOT / "models" / "turbo"
GPU = ROOT / "gpu"
LOCK = json.loads(Path(__file__).with_name("components_lock.json").read_text(encoding="utf-8"))
USER_AGENT = "Fita (https://github.com/lucanth/fita)"
FFMPEG_ASSET = re.compile(r"^ffmpeg-n(\d+(?:\.\d+)*)-latest-win64-gpl-shared-[\d.]+\.zip$")

BUNDLES = {"base": ["ffmpeg", "ytdlp", "exiftool"]}
GROUPS = {
    "ffmpeg": {"title": "FFmpeg + FFprobe", "size": 105_000_000, "required": True,
               "why": tr("converter, comprimir, extrair áudio e quadros")},
    "ytdlp": {"title": "yt-dlp", "size": 20_000_000, "required": True, "why": tr("baixar vídeos e fotos por link")},
    "exiftool": {"title": "ExifTool", "size": 12_000_000, "required": True, "why": tr("ler e limpar metadados")},
    "transcription": {"title": tr("Transcrição (Whisper large-v3-turbo)"), "required": False,
                      "size": sum(w["size"] for w in LOCK["transcription"])
                      + sum(f["size"] for f in LOCK["model"]["files"]),
                      "why": tr("transcrever vídeo e áudio offline")},
    "gpu": {"title": tr("Aceleração NVIDIA (cuBLAS e cuDNN)"), "size": sum(w["size"] for w in LOCK["gpu"]),
            "required": False, "why": tr("transcrever várias vezes mais rápido na placa NVIDIA")},
    "deno": {"title": tr("Deno (JavaScript para o YouTube)"), "size": 45_000_000, "required": False,
             "why": tr("o YouTube exige um motor JavaScript para liberar os vídeos")},
}
ENCODERS_NEEDED = ("libsvtav1", "libmp3lame", "libopus", "libvorbis", "libvpx-vp9", "aac")
FFMPEG_FILES = ("ffmpeg.exe", "ffprobe.exe")


def expand(groups):
    out = []
    for group in groups:
        out.extend(BUNDLES.get(group, [group]))
    return out


def _tool(name):
    """Path of a locally installed tool (inside media), or None."""
    path = MEDIA / name
    return path if path.is_file() else None


def system_tool(name):
    """Path of a tool found on the PC's PATH (never the local media folder), or None."""
    found = shutil.which(name)
    if found and Path(found).resolve().parent != MEDIA.resolve():
        return Path(found)
    return None


_SYSTEM_FFMPEG = {"at": 0.0, "value": None}
_VERSIONS = {}


def system_ffmpeg(fresh=False):
    """Cached (30 s) check of the PC's FFmpeg; see _probe_system_ffmpeg."""
    import time
    if fresh or time.time() - _SYSTEM_FFMPEG["at"] > 30:
        _SYSTEM_FFMPEG.update(at=time.time(), value=_probe_system_ffmpeg())
    return _SYSTEM_FFMPEG["value"]


def _probe_system_ffmpeg():
    """Check the PC's own FFmpeg. Returns {'path','probe','version','missing'} or None when there is none."""
    ffmpeg, ffprobe = system_tool("ffmpeg"), system_tool("ffprobe")
    if not ffmpeg or not ffprobe:
        return None
    try:
        flags = subprocess.CREATE_NO_WINDOW
        out = subprocess.run([str(ffmpeg), "-hide_banner", "-encoders"], capture_output=True, text=True,
                             timeout=30, creationflags=flags).stdout
        version = subprocess.run([str(ffmpeg), "-version"], capture_output=True, text=True, timeout=30,
                                 creationflags=flags).stdout.splitlines()[0]
        filters = subprocess.run([str(ffmpeg), "-hide_banner", "-filters"], capture_output=True, text=True,
                                 timeout=30, creationflags=flags).stdout
    except (OSError, subprocess.SubprocessError, IndexError):
        return None
    missing = [name for name in ENCODERS_NEEDED if f" {name} " not in out]
    if "libvmaf" not in filters:
        missing.append("libvmaf")
    return {"path": ffmpeg, "probe": ffprobe, "version": version.split(" Copyright")[0], "missing": missing}


def using_system_ffmpeg():
    return bool(load_setting("use_system_ffmpeg")) and not _tool("ffmpeg.exe") and system_ffmpeg() is not None


def load_setting(key, default=None):
    return i18n.load_settings().get(key, default)


def apply_tool_paths(backend):
    """Point backend.FFMPEG/FFPROBE at the PC's FFmpeg when the user chose that and no local copy exists."""
    if using_system_ffmpeg():
        found = system_ffmpeg()
        backend.FFMPEG, backend.FFPROBE = found["path"], found["probe"]
    else:
        backend.FFMPEG, backend.FFPROBE = MEDIA / "ffmpeg.exe", MEDIA / "ffprobe.exe"


PROTECTED = {"truststore", "typing-extensions", "typing_extensions", "pillow"}  # the app itself needs these


def _transcription_files():
    """Top-level entries in app/lib that the transcription wheels put there (read from each wheel's RECORD)."""
    found = set()
    for wheel in LOCK["transcription"]:
        if wheel["name"].lower() in PROTECTED or wheel["name"] == "setuptools":
            continue
        for info in LIB.glob(f"{wheel['name'].replace('-', '_')}-*.dist-info"):
            found.add(info)
            record = info / "RECORD"
            if record.is_file():
                for line in record.read_text(encoding="utf-8", errors="replace").splitlines():
                    top = line.split(",")[0].replace("\\", "/").split("/")[0]
                    if top and not top.startswith(("..", "__pycache__")) and top not in ("bin", "_distutils_hack")                             and not top.endswith(".pth") and (LIB / top).exists():
                        found.add(LIB / top)
    return sorted(found)


def files(group):
    """Files and folders that belong to a group (what removing it moves to the Recycle Bin)."""
    if group == "ffmpeg":
        keep = {"yt-dlp.exe", "deno.exe", "exiftool"}
        return [p for p in MEDIA.iterdir() if p.name not in keep and not p.name.endswith((".old", ".part"))] \
            if MEDIA.exists() else []
    if group == "ytdlp":
        return [MEDIA / "yt-dlp.exe"]
    if group == "exiftool":
        return [MEDIA / "exiftool"]
    if group == "deno":
        return [MEDIA / "deno.exe"]
    if group == "transcription":
        return _transcription_files() + [MODEL]
    if group == "gpu":
        return [GPU]
    raise KeyError(group)


def installed(group):
    if group in BUNDLES:
        return all(installed(g) for g in BUNDLES[group])
    if group == "ffmpeg":
        return all((MEDIA / name).is_file() for name in FFMPEG_FILES) or using_system_ffmpeg()
    if group == "ytdlp":
        return (MEDIA / "yt-dlp.exe").is_file()
    if group == "exiftool":
        return (MEDIA / "exiftool" / "exiftool.exe").is_file()
    if group == "deno":
        return (MEDIA / "deno.exe").is_file() or system_tool("deno") is not None or system_tool("node") is not None
    if group == "transcription":
        return (LIB / "faster_whisper").is_dir() and (LIB / "ctranslate2").is_dir() \
            and all((MODEL / f["name"]).is_file() for f in LOCK["model"]["files"])
    if group == "gpu":
        return (GPU / "cublas64_12.dll").is_file() and (GPU / "cudnn64_9.dll").is_file()
    raise KeyError(group)


def missing(groups):
    return [group for group in expand(groups) if not installed(group)]


def nvidia_present():
    """True when an NVIDIA card is there (nvcuda.dll loads). FITA_FAKE_NO_NVIDIA=1 simulates a PC without one."""
    if os.environ.get("FITA_FAKE_NO_NVIDIA"):
        return False
    try:
        ctypes.WinDLL("nvcuda.dll")
        return True
    except OSError:
        return False


def size_on_disk(group):
    total = 0
    for group in BUNDLES.get(group, [group]):
        for path in files(group):
            if path.is_file():
                total += path.stat().st_size
            elif path.is_dir():
                total += sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return total


def version_of(group):
    """Installed version as short text; cached until the tool's file changes."""
    paths = {"ffmpeg": MEDIA / "ffmpeg.exe", "ytdlp": MEDIA / "yt-dlp.exe", "exiftool": MEDIA / "exiftool" / "exiftool.exe",
             "deno": MEDIA / "deno.exe"}
    path = paths.get(group)
    stamp = path.stat().st_mtime if path and path.exists() else None
    key = (group, stamp, using_system_ffmpeg() if group == "ffmpeg" else None)
    if key not in _VERSIONS:
        _VERSIONS[key] = _version_of(group)
    return _VERSIONS[key]


def _version_of(group):
    """Installed version as short text ('' when unknown or not installed)."""
    flags = subprocess.CREATE_NO_WINDOW

    def run(args):
        try:
            return subprocess.run(args, capture_output=True, text=True, timeout=30, creationflags=flags).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    if group == "ffmpeg":
        path = _tool("ffmpeg.exe") or (system_ffmpeg() or {}).get("path")
        text = run([str(path), "-version"]).splitlines()[:1] if path else []
        return text[0].replace("ffmpeg version ", "").split(" Copyright")[0].split("-")[0] if text else ""
    if group == "ytdlp":
        return run([str(MEDIA / "yt-dlp.exe"), "--version"]) if installed("ytdlp") else ""
    if group == "exiftool":
        return run([str(MEDIA / "exiftool" / "exiftool.exe"), "-ver"]) if installed("exiftool") else ""
    if group == "deno":
        path = _tool("deno.exe") or system_tool("deno")
        if path:
            return run([str(path), "--version"]).splitlines()[0].replace("deno ", "").split(" ")[0]
        node = system_tool("node")
        return "Node " + run([str(node), "--version"]).lstrip("v") if node else ""
    if group == "transcription":
        return LOCK["transcription"][0]["version"] if installed("transcription") else ""
    if group == "gpu":
        return LOCK["gpu"][0]["version"] if installed("gpu") else ""
    return ""


def where(group):
    """'local' (inside Fita), 'system' (found on the PC) or '' (absent)."""
    if group == "ffmpeg":
        if all((MEDIA / n).is_file() for n in FFMPEG_FILES):
            return "local"
        return "system" if using_system_ffmpeg() else ""
    if group == "deno":
        if (MEDIA / "deno.exe").is_file():
            return "local"
        return "system" if (system_tool("deno") or system_tool("node")) else ""
    return "local" if installed(group) else ""


def status(fast=False):
    """One dict per component for the setup assistant and the Components screen."""
    rows = []
    sysff = system_ffmpeg()
    from concurrent.futures import ThreadPoolExecutor
    if fast:
        versions = {g: "" for g in GROUPS}
    else:
        with ThreadPoolExecutor(6) as pool:  # each version check starts a program: do them side by side
            versions = dict(zip(GROUPS, pool.map(lambda g: version_of(g) if installed(g) else "", GROUPS)))
    for group, info in GROUPS.items():
        present = installed(group)
        row = {"id": group, "title": info["title"], "why": info["why"], "size": info["size"],
               "required": info["required"], "installed": present, "where": where(group),
               "version": versions[group], "disk": size_on_disk(group) if present and not fast else 0,
               "available": True, "note": ""}
        if group == "gpu" and not nvidia_present():
            row["available"] = False
            row["note"] = tr("Nenhuma placa NVIDIA encontrada neste PC.")
        if group == "ffmpeg" and sysff and where("ffmpeg") != "local":
            row["system"] = {"version": sysff["version"], "missing": sysff["missing"],
                             "usable": not sysff["missing"], "chosen": using_system_ffmpeg()}
        if group == "deno" and where("deno") == "system":
            row["note"] = tr("Encontrado no PC; não precisa baixar.")
        rows.append(row)
    return rows


def recycle(paths):
    """Move paths to the Windows Recycle Bin (nothing is deleted for good)."""
    import ctypes.wintypes as wt

    class FileOp(ctypes.Structure):
        _fields_ = [("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR), ("pTo", wt.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wt.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wt.LPCWSTR)]
    existing = [str(Path(p)) for p in paths if Path(p).exists()]
    if not existing:
        return
    op = FileOp(None, 3, "\0".join(existing) + "\0\0", None, 0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code or op.fAnyOperationsAborted:
        raise RuntimeError(tr("Não consegui mover para a lixeira (código {code}).", code=code))


def remove(group):
    for member in BUNDLES.get(group, [group]):
        recycle(files(member))


# ---------------------------------------------------------------- download helpers

def _context():
    """Verify TLS with the Windows certificate store (Python's bundled roots reject some mirrors)."""
    if str(LIB) not in sys.path:
        sys.path.insert(0, str(LIB))
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return ssl.create_default_context()


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT})


def _open(request, timeout=60):
    if isinstance(request, str):
        request = _request(request)
    return urllib.request.urlopen(request, timeout=timeout, context=_context())


def _json(url):
    with _open(url) as response:
        return json.load(response)


class Cancelled(Exception):
    """The user stopped a component install."""


class Progress:
    """Aggregate byte progress across all files of one install and forward it as (fraction, text)."""

    def __init__(self, total, callback, stop):
        self.total, self.done, self.callback, self.stop = max(1, total), 0, callback, stop
        self.label = ""

    def step(self, label):
        self.label = label
        self.report()

    def add(self, count):
        self.done += count
        self.report()

    def report(self):
        if self.stop is not None and self.stop.is_set():
            raise Cancelled
        if self.callback:
            self.callback(min(1.0, self.done / self.total),
                          f"{self.label} · {self.done / 1e6:,.0f} de {self.total / 1e6:,.0f} MB".replace(",", "."))


def download(url, target, progress, sha256=None):
    """Stream url to target, resuming a previous partial file, and verify the SHA-256 when given."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    start = partial.stat().st_size if partial.exists() else 0
    request = _request(url)
    if start:
        request.add_header("Range", f"bytes={start}-")
    with _open(request) as response:
        if start and response.status != 206:
            start = 0  # server ignored the range: start over
        progress.add(start)
        with open(partial, "ab" if start else "wb") as handle:
            while chunk := response.read(1 << 20):
                handle.write(chunk)
                progress.add(len(chunk))
    if sha256:
        digest = hashlib.sha256()
        with open(partial, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 24), b""):
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            partial.unlink()
            raise RuntimeError(tr("Download corrompido ({name}). Tente de novo.", name=target.name))
    partial.replace(target)
    return target


def _replace(staged, final):
    """Move a finished folder or file into place, keeping the previous one only until the move succeeds."""
    final.parent.mkdir(parents=True, exist_ok=True)
    backup = final.with_name(final.name + ".old")
    if backup.exists():
        shutil.rmtree(backup) if backup.is_dir() else backup.unlink()
    if final.exists():
        final.rename(backup)
    shutil.move(str(staged), str(final))
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True) if backup.is_dir() else backup.unlink(missing_ok=True)


# ---------------------------------------------------------------- groups

def _ffmpeg_asset():
    release = _json("https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest")
    assets = [(tuple(int(p) for p in m.group(1).split(".")), a) for a in release["assets"]
              if (m := FFMPEG_ASSET.match(a["name"]))]
    if not assets:
        raise RuntimeError(tr("Não achei o FFmpeg para Windows no BtbN/FFmpeg-Builds."))
    return max(assets, key=lambda item: item[0])[1]


def _exiftool_url():
    with _open("https://exiftool.org/ver.txt") as response:
        version = response.read().decode().strip()
    name = f"exiftool-{version}_64.zip"
    return name, f"https://sourceforge.net/projects/exiftool/files/{name}/download"


def _verify(path, argument):
    subprocess.run([str(path), argument], check=True, capture_output=True, timeout=60,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def install_ffmpeg(work, callback, stop):
    ffmpeg = _ffmpeg_asset()
    progress = Progress(ffmpeg["size"], callback, stop)
    staged = work / "media"
    staged.mkdir()
    progress.step("FFmpeg")
    archive = download(ffmpeg["browser_download_url"], work / ffmpeg["name"], progress)
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.namelist():
            name = member.rsplit("/", 1)[-1]
            if "/bin/" in member and name and name != "ffplay.exe":
                (staged / name).write_bytes(bundle.read(member))
            elif member.endswith("/LICENSE.txt"):
                (staged / "FFMPEG-LICENSE.txt").write_bytes(bundle.read(member))
    _verify(staged / "ffmpeg.exe", "-version")
    _verify(staged / "ffprobe.exe", "-version")
    MEDIA.mkdir(exist_ok=True)
    for item in staged.iterdir():
        _replace(item, MEDIA / item.name)


def install_ytdlp(work, callback, stop):
    progress = Progress(20_000_000, callback, stop)
    progress.step("yt-dlp")
    staged = download("https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe", work / "yt-dlp.exe",
                      progress)
    _verify(staged, "--version")
    MEDIA.mkdir(exist_ok=True)
    _replace(staged, MEDIA / "yt-dlp.exe")


def install_exiftool(work, callback, stop):
    exif_name, exif_url = _exiftool_url()
    progress = Progress(12_000_000, callback, stop)
    progress.step("ExifTool")
    archive = download(exif_url, work / exif_name, progress)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(work / "exif")
    top = next((work / "exif").iterdir())
    launcher = next(top.glob("exiftool*.exe"))
    launcher.rename(top / "exiftool.exe")
    _verify(top / "exiftool.exe", "-ver")
    MEDIA.mkdir(exist_ok=True)
    _replace(top, MEDIA / "exiftool")


def install_deno(work, callback, stop):
    progress = Progress(45_000_000, callback, stop)
    progress.step("Deno")
    archive = download("https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
                       work / "deno.zip", progress)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extract("deno.exe", work / "deno")
    _verify(work / "deno" / "deno.exe", "--version")
    MEDIA.mkdir(exist_ok=True)
    _replace(work / "deno" / "deno.exe", MEDIA / "deno.exe")


def install_transcription(work, callback, stop):
    wheels, files = LOCK["transcription"], LOCK["model"]["files"]
    progress = Progress(sum(w["size"] for w in wheels) + sum(f["size"] for f in files), callback, stop)
    staged = work / "lib"
    for wheel in wheels:
        progress.step(tr("Pacote {name}", name=wheel['name']))
        archive = download(wheel["url"], work / wheel["url"].rsplit("/", 1)[-1], progress, wheel["sha256"])
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(staged)
        archive.unlink()
    model = work / "turbo"
    for item in files:
        progress.step(tr("Modelo {name}", name=item['name']))
        download(item["url"], model / item["name"], progress, item["sha256"])
    LIB.mkdir(exist_ok=True)
    for item in staged.iterdir():
        _replace(item, LIB / item.name)
    _replace(model, MODEL)


def install_gpu(work, callback, stop):
    wheels = LOCK["gpu"]
    progress = Progress(sum(w["size"] for w in wheels), callback, stop)
    staged = work / "gpu"
    staged.mkdir()
    for wheel in wheels:
        progress.step(wheel["name"])
        archive = download(wheel["url"], work / wheel["url"].rsplit("/", 1)[-1], progress, wheel["sha256"])
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.namelist():
                name = member.rsplit("/", 1)[-1]
                if re.fullmatch(r"(cublas|cublasLt|cudnn\w*)64_\d+\.dll", name):
                    (staged / name).write_bytes(bundle.read(member))
                elif name.upper().startswith("LICENSE") and ".dist-info/" in member:
                    (staged / f"LICENSE-{wheel['name']}.txt").write_bytes(bundle.read(member))
        archive.unlink()
    _replace(staged, GPU)


INSTALLERS = {"ffmpeg": install_ffmpeg, "ytdlp": install_ytdlp, "exiftool": install_exiftool, "deno": install_deno,
              "transcription": install_transcription, "gpu": install_gpu}


def install(group, callback=None, stop=None):
    """Download and install one group (or a bundle such as "base"). callback(fraction, text) reports progress."""
    if group in BUNDLES:
        parts = BUNDLES[group]
        for index, part in enumerate(parts):
            install(part, (lambda f, t, i=index: callback((i + f) / len(parts), t)) if callback else None, stop)
        return
    cache = ROOT / ".fita-downloads"
    cache.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"{group}-", dir=cache))
    try:
        INSTALLERS[group](work, callback, stop)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        try:
            cache.rmdir()  # only when empty
        except OSError:
            pass
