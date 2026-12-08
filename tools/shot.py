r"""Screenshot of a window by title with PrintWindow (PW_RENDERFULLCONTENT), so nothing on top of it leaks in.
Usage: runtime\python.exe -I -X utf8 tools\shot.py <window title> <out.png> [--size WxH] [--pid PID]"""
import ctypes, sys, time
from ctypes import wintypes as w
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "app" / "lib"))
from PIL import Image

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
title, out = sys.argv[1], sys.argv[2]
pid = int(sys.argv[sys.argv.index("--pid") + 1]) if "--pid" in sys.argv else None
found = []
@ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
def each(h, _):
    if user32.IsWindowVisible(h):
        n = user32.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1); user32.GetWindowTextW(h, buf, n + 1)
        owner = w.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(owner))
        r = w.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
        if buf.value == title and (pid is None or owner.value == pid) and r.right - r.left > 300:
            found.append(h)
    return True
user32.EnumWindows(each, 0)
if not found:
    sys.exit("window not found")
hwnd = found[0]
if "--size" in sys.argv:
    width, height = map(int, sys.argv[sys.argv.index("--size") + 1].split("x"))
    user32.SetWindowPos(hwnd, None, 40, 40, width, height, 0x14)
    time.sleep(1.2)
rect = w.RECT(); user32.GetClientRect(hwnd, ctypes.byref(rect))
rect = w.RECT(); user32.GetWindowRect(hwnd, ctypes.byref(rect))
W, H = rect.right - rect.left, rect.bottom - rect.top
dc = user32.GetWindowDC(hwnd); mem = gdi32.CreateCompatibleDC(dc); bmp = gdi32.CreateCompatibleBitmap(dc, W, H)
gdi32.SelectObject(mem, bmp); user32.PrintWindow(hwnd, mem, 2)
class BI(ctypes.Structure):
    _fields_ = [("s", w.DWORD), ("w", w.LONG), ("h", w.LONG), ("p", w.WORD), ("b", w.WORD), ("c", w.DWORD), ("i", w.DWORD), ("x", w.LONG), ("y", w.LONG), ("u", w.DWORD), ("m", w.DWORD)]
bi = BI(ctypes.sizeof(BI), W, -H, 1, 32, 0, 0, 0, 0, 0, 0)
buf = ctypes.create_string_buffer(W * H * 4)
gdi32.GetDIBits(mem, bmp, 0, H, buf, ctypes.byref(bi), 0)
Image.frombuffer("RGBA", (W, H), buf, "raw", "BGRA", 0, 1).convert("RGB").save(out)
print("saved", out, W, H)
