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
from i18n import tr

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "media"
LIB = Path(__file__).with_name("lib")
MODEL = ROOT / "models" / "turbo"
GPU = ROOT / "gpu"
LOCK = json.loads(Path(__file__).with_name("components_lock.json").read_text(encoding="utf-8"))
USER_AGENT = "Fita (https://github.com/rajadomesmo/fita)"
FFMPEG_ASSET = re.compile(r"^ffmpeg-n(\d+(?:\.\d+)*)-latest-win64-gpl-shared-[\d.]+\.zip$")

GROUPS = {
    "base": {"title": tr("FFmpeg, yt-dlp e ExifTool"), "size": 130_000_000,
             "why": tr("converter, comprimir, baixar e ler metadados")},
    "transcription": {"title": tr("Transcrição (Whisper large-v3-turbo)"),
                      "size": sum(w["size"] for w in LOCK["transcription"])
                      + sum(f["size"] for f in LOCK["model"]["files"]),
                      "why": tr("transcrever vídeo e áudio offline")},
    "gpu": {"title": tr("Aceleração NVIDIA (cuBLAS e cuDNN)"), "size": sum(w["size"] for w in LOCK["gpu"]),
            "why": tr("transcrever várias vezes mais rápido na placa NVIDIA")},
}


class Cancelled(Exception):
    pass


def installed(group):
    if group == "base":
        return all((MEDIA / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe", "yt-dlp.exe")) \
            and (MEDIA / "exiftool" / "exiftool.exe").is_file()
    if group == "transcription":
        return (LIB / "faster_whisper").is_dir() and (LIB / "ctranslate2").is_dir() \
            and all((MODEL / f["name"]).is_file() for f in LOCK["model"]["files"])
    if group == "gpu":
        return (GPU / "cublas64_12.dll").is_file() and (GPU / "cudnn64_9.dll").is_file()
    raise KeyError(group)


def missing(groups):
    return [group for group in groups if not installed(group)]


def nvidia_present():
    """True when the NVIDIA driver is installed (nvcuda.dll loads)."""
    try:
        ctypes.WinDLL("nvcuda.dll")
        return True
    except OSError:
        return False


def size_on_disk(group):
    paths = {"base": [MEDIA], "transcription": [LIB, MODEL], "gpu": [GPU]}[group]
    return sum(f.stat().st_size for path in paths if path.exists() for f in path.rglob("*") if f.is_file())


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


def install_base(work, callback, stop):
    ffmpeg = _ffmpeg_asset()
    exif_name, exif_url = _exiftool_url()
    progress = Progress(ffmpeg["size"] + 24_000_000 + 12_000_000, callback, stop)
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
    progress.step("yt-dlp")
    download("https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe", staged / "yt-dlp.exe",
             progress)
    progress.step("ExifTool")
    archive = download(exif_url, work / exif_name, progress)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(work / "exif")
    top = next((work / "exif").iterdir())
    launcher = next(top.glob("exiftool*.exe"))
    launcher.rename(top / "exiftool.exe")
    shutil.move(str(top), str(staged / "exiftool"))
    for tool in ("ffmpeg.exe", "ffprobe.exe", "yt-dlp.exe"):
        subprocess.run([str(staged / tool), "-version" if tool != "yt-dlp.exe" else "--version"], check=True,
                       capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    MEDIA.mkdir(exist_ok=True)
    for item in staged.iterdir():
        _replace(item, MEDIA / item.name)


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


INSTALLERS = {"base": install_base, "transcription": install_transcription, "gpu": install_gpu}


def install(group, callback=None, stop=None):
    """Download and install one group. callback(fraction, text) reports progress; stop is a threading.Event."""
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
