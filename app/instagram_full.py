"""Instagram "full profile": posts, reels, tagged, highlights and the HD profile picture, one subfolder each.

Logged out, Instagram shows only ~12 grid items and a 150 px picture; highlights and tagged need a session
(checked 10/12/2026). The user logs in once inside a Fita window (WebView2, persistent profile in DATA); the
session is only used while the "full profile" option is on.

Browsing like a person (10/12/2026): direct calls to the private REST API answered 404 (endpoints gone) and
then 429, so Fita makes no API calls of its own. It opens the profile in its own window, scrolls the grid,
opens the Reels and Tagged tabs and each highlight, at a human pace, and reads the media the page itself
receives: the JSON preloaded in the HTML (script[type="application/json"]) and the page's own GraphQL
responses (fetch/XHR hook). Only the media files are then fetched from the CDN.
"""
import json
import os
from pathlib import Path
import random
import re
import shutil
import time
from threading import Event, Lock, Thread
from urllib.parse import urlparse
import urllib.request

import backend
from i18n import tr
import instagram

SITE = "https://www.instagram.com/"
LOGIN = "https://www.instagram.com/accounts/login/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SCROLL_PAUSE = (2.5, 4.5)     # seconds between scrolls, like someone looking at the grid
PAGE_PAUSE = (3.0, 5.0)       # after each page opens
MAX_SCROLLS = 120
LIMIT_TEXT = ("please wait a few minutes", "aguarde alguns minutos", "try again later", "tente novamente mais tarde",
              "espera unos minutos")

HOOK = r"""(() => {
  if (window.__fitaHook) return 1;
  window.__fitaHook = 1; window.__fitaCap = [];
  const keep = (t) => { if (t && (t.indexOf('xdt_') >= 0 || t.indexOf('hd_profile_pic') >= 0)) window.__fitaCap.push(t); };
  const wanted = (u) => /graphql|\/api\//.test(String(u || ''));
  const f = window.fetch;
  window.fetch = function (...a) {
    return f.apply(this, a).then((r) => {
      try { const u = a[0] && a[0].url ? a[0].url : a[0]; if (wanted(u)) r.clone().text().then(keep).catch(() => {}); } catch (e) {}
      return r;
    });
  };
  const o = XMLHttpRequest.prototype.open, s = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__fitaUrl = u; return o.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    this.addEventListener('load', () => { try { if (wanted(this.__fitaUrl)) keep(this.responseText); } catch (e) {} });
    return s.apply(this, arguments);
  };
  return 1;
})()"""

COLLECT = r"""(() => {
  const pre = [...document.querySelectorAll('script[type="application/json"]')].map((s) => s.textContent).filter((t) => t.indexOf('xdt_') >= 0 || t.indexOf('hd_profile_pic') >= 0);
  const cap = window.__fitaCap || []; window.__fitaCap = [];
  const grid = [...document.querySelectorAll('main a[href*="/p/"], main a[href*="/reel/"]')].map((a) => a.getAttribute('href'));
  const links = [...document.querySelectorAll('a[href*="/stories/highlights/"]')].map((a) => [a.getAttribute('href'), (a.innerText || a.getAttribute('aria-label') || '').trim()]);
  const pic = [...document.querySelectorAll('img')].filter((i) => /profile picture|foto do perfil|foto de perfil/i.test(i.alt || '')).map((i) => [i.alt || '', i.src, i.naturalWidth || 0]);
  return JSON.stringify({ pre, cap, links, pic, grid, href: location.href, text: (document.body ? document.body.innerText : '').slice(0, 600) });
})()"""

CLICK_VIEW = r"""(() => {
  const b = [...document.querySelectorAll('div[role="button"],button')].find((x) => /^(view story|ver story|ver stories|ver hist[oó]ria|ver destaque|ver)$/i.test((x.innerText || '').trim()));
  if (b) { b.click(); return true; } return false;
})()"""


def data_dir():
    """WebView2 profile (cookies) next to the app when writable, else in %APPDATA%\\Fita."""
    local = backend.ROOT / "data"
    if os.access(backend.ROOT, os.W_OK):
        return local
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "Fita" / "data"


def log(text):
    """Diagnostics for the Instagram session (data/ig_debug.log, no cookies or tokens written)."""
    try:
        path = data_dir() / "ig_debug.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as out:
            out.write(time.strftime("%H:%M:%S ") + text + "\n")
    except OSError:
        pass


def delete_cookies(window, domains, timeout=15):
    """Delete the cookies of these domains only. The WebView2 profile is shared by every window of the app and
    pywebview's clear_cookies() empties all of it. Returns True when done."""
    from System import Action, Func, Type
    from System.Collections.Generic import List
    from System.Threading.Tasks import Task
    from Microsoft.Web.WebView2.Core import CoreWebView2Cookie
    form, done, ok = window.native, Event(), []

    def start():
        manager = form.webview.CoreWebView2.CookieManager

        def remove(task):  # back on the UI thread, where cookies may be touched
            try:
                for cookie in list(task.Result):
                    host = cookie.Domain.lstrip(".").lower()
                    if any(host == d or host.endswith("." + d) for d in domains):
                        manager.DeleteCookie(cookie)
                ok.append(True)
            finally:
                done.set()
        # An empty address lists the cookies of the whole profile.
        manager.GetCookiesAsync("").ContinueWith(Action[Task[List[CoreWebView2Cookie]]](remove),
                                                 form.browser.syncContextTaskScheduler)
        return None
    form.Invoke(Func[Type](start))
    done.wait(timeout)
    return bool(ok)


class Blocked(RuntimeError):
    pass


class Session:
    """Owns the Instagram windows (login and worker). Created by ui.Api; webview is passed in."""

    def __init__(self, webview):
        self.webview = webview
        self.window = None
        self.login_window = None
        self.lock = Lock()
        self.loaded = Event()

    # ---- windows
    def _worker(self):
        with self.lock:
            if self.window is None:
                self.loaded.clear()
                window = self.webview.create_window("Fita · Instagram", SITE, hidden=True, width=1000, height=820)
                window.events.loaded += lambda: self.loaded.set()
                if not self.loaded.wait(40):
                    raise RuntimeError(tr("O Instagram não abriu (sem internet?)."))
                self.window = window
                self._native(window, early_hook=True)
            return self.window

    @staticmethod
    def _native(window, early_hook=False, offscreen=False):
        """WebView2/WinForms bits pywebview does not expose: the hook before any page script runs (the
        profile header, with the HD picture, is fetched before a script run after load could see it), and a
        window that is shown but placed beyond every monitor, without a taskbar button. A hidden WebView is
        throttled and stops loading the grid while scrolling (measured 10/12/2026: 12 items hidden, 27 shown)."""
        try:
            from System import Func, Type
            from System.Drawing import Point
            from System.Windows.Forms import FormStartPosition, SystemInformation
            form = window.native

            def apply():
                if early_hook:
                    form.webview.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(HOOK)
                if offscreen:
                    form.ShowInTaskbar = False
                    form.StartPosition = FormStartPosition.Manual
                    area = SystemInformation.VirtualScreen
                    form.Location = Point(area.Right + 200, area.Top)
                    form.Show()
                return None
            form.Invoke(Func[Type](apply))
        except Exception as error:
            log(f"native: {error!r}")

    def show_offscreen(self):
        self._native(self._worker(), offscreen=True)

    def close(self):
        with self.lock:
            if self.window is not None:
                try:
                    self.window.destroy()
                except Exception:
                    pass
                self.window = None

    def open_login(self):
        if self.login_window is not None:
            try:
                self.login_window.show()
                self.login_window.restore()
                return
            except Exception:
                self.login_window = None
        window = self.webview.create_window(tr("Entrar no Instagram · Fita"), LOGIN, width=500, height=780)
        self.login_window = window

        def closed():
            self.login_window = None
            self.close()  # the worker reloads with the new cookies next time
        window.events.closed += closed

    def cookies(self):
        result = {}
        for jar in self._worker().get_cookies():
            for name, morsel in jar.items():
                result[name] = morsel.value
        return result

    def status(self):
        try:
            cookies = self.cookies()
        except Exception:
            return {"logged": False}
        return {"logged": bool(cookies.get("sessionid") and cookies.get("ds_user_id"))}

    def logout(self):
        done = False
        try:
            done = delete_cookies(self._worker(), ("instagram.com",))
        finally:
            self.close()
        return {"logged": not done}

    # ---- browsing
    def js(self, script, stop, timeout=40):
        """evaluate_js run aside, so a page that never answers cannot hang the job."""
        window, box, done = self._worker(), {}, Event()

        def run():
            try:
                box["value"] = window.evaluate_js(script)
            except Exception as error:
                box["error"] = error
            done.set()
        Thread(target=run, daemon=True).start()
        for _ in range(int(timeout * 10)):
            if done.wait(0.1):
                break
            if stop.is_set():
                raise backend.Cancelled
        else:
            raise RuntimeError(tr("O Instagram demorou demais para responder."))
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def wait(self, stop, span):
        if stop.wait(random.uniform(*span)):
            raise backend.Cancelled

    def goto(self, url, stop):
        window = self._worker()
        self.loaded.clear()
        window.load_url(url)
        for _ in range(400):  # 40 s
            if self.loaded.wait(0.1):
                break
            if stop.is_set():
                raise backend.Cancelled
        self.wait(stop, PAGE_PAUSE)
        self.js(HOOK, stop)

    def collect(self, stop):
        raw = self.js(COLLECT, stop)
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        href, text = data.get("href", ""), (data.get("text") or "").lower()
        if "/challenge" in href or "/checkpoint" in href:
            raise Blocked(tr("O Instagram pediu uma verificação. Abra “Entrar no Instagram”, confirme e tente de novo."))
        if "/accounts/login" in href:
            raise Blocked(tr("A sessão do Instagram não vale mais. Entre de novo em “Entrar no Instagram”."))
        if any(sign in text for sign in LIMIT_TEXT):
            raise Blocked(tr("O Instagram pediu para esperar. Parei para proteger a conta; tente mais tarde."))
        return data


# ---------------------------------------------------------------- what the page received

def documents(texts):
    """JSON documents in page texts (GraphQL answers may come prefixed or as several lines)."""
    for text in texts:
        text = text.strip()
        if text.startswith("for (;;);"):
            text = text[9:]
        try:
            yield json.loads(text)
            continue
        except ValueError:
            pass
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    yield json.loads(line)
                except ValueError:
                    pass


def media_key(node):
    return str(node.get("code") or str(node.get("pk") or node.get("id") or "").split("_")[0])


def richness(node):
    """Grid and tagged lists can carry only a cover; the post page has dates, videos and every carousel item."""
    children = node.get("carousel_media") or []
    return (bool(node.get("taken_at")) + bool(node.get("video_versions")) * 2 + len(children)
            + any(c.get("video_versions") for c in children) * 2)


def incomplete(item):
    if not item.get("taken_at"):
        return True
    if item.get("media_type") == 2 and not item.get("video_versions"):
        return True
    if item.get("media_type") == 8 and not item.get("carousel_media"):
        return True
    return False


def is_media(node):
    return ("image_versions2" in node or "video_versions" in node or "carousel_media" in node) and \
        ("code" in node or "pk" in node or "id" in node)


class Harvest:
    """Everything media-like the page received, keyed by context (the xdt_* query name it came under)."""

    def __init__(self, user):
        self.user = user.lower()
        self.media = {}          # pk -> (context, item)
        self.highlight_items = {}  # "highlight:ID" -> {pk: item}
        self.titles = {}
        self.picture = None
        self.picture_size = 0
        self.contexts = {}
        self.grid = {}           # code -> page it was seen on (grid links in the DOM)
        self.origin = {}         # code -> page where it was first seen
        self.page = ""

    def add(self, texts, page):
        self.page = page
        before = len(self.media) + sum(len(v) for v in self.highlight_items.values())
        for document in documents(texts):
            self._walk(document, page)
        return len(self.media) + sum(len(v) for v in self.highlight_items.values()) - before

    def _walk(self, node, ctx):
        if isinstance(node, list):
            for value in node:
                self._walk(value, ctx)
            return
        if not isinstance(node, dict):
            return
        if str(node.get("username", "")).lower() == self.user:
            versions = [node.get("hd_profile_pic_url_info")] + list(node.get("hd_profile_pic_versions") or [])
            for version in versions:
                if isinstance(version, dict) and version.get("url"):
                    size = version.get("width") or 1080
                    if size > self.picture_size:
                        self.picture, self.picture_size = version["url"], size
        ident = node.get("id")
        if isinstance(ident, str) and ident.startswith("highlight:"):
            if node.get("title"):
                self.titles[ident] = node["title"]
            if isinstance(node.get("items"), list):
                bucket = self.highlight_items.setdefault(ident, {})
                for item in node["items"]:
                    if isinstance(item, dict) and is_media(item):
                        bucket[str(item.get("pk") or item.get("id"))] = item
                node = {k: v for k, v in node.items() if k != "items"}
        if is_media(node) and "reels_media" not in ctx and "story" not in ctx:
            key = media_key(node)
            self.contexts[ctx] = self.contexts.get(ctx, 0) + 1
            old = self.media.get(key)
            if old is None:
                self.media[key] = (ctx, node)
                self.origin[key] = self.page
            elif richness(node) > richness(old[1]):
                self.media[key] = (old[0], node)  # keep where it was first seen (its folder), take the fuller data
            return
        for key, value in node.items():
            self._walk(value, key if key.startswith("xdt_") else ctx)

    def split(self):
        """(posts, reels, tagged) by the query each item came from, falling back to the page it was on."""
        posts, reels, tagged = [], [], []
        for key, (ctx, item) in self.media.items():
            if self.origin.get(key) not in ("page:profile", "page:reels", "page:tagged"):
                continue  # seen only on an opened post page ("more posts from ..."): not this profile's
            owner = str(((item.get("user") or item.get("owner") or {}).get("username")) or "").lower()
            authors = {owner} | {str(c.get("username", "")).lower() for c in item.get("coauthor_producers") or []
                                 if isinstance(c, dict)}
            clip = item.get("product_type") == "clips"
            if "usertag" in ctx or "tagged" in ctx:
                tagged.append(item)
            elif self.user not in authors and owner:
                continue
            elif "clips" in ctx or ctx == "page:reels":
                reels.append(item)
            elif "timeline" in ctx or ctx == "page:profile":
                (reels if clip else posts).append(item)
            elif ctx == "page:tagged" and owner != self.user:
                tagged.append(item)
        order = lambda i: i.get("taken_at") or 0
        return (sorted(posts, key=order, reverse=True), sorted(reels, key=order, reverse=True),
                sorted(tagged, key=order, reverse=True))


# ---------------------------------------------------------------- media helpers

def best_files(item):
    """(url, ext) of every file in a post: carousel children or the item itself, biggest version."""
    files = []
    for media in item.get("carousel_media") or [item]:
        videos = media.get("video_versions") or []
        if videos:
            best = max(videos, key=lambda v: (v.get("width") or 0) * (v.get("height") or 0))
            files.append((best["url"], ".mp4"))
            continue
        candidates = (media.get("image_versions2") or {}).get("candidates") or []
        if candidates:
            best = max(candidates, key=lambda c: (c.get("width") or 0) * (c.get("height") or 0))
            ext = Path(urlparse(best["url"]).path).suffix.lower()
            files.append((best["url"], ext if ext in (".jpg", ".jpeg", ".webp", ".png", ".heic") else ".jpg"))
    return files


def day(item):
    stamp = item.get("taken_at") or 0
    return time.strftime("%Y-%m-%d", time.localtime(stamp)) if stamp else "sem-data"


# ---------------------------------------------------------------- download

def browse(session, harvest, url, page, stop, emit, label):
    """Open a page and scroll until it stops bringing new media."""
    session.goto(url, stop)
    quiet, data = 0, {}
    for round_ in range(MAX_SCROLLS):
        data = session.collect(stop)
        new = harvest.add(data.get("pre", []) + data.get("cap", []), page)
        for href in data.get("grid", []):
            match = re.search(r"/(?:p|reel)/([A-Za-z0-9_-]+)", href or "")
            if match:
                harvest.grid.setdefault(match.group(1), page)
        emit("stage", tr("{label}: {count} itens…", label=label, count=len(harvest.media)))
        quiet = 0 if new else quiet + 1
        if quiet >= 3:
            break
        session.js("window.scrollBy(0, Math.max(900, document.body.scrollHeight))", stop)
        session.wait(stop, SCROLL_PAUSE)
    log(f"{page}: media={len(harvest.media)} contexts={harvest.contexts}")
    return data


def profile_picture(url, folder, session, stop, emit):
    """Profile link (option off) with the Fita session: the original picture, up to 1080 px. Logged out,
    Instagram only serves 150 px, which the Uto refused (14/12/2026: "sempre em HD"). Returns the file or
    None when there is no session or the page gave no HD picture."""
    user = instagram.username(url)
    emit("title", tr("@{user} · foto de perfil", user=user))
    emit("progress", None)
    emit("stage", tr("Conferindo a sessão do Instagram…"))
    if not session.status()["logged"]:
        session.close()
        return None
    harvest = Harvest(user)
    session.show_offscreen()
    try:
        emit("stage", tr("Abrindo o perfil…"))
        session.goto(f"{SITE}{user}/", stop)
        for _ in range(3):
            data = session.collect(stop)
            harvest.add(data.get("pre", []) + data.get("cap", []), "page:profile")
            if harvest.picture:
                break
            session.wait(stop, SCROLL_PAUSE)
    finally:
        session.close()
    log(f"picture only: {'hd ' + str(harvest.picture_size) if harvest.picture else 'none'}")
    if not harvest.picture:
        return None
    emit("stage", tr("Baixando a foto de perfil…"))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{instagram.safe(user)} (foto de perfil).jpg"
    number = 2
    while target.exists():
        target = folder / f"{instagram.safe(user)} (foto de perfil) ({number}).jpg"
        number += 1
    fetch_to(harvest.picture, target, stop)
    emit("progress", 1.0)
    return target


def download(url, folder, session, stop, emit):
    user = instagram.username(url)
    emit("title", tr("@{user} · perfil completo", user=user))
    emit("progress", None)
    emit("stage", tr("Conferindo a sessão do Instagram…"))
    if not session.status()["logged"]:
        raise Blocked(tr("Entre no Instagram primeiro (botão “Entrar no Instagram” na página Baixar)."))
    harvest = Harvest(user)
    session.show_offscreen()
    try:
        base = f"{SITE}{user}/"
        first = browse(session, harvest, base, "page:profile", stop, emit, tr("Posts"))
        if "Sorry, this page" in (first.get("text") or "") or "Esta página não está disponível" in (first.get("text") or ""):
            raise RuntimeError(tr("Perfil @{user} não encontrado.", user=user))
        highlight_links = []
        for href, title in first.get("links", []):
            match = re.search(r"/stories/highlights/(\d+)", href or "")
            if match and match.group(1) not in [h for h, _ in highlight_links]:
                highlight_links.append((match.group(1), title))
        mine = [p for p in first.get("pic", []) if user.lower() in p[0].lower()]
        dom_picture = max(mine, key=lambda p: p[2])[1] if mine else None
        browse(session, harvest, f"{base}reels/", "page:reels", stop, emit, tr("Reels"))
        browse(session, harvest, f"{base}tagged/", "page:tagged", stop, emit, tr("Marcados"))
        for number, (hid, title) in enumerate(highlight_links, 1):
            emit("stage", tr("Abrindo o destaque {done} de {total}…", done=number, total=len(highlight_links)))
            key = f"highlight:{hid}"
            if harvest.highlight_items.get(key):
                harvest.titles.setdefault(key, title)
                continue
            session.goto(f"{SITE}stories/highlights/{hid}/", stop)
            for _ in range(4):
                data = session.collect(stop)
                harvest.add(data.get("pre", []) + data.get("cap", []), "page:highlight")
                if harvest.highlight_items.get(key):
                    break
                session.js(CLICK_VIEW, stop)
                session.wait(stop, PAGE_PAUSE)
            harvest.titles.setdefault(key, title)
            log(f"highlight {number}: items={len(harvest.highlight_items.get(key, {}))}")
        # Open, like a person clicking, every post seen only as a cover (most tagged posts) or seen in the
        # grid but not in the page data, to get its date, videos and full-size files.
        todo = [(key, ctx) for key, (ctx, item) in harvest.media.items()
                if incomplete(item) and harvest.origin.get(key) in ("page:profile", "page:reels", "page:tagged")]
        todo += [(code, page) for code, page in harvest.grid.items()
                 if code not in harvest.media and page in ("page:profile", "page:reels")]
        for number, (code, ctx) in enumerate(todo, 1):
            emit("stage", tr("Abrindo post {done} de {total}…", done=number, total=len(todo)))
            session.goto(f"{SITE}p/{code}/", stop)
            data = session.collect(stop)
            known = code in harvest.media
            harvest.add(data.get("pre", []) + data.get("cap", []), "page:post")
            if code in harvest.media and not known:
                harvest.media[code] = (ctx, harvest.media[code][1])
                harvest.origin[code] = ctx
        log(f"details: opened={len(todo)} still_incomplete={sum(incomplete(harvest.media[k][1]) for k, _ in todo if k in harvest.media)} "
            f"grid={len(harvest.grid)}")
    finally:
        session.close()

    posts, reels, tagged = harvest.split()
    highlights = [(harvest.titles.get(f"highlight:{hid}") or title, list(harvest.highlight_items.get(f"highlight:{hid}", {}).values()))
                  for hid, title in highlight_links]
    log(f"split: posts={len(posts)} reels={len(reels)} tagged={len(tagged)} "
        f"highlights={[len(items) for _, items in highlights]} picture={'hd' if harvest.picture else 'dom'}")
    picture = harvest.picture or dom_picture
    if not harvest.picture and dom_picture:
        try:
            small = fetch_bytes(dom_picture)
            bigger = instagram.threads_picture(user, small, stop)
            if bigger:
                picture = bigger
        except backend.Cancelled:
            raise
        except Exception as error:
            log(f"threads picture: {error!r}")
    return save_all(user, folder, posts, reels, tagged, highlights, picture, stop, emit)


def save_all(user, folder, posts, reels, tagged, highlights, picture, stop, emit):
    root = Path(folder) / instagram.safe(user)
    names = {"posts": tr("Posts"), "reels": tr("Reels"), "tagged": tr("Marcados"),
             "highlights": tr("Destaques"), "all": tr("Tudo")}
    plan = []  # (url, target, taken_at)

    def add(items, sub, name_of):
        for item in items:
            files = best_files(item)
            for n, (link, ext) in enumerate(files, 1):
                base = name_of(item) + (f" ({n})" if len(files) > 1 else "")
                plan.append((link, root / sub / f"{base}{ext}", item.get("taken_at")))
                plan.append((link, root / names["all"] / f"{sub} - {base}{ext}", item.get("taken_at")))

    code = lambda i: i.get("code") or str(i.get("pk") or i.get("id"))
    add(posts, names["posts"], lambda i: f"{day(i)} {code(i)}")
    add(reels, names["reels"], lambda i: f"{day(i)} {code(i)}")
    add(tagged, names["tagged"],
        lambda i: f"{day(i)} @{instagram.safe((i.get('user') or i.get('owner') or {}).get('username', ''))} {code(i)}")
    used = set()
    for title, items in highlights:
        sub = instagram.safe(title) if title else tr("Destaque")
        stem, number = sub, 2
        while sub.lower() in used:
            sub = f"{stem} ({number})"
            number += 1
        used.add(sub.lower())
        items = sorted(items, key=lambda i: i.get("taken_at") or 0)
        for n, item in enumerate(items, 1):
            for m, (link, ext) in enumerate(best_files(item), 1):
                base = f"{n:03d} {day(item)}" + (f" ({m})" if m > 1 else "")
                plan.append((link, root / names["highlights"] / sub / f"{base}{ext}", item.get("taken_at")))
                plan.append((link, root / names["all"] / f"{names['highlights']} - {sub} - {base}{ext}", item.get("taken_at")))

    for key in names:
        (root / names[key]).mkdir(parents=True, exist_ok=True)

    saved, fetched = [], {}
    total = len(plan) + 1
    if picture:
        emit("stage", tr("Baixando a foto de perfil…"))
        target = root / f"{instagram.safe(user)}.jpg"
        if isinstance(picture, bytes):
            target.write_bytes(picture)
        elif not target.exists():
            fetch_to(picture, target, stop)
        saved.append(target)
    for index, (link, target, taken) in enumerate(plan, 1):
        if stop.is_set():
            raise backend.Cancelled
        emit("stage", tr("Baixando {done} de {total}…", done=index, total=len(plan)))
        emit("progress", index / total)
        if not target.exists():
            source = fetched.get(link)
            if source and source.exists():
                shutil.copy2(source, target)  # "Tudo" holds real copies (Uto, 10/12/2026)
            else:
                fetch_to(link, target, stop)
            if taken:
                os.utime(target, (taken, taken))
        fetched.setdefault(link, target)
        saved.append(target)
    emit("progress", 1.0)
    counts = tr("{posts} posts · {reels} reels · {tagged} marcados · {highlights} destaques",
                posts=len(posts), reels=len(reels), tagged=len(tagged), highlights=len(highlights))
    return saved, root, counts


def fetch_bytes(link):
    request = urllib.request.Request(link, headers={"User-Agent": UA, "Referer": SITE})
    return urllib.request.urlopen(request, timeout=30).read()


def fetch_to(link, target, stop):
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(link, headers={"User-Agent": UA, "Referer": SITE})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response, open(part, "wb") as out:
                while chunk := response.read(1 << 16):
                    if stop.is_set():
                        raise backend.Cancelled
                    out.write(chunk)
            part.replace(target)
            return
        except backend.Cancelled:
            part.unlink(missing_ok=True)
            raise
        except Exception:
            part.unlink(missing_ok=True)
            if attempt == 2:
                raise
            if stop.wait(2 + attempt * 3):
                raise backend.Cancelled
