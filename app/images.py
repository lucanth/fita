"""Image compressor (Pillow). Keeps the format by default and never makes a file bigger."""
from dataclasses import dataclass
import io
from pathlib import Path
import shutil
import subprocess
import tempfile

import backend
from i18n import tr

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".avif",
                    ".heic", ".heif"}
OUTPUTS = {"keep": tr("Manter o formato"), "jpg": "JPG", "webp": "WebP", "avif": "AVIF", "png": "PNG"}
QUALITIES = {"high": (tr("Alta"), 90), "balanced": (tr("Equilibrada"), 80), "small": (tr("Pequena"), 68)}
WIDTHS = {"0": tr("Tamanho original"), "3840": tr("Até 3840 px (4K)"), "2560": tr("Até 2560 px"), "1920": tr("Até 1920 px (Full HD)"),
          "1280": tr("Até 1280 px"), "1080": tr("Até 1080 px (Instagram)")}
# Converter page: every common image format (10/12/2026). Lossy formats at high quality; transparency kept
# wherever the format has it (JPG and BMP-less viewers get a white background only for JPG).
CONVERT_TARGETS = {"jpg": "JPG", "png": tr("PNG · sem perda"), "webp": "WebP", "webp_lossless": tr("WebP · sem perda"),
                   "avif": "AVIF", "gif": "GIF", "bmp": "BMP", "tiff": tr("TIFF · sem perda"), "ico": tr("ICO · ícone")}
SAVE_AS = {"jpg": "JPEG", "webp": "WEBP", "avif": "AVIF", "png": "PNG", "gif": "GIF", "tiff": "TIFF"}


@dataclass(frozen=True)
class ImageOptions:
    output: str = "keep"
    quality: str = "balanced"
    max_width: int = 0
    png_colors: bool = False


def pil():
    backend.ensure_deps()
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 300_000_000
    return Image, ImageOps


def open_image(path):
    Image, _ = pil()
    if path.suffix.lower() in (".heic", ".heif"):
        # Pillow has no HEIC decoder here; FFmpeg does.
        with tempfile.TemporaryDirectory() as staging:
            png = Path(staging) / "heic.png"
            subprocess.run([str(backend.FFMPEG), "-hide_banner", "-loglevel", "error", "-i", str(path),
                            "-frames:v", "1", str(png)], check=True, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            image = Image.open(png)
            image.load()
            return image
    return Image.open(path)


def target_format(path, options):
    suffix = path.suffix.lower().lstrip(".")
    if options.output != "keep":
        return options.output
    if suffix in ("jpg", "jpeg", "jfif", "heic", "heif"):
        return "jpg"
    if suffix in ("tif", "tiff"):
        return "tiff"
    if suffix == "bmp":
        return "png"
    return suffix  # png, webp, avif, gif


def encode(image, fmt, options, icc):
    Image, _ = pil()
    quality = QUALITIES[options.quality][1]
    buffer = io.BytesIO()
    extra = {"icc_profile": icc} if icc and fmt in ("jpg", "webp", "avif", "png", "tiff") else {}
    if fmt == "jpg":
        if image.mode not in ("RGB", "L"):
            if "A" in image.getbands() or image.mode == "P":
                rgba = image.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                image = flat
            else:
                image = image.convert("RGB")
        image.save(buffer, "JPEG", quality=quality, optimize=True, progressive=True,
                   subsampling=0 if quality >= 90 else 2, **extra)
    elif fmt == "png":
        if options.png_colors and image.mode != "P":
            source = image.convert("RGBA") if "A" in image.getbands() else image.convert("RGB")
            method = Image.Quantize.FASTOCTREE if source.mode == "RGBA" else Image.Quantize.MEDIANCUT
            image = source.quantize(256, method=method, dither=Image.Dither.FLOYDSTEINBERG)
        image.save(buffer, "PNG", optimize=True, **extra)
    elif fmt == "webp":
        image.save(buffer, "WEBP", quality=quality, method=6, **extra)
    elif fmt == "avif":
        image.save(buffer, "AVIF", quality=max(40, quality - 15), speed=6, **extra)
    elif fmt == "gif":
        if getattr(image, "is_animated", False):
            image.save(buffer, "GIF", save_all=True, optimize=True, loop=image.info.get("loop", 0))
        else:
            image.save(buffer, "GIF", optimize=True)
    elif fmt == "tiff":
        image.save(buffer, "TIFF", compression="tiff_adobe_deflate", **extra)
    return buffer.getvalue()


def convert(path, folder, target):
    """Convert one image to another format (Converter page). Returns (output path, note)."""
    Image, ImageOps = pil()
    path, folder = Path(path), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    quality = QUALITIES["high"][1]
    with open_image(path) as image:
        icc = image.info.get("icc_profile")
        animated = getattr(image, "is_animated", False) and target in ("gif", "webp", "webp_lossless")
        buffer = io.BytesIO()
        extra = {"icc_profile": icc} if icc and target in ("jpg", "webp", "webp_lossless", "avif", "png", "tiff") else {}
        if animated:
            duration = image.info.get("duration", 100)
            if target == "gif":
                image.save(buffer, "GIF", save_all=True, optimize=True, loop=image.info.get("loop", 0), duration=duration)
            else:
                image.save(buffer, "WEBP", save_all=True, lossless=target == "webp_lossless", quality=quality,
                           method=4, loop=image.info.get("loop", 0), duration=duration)
        else:
            image = ImageOps.exif_transpose(image)
            if image.mode.startswith("I;16") or image.mode == "I":
                # 16-bit grayscale: scale to 8 bits (a plain convert clips everything above 255 to white)
                image = image.convert("I").point(lambda v: v * (1 / 256)).convert("L")
            elif image.mode == "F":
                image = image.convert("L")
            elif image.mode not in ("RGB", "RGBA", "L", "LA", "P", "1", "CMYK"):
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            if target in ("jpg", "png", "webp", "avif", "gif", "tiff"):
                fmt = target
                data = encode(image, fmt, ImageOptions(output=fmt, quality="high"), icc)
                buffer.write(data)
            elif target == "webp_lossless":
                image.save(buffer, "WEBP", lossless=True, quality=100, method=4, **extra)
            elif target == "bmp":
                # BMP viewers ignore alpha: flatten transparency onto white, like JPG
                if "A" in image.getbands() or image.mode == "P" or "transparency" in image.info:
                    rgba = image.convert("RGBA")
                    image = Image.new("RGB", rgba.size, (255, 255, 255))
                    image.paste(rgba, mask=rgba.getchannel("A"))
                elif image.mode not in ("RGB", "L", "1"):
                    image = image.convert("RGB")
                image.save(buffer, "BMP")
            elif target == "ico":
                rgba = image.convert("RGBA")
                side = max(rgba.size)
                square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                square.paste(rgba, ((side - rgba.width) // 2, (side - rgba.height) // 2))
                sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= side] or [(side, side)]
                square.save(buffer, "ICO", sizes=sizes)
            else:
                raise ValueError(target)
    extension = {"webp_lossless": "webp", "tiff": "tif"}.get(target, target)
    destination = unique(folder / f"{path.stem}.{extension}")
    destination.write_bytes(buffer.getvalue())
    note = CONVERT_TARGETS[target] + (tr(" · animação mantida") if animated else "")
    return destination, note


def unique(path):
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


def compress(path, folder, options):
    """Compress one image into folder. Returns (output path, original bytes, new bytes, note)."""
    Image, ImageOps = pil()
    path, folder = Path(path), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    original = path.stat().st_size
    fmt = target_format(path, options)
    with open_image(path) as image:
        icc = image.info.get("icc_profile")
        animated = getattr(image, "is_animated", False) and fmt == "gif"
        resized = False
        if not animated:
            image = ImageOps.exif_transpose(image)
            if options.max_width and image.width > options.max_width:
                height = round(image.height * options.max_width / image.width)
                image = image.resize((options.max_width, height), Image.Resampling.LANCZOS)
                resized = True
        data = encode(image, fmt, options, icc)
    extension = "jpg" if fmt == "jpg" and path.suffix.lower() not in (".jpg", ".jpeg") else fmt
    if fmt == "jpg" and path.suffix.lower() in (".jpg", ".jpeg"):
        extension = path.suffix.lower().lstrip(".")
    if fmt == "tiff":
        extension = path.suffix.lower().lstrip(".")
    destination = unique(folder / f"{path.stem}.{extension}")
    same_format = destination.suffix.lower() == path.suffix.lower()
    if len(data) >= original and same_format and not resized:
        shutil.copy2(path, destination)
        return destination, original, original, tr("já estava otimizada · cópia mantida")
    destination.write_bytes(data)
    note = f"{fmt.upper()} {QUALITIES[options.quality][0].lower()}" if fmt in ("jpg", "webp", "avif") else fmt.upper()
    if resized:
        note += tr(" · reduzida para {max_width} px", max_width=options.max_width)
    return destination, original, len(data), note
