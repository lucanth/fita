# Third-party software

Fita's own code is MIT-licensed (see `LICENSE`). It relies on the projects below.

## Included in the release zip

| Component | License | Source |
|---|---|---|
| Python 3.12 (embedded runtime) | PSF License | https://www.python.org |
| Pillow | MIT-CMU (HPND) | https://python-pillow.org |
| pywebview (window: Microsoft WebView2 already on Windows 10/11) | BSD-3-Clause | https://github.com/r0x0r/pywebview |
| pythonnet, clr-loader, cffi, pycparser | MIT | https://github.com/pythonnet/pythonnet |
| Bottle, proxy_tools, typing_extensions | MIT / PSF | https://bottlepy.org |
| Twemoji flag images (`app/web/flags`) | CC-BY 4.0 (graphics) — © Twitter, Inc. and other contributors | https://github.com/jdecked/twemoji |
| Lucide-style line icons (paths inlined in `app/web/app.js`) | ISC | https://lucide.dev |
| truststore | MIT | https://github.com/sethmlarson/truststore |

## Downloaded by Fita on first use (not part of this repository or the zip)

Fita downloads these from their official sources, only when a feature needs them, and keeps them in the
Fita folder (`media/`, `app/lib/`, `models/`, `gpu/`). Their licenses apply to them.

| Component | License | Downloaded from |
|---|---|---|
| FFmpeg and FFprobe (GPL build) | GPL-3.0 | https://github.com/BtbN/FFmpeg-Builds (source: https://github.com/FFmpeg/FFmpeg) |
| yt-dlp | Unlicense | https://github.com/yt-dlp/yt-dlp |
| ExifTool by Phil Harvey | Artistic / GPL | https://exiftool.org |
| faster-whisper, CTranslate2, PyAV, NumPy, ONNX Runtime, tokenizers, huggingface_hub and their dependencies | MIT / BSD / Apache-2.0 | https://pypi.org (exact versions and SHA-256 in `app/components_lock.json`) |
| Whisper large-v3-turbo (CTranslate2 conversion) | MIT | https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo |
| NVIDIA cuBLAS and cuDNN (optional, GPU only) | NVIDIA Software License | https://pypi.org/project/nvidia-cublas-cu12 · https://pypi.org/project/nvidia-cudnn-cu12 |
