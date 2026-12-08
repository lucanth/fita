from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import backend
import components_ui

backend.ensure_deps()  # app/lib (Pillow, tkinterdnd2) must be importable before the UI is built
import ui_kit
from ui_kit import (ACCENT, ACCENT_SOFT, BG, DARK, ERROR, FAINT, LINE, MUTED, PANEL, RAISED, SIDEBAR, TEXT,
                    HOVER, button, desktop_folder, enable_drop, text)
from ui_kit import patterns as dialog_patterns
import i18n
from i18n import tr

TASKS = [
    ("md", tr("Transcrição"), tr("Vídeo ou áudio → Markdown com marcações de tempo")),
    ("audio", tr("Extrair áudio"), tr("Salva ou converte a faixa de áudio")),
    ("frames", tr("Extrair quadros"), tr("Uma imagem JPG por intervalo · só vídeo")),
    ("compress", tr("Comprimir vídeo"), tr("MP4 menor com perda mínima · só vídeo")),
]
CODEC_LABELS = {label: key for key, (label, _) in backend.CODECS.items()}


class ProcessPage(tk.Frame):
    """Transcription, audio, frames and video compression (the original Fita screen)."""

    def __init__(self, app):
        super().__init__(app.content, bg=BG)
        self.app = app
        self.root = app.root
        self.items = []
        self.kinds = {}
        self.infos = {}
        self.running = False
        self.estimating = False
        self.events = Queue()
        self.stop = Event()
        self.estimate_stop = Event()
        self.partial = {}
        self.output = tk.StringVar()
        self.format = tk.StringVar(value="WAV")
        self.language = tk.StringVar(value=tr("Detectar"))
        self.interval = tk.StringVar(value="0,1")
        self.cpu_only = tk.BooleanVar()
        self.level = tk.IntVar(value=1)
        self.codec = tk.StringVar(value=backend.CODECS["av1"][0])
        self.size_mode = tk.StringVar(value="level")
        self.target_mb = tk.StringVar()
        self.measure = tk.BooleanVar(value=True)
        self.task_vars = {key: tk.BooleanVar(value=key == "md") for key, _, _ in TASKS}
        self.input_count = tk.StringVar(value=tr("Nenhum arquivo"))
        self.status = tk.StringVar(value=tr("Adicione vídeos ou áudios para começar."))
        self.percent = tk.StringVar()
        self.level_hint = tk.StringVar()
        self.estimate_text = tk.StringVar()
        self.last_output = None
        self.inputs = []
        self.build()
        enable_drop(self, self.add)
        for variable in (self.level, self.codec, self.size_mode, self.target_mb, self.measure):
            variable.trace_add("write", lambda *_: self.settings_changed())
        self.settings_changed()
        self.root.after(100, self.pump)

    # ------------------------------------------------------------ layout

    def panel(self, parent, number, title, aside=None, expand=False):
        panel = ui_kit.card(parent, expand=expand, pady=(0, 10))
        head = tk.Frame(panel, bg=PANEL)
        head.pack(fill="x", pady=(0, 8))
        tk.Label(head, text=number, bg=ACCENT_SOFT, fg=ACCENT, font=(ui_kit.FONT, 9, "bold"),
                 width=2, pady=1).pack(side="left", padx=(0, 9))
        text(head, title, 12, bg=PANEL, bold=True).pack(side="left")
        if aside is not None:
            tk.Label(head, textvariable=aside, bg=PANEL, fg=MUTED, font=(ui_kit.FONT, 10)).pack(side="right")
        return panel, head

    def remember(self, widget, idle="normal"):
        self.inputs.append((widget, idle))
        return widget

    def combo(self, parent, variable, values, width):
        return self.remember(ttk.Combobox(parent, textvariable=variable, values=values, width=width,
                                          style="Fita.TCombobox", state="readonly"), "readonly")

    def build(self):
        body = self
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        text(head, tr("Processar"), 20, bold=True).pack(anchor="w")
        text(head, tr("Transcrição, áudio, quadros e compressão de vídeo · tudo offline"), 10,
             color=MUTED).pack(anchor="w", pady=(2, 0))

        columns = tk.Frame(body, bg=BG)
        columns.pack(fill="both", expand=True)
        right = tk.Frame(columns, bg=BG, width=540)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        left = tk.Frame(columns, bg=BG)
        left.pack(side="left", fill="both", expand=True)
        self.build_files(left)
        self.build_output(left)
        self.build_run(left)
        self.build_tasks(right)

    def build_files(self, body):
        files, head = self.panel(body, "1", tr("Arquivos"), self.input_count)
        actions = tk.Frame(files, bg=PANEL)
        actions.pack(fill="x", pady=(0, 8))
        for label, action in [(tr("Adicionar arquivos"), self.add_files), (tr("Adicionar pasta"), self.add_folder),
                              (tr("Remover seleção"), self.remove_files)]:
            self.remember(button(actions, label, action, small=True)).pack(side="left", padx=(0, 7))
        text(files, tr("Arraste vídeos e áudios para cá. Clique em um vídeo para usá-lo na estimativa."), 8,
             color=FAINT, bg=PANEL).pack(side="bottom", fill="x", pady=(6, 0))
        _, area = ui_kit.tile(files, fill=BG, padx=0, pady=0)
        scrollbar = ttk.Scrollbar(area, orient="vertical", style="Fita.Vertical.TScrollbar")
        self.tree = ttk.Treeview(area, columns=("kind", "duration", "size"), style="Fita.Treeview",
                                 selectmode="extended", height=6)

        def autohide(first, last):
            # Show the scrollbar only when the list overflows.
            if float(first) <= 0 and float(last) >= 1:
                scrollbar.pack_forget()
            elif not scrollbar.winfo_ismapped():
                scrollbar.pack(side="right", fill="y", before=self.tree)
            scrollbar.set(first, last)

        self.tree.configure(yscrollcommand=autohide)
        self.tree.heading("#0", text=tr("Nome"), anchor="w")
        self.tree.heading("kind", text=tr("Tipo"), anchor="w")
        self.tree.heading("duration", text=tr("Duração"), anchor="e")
        self.tree.heading("size", text=tr("Tamanho"), anchor="e")
        self.tree.column("#0", stretch=True, width=260)
        self.tree.column("kind", width=95, stretch=False)
        self.tree.column("duration", width=75, stretch=False, anchor="e")
        self.tree.column("size", width=85, stretch=False, anchor="e")
        self.tree.tag_configure("audio", foreground="#C9D8FF")
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=self.tree.yview)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.settings_changed())

    def build_tasks(self, body):
        tasks, _ = self.panel(body, "2", tr("O que fazer"), expand=True)
        self.strips = {}
        for key, title, hint in TASKS:
            shell, block = ui_kit.tile(tasks, padx=10, pady=4)
            shell.pack_configure(pady=(0, 3))
            self.strips[key] = shell
            inner = tk.Frame(block, bg=RAISED)
            inner.pack(fill="x")
            toggle = tk.Checkbutton(
                inner, variable=self.task_vars[key], text=title, width=15, anchor="w",
                bg=RAISED, fg=TEXT, selectcolor=BG, activebackground=RAISED,
                activeforeground=ACCENT, font=(ui_kit.FONT, 10, "bold"), highlightthickness=0, cursor="hand2",
                command=self.tasks_changed,
            )
            self.remember(toggle).pack(side="left")
            text(block, hint, 9, color=MUTED, bg=RAISED).pack(fill="x", padx=(24, 0))
            if key == "md":
                self.combo(inner, self.language, (tr("Detectar"), tr("Português"), tr("Inglês"), tr("Espanhol")), 13).pack(side="right")
            elif key == "audio":
                self.combo(inner, self.format, ("WAV", "MP3", tr("WAV + MP3")), 13).pack(side="right")
            elif key == "frames":
                tk.Label(inner, text="s", bg=RAISED, fg=MUTED, font=(ui_kit.FONT, 10)).pack(side="right", padx=(6, 0))
                self.combo(inner, self.interval, ("0,1", "0,2", "0,5", "1", "2", "5"), 9).pack(side="right")
            else:
                self.combo(inner, self.codec, list(CODEC_LABELS), 32).pack(side="right")
        self.compress_panel = self.build_compress(tasks)
        self.tasks_changed()

    def build_compress(self, parent):
        shell = ui_kit.GlassTile(parent)
        box = shell.inner
        box.configure(padx=13, pady=10)
        top = tk.Frame(box, bg=RAISED)
        top.pack(fill="x")
        mode_level = tk.Radiobutton(top, text=tr("Por nível"), value="level", variable=self.size_mode,
                                    bg=RAISED, fg=TEXT, selectcolor=BG, activebackground=RAISED,
                                    activeforeground=ACCENT, font=(ui_kit.FONT, 9, "bold"), highlightthickness=0)
        self.remember(mode_level).pack(side="left", padx=(0, 10))
        self.segments = {}
        text(top, tr("quanto maior o nível, menor o arquivo"), 9, color=FAINT, bg=RAISED).pack(side="left")
        segment_row = tk.Frame(box, bg=LINE, padx=1, pady=1)
        segment_row.pack(fill="x", pady=(6, 0))
        for level, (name, _) in backend.LEVELS.items():
            cell = tk.Label(segment_row, text=f"{level} · {name}", bg=BG, fg=MUTED, font=(ui_kit.FONT, 9, "bold"),
                            padx=10, pady=4, cursor="hand2")
            cell.pack(side="left", fill="x", expand=True, padx=(0 if level == 1 else 1, 0))
            cell.bind("<Button-1>", lambda _, value=level: self.pick_level(value))
            self.segments[level] = cell
        middle = tk.Frame(box, bg=RAISED)
        middle.pack(fill="x", pady=(8, 0))
        mode_size = tk.Radiobutton(middle, text=tr("Tamanho final"), value="size", variable=self.size_mode,
                                   bg=RAISED, fg=TEXT, selectcolor=BG, activebackground=RAISED,
                                   activeforeground=ACCENT, font=(ui_kit.FONT, 9, "bold"), highlightthickness=0)
        self.remember(mode_size).pack(side="left")
        entry = tk.Entry(middle, textvariable=self.target_mb, width=8, bg=BG, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=(ui_kit.FONT, 10), highlightthickness=1, highlightbackground=LINE,
                         highlightcolor=ACCENT, justify="right")
        self.remember(entry).pack(side="left", ipady=3, padx=(6, 4))
        entry.bind("<FocusIn>", lambda _: self.size_mode.set("size"))
        text(middle, tr("MB por vídeo"), 9, color=MUTED, bg=RAISED).pack(side="left")
        self.remember(tk.Checkbutton(
            middle, text=tr("Medir perda (VMAF)"), variable=self.measure, bg=RAISED, fg=MUTED, selectcolor=BG,
            activebackground=RAISED, activeforeground=TEXT, font=(ui_kit.FONT, 9), highlightthickness=0,
        )).pack(side="right")
        tk.Label(box, textvariable=self.level_hint, bg=RAISED, fg=MUTED, anchor="w", justify="left",
                 font=(ui_kit.FONT, 9), wraplength=500).pack(fill="x", pady=(6, 0))
        bottom = tk.Frame(box, bg=ACCENT_SOFT, padx=10, pady=7)
        bottom.pack(fill="x", pady=(8, 0))
        self.estimate_button = self.remember(button(bottom, tr("Estimar tamanho e perda"), self.estimate, small=True))
        self.estimate_button.pack(side="left")
        tk.Label(bottom, textvariable=self.estimate_text, bg=ACCENT_SOFT, fg=TEXT, anchor="w", justify="left",
                 font=(ui_kit.FONT, 9), wraplength=330).pack(side="left", fill="x", expand=True, padx=(10, 0))
        return shell

    def build_output(self, body):
        output, _ = self.panel(body, "3", tr("Pasta de saída"))
        row = tk.Frame(output, bg=PANEL)
        row.pack(fill="x")
        field = tk.Entry(row, textvariable=self.output, bg=BG, fg=TEXT, insertbackground=TEXT,
                         relief="flat", font=(ui_kit.FONT, 10), highlightthickness=1, highlightbackground=LINE,
                         highlightcolor=ACCENT)
        self.remember(field).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self.remember(button(row, tr("Escolher"), self.choose_output, small=True)).pack(side="left")
        self.open_button = button(row, tr("Abrir"), self.open_output, small=True)
        self.open_button.pack(side="left", padx=(7, 0))
        self.open_button.configure(state="disabled")

    def build_run(self, body):
        bottom = tk.Frame(body, bg=BG)
        bottom.pack(fill="both", expand=True)
        controls = tk.Frame(bottom, bg=BG)
        controls.pack(fill="x", pady=(2, 8))
        self.start_button = self.remember(button(controls, tr("Iniciar processamento"), self.start, primary=True))
        self.start_button.pack(side="left")
        self.cancel_button = button(controls, tr("Cancelar"), self.cancel)
        self.cancel_button.pack(side="left", padx=8)
        self.cancel_button.configure(state="disabled")
        self.remember(tk.Checkbutton(
            controls, text=tr("Usar só CPU na transcrição"), variable=self.cpu_only, bg=BG, fg=MUTED,
            selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, font=(ui_kit.FONT, 9),
        )).pack(side="right")
        bar = tk.Frame(bottom, bg=BG)
        bar.pack(fill="x")
        self.progress = ttk.Progressbar(bar, style="Fita.Horizontal.TProgressbar", mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True)
        tk.Label(bar, textvariable=self.percent, bg=BG, fg=ACCENT, width=5, anchor="e",
                 font=(ui_kit.FONT, 9, "bold")).pack(side="left")
        tk.Label(bottom, textvariable=self.status, bg=BG, fg=MUTED, anchor="w", font=(ui_kit.FONT, 10)).pack(fill="x", pady=5)
        self.log = tk.Text(bottom, height=5, bg=PANEL, fg=MUTED, state="disabled", relief="flat",
                           padx=10, pady=6, wrap="word", font=(ui_kit.FONT, 9), highlightthickness=1,
                           highlightbackground=LINE, spacing1=2)
        self.log.tag_configure("error", foreground=ERROR)
        self.log.tag_configure("ok", foreground=TEXT)
        self.log.tag_configure("good", foreground=ACCENT)
        self.log.pack(fill="both", expand=True)

    # ------------------------------------------------------------ compression settings

    def tasks_changed(self):
        for key, shell in self.strips.items():
            shell.set_active(self.task_vars[key].get())
        if self.task_vars["compress"].get():
            self.compress_panel.pack(fill="x", pady=(2, 0))
        else:
            self.compress_panel.pack_forget()

    def pick_level(self, value):
        if self.running:
            return
        self.level.set(value)
        self.size_mode.set("level")

    def compression(self):
        target = None
        if self.size_mode.get() == "size":
            try:
                target = float(self.target_mb.get().replace(",", "."))
            except ValueError:
                raise ValueError(tr("Informe o tamanho final em MB, por exemplo 50.")) from None
            if target <= 0:
                raise ValueError(tr("O tamanho final precisa ser maior que zero."))
        return backend.Compression(level=self.level.get(), codec=CODEC_LABELS[self.codec.get()],
                                   target_mb=target, measure=self.measure.get())

    def settings_changed(self):
        by_level = self.size_mode.get() == "level"
        for level, cell in self.segments.items():
            chosen = by_level and level == self.level.get()
            cell.configure(bg=ACCENT if chosen else BG, fg=DARK if chosen else MUTED)
        if by_level:
            name, description = backend.LEVELS[self.level.get()]
            self.level_hint.set(tr("{name}: {description}. Resolução, fps e áudio são mantidos.", name=name, description=description))
        else:
            self.level_hint.set(tr("O app calcula a taxa de bits para chegar perto do tamanho informado. "
                                "Quanto menor o alvo, maior a perda."))
        if not self.estimating:
            video = self.estimate_source()
            self.estimate_text.set(
                tr("Prévia de {name}: codifica trechos curtos e mostra tamanho final e perda.", name=video.name)
                if video else tr("Adicione um vídeo para estimar o tamanho final e a perda."))

    def estimate_source(self):
        selected = [self.items[int(item)] for item in self.tree.selection()] if hasattr(self, "tree") else []
        for path in selected + self.items:
            if self.kinds.get(path) == "video":
                return path
        return None

    def estimate(self):
        if self.estimating:
            self.estimate_stop.set()
            return
        source = self.estimate_source()
        if not source:
            messagebox.showinfo("Fita", tr("Adicione um vídeo para estimar."), parent=self.root)
            return
        try:
            compression = self.compression()
        except ValueError as error:
            messagebox.showerror("Fita", str(error), parent=self.root)
            return
        self.estimating = True
        self.estimate_stop.clear()
        self.estimate_button.configure(text=tr("Parar estimativa"))
        self.estimate_text.set(tr("Estimando {name}…", name=source.name))

        def work():
            try:
                result = backend.estimate(source, compression, self.estimate_stop,
                                          lambda value: self.events.put((None, "estimate_progress", value)))
                self.events.put((None, "estimate", (source, result)))
            except backend.Cancelled:
                self.events.put((None, "estimate", (source, None)))
            except Exception as error:
                self.events.put((None, "estimate", (source, str(error))))

        Thread(target=work, daemon=True).start()

    def show_estimate(self, source, result):
        self.estimating = False
        self.estimate_button.configure(text=tr("Estimar tamanho e perda"))
        if result is None:
            self.estimate_text.set(tr("Estimativa interrompida."))
            return
        if isinstance(result, str):
            self.estimate_text.set(tr("Não foi possível estimar: {result}", result=result))
            return
        original, size = result["original"], result["size"]
        if size >= original:
            line = (tr("{name}: ficaria com ~{human_size} (original {human_size2}). Já está bem comprimido; tente um nível maior.", name=source.name, human_size=backend.human_size(size), human_size2=backend.human_size(original)))
        else:
            line = (f"{source.name}: {backend.human_size(original)} → ~{backend.human_size(size)} "
                    f"(−{1 - size / original:.0%})")
            if result["vmaf"] is not None:
                score = result["vmaf"]
                line += tr(" · VMAF ~{score:.1f}", score=score).replace(".", ",") + f", {backend.vmaf_verdict(score)}"
        self.estimate_text.set(line)

    # ------------------------------------------------------------ files

    def add_files(self):
        chosen = filedialog.askopenfilenames(parent=self.root, initialdir=desktop_folder(), filetypes=[
            (tr("Vídeos e áudios"), dialog_patterns(backend.MEDIA_EXTENSIONS)),
            (tr("Vídeos"), dialog_patterns(backend.VIDEO_EXTENSIONS)),
            (tr("Áudios"), dialog_patterns(backend.AUDIO_EXTENSIONS)),
            (tr("Todos os arquivos"), "*.*"),
        ])
        self.add(chosen)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.root, initialdir=desktop_folder())
        if not folder:
            return
        try:
            media = sorted(
                (path for path in Path(folder).iterdir() if path.is_file() and path.suffix.lower() in backend.MEDIA_EXTENSIONS),
                key=lambda path: path.name.casefold(),
            )
        except OSError as error:
            messagebox.showerror("Fita", str(error), parent=self.root)
            return
        if not media:
            messagebox.showinfo("Fita", tr("A pasta selecionada está sem vídeos ou áudios compatíveis."), parent=self.root)
            return
        self.add(media)

    def add(self, paths):
        if not paths:
            return
        if not components_ui.require(self.root, ["base"]):
            return
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        if self.running:
            return
        expanded = []
        for item in paths:
            item = Path(item)
            if item.is_dir():
                expanded += sorted(p for p in item.iterdir() if p.suffix.lower() in backend.MEDIA_EXTENSIONS)
            else:
                expanded.append(item)
        paths = expanded
        known = {str(path).casefold() for path in self.items}
        rejected = []
        try:
            for item in paths:
                path = Path(item).resolve()
                identity = str(path).casefold()
                if identity in known:
                    continue
                info = backend.probe(path)
                if not info:
                    rejected.append(path.name)
                    continue
                self.items.append(path)
                self.kinds[path] = info.kind
                self.infos[path] = info
                known.add(identity)
        finally:
            self.root.configure(cursor="")
        self.refresh_files()
        if self.items and not self.output.get():
            self.output.set(str(self.items[0].parent / tr("Fita - Resultados")))
        if rejected:
            names = "\n".join(rejected[:10]) + ("\n…" if len(rejected) > 10 else "")
            messagebox.showwarning("Fita", tr("Sem áudio ou vídeo legível:\n{names}", names=names), parent=self.root)

    def remove_files(self):
        if self.running:
            return
        for index in sorted((int(item) for item in self.tree.selection()), reverse=True):
            path = self.items.pop(index)
            self.kinds.pop(path, None)
        self.refresh_files()

    def refresh_files(self):
        self.tree.delete(*self.tree.get_children())
        for index, path in enumerate(self.items):
            info = self.infos[path]
            if info.kind == "video":
                kind = tr("Vídeo {height}p", height=info.height) if info.height else tr("Vídeo")
            else:
                kind = tr("Áudio")
            self.tree.insert("", "end", iid=str(index), text=f"  {path.name}", tags=(info.kind,),
                             values=(kind, backend.human_duration(info.duration) if info.duration else "—",
                                     backend.human_size(info.size)))
        videos = sum(kind == "video" for kind in self.kinds.values())
        audios = len(self.items) - videos
        parts = [tr("{videos} vídeo(s)", videos=videos) if videos else "", tr("{audios} áudio(s)", audios=audios) if audios else ""]
        self.input_count.set(" · ".join(part for part in parts if part) or tr("Nenhum arquivo"))
        self.settings_changed()

    def choose_output(self):
        selected = filedialog.askdirectory(parent=self.root, initialdir=desktop_folder())
        if selected:
            self.output.set(selected)

    def open_output(self):
        if self.last_output and self.last_output.is_dir():
            os.startfile(self.last_output)

    # ------------------------------------------------------------ run

    def start(self):
        if self.running:
            return
        if self.estimating:
            self.estimate_stop.set()
        actions = [action for action in ("md", "frames", "compress") if self.task_vars[action].get()]
        if self.task_vars["audio"].get():
            actions.extend(self.format.get().lower().split(" + "))
        if not components_ui.require(self.root, ["base"]):
            return
        if "md" in actions:
            if not components_ui.require(self.root, ["transcription"]):
                return
            if not self.cpu_only.get():
                components_ui.offer_gpu(self.root)
        try:
            if not self.output.get().strip():
                raise ValueError(tr("Escolha a pasta de saída."))
            output = Path(self.output.get().strip()).expanduser().resolve()
            interval = Decimal(self.interval.get().replace(",", "."))
            if not Decimal("0.1") <= interval <= Decimal("60"):
                raise ValueError(tr("Escolha um intervalo entre 0,1 e 60 segundos."))
            compression = self.compression() if "compress" in actions else backend.Compression()
            jobs, skipped = backend.plan_jobs(self.items, output, actions, self.kinds)
            output.mkdir(parents=True, exist_ok=True)
        except (ValueError, OSError, InvalidOperation) as error:
            messagebox.showerror("Fita", str(error), parent=self.root)
            return
        languages = {tr("Detectar"): "auto", tr("Português"): "pt", tr("Inglês"): "en", tr("Espanhol"): "es"}
        options = backend.Options(interval=interval, language=languages[self.language.get()],
                                  device="cpu" if self.cpu_only.get() else "auto", compression=compression)
        self.last_output = output
        self.stop.clear()
        self.total = len(jobs)
        self.counts = {"ok": 0, "error": 0, "cancel": 0}
        self.partial = {}
        self.progress.configure(value=0, maximum=self.total)
        self.percent.set("0%")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        if skipped:
            audio_only = len({source for _, source in skipped})
            self.write_log(tr("{audio_only} arquivo(s) de áudio ficam fora de quadros e compressão.", audio_only=audio_only))
        self.status.set(tr("Processando {total} tarefas…", total=self.total))
        self.set_running(True)
        Thread(target=self.run, args=(jobs, options), daemon=True).start()

    def run(self, jobs, options):
        try:
            backend.run(jobs, options, self.stop, lambda *event: self.events.put(event))
        except Exception as error:
            self.events.put((None, "fatal", str(error)))
        finally:
            self.events.put((None, "done", ""))

    def set_running(self, running):
        self.running = running
        for widget, idle in self.inputs:
            widget.configure(state="disabled" if running else idle)
        for cell in self.segments.values():
            cell.configure(cursor="arrow" if running else "hand2")
        self.cancel_button.configure(state="normal" if running else "disabled")
        self.open_button.configure(state="normal" if self.last_output else "disabled")

    def write_log(self, message, tag=()):
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def refresh_progress(self):
        completed = sum(self.counts.values())
        value = completed + sum(self.partial.values())
        self.progress.configure(value=value)
        self.percent.set(f"{value / self.total:.0%}" if self.total else "")

    def pump(self):
        for _ in range(200):
            try:
                job, state, message = self.events.get_nowait()
            except Empty:
                break
            if state == "estimate_progress":
                if self.estimating:
                    self.estimate_text.set(tr("Estimando… {message:.0%}", message=message))
                continue
            if state == "estimate":
                self.show_estimate(*message)
                continue
            if state == "progress":
                if job is not None:
                    self.partial[job] = message
                    self.refresh_progress()
                continue
            if state == "stage":
                self.status.set(f"{job.source.name} · {message}")
                continue
            if state == "done":
                self.set_running(False)
                self.percent.set("100%" if not self.counts["cancel"] else self.percent.get())
                self.status.set(tr("{ok} concluídas · {error} com erro · {cancel} canceladas", ok=self.counts['ok'], error=self.counts['error'], cancel=self.counts['cancel']))
                self.app.toast.show(tr("Processamento concluído: {ok} tarefa(s).", ok=self.counts['ok']),
                                    "error" if self.counts["error"] else "ok")
                continue
            tag = "error" if state in ("error", "fatal") else ()
            if job is not None:
                self.counts[state] += 1
                self.partial.pop(job, None)
                self.refresh_progress()
                if not self.stop.is_set():
                    self.status.set(tr("{sum} de {total} tarefas processadas", sum=sum(self.counts.values()), total=self.total))
                if state == "ok":
                    tag = "good" if job.action == "compress" and "VMAF" in message else "ok"
                message = f"{backend.TITLES[job.action]} · {job.source.name} · {message}"
            if state == "fatal":
                self.counts["error"] += self.total - sum(self.counts.values())
            self.write_log(message, tag)
        self.root.after(100, self.pump)

    def cancel(self):
        self.stop.set()
        self.cancel_button.configure(state="disabled")
        self.status.set(tr("Cancelando. A transcrição em andamento pode terminar primeiro."))

    def busy(self):
        return self.running

    def shutdown(self):
        self.stop.set()
        self.estimate_stop.set()


NAV = [
    ("process", "\uE714", tr("Processar"), tr("Transcrever e comprimir")),
    ("download", "\uE896", tr("Baixar"), tr("Links de vídeo e áudio")),
    ("convert", "\uE8AB", tr("Converter"), tr("MP3, MP4 e outros")),
    ("images", "\uE91B", tr("Imagens"), tr("Comprimir fotos")),
    ("metadata", "\uE8EC", tr("Metadados"), tr("Limpar dados ocultos")),
]


class App:
    def __init__(self, root):
        self.root = root
        root.title("Fita")
        root.configure(bg=BG)
        width = min(1400, root.winfo_screenwidth() - 60)
        height = min(840, root.winfo_screenheight() - 80)
        root.geometry(f"{width}x{height}")
        root.minsize(1180, 660)
        root.iconbitmap(default=str(backend.ROOT / "Fita.ico"))
        ui_kit.setup(root)
        ui_kit.window_chrome(root)
        self.toast = ui_kit.Toast(root)
        self.sidebar = tk.Frame(root, bg=SIDEBAR, width=232)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Frame(root, bg=LINE, width=1).pack(side="left", fill="y")
        self.content = tk.Frame(root, bg=BG, padx=28, pady=22)
        self.content.pack(side="left", fill="both", expand=True)
        self.nav = {}
        self.current = None
        self.build_sidebar()
        # Only the first tab is built at start; the others are built the first time they are opened.
        self.pages = {"process": ProcessPage(self)}
        self.show("process")
        root.after(500, lambda: components_ui.require(root, ["base"]))
        for index, (key, *_) in enumerate(NAV, start=1):
            root.bind_all(f"<Control-Key-{index}>", lambda _, key=key: self.show(key))
        root.protocol("WM_DELETE_WINDOW", self.close)

    def build_sidebar(self):
        brand = tk.Frame(self.sidebar, bg=SIDEBAR, padx=20, pady=22)
        brand.pack(fill="x")
        self.logo = tk.PhotoImage(file=str(backend.ROOT / "app" / "logo.png"))
        tk.Label(brand, image=self.logo, bg=SIDEBAR).pack(side="left", padx=(0, 10))
        titles = tk.Frame(brand, bg=SIDEBAR)
        titles.pack(side="left")
        text(titles, "Fita", 18, bold=True, bg=SIDEBAR).pack(anchor="w")
        text(titles, tr("mídia no seu PC"), 9, color=FAINT, bg=SIDEBAR).pack(anchor="w")
        text(self.sidebar, tr("FERRAMENTAS"), 8, color=FAINT, bg=SIDEBAR, bold=True).pack(fill="x", padx=22, pady=(6, 6))
        for key, glyph, label, hint in NAV:
            row = tk.Frame(self.sidebar, bg=SIDEBAR, cursor="hand2")
            row.pack(fill="x", padx=10, pady=1)
            bar = tk.Frame(row, bg=SIDEBAR, width=3)
            bar.pack(side="left", fill="y")
            inner = tk.Frame(row, bg=SIDEBAR, padx=12, pady=9)
            inner.pack(side="left", fill="x", expand=True)
            glyph_label = tk.Label(inner, text=glyph, bg=SIDEBAR, fg=MUTED, font=(ui_kit.ICONS, 14), width=2)
            glyph_label.pack(side="left", padx=(0, 10))
            words = tk.Frame(inner, bg=SIDEBAR)
            words.pack(side="left", fill="x")
            title = text(words, label, 11, bold=True, bg=SIDEBAR, color=TEXT)
            title.pack(anchor="w")
            sub = text(words, hint, 8, color=FAINT, bg=SIDEBAR)
            sub.pack(anchor="w")
            parts = (row, inner, glyph_label, words, title, sub)
            for widget in parts:
                widget.bind("<Button-1>", lambda _, key=key: self.show(key))
                widget.bind("<Enter>", lambda _, key=key: self.paint(key, hover=True))
                widget.bind("<Leave>", lambda _, key=key: self.paint(key))
            self.nav[key] = (row, parts, glyph_label)
        self.indicator = tk.Frame(self.sidebar, bg=ACCENT, width=3)
        foot = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=18)
        foot.pack(side="bottom", fill="x")
        self.language = tk.StringVar(value=i18n.LANGUAGE)
        ui_kit.Segmented(foot, self.language, {code: code.upper() for code in i18n.LANGUAGES}, bg=SIDEBAR,
                         size=8).pack(fill="x", pady=(0, 12))
        self.language.trace_add("write", lambda *_: self.change_language())
        text(foot, tr("Arraste arquivos ou links para\nqualquer tela. Ctrl+1 a 5 troca de aba."), 8, color=FAINT,
             bg=SIDEBAR).pack(anchor="w", pady=(0, 10))
        button(foot, tr("Atalho no menu Iniciar"), self.create_shortcut, small=True).pack(fill="x")

    def change_language(self):
        language = self.language.get()
        if language == i18n.LANGUAGE:
            return
        if any(page.busy() for page in self.pages.values()):
            messagebox.showinfo("Fita", tr("Termine ou cancele as tarefas antes de trocar o idioma."), parent=self.root)
            self.language.set(i18n.LANGUAGE)
            return
        i18n.save_setting("language", language)
        # Reopen the window in the new language (strings are read once at start).
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())], cwd=str(backend.ROOT),
                         creationflags=subprocess.CREATE_NO_WINDOW)
        self.root.destroy()

    def paint(self, key, hover=False):
        row, parts, glyph = self.nav[key]
        active = key == self.current
        background = RAISED if active else (PANEL if hover else SIDEBAR)
        for widget in parts[1:]:
            ui_kit.tween(widget, "bg", background, ms=120)
        ui_kit.tween(glyph, "fg", ACCENT if active else MUTED, ms=120)

    def slide_indicator(self, step=0, start=None):
        row = self.nav[self.current][0]
        target, height = row.winfo_y(), row.winfo_height()
        if height <= 1:  # not laid out yet
            self.root.after(30, self.slide_indicator)
            return
        if start is None:
            start = self.indicator.winfo_y() if self.indicator.winfo_ismapped() else target
        t = 1 - (1 - step / 10) ** 3
        self.indicator.place(x=10, y=start + (target - start) * t, height=height, width=3)
        self.indicator.lift()
        if step < 10:
            self.root.after(15, self.slide_indicator, step + 1, start)

    def page(self, key):
        if key not in self.pages:
            import pages
            factory = {"download": pages.DownloadPage, "convert": pages.ConvertPage, "images": pages.ImagePage,
                       "metadata": pages.MetadataPage}[key]
            self.pages[key] = factory(self)
        return self.pages[key]

    def show(self, key):
        if key == self.current:
            return
        if self.current:
            self.pages[self.current].place_forget()
        self.current = key
        page = self.page(key)
        for name in self.nav:
            self.paint(name)
        self.slide_indicator()

        def enter(step=0):
            # Short slide from the right: feels alive, costs a handful of geometry updates.
            offset = round(26 * (1 - step / 8) ** 3)
            page.place(x=offset, y=0, relwidth=1, relheight=1, width=-offset)
            if step < 8:
                self.root.after(14, enter, step + 1)

        enter()

    def create_shortcut(self):
        env = os.environ.copy()
        env["FITA_SHORTCUT_TARGET"] = str(backend.ROOT / "Fita.exe")
        script = """
$ErrorActionPreference = 'Stop'
$folder = [Environment]::GetFolderPath('Programs')
$path = Join-Path $folder 'Fita.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and $link.TargetPath -ne $env:FITA_SHORTCUT_TARGET -and
    [IO.Path]::GetFileName($link.TargetPath) -ne 'Fita.exe') { throw 'Já existe outro atalho Fita.' }
$link.TargetPath = $env:FITA_SHORTCUT_TARGET
$link.WorkingDirectory = Split-Path -LiteralPath $env:FITA_SHORTCUT_TARGET
$link.Description = 'Baixar, converter e comprimir mídia'
$link.Save()
"""
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
                           env=env, creationflags=subprocess.CREATE_NO_WINDOW, check=True, capture_output=True)
            messagebox.showinfo("Fita", tr("Atalho criado. Procure por Fita no menu Iniciar."), parent=self.root)
        except (OSError, subprocess.CalledProcessError):
            messagebox.showerror("Fita", tr("O Windows não conseguiu criar o atalho."), parent=self.root)


    def close(self):
        busy = [page for page in self.pages.values() if page.busy()]
        if busy and not messagebox.askyesno("Fita", tr("Há tarefas em andamento. Cancelar tudo e fechar?"),
                                            parent=self.root):
            return
        for page in self.pages.values():
            for name in ("shutdown", "cancel_all", "cancel"):
                if hasattr(page, name):
                    getattr(page, name)()
                    break
        waited = [0]

        def finish():
            # Give child processes (FFmpeg, yt-dlp) time to be killed before the window goes away.
            if any(page.busy() for page in self.pages.values()) and waited[0] < 40:
                waited[0] += 1
                self.root.after(200, finish)
            else:
                self.root.destroy()

        finish()


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    # Files passed on the command line ("Abrir com" or drag onto Fita.exe) are added at start.
    if len(sys.argv) > 1:
        root.after(50, lambda: app.pages["process"].add(sys.argv[1:]))
    root.mainloop()
