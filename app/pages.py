"""Download, Convert and Images pages."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Event, Lock, Thread
import tkinter as tk
from tkinter import filedialog, messagebox
from urllib.parse import urlparse

import backend
import components_ui
import converter
import downloader
import images
import metadata
import ui_kit
from ui_kit import (ACCENT, BG, DARK, ERROR, FAINT, LINE, MUTED, PANEL, RAISED, TEXT, FileList, Segmented,
                    button, card, check, combo, desktop_folder, downloads_folder, enable_drop, entry, patterns, text)
from i18n import tr


def reveal(path):
    path = Path(path)
    if path.is_file():
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif path.is_dir():
        os.startfile(path)


class Page(tk.Frame):
    def __init__(self, app, title, subtitle):
        super().__init__(app.content, bg=BG)
        self.app = app
        self.root = app.root
        self.events = Queue()
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        text(head, title, 20, bold=True).pack(anchor="w")
        text(head, subtitle, 10, color=MUTED).pack(anchor="w", pady=(2, 0))
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.root.after(120, self.poll)

    def poll(self):
        for _ in range(500):
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            self.handle(*event)
        self.root.after(100, self.poll)

    def handle(self, *event):
        pass

    def folder_row(self, parent, variable, bg=PANEL):
        row = tk.Frame(parent, bg=bg)
        text(row, tr("Salvar em"), 9, color=MUTED, bg=bg).pack(side="left", padx=(0, 8))
        entry(row, variable).pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))

        def choose():
            selected = filedialog.askdirectory(parent=self.root, initialdir=variable.get() or desktop_folder())
            if selected:
                variable.set(selected)

        button(row, tr("Escolher"), choose, small=True).pack(side="left")
        button(row, tr("Abrir"), lambda: self.open_folder(variable), small=True).pack(side="left", padx=(6, 0))
        return row

    def open_folder(self, variable):
        folder = Path(variable.get().strip() or ".")
        if folder.is_dir():
            os.startfile(folder)
        else:
            messagebox.showinfo("Fita", tr("A pasta ainda não existe. Ela é criada no primeiro resultado."), parent=self.root)


# ---------------------------------------------------------------- download

SITES = {"youtube.com": "YouTube", "youtu.be": "YouTube", "instagram.com": "Instagram", "facebook.com": "Facebook",
         "fb.watch": "Facebook", "x.com": "X", "twitter.com": "X", "tiktok.com": "TikTok", "vimeo.com": "Vimeo",
         "threads.net": "Threads", "threads.com": "Threads", "reddit.com": "Reddit", "pinterest.com": "Pinterest",
         "twitch.tv": "Twitch", "soundcloud.com": "SoundCloud", "kwai.com": "Kwai", "dailymotion.com": "Dailymotion"}
PLACEHOLDER = (tr("Cole links ou qualquer texto com links (lista, mensagem, abas copiadas): o Fita separa só os links. "
               "YouTube, Instagram (reels, fotos e carrosséis), Facebook, X, TikTok e outros."))


def site_name(url):
    host = urlparse(url).netloc.lower().removeprefix("www.").removeprefix("m.")
    for domain, name in SITES.items():
        if host == domain or host.endswith("." + domain):
            return name
    return host or tr("Link")


class DownloadPage(Page):
    WORKERS = 2

    def __init__(self, app):
        super().__init__(app, tr("Baixar"), tr("Vídeos e áudios de links públicos, direto no seu PC, sem site e sem anúncio."))
        self.mode = tk.StringVar(value="auto")
        self.quality = tk.StringVar(value=downloader.QUALITIES["best"])
        self.audio_format = tk.StringVar(value=downloader.AUDIO_FORMATS["mp3"])
        self.compatible = tk.BooleanVar(value=True)
        self.playlist = tk.BooleanVar(value=False)
        self.folder = tk.StringVar(value=str(downloads_folder() / "Fita"))
        self.summary = tk.StringVar(value="")
        self.tool = tk.StringVar(value=tr("Baixador: verificando versão…"))
        self.items = {}
        self.pending = deque()
        self.lock = Lock()
        self.active = 0
        self.counter = 0
        self.build()
        self.mode.trace_add("write", lambda *_: self.mode_changed())
        self.mode_changed()
        Thread(target=lambda: self.events.put((None, "version", downloader.version())), daemon=True).start()

    def build(self):
        links = card(self.body)
        top = tk.Frame(links, bg=PANEL)
        top.pack(fill="x")
        _, box = ui_kit.tile(top, expand=True, fill=BG, padx=0, pady=0, side="left")
        self.links = tk.Text(box, height=3, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word",
                             font=(ui_kit.FONT, 10), padx=10, pady=8, highlightthickness=0, undo=True)
        self.links.pack(fill="both", expand=True)
        self.placeholder = tk.Label(self.links, text=PLACEHOLDER, bg=BG, fg=FAINT, font=(ui_kit.FONT, 10), cursor="xterm")
        self.placeholder.bind("<Button-1>", lambda _: self.links.focus_set())
        self.links.bind("<<Modified>>", self.links_changed)
        self.links.bind("<Control-Return>", lambda _: (self.start(), "break")[1])
        side = tk.Frame(top, bg=PANEL)
        side.pack(side="left", fill="y", padx=(10, 0))
        self.download_button = button(side, tr("Baixar"), self.start, primary=True)
        self.download_button.configure(font=(ui_kit.FONT, 10, "bold"))
        self.download_button.pack(fill="x")
        button(side, tr("Colar link"), self.paste, small=True).pack(fill="x", pady=(6, 0))
        self.links_changed()

        options = tk.Frame(links, bg=PANEL)
        options.pack(fill="x", pady=(12, 0))
        Segmented(options, self.mode, downloader.MODES).pack(side="left")
        self.quality_label = text(options, tr("Qualidade"), 9, color=MUTED, bg=PANEL)
        self.quality_label.pack(side="left", padx=(18, 6))
        self.quality_box = combo(options, self.quality, list(downloader.QUALITIES.values()), 17)
        self.quality_box.pack(side="left")
        self.audio_label = text(options, tr("Formato"), 9, color=MUTED, bg=PANEL)
        self.audio_label.pack(side="left", padx=(14, 6))
        self.audio_box = combo(options, self.audio_format, list(downloader.AUDIO_FORMATS.values()), 13)
        self.audio_box.pack(side="left")
        extra = tk.Frame(links, bg=PANEL)
        extra.pack(fill="x", pady=(10, 0))
        self.compat_check = check(extra, tr("MP4 compatível (H.264): abre em celular, WhatsApp e editores; "
                                         "acima de 1080p o YouTube só oferece outros codecs"), self.compatible)
        self.compat_check.pack(side="left")
        check(extra, tr("Baixar playlist inteira"), self.playlist).pack(side="right")

        queue = card(self.body, tr("Fila"), aside=self.summary, expand=True)
        self.list = FileList(queue, [("#0", tr("Título"), 320), ("site", tr("Site"), 100, "w"), ("state", tr("Estado"), 190, "w"),
                                     ("speed", tr("Velocidade"), 100, "e")],
                             tr("Nenhum download ainda.\nCole links acima ou arraste um link do navegador para esta janela."),
                             height=7)
        self.list.pack(fill="both", expand=True)
        self.list.tree.bind("<Double-1>", self.open_item)
        bottom = tk.Frame(queue, bg=PANEL)
        bottom.pack(fill="x", pady=(10, 0))
        self.folder_row(bottom, self.folder).pack(side="left", fill="x", expand=True)
        button(bottom, tr("Limpar concluídos"), self.clear_done, small=True).pack(side="left", padx=(16, 0))
        button(bottom, tr("Cancelar tudo"), self.cancel_all, small=True).pack(side="left", padx=(6, 0))

        foot = tk.Frame(self.body, bg=BG)
        foot.pack(fill="x")
        text(foot, variable=self.tool, size=9, color=FAINT).pack(side="left")
        self.update_button = button(foot, tr("Atualizar baixador"), self.update_tool, small=True)
        self.update_button.pack(side="right")
        text(foot, tr("Se um site parar de funcionar, atualize: os sites mudam com frequência."), 9,
             color=FAINT).pack(side="right", padx=10)
        enable_drop(self, self.drop_files, self.add_text)

    # -------------------------------------------------- input

    def links_changed(self, _=None):
        self.links.edit_modified(False)
        if self.links.get("1.0", "end").strip():
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=10, y=8)

    def paste(self):
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            clip = ""
        if not downloader.extract_urls(clip):
            messagebox.showinfo("Fita", tr("A área de transferência não tem nenhum link."), parent=self.root)
            return
        current = self.links.get("1.0", "end").strip()
        self.links.insert("end", ("\n" if current else "") + clip.strip())
        self.links_changed()

    def add_text(self, data):
        current = self.links.get("1.0", "end").strip()
        self.links.insert("end", ("\n" if current else "") + data.strip())
        self.links_changed()
        self.start()

    def drop_files(self, paths):
        # A dropped .url / .txt file may carry links.
        found = []
        for path in paths:
            if path.suffix.lower() in (".url", ".txt") and path.is_file():
                found += downloader.extract_urls(path.read_text("utf-8", errors="ignore"))
        if found:
            self.add_text("\n".join(found))
        else:
            messagebox.showinfo("Fita", tr("Aqui entram links. Para converter arquivos, use a aba Converter."),
                                parent=self.root)

    def mode_changed(self):
        audio = self.mode.get() == "audio"
        self.quality_box.configure(state="disabled" if audio else "readonly")
        self.audio_box.configure(state="readonly" if audio else "disabled")
        self.compat_check.configure(state="disabled" if audio else "normal")
        self.quality_label.configure(fg=FAINT if audio else MUTED)
        self.audio_label.configure(fg=MUTED if audio else FAINT)

    def options(self):
        quality = next(k for k, v in downloader.QUALITIES.items() if v == self.quality.get())
        audio = next(k for k, v in downloader.AUDIO_FORMATS.items() if v == self.audio_format.get())
        return downloader.DownloadOptions(mode=self.mode.get(), quality=quality, audio_format=audio,
                                          compatible=self.compatible.get(), playlist=self.playlist.get())

    # -------------------------------------------------- queue

    def start(self):
        if not components_ui.require(self.root, ["base"]):
            return
        urls = downloader.extract_urls(self.links.get("1.0", "end"))
        if not urls:
            messagebox.showinfo("Fita", tr("Cole pelo menos um link (começando com http)."), parent=self.root)
            return
        folder = Path(self.folder.get().strip() or downloads_folder() / "Fita")
        options = self.options()
        for url in urls:
            self.counter += 1
            iid = str(self.counter)
            self.items[iid] = {"url": url, "options": options, "folder": folder, "state": "wait", "files": [],
                               "stop": Event(), "title": url}
            self.list.tree.insert("", "end", iid=iid, text=f"  {url}", values=(site_name(url), tr("Na fila"), ""),
                                  tags=("wait",))
            self.pending.append(iid)
        self.list.refresh_empty()
        self.links.delete("1.0", "end")
        self.links_changed()
        with self.lock:
            while self.active < self.WORKERS and self.active < len(self.pending):
                self.active += 1
                Thread(target=self.worker, daemon=True).start()
        self.refresh_summary()

    def worker(self):
        while True:
            with self.lock:
                if not self.pending:
                    self.active -= 1
                    return
                iid = self.pending.popleft()
            item = self.items[iid]
            if item["stop"].is_set():
                continue
            self.events.put((iid, "run", None))

            def emit(kind, value, iid=iid):
                self.events.put((iid, kind, value))

            try:
                files = downloader.download(item["url"], item["options"], item["folder"], item["stop"], emit)
                self.events.put((iid, "ok", files))
            except backend.Cancelled:
                self.events.put((iid, "cancel", None))
            except Exception as error:
                self.events.put((iid, "error", str(error)))

    def handle(self, iid, kind, value):
        if kind == "version":
            self.tool.set(tr("Baixador: yt-dlp {value}", value=value) if value else tr("Baixador: yt-dlp.exe não encontrado"))
            return
        if kind == "updated":
            self.update_button.configure(state="normal", text=tr("Atualizar baixador"))
            self.tool.set(value)
            Thread(target=lambda: self.events.put((None, "version", downloader.version())), daemon=True).start()
            return
        tree = self.list.tree
        if iid not in self.items or not tree.exists(iid):
            return
        item = self.items[iid]
        if kind == "title":
            item["title"] = value
            tree.item(iid, text=f"  {value}")
        elif kind == "run":
            item["state"] = "run"
            tree.item(iid, tags=("run",))
            tree.set(iid, "state", tr("Conectando…"))
        elif kind == "progress":
            tree.set(iid, "state", tr("Baixando {value:.0%}", value=value) if value is not None else tr("Baixando…"))
        elif kind == "speed":
            speed, eta = value
            tree.set(iid, "speed", downloader.human_speed(speed))
        elif kind == "stage":
            tree.set(iid, "state", value)
            tree.set(iid, "speed", "")
        elif kind in ("ok", "error", "cancel"):
            item["state"] = kind
            tree.item(iid, tags=(kind,))
            tree.set(iid, "speed", "")
            if kind == "ok":
                item["files"] = value
                size = sum(path.stat().st_size for path in value if path.is_file())
                label = tr("Pronto · {human_size}", human_size=backend.human_size(size))
                tree.set(iid, "state", label if len(value) == 1 else tr("{label} · {count} arquivos", label=label, count=len(value)))
                self.app.toast.show(tr("Baixado: {value}", value=item['title'][:60]))
            elif kind == "error":
                tree.set(iid, "state", tr("Erro"))
                tree.item(iid, text=f"  {item['title']}  —  {value}")
                self.app.toast.show(tr("Falhou: {value}", value=value[:90]), "error")
            else:
                tree.set(iid, "state", tr("Cancelado"))
            self.refresh_summary()

    def refresh_summary(self):
        states = [item["state"] for item in self.items.values()]
        parts = []
        for state, label in (("run", tr("baixando")), ("wait", tr("na fila")), ("ok", tr("prontos")), ("error", tr("com erro"))):
            count = states.count(state)
            if count:
                parts.append(f"{count} {label}")
        self.summary.set(" · ".join(parts))

    def open_item(self, _):
        selection = self.list.tree.selection()
        if not selection:
            return
        item = self.items.get(selection[0])
        if item and item["files"]:
            reveal(item["files"][0])
        elif item:
            reveal(item["folder"])

    def clear_done(self):
        for iid, item in list(self.items.items()):
            if item["state"] in ("ok", "error", "cancel"):
                self.list.tree.delete(iid)
                del self.items[iid]
        self.list.refresh_empty()
        self.refresh_summary()

    def cancel_all(self):
        with self.lock:
            for iid in self.pending:
                self.items[iid]["stop"].set()
                self.events.put((iid, "cancel", None))
            self.pending.clear()
        for item in self.items.values():
            if item["state"] == "run":
                item["stop"].set()

    def busy(self):
        return any(item["state"] in ("run", "wait") for item in self.items.values())

    def update_tool(self):
        self.update_button.configure(state="disabled", text=tr("Atualizando…"))

        def work():
            try:
                message = downloader.update_tool()
            except Exception as error:
                message = tr("Não foi possível atualizar: {error}", error=error)
            self.events.put((None, "updated", message))

        Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- convert

class ConvertPage(Page):
    def __init__(self, app):
        super().__init__(app, tr("Converter"), tr("Formatos comuns em um clique: OGG ou WAV para MP3, MKV para MP4 e outros."))
        self.target = tk.StringVar(value="mp3")
        self.folder = tk.StringVar()
        self.status = tk.StringVar(value="")
        self.hint = tk.StringVar()
        self.items, self.infos, self.results = [], {}, {}
        self.running = False
        self.stop = Event()
        self.build()
        self.target.trace_add("write", lambda *_: self.target_changed())
        self.target_changed()

    def build(self):
        files = card(self.body, tr("Arquivos"), aside=self.status, expand=True)
        actions = tk.Frame(files, bg=PANEL)
        actions.pack(fill="x", pady=(0, 8))
        button(actions, tr("Adicionar arquivos"), self.add_dialog, small=True).pack(side="left")
        button(actions, tr("Remover seleção"), self.remove, small=True).pack(side="left", padx=(6, 0))
        button(actions, tr("Limpar"), self.clear, small=True).pack(side="left", padx=(6, 0))
        self.list = FileList(files, [("#0", tr("Nome"), 300), ("kind", tr("Tipo"), 90, "w"), ("duration", tr("Duração"), 75, "e"),
                                     ("size", tr("Tamanho"), 85, "e"), ("result", tr("Resultado"), 260, "w")],
                             tr("Arraste vídeos e áudios para cá\nou clique para escolher"), height=7,
                             on_click=self.add_dialog)
        self.list.pack(fill="both", expand=True)

        _, target = ui_kit.tile(card(self.body, tr("Converter para")), fill=PANEL, padx=12, pady=10)
        for label, options in ((tr("Áudio"), {k: k.upper() for k in converter.AUDIO_TARGETS}),
                               (tr("Vídeo"), {k: k.upper() for k in converter.VIDEO_TARGETS})):
            row = tk.Frame(target, bg=PANEL)
            row.pack(fill="x", pady=(0, 6))
            text(row, label, 9, color=MUTED, bg=PANEL, width=7).pack(side="left")
            Segmented(row, self.target, options).pack(side="left")
        text(target, variable=self.hint, size=9, color=MUTED, bg=PANEL).pack(fill="x", pady=(4, 0))

        run = tk.Frame(self.body, bg=BG)
        run.pack(fill="x")
        self.folder_row(run, self.folder, bg=BG).pack(fill="x", pady=(0, 10))
        controls = tk.Frame(run, bg=BG)
        controls.pack(fill="x")
        self.start_button = button(controls, tr("Converter"), self.start, primary=True)
        self.start_button.pack(side="left")
        self.cancel_button = button(controls, tr("Cancelar"), self.cancel)
        self.cancel_button.pack(side="left", padx=8)
        self.cancel_button.configure(state="disabled")
        from tkinter import ttk
        self.progress = ttk.Progressbar(controls, style="Fita.Horizontal.TProgressbar", mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(10, 0))
        enable_drop(self, self.add)

    def target_changed(self):
        target = self.target.get()
        hints = {
            "mp3": tr("MP3 320 kbps: toca em qualquer lugar. Vídeos viram só o áudio."),
            "wav": tr("WAV 16 bits sem compressão: para edição. Arquivo grande."),
            "m4a": tr("M4A (AAC 256 kbps): ótimo para iPhone e WhatsApp."),
            "ogg": tr("OGG Vorbis: leve, usado em jogos e no Android."),
            "opus": tr("Opus 160 kbps: o menor arquivo com boa qualidade."),
            "flac": tr("FLAC: sem perda nenhuma, menor que WAV."),
            "mp4": tr("MP4 abre em tudo. Se o vídeo já for H.264/H.265, só troca o recipiente: instantâneo e sem perda."),
            "mkv": tr("MKV: copia tudo sem perda (todas as faixas de áudio e legendas)."),
            "mov": tr("MOV: para Mac, iPhone e editores. Copia sem perda quando o codec permite."),
            "webm": tr("WEBM: para web. Recodifica em AV1 quando necessário (mais lento)."),
            "gif": tr("GIF animado: 480 px, 12 fps, sem som. Bom para trechos curtos."),
        }
        self.hint.set(hints.get(target, ""))

    def add_dialog(self):
        if self.running:
            return
        chosen = filedialog.askopenfilenames(parent=self.root, initialdir=desktop_folder(), filetypes=[
            (tr("Vídeos e áudios"), patterns(backend.MEDIA_EXTENSIONS)), (tr("Todos os arquivos"), "*.*")])
        self.add([Path(path) for path in chosen])

    def add(self, paths):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        expanded = []
        for path in paths:
            path = Path(path)
            if path.is_dir():
                expanded += sorted(p for p in path.iterdir() if p.suffix.lower() in backend.MEDIA_EXTENSIONS)
            else:
                expanded.append(path)
        known = {str(p).casefold() for p in self.items}
        rejected = []
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            for path in expanded:
                path = path.resolve()
                if str(path).casefold() in known:
                    continue
                info = backend.probe(path)
                if not info:
                    rejected.append(path.name)
                    continue
                self.items.append(path)
                self.infos[path] = info
                known.add(str(path).casefold())
        finally:
            self.root.configure(cursor="")
        if self.items and not self.folder.get():
            self.folder.set(str(self.items[0].parent / tr("Fita - Convertidos")))
        self.refresh()
        if rejected:
            messagebox.showwarning("Fita", tr("Sem áudio ou vídeo legível:\n") + "\n".join(rejected[:10]), parent=self.root)

    def refresh(self):
        tree = self.list.tree
        tree.delete(*tree.get_children())
        for index, path in enumerate(self.items):
            info = self.infos[path]
            kind = (tr("Vídeo {height}p", height=info.height) if info.height else tr("Vídeo")) if info.kind == "video" else tr("Áudio")
            state, tag = self.results.get(path, ("", info.kind))
            tree.insert("", "end", iid=str(index), text=f"  {path.name}", tags=(tag,),
                        values=(kind, backend.human_duration(info.duration) if info.duration else "—",
                                backend.human_size(info.size), state))
        videos = sum(info.kind == "video" for info in self.infos.values())
        self.status.set(tr("{count} arquivo(s) · {videos} vídeo(s)", count=len(self.items), videos=videos) if self.items else "")
        self.list.refresh_empty()

    def remove(self):
        if self.running:
            return
        for index in sorted((int(i) for i in self.list.tree.selection()), reverse=True):
            path = self.items.pop(index)
            self.infos.pop(path, None)
            self.results.pop(path, None)
        self.refresh()

    def clear(self):
        if not self.running:
            self.items, self.infos, self.results = [], {}, {}
            self.refresh()

    def start(self):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        if not self.items:
            messagebox.showinfo("Fita", tr("Adicione ou arraste arquivos primeiro."), parent=self.root)
            return
        if not self.folder.get().strip():
            self.folder.set(str(self.items[0].parent / tr("Fita - Convertidos")))
        folder = Path(self.folder.get().strip())
        self.running = True
        self.stop.clear()
        self.results = {}
        self.refresh()
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.progress.configure(value=0, maximum=len(self.items))
        Thread(target=self.work, args=(list(self.items), self.target.get(), folder), daemon=True).start()

    def work(self, items, target, folder):
        for index, path in enumerate(items):
            if self.stop.is_set():
                self.events.put((index, "cancel", tr("Cancelado")))
                continue
            info = self.infos[path]
            if target in converter.VIDEO_TARGETS and info.kind != "video":
                self.events.put((index, "skip", tr("Áudio não vira vídeo")))
                continue
            self.events.put((index, "run", tr("Convertendo…")))
            try:
                output, description = converter.convert(
                    path, info, target, folder, self.stop,
                    progress=lambda value, index=index: self.events.put((index, "progress", value)))
                self.events.put((index, "ok", f"{output.name} · {description}"))
            except backend.Cancelled:
                self.events.put((index, "cancel", tr("Cancelado")))
            except Exception as error:
                self.events.put((index, "error", str(error).splitlines()[-1][:200]))
        self.events.put((None, "done", None))

    def handle(self, index, kind, message):
        if kind == "done":
            self.running = False
            self.start_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            done = sum(1 for _, tag in self.results.values() if tag == "ok")
            self.status.set(f"{done} de {len(self.items)} convertidos")
            self.app.toast.show(tr("{done} de {count} arquivo(s) convertidos.", done=done, count=len(self.items)), "ok" if done else "error")
            return
        tree = self.list.tree
        iid = str(index)
        if not tree.exists(iid):
            return
        if kind == "progress":
            tree.set(iid, "result", tr("Convertendo {message:.0%}", message=message))
            self.progress.configure(value=index + message)
            return
        tag = {"run": "run", "ok": "ok", "error": "error", "cancel": "cancel", "skip": "skip"}[kind]
        tree.set(iid, "result", message if kind != "error" else tr("Erro: {message}", message=message))
        tree.item(iid, tags=(tag,))
        if kind != "run":
            self.results[self.items[index]] = (tree.set(iid, "result"), tag)
            self.progress.configure(value=index + 1)

    def cancel(self):
        self.stop.set()
        self.cancel_button.configure(state="disabled")

    def busy(self):
        return self.running


# ---------------------------------------------------------------- images

class ImagePage(Page):
    def __init__(self, app):
        super().__init__(app, tr("Imagens"), tr("Fotos e imagens menores, sem perda visível. Nunca deixa um arquivo maior."))
        self.output = tk.StringVar(value="keep")
        self.quality = tk.StringVar(value="balanced")
        self.width = tk.StringVar(value=images.WIDTHS["0"])
        self.png_colors = tk.BooleanVar(value=False)
        self.folder = tk.StringVar()
        self.status = tk.StringVar(value="")
        self.total = tk.StringVar(value="")
        self.items, self.sizes = [], {}
        self.running = False
        self.stop = Event()
        self.build()

    def build(self):
        files = card(self.body, tr("Imagens"), aside=self.status, expand=True)
        actions = tk.Frame(files, bg=PANEL)
        actions.pack(fill="x", pady=(0, 8))
        button(actions, tr("Adicionar imagens"), self.add_dialog, small=True).pack(side="left")
        button(actions, tr("Adicionar pasta"), self.add_folder, small=True).pack(side="left", padx=(6, 0))
        button(actions, tr("Remover seleção"), self.remove, small=True).pack(side="left", padx=(6, 0))
        button(actions, tr("Limpar"), self.clear, small=True).pack(side="left", padx=(6, 0))
        self.list = FileList(files, [("#0", tr("Nome"), 300), ("dims", tr("Dimensões"), 110, "e"), ("size", tr("Tamanho"), 90, "e"),
                                     ("new", tr("Novo"), 90, "e"), ("saving", tr("Resultado"), 230, "w")],
                             tr("Arraste fotos para cá ou clique para escolher\nJPG, PNG, WebP, AVIF, HEIC, BMP, TIFF, GIF"),
                             height=7, on_click=self.add_dialog)
        self.list.pack(fill="both", expand=True)

        _, settings = ui_kit.tile(card(self.body, tr("Como comprimir")), fill=PANEL, padx=12, pady=10)
        row = tk.Frame(settings, bg=PANEL)
        row.pack(fill="x")
        text(row, tr("Formato"), 9, color=MUTED, bg=PANEL, width=9).pack(side="left")
        Segmented(row, self.output, images.OUTPUTS).pack(side="left")
        text(row, tr("Largura"), 9, color=MUTED, bg=PANEL).pack(side="left", padx=(18, 6))
        combo(row, self.width, list(images.WIDTHS.values()), 20).pack(side="left")
        row = tk.Frame(settings, bg=PANEL)
        row.pack(fill="x", pady=(8, 0))
        text(row, tr("Qualidade"), 9, color=MUTED, bg=PANEL, width=9).pack(side="left")
        Segmented(row, self.quality, {k: f"{name} ({value})" for k, (name, value) in images.QUALITIES.items()}).pack(side="left")
        check(row, tr("PNG menor (até 256 cores; ótimo para prints e logos)"), self.png_colors).pack(side="left", padx=(18, 0))
        text(settings, tr("Manter o formato: JPG continua JPG, PNG continua PNG. WebP e AVIF ficam bem menores. "
             "Metadados (GPS, câmera) são removidos; a rotação da foto é aplicada."), 9, color=MUTED, bg=PANEL,
             wraplength=900).pack(fill="x", pady=(8, 0))

        run = tk.Frame(self.body, bg=BG)
        run.pack(fill="x")
        self.folder_row(run, self.folder, bg=BG).pack(fill="x", pady=(0, 10))
        controls = tk.Frame(run, bg=BG)
        controls.pack(fill="x")
        self.start_button = button(controls, tr("Comprimir"), self.start, primary=True)
        self.start_button.pack(side="left")
        self.cancel_button = button(controls, tr("Cancelar"), self.cancel)
        self.cancel_button.pack(side="left", padx=8)
        self.cancel_button.configure(state="disabled")
        text(controls, variable=self.total, size=10, color=ACCENT, bold=True).pack(side="left", padx=(10, 0))
        enable_drop(self, self.add)

    def add_dialog(self):
        if self.running:
            return
        chosen = filedialog.askopenfilenames(parent=self.root, initialdir=desktop_folder(), filetypes=[
            (tr("Imagens"), patterns(images.IMAGE_EXTENSIONS)), (tr("Todos os arquivos"), "*.*")])
        self.add([Path(path) for path in chosen])

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.root, initialdir=desktop_folder())
        if folder:
            self.add([Path(folder)])

    def add(self, paths):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        expanded = []
        for path in paths:
            path = Path(path)
            if path.is_dir():
                expanded += sorted(p for p in path.iterdir() if p.suffix.lower() in images.IMAGE_EXTENSIONS)
            elif path.suffix.lower() in images.IMAGE_EXTENSIONS:
                expanded.append(path)
        known = {str(p).casefold() for p in self.items}
        Image, _ = images.pil()
        for path in expanded:
            path = path.resolve()
            if str(path).casefold() in known or not path.is_file():
                continue
            try:
                with Image.open(path) as image:
                    dims = f"{image.width} × {image.height}"
            except Exception:
                dims = path.suffix.upper().lstrip(".") if path.suffix.lower() in (".heic", ".heif") else ""
                if not dims:
                    continue
            self.items.append(path)
            self.sizes[path] = (dims, path.stat().st_size)
            known.add(str(path).casefold())
        if not expanded and paths:
            messagebox.showinfo("Fita", tr("Nenhuma imagem compatível. Vídeos e áudios vão na aba Converter."),
                                parent=self.root)
        if self.items and not self.folder.get():
            self.folder.set(str(self.items[0].parent / tr("Fita - Imagens")))
        self.refresh()

    def refresh(self):
        tree = self.list.tree
        tree.delete(*tree.get_children())
        for index, path in enumerate(self.items):
            dims, size = self.sizes[path]
            tree.insert("", "end", iid=str(index), text=f"  {path.name}", values=(dims, backend.human_size(size), "", ""))
        total = sum(size for _, size in self.sizes.values())
        self.status.set(tr("{count} imagem(ns) · {human_size}", count=len(self.items), human_size=backend.human_size(total)) if self.items else "")
        self.total.set("")
        self.list.refresh_empty()

    def remove(self):
        if self.running:
            return
        for index in sorted((int(i) for i in self.list.tree.selection()), reverse=True):
            self.sizes.pop(self.items.pop(index), None)
        self.refresh()

    def clear(self):
        if not self.running:
            self.items, self.sizes = [], {}
            self.refresh()

    def start(self):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        if not self.items:
            messagebox.showinfo("Fita", tr("Adicione ou arraste imagens primeiro."), parent=self.root)
            return
        if not self.folder.get().strip():
            self.folder.set(str(self.items[0].parent / tr("Fita - Imagens")))
        width = next(int(k) for k, v in images.WIDTHS.items() if v == self.width.get())
        options = images.ImageOptions(output=self.output.get(), quality=self.quality.get(), max_width=width,
                                      png_colors=self.png_colors.get())
        self.refresh()
        self.running = True
        self.stop.clear()
        self.before = self.after_total = 0
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        Thread(target=self.work, args=(list(self.items), Path(self.folder.get().strip()), options), daemon=True).start()

    def work(self, items, folder, options):
        def one(index, path):
            if self.stop.is_set():
                return self.events.put((index, "cancel", None))
            self.events.put((index, "run", None))
            try:
                self.events.put((index, "ok", images.compress(path, folder, options)))
            except Exception as error:
                self.events.put((index, "error", str(error)[:200]))

        # Four threads at most (PC rule: CPU up to 4 cores).
        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, path in enumerate(items):
                pool.submit(one, index, path)
        self.events.put((None, "done", None))

    def handle(self, index, kind, value):
        if kind == "done":
            self.running = False
            self.start_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            if self.before:
                saved = 1 - self.after_total / self.before
                self.total.set(tr("Total: {human_size} → {human_size2}  (−{saved:.0%})", human_size=backend.human_size(self.before), human_size2=backend.human_size(self.after_total), saved=saved))
                self.app.toast.show(tr("Imagens prontas: −{saved:.0%} no total.", saved=saved))
            return
        tree = self.list.tree
        iid = str(index)
        if not tree.exists(iid):
            return
        if kind == "run":
            tree.item(iid, tags=("run",))
            tree.set(iid, "saving", tr("Comprimindo…"))
        elif kind == "ok":
            output, before, after, note = value
            self.before += before
            self.after_total += after
            tree.set(iid, "new", backend.human_size(after))
            saving = f"−{1 - after / before:.0%} · {note}" if after < before else note
            tree.set(iid, "saving", saving)
            tree.item(iid, tags=("ok",))
        elif kind == "error":
            tree.set(iid, "saving", tr("Erro: {value}", value=value))
            tree.item(iid, tags=("error",))
        else:
            tree.set(iid, "saving", tr("Cancelado"))
            tree.item(iid, tags=("cancel",))

    def cancel(self):
        self.stop.set()
        self.cancel_button.configure(state="disabled")

    def busy(self):
        return self.running


# ---------------------------------------------------------------- metadata

class MetadataPage(Page):
    def __init__(self, app):
        super().__init__(app, tr("Metadados"), tr("Veja e apague dados ocultos: GPS, câmera, autor, datas e programa usado. "
                                           "O original fica intacto."))
        self.folder = tk.StringVar()
        self.status = tk.StringVar(value="")
        self.detail = tk.StringVar(value=tr("Selecione um arquivo para ver os metadados."))
        self.total = tk.StringVar(value="")
        self.keep = tk.BooleanVar(value=True)
        self.items, self.rows, self.results = [], {}, {}
        self.running = False
        self.stop = Event()
        self.build()

    def build(self):
        columns = tk.Frame(self.body, bg=BG)
        columns.pack(fill="both", expand=True)
        right = tk.Frame(columns, bg=BG, width=500)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        left = tk.Frame(columns, bg=BG)
        left.pack(side="left", fill="both", expand=True)

        files = card(left, tr("Arquivos"), aside=self.status, expand=True)
        actions = tk.Frame(files, bg=PANEL)
        actions.pack(fill="x", pady=(0, 8))
        button(actions, tr("Adicionar arquivos"), self.add_dialog, small=True).pack(side="left")
        button(actions, tr("Remover seleção"), self.remove, small=True).pack(side="left", padx=(6, 0))
        button(actions, tr("Limpar"), self.clear, small=True).pack(side="left", padx=(6, 0))
        self.list = FileList(files, [("#0", tr("Nome"), 240), ("kind", tr("Tipo"), 70, "w"), ("personal", tr("Pessoais"), 80, "e"),
                                     ("result", tr("Resultado"), 200, "w")],
                             tr("Arraste fotos, vídeos, áudios ou PDFs para cá\nou clique para escolher"), height=8,
                             on_click=self.add_dialog)
        self.list.pack(fill="both", expand=True)
        self.list.tree.bind("<<TreeviewSelect>>", lambda _: self.show_selected())

        info = card(right, tr("O que tem dentro"), expand=True)
        text(info, variable=self.detail, size=9, color=MUTED, bg=PANEL, wraplength=440).pack(fill="x", pady=(0, 8))
        self.fields = FileList(info, [("#0", tr("Campo"), 170), ("value", tr("Valor"), 250, "w")],
                               tr("Nenhum arquivo selecionado."), height=10)
        self.fields.tree.tag_configure("personal", foreground=ui_kit.WARN)
        self.fields.tree.tag_configure("group", foreground=FAINT)
        self.fields.pack(fill="both", expand=True)
        text(info, tr("Em amarelo: dados pessoais. Campos técnicos (codec, tamanho) continuam, são necessários para o "
             "arquivo abrir."), 8, color=FAINT, bg=PANEL, wraplength=440).pack(fill="x", pady=(8, 0))

        run = tk.Frame(left, bg=BG)
        run.pack(fill="x")
        self.folder_row(run, self.folder, bg=BG).pack(fill="x", pady=(0, 10))
        controls = tk.Frame(run, bg=BG)
        controls.pack(fill="x")
        self.start_button = button(controls, tr("Remover metadados"), self.start, primary=True)
        self.start_button.pack(side="left")
        self.cancel_button = button(controls, tr("Cancelar"), self.cancel)
        self.cancel_button.pack(side="left", padx=8)
        self.cancel_button.configure(state="disabled")
        check(controls, tr("Manter rotação e cor da foto"), self.keep, bg=BG).pack(side="left", padx=(6, 0))
        text(controls, variable=self.total, size=10, color=ACCENT, bold=True).pack(side="left", padx=(14, 0))
        enable_drop(self, self.add)

    def add_dialog(self):
        if self.running:
            return
        chosen = filedialog.askopenfilenames(parent=self.root, initialdir=desktop_folder(), filetypes=[
            (tr("Fotos, vídeos, áudios e PDF"), patterns(metadata.SUPPORTED)), (tr("Todos os arquivos"), "*.*")])
        self.add([Path(path) for path in chosen])

    def add(self, paths):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        expanded = []
        for path in paths:
            path = Path(path)
            if path.is_dir():
                expanded += sorted(p for p in path.iterdir() if p.suffix.lower() in metadata.SUPPORTED)
            elif path.suffix.lower() in metadata.SUPPORTED and path.is_file():
                expanded.append(path)
        if paths and not expanded:
            messagebox.showinfo("Fita", tr("Nenhum arquivo compatível (fotos, vídeos, áudios ou PDF)."), parent=self.root)
        known = {str(p).casefold() for p in self.items}
        new = []
        for path in expanded:
            path = path.resolve()
            if str(path).casefold() not in known:
                self.items.append(path)
                known.add(str(path).casefold())
                new.append(path)
        if self.items and not self.folder.get():
            self.folder.set(str(self.items[0].parent / tr("Fita - Sem metadados")))
        self.refresh()
        if new:
            Thread(target=self.scan, args=(new,), daemon=True).start()
            if not self.list.tree.selection():
                self.list.tree.selection_set(str(self.items.index(new[0])))

    def scan(self, paths):
        for path in paths:
            try:
                self.events.put((path, "rows", metadata.read(path)))
            except Exception as error:
                self.events.put((path, "rows", str(error)))

    def kind(self, path):
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return "PDF"
        if suffix in images.IMAGE_EXTENSIONS or suffix in (".dng", ".cr2", ".cr3", ".nef", ".arw", ".psd"):
            return tr("Imagem")
        return tr("Vídeo") if suffix in backend.VIDEO_EXTENSIONS else tr("Áudio")

    def refresh(self):
        tree = self.list.tree
        selection = tree.selection()
        tree.delete(*tree.get_children())
        for index, path in enumerate(self.items):
            rows = self.rows.get(path)
            personal = "…" if rows is None else ("—" if isinstance(rows, str) else str(sum(r[3] for r in rows)))
            result, tag = self.results.get(path, ("", "wait" if rows is None else "ok"))
            tree.insert("", "end", iid=str(index), text=f"  {path.name}", tags=(tag,),
                        values=(self.kind(path), personal, result))
        for iid in selection:
            if tree.exists(iid):
                tree.selection_set(iid)
        self.status.set(tr("{count} arquivo(s)", count=len(self.items)) if self.items else "")
        self.list.refresh_empty()

    def show_selected(self):
        selection = self.list.tree.selection()
        tree = self.fields.tree
        tree.delete(*tree.get_children())
        if not selection:
            self.fields.refresh_empty()
            return
        path = self.items[int(selection[0])]
        rows = self.rows.get(path)
        if rows is None:
            self.detail.set(tr("Lendo {name}…", name=path.name))
        elif isinstance(rows, str):
            self.detail.set(f"{path.name}: {rows}")
        else:
            personal = sum(r[3] for r in rows)
            self.detail.set(tr("{name}: {count} campos, {personal} com dados pessoais.", name=path.name, count=len(rows), personal=personal)
                            if rows else tr("{name}: nenhum metadado guardado.", name=path.name))
            group = None
            for name, tag, value, sensitive in sorted(rows, key=lambda r: (not r[3], r[0])):
                if name != group:
                    group = name
                    tree.insert("", "end", text=f"  {name}", tags=("group",), open=True)
                tree.insert("", "end", text=f"    {tag}", values=(value,), tags=("personal",) if sensitive else ())
        self.fields.refresh_empty()

    def remove(self):
        if self.running:
            return
        for index in sorted((int(i) for i in self.list.tree.selection()), reverse=True):
            path = self.items.pop(index)
            self.rows.pop(path, None)
            self.results.pop(path, None)
        self.refresh()
        self.show_selected()

    def clear(self):
        if not self.running:
            self.items, self.rows, self.results = [], {}, {}
            self.refresh()
            self.show_selected()

    def start(self):
        if not components_ui.require(self.root, ["base"]):
            return
        if self.running:
            return
        if not self.items:
            messagebox.showinfo("Fita", tr("Adicione ou arraste arquivos primeiro."), parent=self.root)
            return
        if not self.folder.get().strip():
            self.folder.set(str(self.items[0].parent / tr("Fita - Sem metadados")))
        self.running = True
        self.stop.clear()
        self.results = {}
        self.cleared = 0
        self.refresh()
        self.start_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        Thread(target=self.work, args=(list(self.items), Path(self.folder.get().strip()), self.keep.get()),
               daemon=True).start()

    def work(self, items, folder, keep):
        for path in items:
            if self.stop.is_set():
                self.events.put((path, "result", (tr("Cancelado"), "cancel")))
                continue
            self.events.put((path, "result", (tr("Limpando…"), "run")))
            try:
                output, before, after, method = metadata.clean(path, folder, self.stop, keep)
                note = tr("{before} → {after} pessoais · {name}", before=before, after=after, name=output.name)
                self.events.put((path, "result", (note, "ok" if after == 0 else "skip")))
                self.events.put((path, "cleared", before - after))
            except backend.Cancelled:
                self.events.put((path, "result", (tr("Cancelado"), "cancel")))
            except Exception as error:
                self.events.put((path, "result", (tr("Erro: {value}", value=str(error)[:160]), "error")))
        self.events.put((None, "done", None))

    def handle(self, path, kind, value):
        if kind == "rows":
            self.rows[path] = value
            self.refresh()
            selection = self.list.tree.selection()
            if selection and self.items[int(selection[0])] == path:
                self.show_selected()
        elif kind == "result":
            self.results[path] = value
            self.refresh()
        elif kind == "cleared":
            self.cleared += value
        elif kind == "done":
            self.running = False
            self.start_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            done = sum(1 for _, tag in self.results.values() if tag in ("ok", "skip"))
            self.total.set(tr("{done} arquivo(s) limpos · {cleared} dados pessoais removidos", done=done, cleared=self.cleared))
            self.app.toast.show(tr("Metadados removidos de {done} arquivo(s).", done=done), "ok" if done else "error")

    def cancel(self):
        self.stop.set()
        self.cancel_button.configure(state="disabled")

    def busy(self):
        return self.running
