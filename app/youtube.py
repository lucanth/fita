"""YouTube sign-in done by the user inside Fita. The cookies stay in the app's WebView2 profile and are only
written to a temporary file for yt-dlp when YouTube refuses to work without an account."""
from email.utils import parsedate_to_datetime
from threading import Event, Lock

from i18n import tr
from instagram_full import delete_cookies

# A page without scripts: enough to read the cookies, and YouTube does not rotate them while the window sits there.
SITE = "https://www.youtube.com/robots.txt"
LOGIN = ("https://accounts.google.com/ServiceLogin?service=youtube"
         "&continue=https%3A%2F%2Fwww.youtube.com%2F")


def is_youtube_domain(domain):
    host = domain.lstrip(".").lower()
    return host == "youtube.com" or host.endswith(".youtube.com")


def logged_in(morsels):
    names = {m.key for m in morsels if m.value and is_youtube_domain(m["domain"])}
    return "LOGIN_INFO" in names and bool(names & {"SAPISID", "__Secure-3PAPISID"})


def netscape(morsels):
    """Cookie file in the format yt-dlp reads, youtube.com only."""
    lines = ["# Netscape HTTP Cookie File"]
    for m in morsels:
        domain = m["domain"]
        if not is_youtube_domain(domain):
            continue
        try:
            expires = max(0, int(parsedate_to_datetime(m["expires"]).timestamp()))
        except (TypeError, ValueError, OverflowError, OSError):
            expires = 0  # session cookie
        fields = [("#HttpOnly_" if m["httponly"] else "") + domain, "TRUE" if domain.startswith(".") else "FALSE",
                  m["path"] or "/", "TRUE" if m["secure"] else "FALSE", str(expires), m.key, m.value]
        if not any(c in field for field in fields for c in "\t\r\n"):
            lines.append("\t".join(fields))
    return "\n".join(lines) + "\n"


class Session:
    """Owns the YouTube windows (login and cookie reader). Created by ui.Api; webview is passed in."""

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
                window = self.webview.create_window("Fita · YouTube", SITE, hidden=True, width=800, height=600)
                window.events.loaded += lambda: self.loaded.set()
                if not self.loaded.wait(40):
                    raise RuntimeError(tr("O YouTube não abriu (sem internet?)."))
                self.window = window
            return self.window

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
        window = self.webview.create_window(tr("Entrar no YouTube · Fita"), LOGIN, width=500, height=780)
        self.login_window = window

        def closed():
            self.login_window = None
        window.events.closed += closed

    # ---- session
    def cookies(self):
        return [morsel for jar in self._worker().get_cookies() for morsel in jar.values()]

    def status(self):
        try:
            return {"logged": logged_in(self.cookies())}
        except Exception:
            return {"logged": False}

    def logout(self):
        done = False
        try:
            # google.com too: otherwise the next "Entrar" signs straight back into the same account.
            done = delete_cookies(self._worker(), ("youtube.com", "google.com"))
        finally:
            self.close()
        return {"logged": not done}

    def export_cookies(self, path):
        try:
            morsels = self.cookies()
            if not logged_in(morsels):
                return False
            with open(path, "w", encoding="utf-8", newline="\n") as out:
                out.write(netscape(morsels))
            return True
        except Exception:
            return False
