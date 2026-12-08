<p align="center">
  <img src="docs/img/banner.jpg" alt="Fita — download, convert, compress and transcribe media on your PC" width="100%">
</p>

<p align="center">
  <b>English</b> · <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

<p align="center">
  <a href="https://github.com/rajadomesmo/fita/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download-Windows%2010%2F11-76E5BA?style=for-the-badge&logo=windows&logoColor=0A1317&labelColor=111E23"></a>
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-76E5BA?style=for-the-badge&labelColor=111E23">
</p>

# Fita

**Fita** is a free, open-source Windows app that keeps your everyday media chores in one window — and runs them on your own PC:

- **Download** videos, audio and photos from YouTube, Instagram, Facebook, X, TikTok and hundreds of other sites.
- **Transcribe** video and audio to Markdown with timestamps, offline, with Whisper large-v3-turbo (fast on NVIDIA GPUs).
- **Compress** videos with a measured quality score (VMAF), or to a target size in MB.
- **Convert** audio and video between common formats (MP3, WAV, M4A, OGG, Opus, FLAC, MP4, MKV, MOV, WEBM, GIF).
- **Compress images** (JPG, PNG, WebP, AVIF, HEIC…) and strip hidden metadata such as GPS location.
- **Extract** audio tracks and video frames.

No account, no login, no ads, no telemetry. Files never leave your computer.

The interface is available in **English, Portuguese and Spanish** (switch at the bottom of the sidebar; on first launch Fita follows your Windows language).

<p align="center"><img src="docs/img/process.png" alt="Fita - Process tab" width="90%"></p>

## Download

1. Get **`Fita-vX.Y.Z-win64.zip`** (about 21 MB) from the [latest release](https://github.com/rajadomesmo/fita/releases/latest).
2. Extract the whole zip anywhere (Desktop, Documents, a USB drive — no installer, no admin rights).
3. Open **`Fita.exe`**.

On first launch Fita offers to download its core tools (FFmpeg, yt-dlp and ExifTool, ~130 MB). Heavier parts are downloaded only if you use them — see [How Fita stays small](#how-fita-stays-small).

**Requirements:** Windows 10 or 11, 64-bit. An NVIDIA graphics card is optional: it makes transcription and video compression much faster. YouTube downloads also need [Node.js](https://nodejs.org) installed (yt-dlp uses it to read YouTube pages).

## What each tab does

| Tab | What it does |
|---|---|
| **Processar** (Process) | Add videos or audio files (or a whole folder) and tick what you want: **transcription** to Markdown with timestamps and low-confidence passages flagged; **audio** as 32-bit WAV and/or 320 kbps MP3; **frames** as JPG, one every 0.1 s or more; **video compression** by quality level (1 = least loss … 5 = smallest file) or to a target size, with a preview estimate and a VMAF score at the end. Codecs: AV1 (smallest, CPU), H.265 and H.264 (fast, NVIDIA GPU). |
| **Baixar** (Download) | Paste one or many links — even messy text like a list of browser tabs; Fita picks out the links, cleans tracking junk and removes duplicates. Modes: video + audio, audio only (MP3, M4A, Opus, WAV) or video only, with quality choice. Instagram: reels, videos, photos and full carousels at original size and aspect ratio; a profile link saves the profile picture. Facebook: videos, reels and public photos/posts. Downloads that are not H.264/HEVC are converted so they play everywhere. |
| **Converter** (Convert) | Audio and video between common formats. MKV → MP4 is instant and lossless when the video is already H.264/H.265. Nothing is overwritten. |
| **Imagens** (Images) | Compresses photos, keeping the format or converting to WebP/AVIF, with an optional maximum width. Applies the photo rotation and removes metadata (GPS, camera). Keeps the original if the result would not be smaller. |
| **Metadados** (Metadata) | Shows the hidden data inside a file (GPS, camera, author, dates, software) and saves a clean copy without re-encoding. Photos, PDF, MP4 and MOV via ExifTool; MKV, WEBM, AVI and audio via FFmpeg. |

You can drag files (or links, in the Download tab) onto any screen, and switch tabs with `Ctrl+1` … `Ctrl+5`.

### Screenshots

<table>
  <tr>
    <td><img src="docs/img/process.png" alt="Process"></td>
    <td><img src="docs/img/download.png" alt="Download"></td>
  </tr>
  <tr>
    <td><img src="docs/img/convert.png" alt="Convert"></td>
    <td><img src="docs/img/images.png" alt="Images"></td>
  </tr>
</table>

## How Fita stays small

The release zip contains only the app, a private copy of Python 3.12 and a few small libraries (~55 MB extracted). Everything heavy is fetched from its **official source** the first time a feature needs it, verified, and stored inside the Fita folder:

| Component | Size | When | Source |
|---|---|---|---|
| FFmpeg + FFprobe, yt-dlp, ExifTool | ~130 MB | first launch | BtbN/FFmpeg-Builds, yt-dlp releases, exiftool.org |
| Transcription (faster-whisper + Whisper large-v3-turbo) | ~1.7 GB | first transcription | PyPI (pinned versions + SHA-256) and Hugging Face |
| NVIDIA acceleration (cuBLAS + cuDNN) | ~1.25 GB | first transcription, only with an NVIDIA card, optional | PyPI (pinned versions + SHA-256) |

Downloads are written to a staging folder and moved into place only when complete, so a cancelled or failed download never leaves a broken install. Exact versions and hashes live in [`app/components_lock.json`](app/components_lock.json).

To uninstall, close Fita and delete its folder. If you created a Start-menu shortcut, remove it from `%APPDATA%\Microsoft\Windows\Start Menu\Programs`.

## Privacy

- No account and no login. Instagram and Facebook are read the same way a logged-out visitor sees them.
- No telemetry or analytics. The only network traffic is the links you ask Fita to download and the component downloads listed above.
- For some Facebook posts Fita opens the page invisibly in your installed Chrome, Edge or Brave, using a temporary profile without your logins.

## Build from source

Fita is plain Python (Tkinter) plus a tiny C# launcher.

```powershell
git clone https://github.com/rajadomesmo/fita.git
cd fita
```

1. Put a Python 3.12 (64-bit, with Tcl/Tk) in `runtime\` — for example, copy the folder of a python.org install there.
2. Install the window's libraries into `app\lib`:
   ```powershell
   runtime\python.exe -m pip install --target app\lib pillow tkinterdnd2 truststore
   ```
3. Run it: `runtime\pythonw.exe app\ui.py` (the app downloads FFmpeg and the rest on first use).
4. Optional — build the launcher and the release zip:
   ```powershell
   powershell -ExecutionPolicy Bypass -File launcher\build.ps1
   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -Version 1.0.0
   ```
5. To change pinned component versions, edit `tools\make_lock.py` and run `runtime\python.exe -I tools\make_lock.py`.

### Project layout

```
app/
  ui.py, ui_kit.py, pages.py   window, widgets and the tabs
  backend.py                   processing: transcription, audio, frames, compression (FFmpeg / faster-whisper)
  downloader.py                yt-dlp wrapper, link extraction, H.264 conversion
  instagram.py, facebook.py    photo/carousel/profile-picture support
  converter.py, images.py, metadata.py
  components.py, components_ui.py, components_lock.json   on-demand downloads
launcher/Fita.cs               Fita.exe source (compiled with the C# compiler built into Windows)
tools/                         release and lock-file scripts
```

## Roadmap

- Download everything from an Instagram profile (posts, reels, stories, highlights), optionally only the last 15/30/60 days — this needs a login through your own browser cookies.

Issues and pull requests are welcome.

## License

Fita is released under the [MIT License](LICENSE). It builds on great open-source projects (FFmpeg, yt-dlp, ExifTool, Whisper, faster-whisper, Python, Pillow…); see [THIRD_PARTY.md](THIRD_PARTY.md) for their licenses. Only download content you have the right to download.
