"""Update check: asks GitHub for the latest Fita release and says whether it is newer than this version.

Only one anonymous request to api.github.com, no data sent. Turn it off with "check_updates": false in fita_settings.json.
"""
import json
import re

import components

REPO = "lucanth/fita"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE_PREFIX = f"https://github.com/{REPO}/"


def parse(version):
    """'v1.2.10' -> (1, 2, 10); anything unreadable -> None."""
    found = re.match(r"^v?(\d+(?:\.\d+){0,3})", str(version).strip())
    return tuple(int(part) for part in found.group(1).split(".")) if found else None


def newer(latest, current):
    a, b = parse(latest), parse(current)
    if a is None or b is None:
        return False
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)) > b + (0,) * (size - len(b))


def check(current, timeout=8):
    """Return {"version", "url"} when a newer release exists, else None. Never raises."""
    try:
        request = components.urllib.request.Request(
            API, headers={"User-Agent": components.USER_AGENT, "Accept": "application/vnd.github+json"})
        with components._open(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        tag = str(data.get("tag_name", ""))
        url = str(data.get("html_url", ""))
        if data.get("draft") or data.get("prerelease") or not url.startswith(PAGE_PREFIX):
            return None
        if newer(tag, current):
            return {"version": tag.lstrip("v"), "url": url}
    except Exception:
        pass
    return None
