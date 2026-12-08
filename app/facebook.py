"""Facebook photos and photo posts (public, no login).

yt-dlp only handles Facebook videos. For photos:
- photo links: the mobile page carries og:image at full resolution;
- posts / share links: the photo ids only appear after the page's JavaScript runs, so the post is rendered once
  with the installed Chrome/Edge/Brave in headless mode (temporary profile, never the user's own cookies).
"""
import html
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Thread
from urllib.parse import parse_qs, urlparse
import urllib.request

import backend
from i18n import tr

MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
HOSTS = ("facebook.com", "fb.com", "fb.watch", "fb.me")
VIDEO_HINTS = ("/reel/", "/reels/", "/videos/", "/watch", "/share/v/", "/share/r/", "video.php", "/live/")
PHOTO_ID = re.compile(r"(?:photo\.php\?fbid=|/photo/?\?fbid=|[?&]fbid=)(\d{6,})")


def is_facebook(url):
    host = urlparse(url).netloc.lower().split(":")[0]
    return any(host == h or host.endswith("." + h) for h in HOSTS)


def is_video_link(url):
    lower = url.lower()
    return urlparse(url).netloc.lower().endswith("fb.watch") or any(hint in lower for hint in VIDEO_HINTS)


def fetch(url, timeout=25):
    request = urllib.request.Request(url, headers={"User-Agent": MOBILE_UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def meta(page, name):
    match = re.search(r'<meta\s+(?:property|name)="' + re.escape(name) + r'"\s+content="([^"]*)"', page)
    return html.unescape(match.group(1)) if match else ""


def direct_photo_id(url):
    query = parse_qs(urlparse(url).query)
    if "fbid" in query and query["fbid"][0].isdigit():
        return query["fbid"][0]
    match = re.search(r"/photos/(?:[^/]+/)?(\d{6,})", url)
    return match.group(1) if match else None


def photo(fbid):
    """Full-size image URL and title for a public photo id."""
    page = fetch(f"https://m.facebook.com/photo.php?fbid={fbid}")
    image = meta(page, "og:image")
    if not image:
        return None, ""
    return image, meta(page, "og:title")


def find_browser():
    candidates = []
    for name in ("chrome.exe", "msedge.exe", "brave.exe"):
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}") as key:
                        candidates.append(winreg.QueryValue(key, None))
                except OSError:
                    pass
        except ImportError:
            pass
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("LOCALAPPDATA", "")):
        candidates += [os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
                       os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                       os.path.join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe")]
    return next((path for path in candidates if path and os.path.isfile(path)), None)


def render(url, stop):
    browser = find_browser()
    if not browser:
        raise RuntimeError(tr("Para posts do Facebook o Fita precisa do Chrome, Edge ou Brave instalado."))
    with tempfile.TemporaryDirectory(prefix="fita-fb-", ignore_cleanup_errors=True) as profile:
        process = subprocess.Popen(
            [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             "--disable-extensions", f"--user-data-dir={profile}", "--virtual-time-budget=10000", "--dump-dom", url],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        chunks = []
        # Read while the browser runs: the DOM is larger than the pipe buffer.
        reader = Thread(target=lambda: chunks.append(process.stdout.read()), daemon=True)
        reader.start()
        try:
            for _ in range(300):  # up to 60 s
                if stop.wait(0.2):
                    raise backend.Cancelled
                if process.poll() is not None:
                    break
            else:
                raise RuntimeError(tr("O Facebook demorou demais para abrir o post."))
            reader.join(10)
            return b"".join(chunks).decode("utf-8", errors="replace")
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()


def safe_name(text):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text).strip(" .")
    return re.sub(r"\s+", " ", text)[:90] or "Facebook"


def save(image_url, folder, title, fbid):
    data = urllib.request.urlopen(urllib.request.Request(image_url, headers={"User-Agent": MOBILE_UA}), timeout=30).read()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{safe_name(title)} [{fbid}].jpg"
    number = 2
    while target.exists():
        target = folder / f"{safe_name(title)} [{fbid}] ({number}).jpg"
        number += 1
    target.write_bytes(data)
    return target


def download_photos(url, folder, stop, emit):
    """Return saved photo files, or [] when the link holds no public photo (caller may try yt-dlp)."""
    folder = Path(folder)
    fbid = direct_photo_id(url)
    if fbid:
        ids = [fbid]
    else:
        emit("stage", tr("Abrindo o post…"))
        dom = render(url, stop)
        ids = list(dict.fromkeys(PHOTO_ID.findall(dom)))
    files = []
    for index, fbid in enumerate(ids):
        if stop.is_set():
            raise backend.Cancelled
        emit("stage", tr("Baixando foto {value} de {count}…", value=index + 1, count=len(ids)))
        image, title = photo(fbid)
        if not image:
            continue
        if index == 0:
            emit("title", title or tr("Foto {fbid}", fbid=fbid))
        files.append(save(image, folder, title or tr("Foto do Facebook"), fbid))
        emit("progress", (index + 1) / len(ids))
    return files
