"""Instagram photo posts and carousels (public, no login).

yt-dlp downloads Instagram videos but stops at photos ("No video formats found"). With
--ignore-no-formats-error it still returns every carousel item. Each item lists grid crops (square or 3:4,
"c<x>.<y>.<w>.<h>" in the stp parameter) and uncropped copies; only the uncropped original keeps the post's
real aspect ratio (4:5, 3:4, 1:1...). See rank_candidates.
"""
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import parse_qs, urlparse
import urllib.request

import backend
from i18n import tr

HOSTS = ("instagram.com", "instagr.am")
POST = re.compile(r"/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)")
RESERVED = {"p", "reel", "reels", "tv", "stories", "explore", "accounts", "direct", "about", "developer"}


def is_instagram(url):
    host = urlparse(url).netloc.lower().split(":")[0]
    return any(host == h or host.endswith("." + h) for h in HOSTS)


def is_post(url):
    return "/p/" in urlparse(url).path


def is_profile(url):
    parts = [part for part in urlparse(url).path.split("/") if part]
    return len(parts) == 1 and parts[0].lower() not in RESERVED


def clean(url):
    """Canonical post link: drops the profile prefix and tracking parameters (igsh, img_index, utm)."""
    match = POST.search(urlparse(url).path)
    if not match:
        return url
    kind = "reel" if "/reel" in url else "tv" if "/tv/" in url else "p"
    return f"https://www.instagram.com/{kind}/{match.group(1)}/"


def safe(text):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text or "").strip(" .")
    return re.sub(r"\s+", " ", text)[:60] or "Instagram"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(request, timeout=30).read()


CROP = re.compile(r"(?:^|_)c\d+\.\d+\.\d+\.\d+")   # grid crop in the stp parameter, e.g. c0.135.1080.1080a
SIZE = re.compile(r"(?:^|_)[ps](\d+)x(\d+)")       # resized copy, e.g. s640x640 / p1080x1080


def rank_candidates(candidates):
    """Uncropped versions first, the untouched original (no size token) before resized copies, larger first.

    Instagram lists the profile-grid crop (square or 3:4) first; taking it cut 4:5 posts (fixed 07/12/2026).
    """
    def stp(url):
        return (parse_qs(urlparse(url).query).get("stp") or [""])[0]

    uncropped = [url for url in dict.fromkeys(candidates) if not CROP.search(stp(url))]
    cropped = [url for url in dict.fromkeys(candidates) if url not in uncropped]

    def key(url):
        size = SIZE.search(stp(url))
        return -10**9 if not size else -int(size.group(1))
    return sorted(uncropped, key=key) + cropped


def best_image(candidates):
    """Download the original, uncropped picture; fall back to the largest one that loads."""
    backend.ensure_deps()
    from PIL import Image
    import io
    best, best_pixels = None, 0
    for url in rank_candidates(candidates):
        if best and CROP.search((parse_qs(urlparse(url).query).get("stp") or [""])[0]):
            break  # never trade an uncropped picture for a crop
        try:
            data = fetch(url)
            width, height = Image.open(io.BytesIO(data)).size
        except Exception:
            continue
        if width * height > best_pixels:
            best, best_pixels = data, width * height
        if width >= 1080:
            break
    return best


def download_photos(url, folder, ytdlp, stop, emit):
    """Save the photos of a post. Returns (photo files, has_video)."""
    result = subprocess.run([str(ytdlp), "--ignore-config", "--ignore-no-formats-error", "-J", url],
                            capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    if stop.is_set():
        raise backend.Cancelled
    try:
        info = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return [], False
    entries = info.get("entries") or [info]
    owner = safe(info.get("uploader") or info.get("channel") or entries[0].get("uploader"))
    code = POST.search(urlparse(url).path)
    code = code.group(1) if code else info.get("id", "post")
    emit("title", f"{owner} · {len(entries)} item(ns)")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files, has_video = [], False
    for index, entry in enumerate(entries, start=1):
        if stop.is_set():
            raise backend.Cancelled
        if entry.get("formats"):
            has_video = True
            continue
        candidates = [thumb["url"] for thumb in entry.get("thumbnails") or [] if thumb.get("url")]
        if entry.get("thumbnail"):
            candidates.append(entry["thumbnail"])
        if not candidates:
            continue
        emit("stage", tr("Baixando foto {index} de {count}…", index=index, count=len(entries)))
        data = best_image(candidates)
        if not data:
            continue
        suffix = f" {index:02d}" if len(entries) > 1 else ""
        target = folder / f"{owner} [{code}]{suffix}.jpg"
        number = 2
        while target.exists():
            target = folder / f"{owner} [{code}]{suffix} ({number}).jpg"
            number += 1
        target.write_bytes(data)
        files.append(target)
        emit("progress", index / len(entries))
    return files, has_video


def username(url):
    parts = [part for part in urlparse(url).path.split("/") if part]
    return parts[0] if parts else ""


def threads_picture(user, instagram_data, stop):
    """Larger copy of the profile picture from the public Threads profile (up to 640 px, usually the original
    upload), used only when it is the same picture as on Instagram: Threads lets people pick another one.
    Returns None otherwise."""
    import io
    import json
    import facebook
    backend.ensure_deps()
    from PIL import Image, ImageChops, ImageStat

    dom = facebook.render(f"https://www.threads.com/@{user}", stop) or ""
    match = re.search(r'"hd_profile_pic_versions":(\[[^\]]*\])', dom)
    if not match:
        return None
    versions = [v for v in json.loads(match.group(1)) if v.get("url")]
    if not versions:
        return None
    best = max(versions, key=lambda v: v.get("height") or 0)
    data = fetch(best["url"])
    big = Image.open(io.BytesIO(data)).convert("RGB")
    small = Image.open(io.BytesIO(instagram_data)).convert("RGB")
    if big.width <= small.width:
        return None
    difference = ImageStat.Stat(ImageChops.difference(big.resize(small.size, Image.LANCZOS), small)).mean
    # Same picture: ~1 (JPEG noise); a different one: 50+ (measured 07/12/2026).
    return data if sum(difference) / 3 < 8 else None


def download_profile_picture(url, folder, stop, emit):
    """Profile link: save the account's profile picture in the best size public pages give.

    Logged out, Instagram itself only serves 150x150 (the CDN signs the size; a bigger stp returns 403,
    checked 07/12/2026); the public Threads profile often has the same picture up to 640 px. The original
    (up to 1080) needs a logged-in session. Pages are rendered in headless Chrome (raw HTML is a login wall).
    """
    import html
    import facebook

    user = username(url)
    emit("title", tr("@{user} · foto de perfil", user=user))
    emit("stage", tr("Abrindo o perfil…"))
    dom = html.unescape(facebook.render(f"https://www.instagram.com/{user}/", stop) or "")
    picture = None
    for tag in re.findall(r"<img\b[^>]*>", dom):
        alt = re.search(r'alt="([^"]*)"', tag)
        src = re.search(r'src="([^"]+)"', tag)
        if alt and src and alt.group(1).lower() == f"{user.lower()}'s profile picture":
            picture = src.group(1)
            break
    if not picture:
        raise RuntimeError(tr("Não achei a foto de perfil de @{user} (perfil inexistente ou o Instagram pediu login).", user=user))
    if stop.is_set():
        raise backend.Cancelled
    emit("stage", tr("Baixando a foto de perfil…"))
    data = fetch(picture)
    emit("stage", tr("Procurando a foto de perfil em alta…"))
    try:
        data = threads_picture(user, data, stop) or data
    except backend.Cancelled:
        raise
    except Exception:
        pass  # keep Instagram's copy
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{safe(user)} (foto de perfil).jpg"
    number = 2
    while target.exists():
        target = folder / f"{safe(user)} (foto de perfil) ({number}).jpg"
        number += 1
    target.write_bytes(data)
    emit("progress", 1.0)
    return [target]
