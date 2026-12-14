<p align="center">
  <img src="docs/img/banner.jpg" alt="Fita — download, convert, compress and transcribe media on your PC" width="100%">
</p>

<p align="center">
  <b>English</b> · <a href="README.pt-BR.md">Português (Brasil)</a>
</p>

<p align="center">
  <a href="https://github.com/lucanth/fita/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download-Windows%2010%2F11-76E5BA?style=for-the-badge&logo=windows&logoColor=0A1317&labelColor=111E23"></a>
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-76E5BA?style=for-the-badge&labelColor=111E23">
</p>

# Fita

**Fita** is a free, open-source Windows app that keeps your everyday media chores in one window — and runs them on your own PC:

- **Download** videos, audio and photos from YouTube, Instagram, Facebook, X, TikTok and hundreds of other sites.
- **Transcribe** video and audio to Markdown with timestamps, offline, with Whisper large-v3-turbo (fast on NVIDIA GPUs).
- **Compress** videos with a measured quality score (VMAF), or to a target size in MB.
- **Convert** audio and video between common formats (MP3, WAV, M4A, OGG, Opus, FLAC, MP4, MKV, MOV, WEBM, GIF) and images (JPG, PNG, WebP, AVIF, GIF, BMP, TIFF, ICO; HEIC in).
- **Compress images** (JPG, PNG, WebP, AVIF, HEIC…) and strip hidden metadata such as GPS location.
- **Extract** audio tracks and video frames.

No account, no login, no ads, no telemetry. Files never leave your computer.

The interface is available in **English, Portuguese and Spanish** (flag button at the bottom of the sidebar; on first launch Fita follows your Windows language).

<p align="center"><img src="docs/img/download.png" alt="Fita" width="90%"></p>

## Download

Get it from the [latest release](https://github.com/lucanth/fita/releases/latest) — two ways:

- **`Fita-Setup-X.Y.Z.exe`** (about 18 MB) — the installer. It installs Fita for your user only (no administrator rights) in `%LOCALAPPDATA%\Programs\Fita`, adds a Start-menu shortcut and an entry in *Installed apps* with an uninstaller.
- **`Fita-vX.Y.Z-win64.zip`** — portable: extract anywhere (Desktop, a USB drive…) and open `Fita.exe`.

The first time you open Fita, a **setup assistant** checks your PC and shows what it already has and what is missing: the required tools (FFmpeg, yt-dlp, ExifTool; it offers to reuse an FFmpeg already on your PC when that one has the encoders Fita needs) and optional extras (transcription, NVIDIA acceleration, a JavaScript engine for YouTube). One button installs what's needed; you can skip it and install later from **Components**.

**Requirements:** Windows 10 or 11, 64-bit, with the Microsoft Edge WebView2 runtime (already part of Windows 11 and up-to-date Windows 10). An NVIDIA graphics card is optional: it makes transcription and video compression much faster. YouTube downloads need a JavaScript engine: Fita uses the Node.js or Deno it finds on your PC, or downloads Deno for you.

## What each screen does

| Screen | What it does |
|---|---|
| **Home** | The everyday work on your videos, as blocks you tick and open: **Transcription** (Markdown with timestamps and low-confidence passages flagged; offline, Whisper large-v3-turbo, fast on NVIDIA), **Frames** (a picture every 0.1–60 s as JPG, WebP or AVIF) and **Audio** (MP3, WAV, M4A, OGG, Opus or FLAC). Pick one or more: they run in a queue and each saves to its own subfolder (`Transcripts`, `Frames`, `Audio`). |
| **Download** | Paste one or many links — even messy text like a list of browser tabs; Fita picks out the links, cleans tracking junk and removes duplicates. Modes: video + audio, audio only (MP3, M4A, Opus, WAV) or video only, with quality choice. Instagram works **with the link only, no login**: reels, videos, photos and full carousels at original size and aspect ratio; a profile link saves the profile picture. **Full profile (Instagram only, optional):** turn it on, log in once in a Fita window, and a profile link saves everything into a folder named after the account: the profile picture at full size plus `Posts`, `Reels`, `Tagged`, `Highlights` (one folder per highlight) and `All`. Fita browses the profile like a person at a human pace and stops at the first sign of rate limiting. Facebook: videos, reels and public photos/posts. |
| **Compress video** | By quality level (1 = least loss … 5 = smallest file) **or to a final size in MB** that is respected (constant-bitrate encoding, one automatic retry if it overshoots, video copied untouched when it already fits). Preview estimate and a VMAF score at the end. Codecs: AV1 (smallest, CPU), H.265 and H.264 (fast, NVIDIA GPU). |
| **Convert** | *Format* (video; MKV → MP4 is instant and lossless when the video is already H.264/H.265; images to JPG, PNG, WebP, lossless WebP, AVIF, GIF, BMP, TIFF or ICO, keeping transparency and GIF animation where the format allows). Saved in a `Converted` subfolder; nothing is overwritten. |
| **Images** | Compresses photos, keeping the format or converting to WebP/AVIF, with an optional maximum width. Keeps the original if the result would not be smaller. |
| **Metadata** | Shows the hidden data inside a file (GPS, camera, author, dates, software) and saves a clean copy without re-encoding. |
| **Activity** | One queue for everything: *In progress / Queued / Finished*, with cancel and "show in folder". |
| **Components** | What Fita uses under the hood, with version and size on disk: install, update or remove each piece (removed files go to the Recycle Bin). |

Drag files (or links, in Download) onto any screen. `Ctrl+1` … `Ctrl+7` switch screens.

### Screenshots

<table>
  <tr>
    <td><img src="docs/img/download.png" alt="Download"></td>
    <td><img src="docs/img/compress.png" alt="Compress video"></td>
  </tr>
  <tr>
    <td><img src="docs/img/activity.png" alt="Activity"></td>
    <td><img src="docs/img/components.png" alt="Components"></td>
  </tr>
  <tr>
    <td><img src="docs/img/convert.png" alt="Convert"></td>
    <td><img src="docs/img/metadata.png" alt="Metadata"></td>
  </tr>
</table>

## How Fita stays small

The installer and the zip contain only the app, a private copy of Python 3.12 and a few small libraries (~45 MB installed). Everything heavy is fetched from its **official source** when you ask for it, verified, and stored inside the Fita folder:

| Component | Size | Source |
|---|---|---|
| FFmpeg + FFprobe | ~105 MB | BtbN/FFmpeg-Builds |
| yt-dlp | ~20 MB | yt-dlp releases |
| ExifTool | ~12 MB | exiftool.org |
| Transcription (faster-whisper + Whisper large-v3-turbo) | ~1.7 GB | PyPI (pinned versions + SHA-256) and Hugging Face |
| NVIDIA acceleration (cuBLAS + cuDNN), optional, only with an NVIDIA card | ~1.25 GB | PyPI (pinned versions + SHA-256) |
| Deno, optional, only if the PC has no Node.js/Deno | ~45 MB | denoland/deno releases |

Downloads are written to a staging folder and moved into place only when complete, so a cancelled or failed download never leaves a broken install. Exact versions and hashes live in [`app/components_lock.json`](app/components_lock.json).

**Uninstall:** *Settings → Apps → Fita* (installer) or just delete the folder (zip). Components you downloaded live inside that folder and go with it.

**Memory and speed:** the window is Microsoft WebView2 (the engine of Edge), so Fita uses roughly 350 MB of RAM while open and opens in about 2.5 s; the work itself (FFmpeg, Whisper) is unchanged.

## Privacy

- No account and no login by default. Instagram and Facebook are read the same way a logged-out visitor sees them.
- The optional Instagram full profile uses a session you create by logging in inside a Fita window. It is stored only on your PC (`data\` next to the app), is used only while that option is on, and "Log out of Instagram" removes it. Use a secondary account if you download a lot: Instagram may limit accounts that browse heavily.
- No telemetry or analytics. The only network traffic is the links you ask Fita to download and the component downloads listed above. Fita also asks GitHub once at start whether a newer release exists (one anonymous request, nothing sent); if so, a "New version" button appears in the sidebar. Turn it off with `"check_updates": false` in `fita_settings.json`.
- For some Facebook posts Fita opens the page invisibly in your installed Chrome, Edge or Brave, using a temporary profile without your logins.

## Build from source

Fita is Python (a pywebview/WebView2 window with an HTML/CSS interface) plus a tiny C# launcher and installer.

```powershell
git clone https://github.com/lucanth/fita.git
cd fita
```

1. Put a Python 3.12 (64-bit) in `runtime\` — for example, copy the folder of a python.org install there.
2. Install the window's libraries into `app\lib`:
   ```powershell
   runtime\python.exe -m pip install --target app\lib pillow truststore pywebview
   ```
3. Run it: `runtime\pythonw.exe app\ui.py` (the setup assistant downloads FFmpeg and the rest).
4. Optional — build the launcher, the release zip and the installer:
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -Version 1.2.0
   powershell -ExecutionPolicy Bypass -File installer\build.ps1 -Version 1.2.0
   ```
5. To change pinned component versions, edit `tools\make_lock.py` and run `runtime\python.exe -I tools\make_lock.py`.
6. Translations: every text is `tr("português")` in Python or `t("português")` in `app/web/app.js`; `tools\i18n_check.py` fails the build when `app/locales/en.json` or `es.json` lack a key.

### Project layout

```
app/
  ui.py                        window (pywebview) and the Python API / job engine
  web/                         the interface: index.html, style.css, app.js, flags/
  backend.py                   transcription, audio, frames, compression (FFmpeg / faster-whisper)
  downloader.py                yt-dlp wrapper, link extraction, H.264 conversion
  instagram.py, facebook.py    photo/carousel/profile-picture support
  instagram_full.py            Instagram full profile (logged-in, browses like a person)
  converter.py, images.py, metadata.py
  components.py, components_lock.json   detection, install, update and removal of components
launcher/Fita.cs               Fita.exe source (compiled with the C# compiler built into Windows)
installer/Setup.cs             per-user installer and uninstaller (same compiler)
tools/                         release, icon, lock-file and test scripts
```

## Roadmap

- Current Instagram stories (24 h) are not downloaded yet; highlights are.

Issues and pull requests are welcome.

## License

Fita is released under the [MIT License](LICENSE). It builds on great open-source projects (FFmpeg, yt-dlp, ExifTool, Whisper, faster-whisper, Python, Pillow…); see [THIRD_PARTY.md](THIRD_PARTY.md) for their licenses. Only download content you have the right to download.
