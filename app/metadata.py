"""Read and remove file metadata. ExifTool for images, PDF and MP4/MOV; FFmpeg for other video and audio."""
import json
from pathlib import Path
import subprocess
import tempfile

import backend
from i18n import tr

EXIFTOOL = backend.ROOT / "media" / "exiftool" / "exiftool.exe"
# ExifTool can rewrite these without touching the image or video data.
EXIF_WRITE = {".jpg", ".jpeg", ".jfif", ".png", ".tif", ".tiff", ".webp", ".heic", ".heif", ".avif", ".gif", ".jxl",
              ".pdf", ".mp4", ".m4v", ".mov", ".3gp", ".3g2", ".psd", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".orf",
              ".rw2", ".raf", ".jp2", ".eps", ".ai"}
FFMPEG_WRITE = backend.MEDIA_EXTENSIONS - EXIF_WRITE
SUPPORTED = EXIF_WRITE | FFMPEG_WRITE
# Groups that describe the file itself (size, dates on disk, decoded dimensions) rather than stored metadata.
TECHNICAL = ("handlertype", "handlervendorid", "handlerdescription", "copyrightflag", "encodingprocess")
FILE_GROUPS = {"ExifTool", "System", "File", "Composite"}
SENSITIVE = ("gps", "latitude", "longitude", "location", "city", "country", "make", "model", "serial", "lens",
             "artist", "author", "creator", "owner", "copyright", "byline", "software", "creatortool", "producer",
             "datetimeoriginal", "createdate", "modifydate", "comment", "description", "title", "keywords",
             "user", "email", "phone", "address", "camera", "device", "encoder", "handler")


def run(arguments, timeout=120):
    result = subprocess.run([str(EXIFTOOL), *arguments], capture_output=True, timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode, result.stdout.decode("utf-8", errors="replace"), result.stderr.decode("utf-8", errors="replace")


def read(path):
    """Return [(group, tag, value, sensitive)] of stored metadata (file-system properties left out)."""
    code, out, err = run(["-j", "-G1", "-a", "-charset", "filename=utf8", "-api", "largefilesupport=1", str(path)])
    if code and not out.strip():
        raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else tr("ExifTool não leu o arquivo."))
    data = json.loads(out)[0]
    rows = []
    for key, value in data.items():
        if ":" not in key:
            continue
        group, tag = key.split(":", 1)
        if group in FILE_GROUPS:
            continue
        if isinstance(value, (list, dict)):
            value = json.dumps(value, ensure_ascii=False)
        text = str(value)
        if text.startswith("(Binary data"):
            text = text.replace("(Binary data", tr("(dados binários")).replace("use -b option to extract)", ")")
        lowered = f"{group}{tag}".lower()
        empty = text.strip() in ("", "0", "False", "0000:00:00 00:00:00", "Unknown", "(none)")
        personal = not empty and not lowered.endswith(TECHNICAL) and any(word in lowered for word in SENSITIVE)
        rows.append((group, tag, text[:300], personal))
    return rows


def unique(path):
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


def clean(path, folder, stop, keep_orientation=True):
    """Write a metadata-free copy into folder. Returns (output, personal fields before, after, method)."""
    path, folder = Path(path), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    before = sum(row[3] for row in read(path))
    destination = unique(folder / path.name)
    suffix = path.suffix.lower()
    if suffix in EXIF_WRITE:
        arguments = ["-all="]
        if suffix in (".mp4", ".m4v", ".mov", ".3gp", ".3g2"):
            arguments += ["-time:all="]  # required QuickTime dates cannot go, so they are zeroed
        elif keep_orientation and suffix != ".pdf":
            # Keep what changes how the picture looks: rotation and colour profile.
            arguments += ["-tagsFromFile", "@", "-Orientation", "-ICC_Profile", "-ColorSpaceTags"]
        code, _, err = run([*arguments, "-charset", "filename=utf8", "-o", str(destination), str(path)])
        if code or not destination.exists():
            raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else tr("ExifTool não conseguiu limpar."))
        method = tr("ExifTool, sem recompressão")
    else:
        info = backend.probe(path)
        if not info:
            raise RuntimeError(tr("Formato não suportado."))
        maps = ["-map", "0"] if info.kind == "video" else ["-map", "0:a"]  # audio: drop embedded cover art
        with tempfile.TemporaryDirectory(prefix=".fita-", dir=folder) as staging:
            draft = Path(staging) / destination.name
            backend.run_ffmpeg(["-i", str(path), *maps, "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1",
                                "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
                                str(draft)], stop)
            draft.rename(destination)
        method = tr("FFmpeg, streams copiados sem recompressão")
    after = sum(row[3] for row in read(destination))
    return destination, before, after, method
