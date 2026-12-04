#!/usr/bin/env python3

import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "cek_judi.py")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cek Situs Judi")
        self.geometry("780x680")
        self.minsize(640, 540)
        self.proc = None
        self.tmp = None
        self.q = queue.Queue()
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        tk.Label(self, text="Domain, satu per baris").grid(
            row=0, column=0, sticky="w", padx=10, pady=(10, 2))

        box = tk.Frame(self)
        box.grid(row=1, column=0, sticky="nsew", padx=10)
        box.columnconfigure(0, weight=1)
        self.domains = tk.Text(box, height=6, wrap="none")
        self.domains.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(box, command=self.domains.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.domains.configure(yscrollcommand=bar.set)

        ttk.Button(box, text="Muat dari file...", command=self.load_file).grid(
            row=1, column=0, sticky="w", pady=4)

        opts = tk.LabelFrame(self, text="Opsi")
        opts.grid(row=2, column=0, sticky="ew", padx=10, pady=6)
        opts.columnconfigure(5, weight=1)

        self.subs = tk.BooleanVar()
        self.subs_scan = tk.BooleanVar()
        self.render = tk.BooleanVar()
        self.browser = tk.StringVar(value="auto")
        ttk.Checkbutton(opts, text="Subdomain pasif", variable=self.subs).grid(
            row=0, column=0, sticky="w", padx=6, pady=4)
        ttk.Checkbutton(opts, text="Scan subdomain", variable=self.subs_scan).grid(
            row=0, column=1, sticky="w", padx=6)
        ttk.Checkbutton(opts, text="Render JS", variable=self.render,
                        command=self._toggle_browser).grid(
            row=0, column=2, sticky="w", padx=6)

        tk.Label(opts, text="Workers").grid(row=0, column=3, sticky="e", padx=(12, 4))
        self.workers = tk.Spinbox(opts, from_=1, to=16, width=4)
        self.workers.delete(0, "end")
        self.workers.insert(0, "4")
        self.workers.grid(row=0, column=4, sticky="w")

        tk.Label(opts, text="Browser render").grid(
            row=1, column=0, columnspan=3, sticky="w", padx=6, pady=2)
        self.browser_box = ttk.Combobox(
            opts, textvariable=self.browser,
            values=("auto", "firefox", "chrome", "edge"),
            state="disabled", width=12)
        self.browser_box.grid(row=1, column=3, columnspan=2, sticky="w", padx=6)

        self.blocklist = self._file_row(opts, 2, "Blocklist (opsional)")
        self.csv = self._file_row(opts, 3, "Simpan CSV (opsional)", save=True)

        run = tk.Frame(self)
        run.grid(row=3, column=0, sticky="ew", padx=10)
        self.btn = ttk.Button(run, text="Mulai cek", command=self.start)
        self.btn.pack(side="left")
        self.status = tk.Label(run, text="Siap", anchor="w")
        self.status.pack(side="left", padx=10)

        out = tk.Frame(self)
        out.grid(row=4, column=0, sticky="nsew", padx=10, pady=8)
        out.columnconfigure(0, weight=1)
        out.rowconfigure(0, weight=1)
        self.out = tk.Text(out, wrap="word", state="disabled")
        self.out.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(out, command=self.out.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.out.configure(yscrollcommand=sb.set)

        self.protocol("WM_DELETE_WINDOW", self.close)
        self._toggle_browser()

    def _toggle_browser(self):
        self.browser_box.configure(
            state="readonly" if self.render.get() else "disabled")

    def _file_row(self, parent, row, label, save=False):
        tk.Label(parent, text=label).grid(row=row, column=0, columnspan=3,
                                          sticky="w", padx=6, pady=2)
        var = tk.StringVar()
        ttk.Entry(parent, textvariable=var).grid(
            row=row, column=3, columnspan=2, sticky="ew", padx=6)
        ttk.Button(parent, text="Pilih...", width=8,
                   command=lambda: self.pick(var, save)).grid(
            row=row, column=5, sticky="w", padx=6)
        return var

    def pick(self, var, save):
        if save:
            path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV", "*.csv"), ("Semua file", "*.*")])
        else:
            path = filedialog.askopenfilename(
                filetypes=[("Text", "*.txt"), ("Semua file", "*.*")])
        if path:
            var.set(path)

    def load_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Text", "*.txt"), ("Semua file", "*.*")])
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as f:
            self.domains.delete("1.0", "end")
            self.domains.insert("1.0", f.read())

    def start(self):
        text = self.domains.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Domain kosong", "Isi minimal satu domain.")
            return

        # shortcut: daftar domain lewat file sementara supaya tidak kena batas
        # panjang argumen Windows. Ceiling: satu file per run. Upgrade: stdin.
        tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".txt", delete=False, encoding="utf-8")
        tmp.write(text + "\n")
        tmp.close()
        self.tmp = tmp.name

        args = [sys.executable, CLI, "--file", tmp.name,
                "--workers", self.workers.get().strip() or "4"]
        if self.subs.get():
            args.append("--subs")
        if self.subs_scan.get():
            args.append("--subs-scan")
        if self.render.get():
            args += ["--render", "--browser", self.browser.get() or "auto"]
        if self.blocklist.get().strip():
            args += ["--blocklist", self.blocklist.get().strip()]
        if self.csv.get().strip():
            args += ["--csv", self.csv.get().strip()]

        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")
        self.btn.configure(state="disabled")
        self.status.configure(text="Berjalan...")

        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen(
            args, cwd=HERE, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace")
        threading.Thread(target=self._reader, args=(self.proc,),
                         daemon=True).start()
        self.after(120, self._drain)

    def _reader(self, proc):
        for line in proc.stdout:
            self.q.put(line)
        proc.wait()
        self.q.put(None)

    def _drain(self):
        while True:
            try:
                line = self.q.get_nowait()
            except queue.Empty:
                break
            if line is None:
                self._done()
                return
            self.out.configure(state="normal")
            self.out.insert("end", line)
            self.out.see("end")
            self.out.configure(state="disabled")
        self.after(120, self._drain)

    def _done(self):
        code = self.proc.returncode if self.proc else None
        self.proc = None
        self.btn.configure(state="normal")
        self.status.configure(
            text="Selesai" if code == 0 else "Selesai dengan error")
        if self.tmp:
            try:
                os.unlink(self.tmp)
            except OSError:
                pass
            self.tmp = None

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        if self.tmp:
            try:
                os.unlink(self.tmp)
            except OSError:
                pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
