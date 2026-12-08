"""Format converter for the everyday cases: OGG/WAV → MP3, MKV → MP4 and friends. Uses the bundled FFmpeg."""
from pathlib import Path
import subprocess
import tempfile

import backend
from i18n import tr

AUDIO_TARGETS = {
    "mp3": ("MP3 · 320 kbps", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    "wav": (tr("WAV · 16 bits"), ["-c:a", "pcm_s16le"]),
    "m4a": (tr("M4A · AAC 256 kbps"), ["-c:a", "aac", "-b:a", "256k"]),
    "ogg": (tr("OGG · Vorbis"), ["-c:a", "libvorbis", "-q:a", "6"]),
    "opus": (tr("Opus · 160 kbps"), ["-c:a", "libopus", "-b:a", "160k"]),
    "flac": (tr("FLAC · sem perda"), ["-c:a", "flac"]),
}
VIDEO_TARGETS = {
    "mp4": tr("MP4 · abre em tudo"),
    "mkv": "MKV",
    "mov": "MOV",
    "webm": "WEBM",
    "gif": tr("GIF animado"),
}
# Codec names as PyAV reports them (decoder names included).
MP4_VIDEO = {"h264", "hevc"}
MOV_VIDEO = MP4_VIDEO | {"prores", "mjpeg"}
WEBM_VIDEO = {"vp8", "vp9", "libvpx", "libvpx-vp9", "av1", "libdav1d", "libaom-av1"}
WEBM_AUDIO = {"opus", "vorbis"}
CPU = ["-threads", "4"]
# Audio already in the requested codec is copied instead of re-encoded.
SAME_AUDIO = {"mp3": {"mp3", "mp3float"}, "m4a": {"aac"}, "opus": {"opus"}, "ogg": {"vorbis"}, "flac": {"flac"}}
_nvenc = None


def targets_for(kind):
    """Output choices for a file kind (an audio file cannot become a video)."""
    audio = {key: label for key, (label, _) in AUDIO_TARGETS.items()}
    if kind == "audio":
        return audio
    return {**VIDEO_TARGETS, **{key: tr("Só áudio · {label}", label=label) for key, label in audio.items()}}


def nvenc_available():
    global _nvenc
    if _nvenc is None:
        try:
            result = subprocess.run(
                [str(backend.FFMPEG), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                 "color=s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
            _nvenc = result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _nvenc = False
    return _nvenc


def h264_args(info):
    if nvenc_available():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0",
                "-pix_fmt", "yuv420p", "-profile:v", "high"]
    # LGPL build: no libx264. OpenH264 is bitrate-only, so pick a generous rate for the resolution.
    pixels = max(1, info.width * info.height)
    rate = max(2000, min(20000, int(pixels * max(info.fps, 24) * 0.12 / 1000)))
    return ["-c:v", "libopenh264", "-b:v", f"{rate}k", "-pix_fmt", "yuv420p", *CPU]


def audio_copy_or(info, allowed, fallback):
    args = []
    for index, (name, _, _) in enumerate(info.audio):
        args += [f"-c:a:{index}", "copy"] if name in allowed else [f"-c:a:{index}", *fallback]
    return args


def video_plan(info, target):
    """Return (ffmpeg args after input, short description)."""
    maps = ["-map", "0:V:0?", "-map", "0:a?"]
    if target == "mkv":
        return ["-map", "0", "-c", "copy"], tr("copiado sem perda")
    if target == "gif":
        width = min(info.width or 480, 480)
        graph = (f"fps=12,scale={width}:-1:flags=lanczos,split[a][b];"
                 f"[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")
        return ["-filter_threads", "2", "-filter_complex", graph, "-an", "-loop", "0"], tr("GIF {width}px, 12 fps", width=width)
    if target == "webm":
        copy = info.video_codec in WEBM_VIDEO
        video = ["-c:v", "copy"] if copy else ["-c:v", "libsvtav1", "-preset", "8", "-crf", "30"]
        audio = audio_copy_or(info, WEBM_AUDIO, ["libopus", "-b:a", "160k"])
        return [*maps, *video, *audio, *CPU], tr("vídeo copiado") if copy else tr("vídeo recodificado em AV1")
    allowed = MP4_VIDEO if target == "mp4" else MOV_VIDEO
    copy = info.video_codec in allowed
    video = ["-c:v", "copy"] if copy else h264_args(info)
    if copy and info.video_codec == "hevc":
        video += ["-tag:v", "hvc1"]
    audio = audio_copy_or(info, backend.MP4_AUDIO, ["aac", "-b:a", "256k"])
    subs, _, _ = backend.subtitle_plan(info)
    return ([*maps, *video, *audio, *subs, "-movflags", "+faststart"],
            tr("copiado sem perda (instantâneo)") if copy else tr("vídeo recodificado em H.264"))


def unique(path):
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


def convert(source, info, target, folder, stop, progress=None):
    """Convert one file. Returns (output path, description)."""
    source, folder = Path(source), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    destination = unique(folder / f"{source.stem}.{target}")
    if target in AUDIO_TARGETS:
        if not info.audio:
            raise RuntimeError(tr("O arquivo não tem faixa de áudio."))
        codec = info.audio[0][0]
        if codec in SAME_AUDIO.get(target, ()):
            args = ["-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "0", "-c:a", "copy"]
            description = tr("áudio copiado sem perda")
        else:
            args = ["-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "0", *AUDIO_TARGETS[target][1]]
            description = AUDIO_TARGETS[target][0]
    else:
        if info.kind != "video":
            raise RuntimeError(tr("Áudio não vira vídeo. Escolha um formato de áudio."))
        args, description = video_plan(info, target)
    with tempfile.TemporaryDirectory(prefix=".fita-", dir=folder) as staging:
        draft = Path(staging) / destination.name
        try:
            backend.run_ffmpeg(["-i", str(source), *args, str(draft)], stop, progress=progress,
                               duration=info.duration)
        except RuntimeError:
            if target in ("mp4", "mov") and "copy" in args:
                # Stream copy can fail on odd timestamps; re-encode instead.
                args = [*["-map", "0:V:0?", "-map", "0:a?"], *h264_args(info), "-c:a", "aac", "-b:a", "256k",
                        "-movflags", "+faststart"]
                draft.unlink(missing_ok=True)
                backend.run_ffmpeg(["-i", str(source), *args, str(draft)], stop, progress=progress,
                                   duration=info.duration)
                description = tr("vídeo recodificado em H.264")
            else:
                raise
        if stop.is_set():
            raise backend.Cancelled
        draft.rename(destination)
    return destination, description
