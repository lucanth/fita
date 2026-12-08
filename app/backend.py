from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from threading import Event, Lock, Thread
from types import SimpleNamespace
import ctypes
import json
import os
import subprocess
import sys
import tempfile

from igao import AUDIO_EXTENSIONS, MEDIA_EXTENSIONS, VIDEO_EXTENSIONS, transcript_worker
from i18n import tr


ROOT = Path(__file__).resolve().parents[1]
FFMPEG = ROOT / "media" / "ffmpeg.exe"
FFPROBE = ROOT / "media" / "ffprobe.exe"
MODEL = ROOT / "models" / "turbo"
TITLES = {"md": tr("Transcrição"), "wav": "WAV", "mp3": "MP3", "frames": tr("Quadros"), "compress": tr("Compressão")}
VIDEO_ONLY = {"frames", "compress"}

# Compression levels: 1 = least loss, 5 = smallest file.
LEVELS = {
    1: (tr("Mínima perda"), tr("Visualmente idêntico ao original")),
    2: (tr("Leve"), tr("Diferença imperceptível na maioria das cenas")),
    3: (tr("Equilibrada"), tr("Perda pequena em detalhes finos")),
    4: (tr("Forte"), tr("Perda visível em cenas com muito movimento")),
    5: (tr("Máxima"), tr("Arquivo mínimo, perda clara de detalhes")),
}
CODECS = {
    "av1": (tr("AV1 · menor arquivo (CPU)"), {1: 24, 2: 29, 3: 34, 4: 40, 5: 46}),
    "hevc_nvenc": (tr("H.265 · rápido (GPU NVIDIA)"), {1: 20, 2: 24, 3: 28, 4: 32, 5: 37}),
    "h264_nvenc": (tr("H.264 · máxima compatibilidade (GPU)"), {1: 19, 2: 23, 3: 27, 4: 31, 5: 36}),
}
MP4_AUDIO = {"aac", "mp3", "mp3float", "ac3", "eac3", "alac", "opus", "flac"}
TEXT_SUBTITLES = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
AAC_RATE = 256


@dataclass(frozen=True)
class Job:
    action: str
    source: Path
    target: Path


@dataclass(frozen=True)
class Compression:
    level: int = 1
    codec: str = "av1"
    target_mb: float | None = None
    measure: bool = True


@dataclass(frozen=True)
class Options:
    interval: Decimal = Decimal("0.1")
    language: str = "auto"
    mp3_rate: int = 320
    device: str = "auto"
    compression: Compression = field(default_factory=Compression)
    frame_format: str = "jpg"   # jpg (max quality) | webp | avif (smallest; measured 07/12/2026)


@dataclass(frozen=True)
class MediaInfo:
    kind: str
    duration: float
    size: int
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    pix_fmt: str = ""
    audio: tuple = ()
    subtitles: tuple = ()


class Cancelled(Exception):
    pass


def ensure_deps():
    dependencies = Path(__file__).with_name("lib")
    if str(dependencies) not in sys.path:
        sys.path.insert(0, str(dependencies))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def _rate(text):
    try:
        top, _, bottom = (text or "0/1").partition("/")
        return float(top) / float(bottom or 1) if float(bottom or 1) else 0.0
    except ValueError:
        return 0.0


def probe(path):
    """Read stream layout with FFprobe. Returns None when the file has no usable media."""
    path = Path(path)
    try:
        result = subprocess.run(
            [str(FFPROBE), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        data = json.loads(result.stdout.decode("utf-8", errors="replace") or "{}")
        size = path.stat().st_size
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    streams = data.get("streams") or []
    kind = lambda s, name: s.get("codec_type") == name
    videos = [s for s in streams if kind(s, "video") and not s.get("disposition", {}).get("attached_pic")]
    audios = [s for s in streams if kind(s, "audio")]
    duration = float(data.get("format", {}).get("duration") or 0)
    if not duration:
        duration = max((float(s["duration"]) for s in streams if s.get("duration")), default=0.0)
    audio = tuple((s.get("codec_name", ""), int(s.get("bit_rate") or 0), int(s.get("channels") or 0))
                  for s in audios)
    subtitles = tuple(s.get("codec_name", "") for s in streams if kind(s, "subtitle"))
    if videos:
        video = videos[0]
        fps = _rate(video.get("avg_frame_rate")) or _rate(video.get("r_frame_rate"))
        return MediaInfo("video", duration, size, int(video.get("width") or 0), int(video.get("height") or 0),
                         fps, video.get("codec_name", ""), video.get("pix_fmt") or "", audio, subtitles)
    if audios:
        return MediaInfo("audio", duration, size, audio=audio)
    return None


def human_size(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            break
        value /= 1024
    digits = 0 if unit in ("B", "KB") or value >= 100 else 1 if value >= 10 else 2
    return f"{value:.{digits}f} {unit}".replace(".", ",")


def human_duration(seconds):
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def vmaf_verdict(score):
    if score >= 95:
        return tr("perda imperceptível")
    if score >= 90:
        return tr("perda quase imperceptível")
    if score >= 80:
        return tr("leve perda visível")
    return tr("perda visível")


def plan_jobs(sources, output, actions, kinds):
    """Build jobs; tasks that do not apply to a file type are returned as skipped."""
    if not sources or not actions:
        raise ValueError(tr("Adicione arquivos e marque pelo menos uma tarefa."))
    used = set()
    jobs, skipped = [], []
    for source in sources:
        kind = kinds.get(source)
        if not source.is_file() or kind not in ("video", "audio"):
            raise ValueError(tr("Arquivo de mídia inválido: {name}", name=source.name))
        basename = source.stem
        if basename.casefold() in used:
            basename = source.name
        suffix = 2
        candidate = basename
        while candidate.casefold() in used:
            candidate = f"{basename} ({suffix})"
            suffix += 1
        used.add(candidate.casefold())
        for action in actions:
            if action in VIDEO_ONLY and kind != "video":
                skipped.append((action, source))
                continue
            if action == "frames":
                target = output / tr("Quadros") / candidate
            elif action == "compress":
                target = output / tr("Comprimidos") / f"{candidate}.mp4"
            else:
                folder = tr("Transcrições") if action == "md" else tr("Áudio")
                target = output / folder / f"{candidate}.{action}"
            jobs.append(Job(action, source, target))
    if not jobs:
        raise ValueError(tr("Nenhuma tarefa se aplica aos arquivos. Quadros e compressão exigem vídeo."))
    return jobs, skipped


def run_ffmpeg(arguments, stop, *, progress=None, duration=0.0, cwd=None, overwrite=False):
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-nostdin", "-y" if overwrite else "-n"]
    if progress:
        command += ["-progress", "pipe:1", "-nostats"]
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(
            [*command, *arguments], cwd=cwd,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if progress else subprocess.DEVNULL,
            stderr=errors, creationflags=subprocess.CREATE_NO_WINDOW,
        ) as process:
            reader = None
            if progress:
                def read():
                    for raw in process.stdout:
                        key, _, value = raw.decode("ascii", errors="ignore").strip().partition("=")
                        if key == "out_time_us" and value.isdigit() and duration > 0:
                            progress(min(1.0, int(value) / 1_000_000 / duration))
                reader = Thread(target=read, daemon=True)
                reader.start()
            while process.poll() is None:
                if stop.wait(0.2):
                    process.kill()
                    process.wait()
                    raise Cancelled
            if reader:
                reader.join(2)
        if process.returncode:
            errors.seek(0)
            lines = [line for line in errors.read(65536).decode("utf-8", errors="replace").splitlines()
                     if line.strip() and not line.startswith("Svt[")]
            details = "\n".join(lines[-6:]).strip()
            raise RuntimeError(details or tr("FFmpeg encerrou com código {returncode}.", returncode=process.returncode))


def publish(draft, destination):
    try:
        draft.rename(destination)
    except FileExistsError:
        return tr("Já existe. Arquivo mantido.")
    return None


# Settings from the 07/12/2026 bench (1080p lecture video, vs lossless PNG): JPG q3 81 KB SSIM 0.998;
# WebP q85 42 KB SSIM 0.997; AVIF q50 30-37 KB SSIM 0.996. ffmpeg's image2 ".avif" is raw AV1 (not a
# readable image), so AVIF goes through Pillow/libavif.
FRAME_SETTINGS = {"webp": {"format": "WEBP", "quality": 85, "method": 4},
                  "avif": {"format": "AVIF", "quality": 50, "speed": 8, "max_threads": 1}}


def encode_frames(source, input_args, select, folder, frame_format, stop, workers=4):
    """Stream raw RGB frames out of FFmpeg and encode them with Pillow on up to 4 threads."""
    ensure_deps()
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image

    import io
    # Frame size as FFmpeg delivers it (after autorotate), read from one PNG frame.
    first = subprocess.run([str(FFMPEG), "-hide_banner", "-loglevel", "error", "-nostdin", *input_args, *select,
                            "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        width, height = Image.open(io.BytesIO(first.stdout)).size
    except Exception:
        raise RuntimeError(tr("Não consegui ler o tamanho do vídeo.")) from None
    frame_bytes = width * height * 3
    settings = FRAME_SETTINGS[frame_format]
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-nostdin", *input_args, *select,
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)

    def save(index, data):
        Image.frombytes("RGB", (width, height), data).save(folder / f"quadro_{index:06d}.{frame_format}", **settings)

    try:
        with ThreadPoolExecutor(workers) as pool:
            pending, index = [], 0
            while True:
                if stop.is_set():
                    raise Cancelled
                data = process.stdout.read(frame_bytes)
                if len(data) < frame_bytes:
                    break
                pending.append(pool.submit(save, index, data))
                index += 1
                if len(pending) >= workers * 2:  # bounded memory: ~8 frames in flight
                    pending.pop(0).result()
            for future in pending:
                future.result()
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
    if process.returncode not in (0, None) and not stop.is_set() and index == 0:
        raise RuntimeError(tr("FFmpeg não conseguiu ler os quadros."))


def media_job(job, options, stop):
    if stop.is_set():
        raise Cancelled
    if job.target.exists():
        return tr("Já existe. Resultado mantido.")
    job.target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".fita-", dir=job.target.parent) as staging:
        temporary = Path(staging)
        input_args = ["-threads", "1", "-i", str(job.source)]
        if job.action == "frames":
            draft = temporary / "quadros"
            draft.mkdir()
            with localcontext() as context:
                context.prec = 12
                rate = Decimal(1) / options.interval
            select = ["-map", "0:V:0", "-an", "-sn", "-dn", "-filter_threads", "1",
                      "-vf", f"setpts=PTS-STARTPTS,fps={rate:f}:start_time=0:round=up:eof_action=pass"]
            if options.frame_format == "jpg":
                run_ffmpeg([*input_args, *select, "-c:v", "mjpeg", "-threads", "1", "-q:v", "3",
                            "-start_number", "0", str(draft / "quadro_%06d.jpg")], stop)
            else:
                encode_frames(job.source, input_args, select, draft, options.frame_format, stop)
            extension = options.frame_format
            count = sum(1 for _ in draft.glob(f"quadro_*.{extension}"))
            if not count:
                raise RuntimeError(tr("Nenhum quadro gerado."))
            message = tr("{count} quadros {upper}.", count=count, upper=extension.upper())
        else:
            draft = temporary / job.target.name
            codec = ["-c:a", "pcm_f32le"] if job.action == "wav" else [
                "-c:a", "libmp3lame", "-b:a", f"{options.mp3_rate}k",
                "-ac", "2",
            ]
            run_ffmpeg([*input_args, "-map", "0:a:0", "-vn", "-sn", "-dn", *codec, str(draft)], stop)
            message = tr("Áudio {upper} salvo.", upper=job.action.upper())
        if stop.is_set():
            raise Cancelled
        return publish(draft, job.target) or message


# ---------------------------------------------------------------- compression

def video_args(compression, info, bitrate_k=None):
    codec = compression.codec
    quality = CODECS[codec][1][compression.level]
    if codec == "av1":
        args = ["-c:v", "libsvtav1", "-preset", "6", "-pix_fmt", "yuv420p10le",
                "-svtav1-params", "enable-overlays=1:scd=1"]
        args += ["-b:v", f"{bitrate_k}k"] if bitrate_k else ["-crf", str(quality)]
        return args
    if bitrate_k:
        # Size target: constant bitrate lands on the target; the 2-pass "fullres" mode only slows it down.
        args = ["-c:v", codec, "-preset", "p5", "-tune", "hq", "-multipass", "qres", "-rc-lookahead", "32",
                "-spatial-aq", "1", "-bf", "3", "-b_ref_mode", "middle",
                "-rc", "cbr", "-b:v", f"{bitrate_k}k", "-maxrate", f"{bitrate_k}k", "-bufsize", f"{bitrate_k * 2}k"]
    else:
        args = ["-c:v", codec, "-preset", "p7", "-tune", "hq", "-multipass", "fullres", "-rc-lookahead", "32",
                "-spatial-aq", "1", "-temporal-aq", "1", "-bf", "3", "-b_ref_mode", "middle",
                "-rc", "vbr", "-cq", str(quality), "-b:v", "0"]
    if codec == "hevc_nvenc":
        args += ["-tag:v", "hvc1", "-pix_fmt", "p010le" if high_depth(info) else "yuv420p"]
    else:
        args += ["-pix_fmt", "yuv420p", "-profile:v", "high"]
    return args


def high_depth(info):
    return any(mark in info.pix_fmt for mark in ("10", "12", "16"))


def audio_plan(info, rate_k=None):
    """Return ffmpeg audio args, estimated audio bitrate (kbps) and a description.

    rate_k forces every track to AAC at that bitrate (used when the audio alone eats the size target).
    """
    args, total, copied, encoded = [], 0, 0, 0
    for index, (name, rate, _) in enumerate(info.audio):
        if rate_k:
            args += [f"-c:a:{index}", "aac", f"-b:a:{index}", f"{rate_k}k"]
            total += rate_k
            encoded += 1
        elif name in MP4_AUDIO:
            args += [f"-c:a:{index}", "copy"]
            total += (rate or 192_000) / 1000
            copied += 1
        else:
            args += [f"-c:a:{index}", "aac", f"-b:a:{index}", f"{AAC_RATE}k"]
            total += AAC_RATE
            encoded += 1
    if not info.audio:
        text = tr("sem faixa de áudio")
    elif encoded:
        text = tr("áudio convertido para AAC {AAC_RATE} kbps (perda inaudível)", AAC_RATE=rate_k or AAC_RATE)
        if copied:
            text += tr("; {copied} faixa(s) copiada(s) sem perda", copied=copied)
    else:
        text = tr("áudio copiado sem perda")
    return args, total, text


def subtitle_plan(info):
    args, kept, dropped = [], 0, 0
    for index, name in enumerate(info.subtitles):
        if name in TEXT_SUBTITLES:
            args += ["-map", f"0:s:{index}", f"-c:s:{kept}", "mov_text"]
            kept += 1
        else:
            dropped += 1
    return args, kept, dropped


def target_bitrate(compression, info, audio_k):
    if not compression.target_mb:
        return None
    if info.duration <= 0:
        raise RuntimeError(tr("Duração desconhecida; use o modo por nível de qualidade."))
    total_k = compression.target_mb * 1024 * 1024 * 8 / 1000 * 0.97 / info.duration
    video_k = int(total_k - audio_k)
    if video_k < 150:
        minimum = (150 + audio_k) * info.duration * 1000 / 8 / 0.97 / 1024 / 1024
        raise RuntimeError(tr("Tamanho final pequeno demais para este vídeo. Mínimo aceitável: {minimum:.0f} MB.", minimum=minimum))
    return video_k


COPYABLE_VIDEO = {"h264", "hevc", "av1", "vp9", "mpeg4"}


def target_plan(compression, info):
    """Decide audio, video bitrate and whether the video can be copied for a size target.

    Returns (audio_args, audio_k, audio_text, bitrate_k, copy_video). bitrate_k is None without a target.
    """
    audio_args, audio_k, audio_text = audio_plan(info)
    if not compression.target_mb:
        return audio_args, audio_k, audio_text, None, False
    if info.duration <= 0:
        raise RuntimeError(tr("Duração desconhecida; use o modo por nível de qualidade."))
    total_k = compression.target_mb * 1024 * 1024 * 8 / 1000 * 0.97 / info.duration
    if info.audio and audio_k > 96 * len(info.audio) and audio_k > total_k * 0.15:
        audio_args, audio_k, audio_text = audio_plan(info, rate_k=96)
    source_video_k = max(info.size * 8 / 1000 / info.duration - sum((r or 0) for _, r, _ in info.audio) / 1000, 0)
    if source_video_k and source_video_k + audio_k <= total_k and info.video_codec in COPYABLE_VIDEO:
        return audio_args, audio_k, audio_text, None, True
    return audio_args, audio_k, audio_text, target_bitrate(compression, info, audio_k), False


def measure_vmaf(encoded, reference, stop, *, start=None, length=None, progress=None, duration=0.0,
                 frames=0):
    """Compare the encoded video with the source and return VMAF mean and worst frame."""
    with tempfile.TemporaryDirectory(prefix=".fita-vmaf-") as folder:
        seek = ["-ss", f"{start:.3f}", "-t", f"{length:.3f}"] if start is not None else []
        subsample = max(1, frames // 1800)
        threads = max(2, min(8, (os.cpu_count() or 4)))
        # Sync by frame index: container timestamp rounding can shift frames by one.
        graph = ("[0:v:0]settb=1/1000,setpts=N*40,format=yuv420p10le[d];"
                 "[1:v:0]settb=1/1000,setpts=N*40,format=yuv420p10le[r];"
                 f"[d][r]libvmaf=n_threads={threads}:n_subsample={subsample}:log_fmt=json:log_path=vmaf.json")
        run_ffmpeg(["-i", str(encoded), *seek, "-i", str(reference), "-lavfi", graph, "-f", "null", "-"],
                   stop, progress=progress, duration=duration, cwd=folder)
        data = json.loads((Path(folder) / "vmaf.json").read_text(encoding="utf-8"))
        pooled = data["pooled_metrics"]["vmaf"]
        return float(pooled["mean"]), float(pooled["min"])


def loss_report(info, compression, audio_text, subs_kept, subs_dropped):
    items = [tr("resolução {width}×{height} e {fps:.3g} fps mantidas", width=info.width, height=info.height, fps=info.fps).replace(".", ","), audio_text]
    if high_depth(info) and compression.codec == "h264_nvenc":
        items.append(tr("cor reduzida de 10 para 8 bits (HDR não preservado)"))
    if subs_kept:
        items.append(tr("{subs_kept} legenda(s) mantida(s)", subs_kept=subs_kept))
    if subs_dropped:
        items.append(tr("{subs_dropped} legenda(s) em imagem não incluída(s)", subs_dropped=subs_dropped))
    return items


REPORT_LOCK = Lock()


def write_report(folder, line):
    with REPORT_LOCK:
        with open(folder / tr("relatório de compressão.txt"), "a", encoding="utf-8") as report:
            report.write(line + "\n")


def compress_job(job, options, stop, emit):
    if stop.is_set():
        raise Cancelled
    if job.target.exists():
        return tr("Já existe. Resultado mantido.")
    compression = options.compression
    info = probe(job.source)
    if not info or info.kind != "video":
        raise RuntimeError(tr("O arquivo não tem faixa de vídeo."))
    job.target.parent.mkdir(parents=True, exist_ok=True)
    audio_args, audio_k, audio_text, bitrate, copy_video = target_plan(compression, info)
    subtitle_args, subs_kept, subs_dropped = subtitle_plan(info)
    share = 0.8 if compression.measure else 1.0
    target_bytes = compression.target_mb * 1024 * 1024 if compression.target_mb else None
    warning = ""

    def encode_progress(value):
        emit(job, "progress", value * share)

    def encode(draft, rate_k):
        video = ["-c:v", "copy"] if copy_video else video_args(compression, info, rate_k)
        run_ffmpeg([
            "-i", str(job.source), "-map", "0:v:0", "-map", "0:a?", *subtitle_args, "-dn",
            "-map_metadata", "0", "-map_chapters", "0",
            "-fps_mode", "passthrough", *video, *audio_args,
            "-movflags", "+faststart", str(draft),
        ], stop, progress=encode_progress, duration=info.duration)
        return draft.stat().st_size

    with tempfile.TemporaryDirectory(prefix=".fita-", dir=job.target.parent) as staging:
        draft = Path(staging) / job.target.name
        new_size = encode(draft, bitrate)
        if target_bytes and new_size > target_bytes and bitrate:
            # Overshot the target: redo once with the bitrate scaled down by the overshoot (at least 7% less).
            draft.unlink()
            bitrate = int(bitrate * min(0.93, target_bytes / new_size * 0.97))
            emit(job, "stage", tr("Passou do tamanho alvo; refazendo com bitrate menor…"))
            new_size = encode(draft, bitrate)
        if target_bytes and new_size > target_bytes:
            warning = tr("ATENÇÃO: passou do alvo ({human_size} > {target_mb:g} MB). ", human_size=human_size(new_size),
                         target_mb=compression.target_mb)
        if new_size >= info.size:
            return (tr("Sem ganho: o resultado teria {human_size} e o original tem {human_size2}. O vídeo já está bem comprimido; nada foi salvo.", human_size=human_size(new_size), human_size2=human_size(info.size)))
        quality = None
        if compression.measure:
            emit(job, "stage", tr("Medindo a perda de qualidade (VMAF)…"))
            frames = int(info.duration * (info.fps or 30))
            quality = measure_vmaf(draft, job.source, stop, duration=info.duration, frames=frames,
                                   progress=lambda value: emit(job, "progress", share + value * (1 - share)))
        if stop.is_set():
            raise Cancelled
        exists = publish(draft, job.target)
        if exists:
            return exists
    saved = 1 - new_size / info.size
    summary = f"{human_size(info.size)} → {human_size(new_size)} (−{saved:.0%})"
    lost = loss_report(info, compression, audio_text, subs_kept, subs_dropped)
    if copy_video:
        lost.insert(0, tr("vídeo copiado sem recompressão (já cabia no alvo)"))
    if quality:
        mean, worst = quality
        verdict = tr("VMAF {mean:.1f}/100, {vmaf_verdict} (pior quadro {worst:.0f})", mean=mean, vmaf_verdict=vmaf_verdict(mean), worst=worst).replace(".", ",")
    else:
        verdict = tr("perda não medida")
    message = warning + f"{summary} · {verdict} · " + " · ".join(lost)
    mode = tr("alvo {target_mb:g} MB", target_mb=compression.target_mb) if compression.target_mb else LEVELS[compression.level][0]
    write_report(job.target.parent, f"{datetime.now():%d/%m/%Y %H:%M} · {job.source.name} · "
                                    f"{CODECS[compression.codec][0]} · {mode} · {message}")
    return message


def estimate(source, compression, stop, progress=None):
    """Encode short samples to predict final size and quality before compressing."""
    info = probe(source)
    if not info or info.kind != "video":
        raise RuntimeError(tr("Escolha um vídeo para estimar."))
    duration = info.duration
    if duration <= 0:
        raise RuntimeError(tr("Duração desconhecida."))
    _, audio_k, _, bitrate, copy_video = target_plan(compression, info)
    if copy_video:
        original_audio = sum((rate or 0) for _, rate, _ in info.audio) / 8 * duration
        return {"original": info.size, "size": info.size - original_audio + audio_k * 1000 / 8 * duration,
                "vmaf": None, "duration": duration}
    if duration <= 20:
        samples = [(0.0, duration)]
    else:
        length = 4.0
        samples = [(duration * (index + 0.5) / 4 - length / 2, length) for index in range(4)]
    sampled, video_bytes, scores = 0.0, 0, []
    steps = len(samples) * (2 if compression.measure else 1)
    done = 0
    with tempfile.TemporaryDirectory(prefix=".fita-estimar-") as folder:
        for index, (start, length) in enumerate(samples):
            part = Path(folder) / f"amostra_{index}.mp4"
            run_ffmpeg(["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(source), "-map", "0:v:0",
                        "-an", "-sn", "-dn", "-fps_mode", "passthrough",
                        *video_args(compression, info, bitrate), str(part)], stop)
            done += 1
            if progress:
                progress(done / steps)
            video_bytes += part.stat().st_size
            sampled += length
            if compression.measure:
                scores.append(measure_vmaf(part, source, stop, start=start, length=length,
                                           frames=int(length * (info.fps or 30)))[0])
                done += 1
                if progress:
                    progress(done / steps)
    if bitrate:
        size = compression.target_mb * 1024 * 1024
    else:
        size = video_bytes / sampled * duration + audio_k * 1000 / 8 * duration
        size *= 1.01
    return {"original": info.size, "size": size, "vmaf": min(scores) if scores else None,
            "duration": duration}


# ---------------------------------------------------------------- transcription

def gpu_available(ctranslate2):
    directory = ROOT / "gpu"
    try:
        if ctranslate2.get_cuda_device_count() < 1:
            return False
        if directory.is_dir():
            dll_search = os.add_dll_directory(str(directory))
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")
            # Keep the Windows loader directory active until the application exits.
            GPU_DLL_HANDLES.append(dll_search)
        for library in ("cublas64_12.dll", "cublasLt64_12.dll", "cudnn64_9.dll", "cudnn_ops64_9.dll"):
            local = directory / library
            ctypes.WinDLL(str(local) if local.is_file() else library)
    except (OSError, RuntimeError):
        return False
    return True


GPU_DLL_HANDLES = []


def warm_up(model):
    import numpy as np

    segments, _ = model.transcribe(
        np.zeros(16000, dtype=np.float32), language="pt", beam_size=1,
        word_timestamps=True, vad_filter=False, no_speech_threshold=None,
        max_new_tokens=4, temperature=0.0,
    )
    list(segments)


def transcript_batch(jobs, options, stop, emit, cpu_budget):
    pending = []
    for job in jobs:
        if job.target.is_file():
            emit(job, "ok", tr("Já existe. Resultado mantido."))
        else:
            pending.append(job)
    if not pending:
        return
    if stop.is_set():
        for job in pending:
            emit(job, "cancel", tr("Cancelado."))
        return
    try:
        import ctranslate2
        from faster_whisper import WhisperModel

        use_gpu = options.device != "cpu" and gpu_available(ctranslate2)
        cpu_workers = min(len(pending), max(1, min(3, cpu_budget // 3)))
        if use_gpu:
            try:
                workers = min(2, len(pending))
                emit(None, "info", tr("Carregando Whisper na GPU · {workers} arquivo(s) em paralelo.", workers=workers))
                model = WhisperModel(str(MODEL), device="cuda", compute_type="int8_float16", num_workers=workers, cpu_threads=2, local_files_only=True)
                warm_up(model)
            except RuntimeError as error:
                use_gpu = False
                model = None
                emit(None, "info", tr("GPU indisponível nesta execução. Continuando na CPU. ({error})", error=error))
        if not use_gpu:
            workers = cpu_workers
            emit(None, "info", tr("Carregando Whisper na CPU · {workers} arquivo(s) em paralelo.", workers=workers))
            model = WhisperModel(
                str(MODEL), device="cpu", compute_type="int8",
                num_workers=workers, cpu_threads=max(1, min(6, cpu_budget // workers)),
                local_files_only=True,
            )
    except Exception as error:
        for job in pending:
            emit(job, "error", str(error))
        return

    args = SimpleNamespace(idioma=options.language, modelo="large-v3-turbo", sem_vad=False, initial_prompt=None)

    def process(job):
        if stop.is_set():
            raise Cancelled
        job.target.parent.mkdir(parents=True, exist_ok=True)
        return transcript_worker(model, args, job.source, job.target)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        collect({pool.submit(process, job): job for job in pending}, emit)


def collect(futures, emit):
    for future in as_completed(futures):
        job = futures[future]
        try:
            emit(job, "ok", future.result())
        except Cancelled:
            emit(job, "cancel", tr("Cancelado."))
        except Exception as error:
            emit(job, "error", str(error))


def compress_batch(jobs, options, stop, emit):
    # Encoders already use every core (or the single NVENC unit), so run one at a time.
    for job in jobs:
        if stop.is_set():
            emit(job, "cancel", tr("Cancelado."))
            continue
        try:
            emit(job, "ok", compress_job(job, options, stop, emit))
        except Cancelled:
            emit(job, "cancel", tr("Cancelado."))
        except Exception as error:
            emit(job, "error", str(error))


def run(jobs, options, stop: Event, emit):
    ensure_deps()
    transcripts = [job for job in jobs if job.action == "md"]
    compressions = [job for job in jobs if job.action == "compress"]
    media = [job for job in jobs if job.action not in ("md", "compress")]
    cpu = os.cpu_count() or 4
    media_workers = min(len(media), max(1, min(6, cpu // (3 if transcripts else 2)))) if media else 0
    if media_workers:
        emit(None, "info", tr("Conversão e quadros · até {media_workers} tarefas em paralelo.", media_workers=media_workers))
    if compressions:
        codec = CODECS[options.compression.codec][0]
        emit(None, "info", tr("Compressão · {codec} · um vídeo por vez.", codec=codec))
    with ThreadPoolExecutor(max_workers=media_workers + bool(transcripts) + bool(compressions)) as pool:
        transcript_task = pool.submit(transcript_batch, transcripts, options, stop, emit, max(1, cpu - media_workers)) if transcripts else None
        compress_task = pool.submit(compress_batch, compressions, options, stop, emit) if compressions else None
        collect({pool.submit(media_job, job, options, stop): job for job in media}, emit)
        for task in (transcript_task, compress_task):
            if task is not None:
                task.result()
