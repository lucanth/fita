"""Shrink a copied Python runtime for the release (never run it on the development runtime).

    runtime\\python.exe -I tools\\slim_runtime.py <staged runtime folder>

- The standard library keeps only compiled .pyc files (sourceless, faster to start than a zip) and drops tests,
  IDLE, lib2to3, venv, ensurepip, pydoc data, turtle demos and sqlite3. A python312._pth pins the search path.
- Test and unused extension modules are removed from DLLs; Tix, Tk demos and Tcl time-zone data are removed.
"""
import compileall
import shutil
import sys
import tempfile
from pathlib import Path

runtime = Path(sys.argv[1]).resolve()
if (runtime / "python.exe").samefile(sys.executable):
    raise SystemExit("Refusing to slim the runtime that is running this script.")
lib = runtime / "Lib"
SKIP_DIRS = {"tkinter", "test", "tests", "idlelib", "ensurepip", "lib2to3", "pydoc_data", "turtledemo", "venv", "sqlite3",
             "site-packages", "__pycache__", "msilib"}
SKIP_FILES = {"turtle.py", "this.py", "antigravity.py", "__phello__.foo.py"}
DLLS = ["_ctypes_test.pyd", "_testbuffer.pyd", "_testcapi.pyd", "_testclinic.pyd", "_testconsole.pyd",
        "_testimportmultiple.pyd", "_testinternalcapi.pyd", "_testmultiphase.pyd", "_testsinglephase.pyd",
        "_msi.pyd", "_sqlite3.pyd", "sqlite3.dll", "winsound.pyd"]
TCL = ["tcl/tix8.4.3", "tcl/tk8.6/demos", "tcl/tcl8.6/tzdata", "tcl/tk8.6/images"]


def size(path):
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


before = size(runtime)
with tempfile.TemporaryDirectory() as work:
    work = Path(work)
    for source in lib.rglob("*.py"):
        relative = source.relative_to(lib)
        if SKIP_DIRS & set(relative.parts[:-1]) or relative.name in SKIP_FILES:
            continue
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    if not compileall.compile_dir(str(work), quiet=1, legacy=True, optimize=0):
        raise SystemExit("compileall failed")
    pems = {pem.name: pem.read_bytes() for pem in lib.glob("*.pem")}  # ssl.py of this runtime reads codex-rejected-cas.pem next to itself
    shutil.rmtree(lib)
    lib.mkdir()
    for name, data in pems.items():
        (lib / name).write_bytes(data)
    for pyc in work.rglob("*.pyc"):
        target = lib / pyc.relative_to(work)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(pyc), str(target))
# Pin the search path: without Lib, Python would otherwise read PythonPath from the registry and mix in another
# installed Python 3.12 (crashes). Paths are relative to this file; ..\app makes the app modules importable.
name = f"python{sys.version_info.major}{sys.version_info.minor}"
(runtime / f"{name}._pth").write_text("Lib\nDLLs\n.\n../app\n", encoding="ascii")
for name in DLLS:
    (runtime / "DLLs" / name).unlink(missing_ok=True)
for folder in TCL:
    shutil.rmtree(runtime / folder, ignore_errors=True)
# The window is WebView2 now (pywebview): Tk, Tcl and IDLE are dead weight.
shutil.rmtree(runtime / "tcl", ignore_errors=True)
for leftover in ("DLLs/_tkinter.pyd", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "tcl86t.dll", "tk86t.dll", "_tkinter.pyd"):
    (runtime / leftover).unlink(missing_ok=True)
print(f"runtime {before / 2**20:.1f} MB -> {size(runtime) / 2**20:.1f} MB")
