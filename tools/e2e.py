r"""Drive the real Fita window from a test: start the app with FITA_TEST_DIR, run JS in the page, read the result.
Import as a module: from e2e import App; app = App(); app.js("1+1"); app.shot("prints/x.png"); app.close()"""
import json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

class App:
    def __init__(self, root=ROOT, folder=None):
        self.root = Path(root)
        self.dir = Path(folder or (self.root / ".e2e")); self.dir.mkdir(exist_ok=True)
        for f in self.dir.glob("*"): f.unlink()
        env = {**os.environ, "FITA_TEST_DIR": str(self.dir)}
        self.proc = subprocess.Popen([str(self.root / "runtime" / "pythonw.exe"), str(self.root / "app" / "ui.py")], env=env, cwd=str(self.root))
        self.t0 = time.time()
        for _ in range(100):
            time.sleep(0.2)
            try:
                if self.js("!!document.querySelector('.nav')") is True: break
            except Exception: pass
        self.open_seconds = round(time.time() - self.t0, 2)
    def js(self, code, wait=30):
        (self.dir / "out.json").unlink(missing_ok=True)
        (self.dir / "in.js").write_text(code, encoding="utf-8")
        end = time.time() + wait
        while time.time() < end:
            time.sleep(0.1)
            out = self.dir / "out.json"
            if out.is_file() and not (self.dir / "in.js").exists():
                return json.loads(out.read_text(encoding="utf-8"))
        raise TimeoutError(code[:60])
    def shot(self, path, size=None):
        args = [str(self.root / "runtime" / "python.exe"), "-I", "-X", "utf8", str(self.root / "tools" / "shot.py"), "Fita", str(path), "--pid", str(self.proc.pid)]
        if size: args += ["--size", size]
        return subprocess.run(args, capture_output=True, text=True).stdout.strip()
    def close(self):
        self.proc.terminate()
