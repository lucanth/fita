"""Modal window that offers and downloads missing components (see components.py) with a progress bar."""
from queue import Empty, Queue
from threading import Event, Thread
from tkinter import ttk
import tkinter as tk

import components
import ui_kit
from ui_kit import BG, ERROR, MUTED
from i18n import tr


def _size(value):
    return f"{value / 1e9:.1f} GB".replace(".", ",") if value >= 1e9 else f"{value / 1e6:.0f} MB"


class ComponentDialog(tk.Toplevel):
    def __init__(self, root, groups, *, decline=tr("Agora não"), note=""):
        super().__init__(root, bg=BG, padx=26, pady=22)
        self.groups, self.result = groups, False
        self.stop, self.events = Event(), Queue()
        self.title(tr("Fita · componentes"))
        self.resizable(False, False)
        self.transient(root)
        try:
            self.iconbitmap(str(components.ROOT / "Fita.ico"))
        except tk.TclError:
            pass
        total = sum(components.GROUPS[g]["size"] for g in groups)
        ui_kit.text(self, tr("Download necessário"), 15, bold=True).pack(anchor="w")
        lines = [tr("•  {title} — para {why}", title=components.GROUPS[g]['title'], why=components.GROUPS[g]['why']) for g in groups]
        body = "\n".join(lines)
        body += tr("\n\nTamanho do download: {value}. É feito uma vez só, direto das fontes oficiais.", value=_size(total))
        if note:
            body += f"\n{note}"
        ui_kit.text(self, body, 10, color=MUTED, wraplength=470).pack(anchor="w", pady=(8, 14))
        self.status = tk.StringVar(value="")
        self.bar = ttk.Progressbar(self, style="Fita.Horizontal.TProgressbar", mode="determinate", maximum=1.0,
                                   length=470)
        self.status_label = ui_kit.text(self, "", 9, color=MUTED, variable=self.status)
        buttons = tk.Frame(self, bg=BG)
        buttons.pack(side="bottom", anchor="e", pady=(16, 0))
        self.cancel_button = ui_kit.button(buttons, decline, self.close)
        self.cancel_button.pack(side="right")
        self.ok_button = ui_kit.button(buttons, tr("Baixar agora"), self.start, primary=True)
        self.ok_button.pack(side="right", padx=(0, 10))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - self.winfo_width()) // 2
        y = root.winfo_rooty() + (root.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self.ok_button.focus_set()

    def start(self):
        self.ok_button.configure(state="disabled")
        self.cancel_button.configure(text=tr("Cancelar"))
        self.bar.pack(anchor="w")
        self.status_label.pack(anchor="w", pady=(6, 0))
        self.status.set(tr("Conectando…"))
        Thread(target=self.work, daemon=True).start()
        self.after(100, self.pump)

    def work(self):
        try:
            for index, group in enumerate(self.groups):
                share = 1 / len(self.groups)
                components.install(group, lambda f, t, i=index: self.events.put(("progress", (i + f) * share, t)),
                                   self.stop)
            self.events.put(("done", 1.0, ""))
        except components.Cancelled:
            self.events.put(("cancelled", 0, ""))
        except Exception as error:  # network, disk or verification failure: show it and let the user retry
            self.events.put(("error", 0, str(error)))

    def pump(self):
        try:
            while True:
                kind, value, text = self.events.get_nowait()
                if kind == "progress":
                    self.bar.configure(value=value)
                    self.status.set(text)
                elif kind == "done":
                    self.result = True
                    self.destroy()
                    return
                elif kind == "cancelled":
                    self.destroy()
                    return
                else:
                    self.status_label.configure(fg=ERROR)
                    self.status.set(tr("Falhou: {text}", text=text))
                    self.ok_button.configure(state="normal", text=tr("Tentar de novo"))
                    self.cancel_button.configure(text=tr("Fechar"))
                    self.status_label.configure(fg=ERROR)
                    return
        except Empty:
            pass
        self.after(100, self.pump)

    def close(self):
        if str(self.ok_button["state"]) == "disabled":
            self.stop.set()  # the worker raises Cancelled; pump() closes the window
            self.status.set(tr("Cancelando…"))
        else:
            self.destroy()

    def run(self):
        self.wait_window()
        return self.result


def require(root, groups, **options):
    """Make sure the groups are installed, asking the user and downloading if needed. True when ready."""
    groups = components.missing(groups)
    if not groups:
        return True
    return ComponentDialog(root, groups, **options).run()


def offer_gpu(root):
    """Ask once per session for the optional NVIDIA libraries when an NVIDIA driver is present."""
    if components.installed("gpu") or not components.nvidia_present() or getattr(root, "_fita_gpu_asked", False):
        return
    root._fita_gpu_asked = True
    require(root, ["gpu"], decline=tr("Usar só a CPU"),
            note=tr("Opcional: sem isso a transcrição usa a CPU (funciona, mas é bem mais lenta)."))
