"""YouTube sign-in flow without network: yt-dlp and the WebView session are fakes.

    runtime\\python.exe tools\\test_youtube.py
"""
import io
import sys
import tempfile
from http.cookies import SimpleCookie
from pathlib import Path
from threading import Event

APP = Path(__file__).resolve().parents[1] / "app"
sys.path[:0] = [str(APP), str(APP / "lib")]

import backend  # noqa: E402
import downloader  # noqa: E402
import youtube  # noqa: E402
from i18n import tr  # noqa: E402

URL = "https://www.youtube.com/watch?v=abc"
BOT = "ERROR: [youtube] abc: Sign in to confirm you’re not a bot."
FORBIDDEN = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


def morsel(name, value, domain, httponly=False, expires="Fri, 01 Jan 2100 00:00:00 GMT"):
    jar = SimpleCookie()
    jar[name] = value
    jar[name].update({"domain": domain, "path": "/", "secure": True, "httponly": httponly, "expires": expires})
    return jar[name]


COOKIES = [morsel("SAPISID", "s1", ".youtube.com"), morsel("LOGIN_INFO", "s2", ".youtube.com", httponly=True),
           morsel("SID", "g", ".google.com"), morsel("x", "y", ".notyoutube.com")]


class FakeSession(youtube.Session):
    def __init__(self, morsels):
        super().__init__(None)
        self.morsels = morsels

    def cookies(self):
        return self.morsels


class FakeYtdlp:
    """Stands for subprocess.Popen: each run takes the next outcome ('ok', an error line or 'hang')."""

    def __init__(self, *outcomes):
        self.outcomes, self.runs, self.files = list(outcomes), [], []

    def __call__(self, args, stdout=None, stderr=None, **kwargs):
        outcome = self.outcomes.pop(0)
        cookies = Path(args[args.index("--cookies") + 1]) if "--cookies" in args else None
        self.runs.append(cookies.read_text(encoding="utf-8") if cookies else None)
        if cookies:
            self.files.append(cookies)
        process = type("Process", (), {"pid": 0})()
        process.stdout, process.returncode = io.BytesIO(), 0
        process.poll = lambda: None if outcome == "hang" else process.returncode
        if outcome == "ok":
            video = Path(args[args.index("-P") + 1]) / "video.mp4"
            video.write_bytes(b"x")
            process.stdout = io.BytesIO(f"FILE|{video}\n".encode("utf-8"))
        elif outcome != "hang":
            stderr.write(outcome.encode("utf-8"))
            process.returncode = 1
        return process


class Stop(Event):
    """Never really waits, so the 403 pauses cost nothing. cancel_after sets it after that many polls."""

    def __init__(self, cancel_after=None):
        super().__init__()
        self.left = cancel_after

    def wait(self, timeout=None):
        if self.left is not None:
            self.left -= 1
            if self.left < 0:
                self.set()
        return self.is_set()


def run(ytdlp, session, stop=None):
    downloader.subprocess.Popen = ytdlp
    with tempfile.TemporaryDirectory() as folder:
        options = downloader.DownloadOptions(compatible=False)
        try:
            downloader.download(URL, options, folder, stop or Stop(), lambda *a: None, session)
            return None
        except Exception as error:
            return error
        finally:
            assert not any(f.exists() for f in ytdlp.files), "cookie file left behind"
            assert not any(Path(folder) in f.parents for f in ytdlp.files), "cookie file inside the destination"


def main():
    downloader.YTDLP = Path(__file__)  # only has to exist
    downloader.kill_tree = lambda process: None
    logged, anonymous = FakeSession(COOKIES), FakeSession([])
    ask = tr("O YouTube está barrando downloads nesta conexão. Reinicie o modem ou tente mais tarde. Entrar no YouTube, na página Baixar, é opcional.")
    refused = tr("O YouTube recusou mesmo com a sua conta. Saia e entre de novo na página Baixar, ou tente mais tarde.")

    for session in (anonymous, None):
        fake = FakeYtdlp(BOT)
        assert str(run(fake, session)) == ask and fake.runs == [None]

    fake = FakeYtdlp("ok")
    assert run(fake, logged) is None and fake.runs == [None], "no cookies unless asked"

    fake = FakeYtdlp(BOT, "ok")
    assert run(fake, logged) is None and fake.runs[0] is None and "SAPISID\ts1" in fake.runs[1]

    fake = FakeYtdlp(BOT, BOT)
    assert str(run(fake, logged)) == refused and len(fake.runs) == 2

    fake = FakeYtdlp(FORBIDDEN, "ok")
    assert run(fake, anonymous) is None and fake.runs == [None, None]
    fake = FakeYtdlp(BOT, FORBIDDEN, "ok")
    assert run(fake, logged) is None and fake.runs[1] and fake.runs[2], "403 retry keeps the cookies"

    fake = FakeYtdlp(BOT, "hang")
    error = run(fake, logged, Stop(cancel_after=0))
    assert isinstance(error, backend.Cancelled) and len(fake.files) == 1

    text = youtube.netscape(COOKIES)
    rows = [line.split("\t") for line in text.splitlines()[1:]]
    assert [r[0] for r in rows] == [".youtube.com", "#HttpOnly_.youtube.com"], rows
    assert rows[0][1:5] == ["TRUE", "/", "TRUE", "4102444800"], rows[0]
    assert not youtube.logged_in([COOKIES[0]]) and youtube.logged_in(COOKIES)
    print("ok: YouTube sign-in flow")


if __name__ == "__main__":
    main()
