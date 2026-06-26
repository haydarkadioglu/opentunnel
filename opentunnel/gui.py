"""
gui.py
OpenTunnel — Tkinter GUI with multi-tunnel support.
Each port runs as an independent Cloudflare Quick Tunnel shown in a list.
"""

import sys
import time
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional, Dict

from opentunnel.cloudflared_manager import (
    is_cloudflared_installed,
    download_cloudflared,
    get_version,
)
from opentunnel.tunnel import TunnelSession


# ── Color palette ─────────────────────────────────────────────────────────────

COLORS = {
    "bg":         "#0D0F1A",
    "surface":    "#161929",
    "surface2":   "#1E2236",
    "surface3":   "#252840",
    "accent":     "#F48120",
    "accent2":    "#FBAD41",
    "green":      "#2ECC71",
    "green2":     "#27AE60",
    "red":        "#E74C3C",
    "red2":       "#C0392B",
    "text":       "#E8EAF6",
    "text_muted": "#7B83A8",
    "border":     "#2A2E45",
    "log_bg":     "#0A0C17",
}


# ── Reusable widgets ──────────────────────────────────────────────────────────

class RoundedButton(tk.Canvas):
    """Rounded-corner canvas button with hover animation."""

    def __init__(self, parent, text, command=None,
                 bg=COLORS["accent"], fg="#000",
                 hover_bg=COLORS["accent2"],
                 radius=10, font_size=10, **kwargs):
        super().__init__(
            parent, highlightthickness=0,
            background=(
                parent["background"]
                if "background" in parent.keys()
                else COLORS["bg"]
            ),
            **kwargs,
        )
        self._text     = text
        self._command  = command
        self._bg       = bg
        self._fg       = fg
        self._hover_bg = hover_bg
        self._radius   = radius
        self._disabled = False
        self._font     = ("Segoe UI", font_size, "bold")

        self._draw(self._bg)
        self.bind("<Enter>",     self._on_enter)
        self.bind("<Leave>",     self._on_leave)
        self.bind("<Button-1>",  self._on_click)
        self.bind("<Configure>", lambda e: self._redraw())

    def _draw(self, fill: str):
        self.delete("all")
        w = max(self.winfo_width(),  60)
        h = max(self.winfo_height(), 28)
        r = self._radius
        self.create_arc(0,     0,     2*r,   2*r,   start=90,  extent=90,  fill=fill, outline=fill)
        self.create_arc(w-2*r, 0,     w,     2*r,   start=0,   extent=90,  fill=fill, outline=fill)
        self.create_arc(0,     h-2*r, 2*r,   h,     start=180, extent=90,  fill=fill, outline=fill)
        self.create_arc(w-2*r, h-2*r, w,     h,     start=270, extent=90,  fill=fill, outline=fill)
        self.create_rectangle(r, 0,   w-r,   h,     fill=fill, outline=fill)
        self.create_rectangle(0, r,   w,     h-r,   fill=fill, outline=fill)
        fg = COLORS["text_muted"] if self._disabled else self._fg
        self.create_text(w//2, h//2, text=self._text,
                         fill=fg, font=self._font, anchor="center")

    def _redraw(self):       self._draw(self._bg)
    def _on_enter(self, _):
        if not self._disabled: self._draw(self._hover_bg)
    def _on_leave(self, _):
        if not self._disabled: self._draw(self._bg)
    def _on_click(self, _):
        if self._command and not self._disabled: self._command()

    def set_disabled(self, val: bool):
        self._disabled = val
        self._draw(self._bg)

    def set_text_and_color(self, text: str, bg: str, hover_bg: str, fg: str = "#fff"):
        self._text     = text
        self._bg       = bg
        self._hover_bg = hover_bg
        self._fg       = fg
        self.set_disabled(False)   # redraws


class StatusDot(tk.Canvas):
    """Small pulsing status dot."""

    IDLE    = COLORS["text_muted"]
    ACTIVE  = COLORS["green"]
    BUSY    = COLORS["accent"]
    ERROR   = COLORS["red"]

    def __init__(self, parent, size=12, **kwargs):
        super().__init__(
            parent, width=size, height=size,
            highlightthickness=0,
            background=(
                parent["background"]
                if "background" in parent.keys()
                else COLORS["bg"]
            ),
            **kwargs,
        )
        self._size = size
        self._color = self.IDLE
        self._oval = None
        self._anim_id = None
        self._draw()

    def _draw(self):
        self.delete("all")
        s = self._size
        self._oval = self.create_oval(2, 2, s-2, s-2, fill=self._color, outline="")

    def set_state(self, color: str, pulsing: bool = False):
        self._color = color
        self._draw()
        if self._anim_id:
            self.after_cancel(self._anim_id)
            self._anim_id = None
        if pulsing:
            self._anim_id = self.after(700, self._pulse)

    def _pulse(self):
        try:
            self.itemconfig(self._oval, fill=self._color)
        except tk.TclError:
            return
        self._anim_id = self.after(700, self._pulse)


# ── Tunnel row widget ─────────────────────────────────────────────────────────

class TunnelRow(tk.Frame):
    """One row in the tunnel list representing a single port tunnel."""

    def __init__(self, parent, port: int,
                 on_start,    # callback(port)
                 on_stop,     # callback(port)
                 on_remove,   # callback(port)
                 **kwargs):
        super().__init__(
            parent,
            bg=COLORS["surface2"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            **kwargs,
        )
        self.port       = port
        self._on_start  = on_start
        self._on_stop   = on_stop
        self._on_remove = on_remove
        self._running   = False
        self._url: Optional[str] = None

        self._build()

    def _build(self):
        pad = {"padx": 8, "pady": 6}

        # Status dot
        self._dot = StatusDot(self, size=12)
        self._dot.pack(side="left", **pad)

        # Port label
        tk.Label(
            self, text=f":{self.port}",
            font=("Consolas", 12, "bold"),
            bg=COLORS["surface2"], fg=COLORS["accent"],
            width=7, anchor="w",
        ).pack(side="left", padx=(0, 4))

        # URL label (expands)
        self._url_var = tk.StringVar(value="—")
        self._url_lbl = tk.Label(
            self, textvariable=self._url_var,
            font=("Consolas", 9),
            bg=COLORS["surface2"], fg=COLORS["text_muted"],
            anchor="w", cursor="hand2",
        )
        self._url_lbl.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._url_lbl.bind("<Button-1>", lambda e: self._open_url())

        # Copy button
        self._copy_btn = RoundedButton(
            self, text="Copy",
            command=self._copy_url,
            bg=COLORS["surface3"], fg=COLORS["text"],
            hover_bg=COLORS["border"],
            width=60, height=26, font_size=9,
        )
        self._copy_btn.pack(side="left", padx=(0, 4))
        self._copy_btn.set_disabled(True)

        # Toggle (Start / Stop)
        self._toggle_btn = RoundedButton(
            self, text="Start",
            command=self._on_toggle,
            bg=COLORS["green"], fg="#fff",
            hover_bg=COLORS["green2"],
            width=70, height=26, font_size=9,
        )
        self._toggle_btn.pack(side="left", padx=(0, 4))

        # Remove button
        self._remove_btn = RoundedButton(
            self, text="✕",
            command=lambda: self._on_remove(self.port),
            bg=COLORS["surface3"], fg=COLORS["text_muted"],
            hover_bg=COLORS["red2"],
            width=30, height=26, font_size=9,
        )
        self._remove_btn.pack(side="left", padx=(0, 6))

    # ── State setters (called by App) ─────────────────────────────────────────

    def set_starting(self):
        """Tunnel process launched; waiting for URL."""
        self._running = True
        self._dot.set_state(StatusDot.BUSY, pulsing=True)
        self._url_var.set("connecting...")
        self._url_lbl.configure(fg=COLORS["accent"])
        self._toggle_btn.set_text_and_color("Stop", COLORS["red"], COLORS["red2"])
        self._toggle_btn.set_disabled(True)   # disable until URL arrives or error
        self._remove_btn.set_disabled(True)

    def set_active(self, url: str):
        """Tunnel is live with a public URL."""
        self._url = url
        self._running = True
        self._dot.set_state(StatusDot.ACTIVE, pulsing=True)
        short = url.replace("https://", "")
        self._url_var.set(short)
        self._url_lbl.configure(fg=COLORS["green"])
        self._toggle_btn.set_text_and_color("Stop", COLORS["red"], COLORS["red2"])
        self._toggle_btn.set_disabled(False)
        self._copy_btn.set_disabled(False)
        self._remove_btn.set_disabled(True)

    def set_stopped(self):
        """Tunnel is stopped / idle."""
        self._url = None
        self._running = False
        self._dot.set_state(StatusDot.IDLE, pulsing=False)
        self._url_var.set("—")
        self._url_lbl.configure(fg=COLORS["text_muted"])
        self._toggle_btn.set_text_and_color("Start", COLORS["green"], COLORS["green2"])
        self._toggle_btn.set_disabled(False)
        self._copy_btn.set_disabled(True)
        self._remove_btn.set_disabled(False)

    def set_error(self, msg: str):
        """Tunnel failed."""
        self.set_stopped()
        self._dot.set_state(StatusDot.ERROR, pulsing=False)
        self._url_var.set(f"Error: {msg[:50]}")
        self._url_lbl.configure(fg=COLORS["red"])

    # ── Internal actions ──────────────────────────────────────────────────────

    def _on_toggle(self):
        if self._running:
            self._on_stop(self.port)
        else:
            self._on_start(self.port)

    def _copy_url(self):
        if self._url:
            self.clipboard_clear()
            self.clipboard_append(self._url)

    def _open_url(self):
        if self._url:
            webbrowser.open(self._url)


# ── Main application window ───────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("OpenTunnel — Cloudflare Quick Tunnel")
        self.configure(bg=COLORS["bg"])
        self.resizable(True, True)
        self.minsize(640, 460)

        # port -> TunnelSession
        self._sessions: Dict[int, TunnelSession] = {}
        # port -> TunnelRow widget
        self._rows:     Dict[int, TunnelRow]     = {}

        self._build_ui()
        self._check_cloudflared_status()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._center_window(720, 580)

    def _center_window(self, w: int, h: int):
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        # Header
        header = tk.Frame(self, bg=COLORS["surface"], pady=12)
        header.pack(fill="x")
        hf = tk.Frame(header, bg=COLORS["surface"])
        hf.pack()
        tk.Label(hf, text="O", font=("Segoe UI", 20, "bold"),
                 bg=COLORS["surface"], fg=COLORS["accent"]).pack(side="left")
        tk.Label(hf, text="penTunnel",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["surface"], fg=COLORS["text"]).pack(side="left")
        tk.Label(hf, text="  Multi-Tunnel  ·  powered by Cloudflare",
                 font=("Segoe UI", 9),
                 bg=COLORS["surface"], fg=COLORS["text_muted"]).pack(side="left", pady=(4,0))

        # Accent divider
        tk.Frame(self, bg=COLORS["accent"], height=2).pack(fill="x")

        content = tk.Frame(self, bg=COLORS["bg"])
        content.pack(fill="both", expand=True, padx=20, pady=16)

        # ── cloudflared status card ───────────────────────────────────────────
        cf_card = tk.Frame(content, bg=COLORS["surface"],
                           highlightbackground=COLORS["border"],
                           highlightthickness=1)
        cf_card.pack(fill="x", pady=(0, 12))

        cf_inner = tk.Frame(cf_card, bg=COLORS["surface"])
        cf_inner.pack(fill="x", padx=14, pady=10)

        self._cf_dot = StatusDot(cf_inner, size=12)
        self._cf_dot.pack(side="left", padx=(0, 8))

        self._cf_label = tk.Label(
            cf_inner, text="Checking cloudflared...",
            font=("Segoe UI", 9),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        )
        self._cf_label.pack(side="left", fill="x", expand=True)

        self._dl_progress = ttk.Progressbar(
            cf_card, mode="determinate",
            style="Accent.Horizontal.TProgressbar",
        )
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Accent.Horizontal.TProgressbar",
                        troughcolor=COLORS["surface2"],
                        background=COLORS["accent"],
                        bordercolor=COLORS["surface2"],
                        lightcolor=COLORS["accent"],
                        darkcolor=COLORS["accent"])

        # ── Add tunnel row ────────────────────────────────────────────────────
        add_card = tk.Frame(content, bg=COLORS["surface"],
                            highlightbackground=COLORS["border"],
                            highlightthickness=1)
        add_card.pack(fill="x", pady=(0, 12))

        add_inner = tk.Frame(add_card, bg=COLORS["surface"])
        add_inner.pack(fill="x", padx=14, pady=10)

        tk.Label(add_inner, text="Add tunnel on port:",
                 font=("Segoe UI", 9, "bold"),
                 bg=COLORS["surface"], fg=COLORS["text"]).pack(side="left", padx=(0, 8))

        self._port_var = tk.StringVar(value="8080")
        self._port_entry = tk.Entry(
            add_inner, textvariable=self._port_var,
            font=("Consolas", 12), width=7,
            bg=COLORS["surface2"], fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat", bd=0,
            highlightbackground=COLORS["border"],
            highlightthickness=2,
            highlightcolor=COLORS["accent"],
        )
        self._port_entry.pack(side="left", ipady=5, ipadx=4)
        self._port_entry.bind("<Return>", lambda e: self._add_tunnel())

        # Quick-pick port chips
        for p in [80, 3000, 5000, 8080, 8000]:
            lbl = tk.Label(
                add_inner, text=str(p),
                font=("Segoe UI", 8),
                bg=COLORS["surface2"], fg=COLORS["text_muted"],
                padx=6, pady=3, cursor="hand2",
            )
            lbl.pack(side="left", padx=(5, 0))
            lbl.bind("<Button-1>", lambda e, port=p: self._port_var.set(str(port)))
            lbl.bind("<Enter>",    lambda e, w=lbl: w.configure(fg=COLORS["accent"]))
            lbl.bind("<Leave>",    lambda e, w=lbl: w.configure(fg=COLORS["text_muted"]))

        self._add_btn = RoundedButton(
            add_inner, text="+ Add",
            command=self._add_tunnel,
            bg=COLORS["accent"], fg="#000",
            hover_bg=COLORS["accent2"],
            width=80, height=30, font_size=10,
        )
        self._add_btn.pack(side="right")

        # Start All / Stop All
        ctrl_row = tk.Frame(content, bg=COLORS["bg"])
        ctrl_row.pack(fill="x", pady=(0, 8))

        RoundedButton(
            ctrl_row, text="▶  Start All",
            command=self._start_all,
            bg=COLORS["green"], fg="#fff", hover_bg=COLORS["green2"],
            width=110, height=32, font_size=10,
        ).pack(side="left")

        RoundedButton(
            ctrl_row, text="■  Stop All",
            command=self._stop_all,
            bg=COLORS["red"], fg="#fff", hover_bg=COLORS["red2"],
            width=110, height=32, font_size=10,
        ).pack(side="left", padx=(8, 0))

        # ── Tunnel list ───────────────────────────────────────────────────────
        list_label = tk.Label(content, text="TUNNELS",
                              font=("Segoe UI", 8, "bold"),
                              bg=COLORS["bg"], fg=COLORS["text_muted"])
        list_label.pack(anchor="w", pady=(4, 4))

        list_outer = tk.Frame(content, bg=COLORS["border"], padx=1, pady=1)
        list_outer.pack(fill="both", expand=True)

        # Scrollable canvas for tunnel rows
        self._canvas = tk.Canvas(list_outer, bg=COLORS["log_bg"],
                                  highlightthickness=0)
        scrollbar = tk.Scrollbar(list_outer, orient="vertical",
                                 command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._list_frame = tk.Frame(self._canvas, bg=COLORS["log_bg"])
        self._list_window = self._canvas.create_window(
            (0, 0), window=self._list_frame, anchor="nw"
        )

        self._list_frame.bind("<Configure>", self._on_list_resize)
        self._canvas.bind("<Configure>",     self._on_canvas_resize)

        # Empty state label
        self._empty_label = tk.Label(
            self._list_frame,
            text="No tunnels added yet.\nEnter a port above and click  + Add",
            font=("Segoe UI", 10),
            bg=COLORS["log_bg"], fg=COLORS["text_muted"],
            justify="center",
        )
        self._empty_label.pack(pady=30)

    def _on_list_resize(self, _):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resize(self, event):
        self._canvas.itemconfig(self._list_window, width=event.width)

    # ── cloudflared status ────────────────────────────────────────────────────

    def _check_cloudflared_status(self):
        if is_cloudflared_installed():
            ver = get_version()
            self._set_cf_ok(f"cloudflared ready  |  {ver or ''}")
        else:
            self._cf_dot.set_state(StatusDot.BUSY, pulsing=True)
            self._cf_label.configure(
                fg=COLORS["accent"],
                text="cloudflared not found — will auto-download on first tunnel start",
            )

    def _set_cf_ok(self, msg: str):
        self._cf_dot.set_state(StatusDot.ACTIVE, pulsing=False)
        self._cf_label.configure(fg=COLORS["green"], text=msg)

    # ── Add / remove tunnel rows ──────────────────────────────────────────────

    def _add_tunnel(self):
        port_str = self._port_var.get().strip()
        try:
            port = int(port_str)
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Port",
                                 "Please enter a valid port between 1 and 65535.")
            return

        if port in self._rows:
            messagebox.showinfo("Already Added",
                                f"Port {port} is already in the list.")
            return

        # Hide empty label on first tunnel
        self._empty_label.pack_forget()

        row = TunnelRow(
            self._list_frame, port=port,
            on_start  = self._start_tunnel,
            on_stop   = self._stop_tunnel,
            on_remove = self._remove_tunnel,
        )
        row.pack(fill="x", padx=6, pady=(6, 0))
        self._rows[port] = row

        # Auto-start after adding
        self._start_tunnel(port)

    def _remove_tunnel(self, port: int):
        if port in self._sessions:
            self._sessions[port].stop()
            del self._sessions[port]
        if port in self._rows:
            self._rows[port].destroy()
            del self._rows[port]
        # Restore empty label if no rows left
        if not self._rows:
            self._empty_label.pack(pady=30)

    # ── Start / stop individual tunnel ────────────────────────────────────────

    def _start_tunnel(self, port: int):
        """Ensure cloudflared is available, then start the tunnel for port."""
        if not is_cloudflared_installed():
            self._auto_download_then(port)
            return
        self._launch(port)

    def _launch(self, port: int):
        row = self._rows.get(port)
        if not row:
            return
        row.set_starting()

        session = TunnelSession(
            port     = port,
            on_url   = lambda u: self.after(0, lambda: self._on_url(port, u)),
            on_log   = lambda m: None,   # log is per-tunnel; suppressed for brevity
            on_error = lambda e: self.after(0, lambda: self._on_error(port, e)),
            on_stop  = lambda:   self.after(0, lambda: self._on_stopped(port)),
        )
        self._sessions[port] = session
        session.start()

    def _stop_tunnel(self, port: int):
        session = self._sessions.get(port)
        if session:
            session.stop()
            # _on_stopped callback will update the row

    # ── Start All / Stop All ──────────────────────────────────────────────────

    def _start_all(self):
        for port, row in self._rows.items():
            if not row._running:
                self._start_tunnel(port)

    def _stop_all(self):
        for port in list(self._sessions.keys()):
            self._stop_tunnel(port)

    # ── Tunnel event callbacks ────────────────────────────────────────────────

    def _on_url(self, port: int, url: str):
        row = self._rows.get(port)
        if row:
            row.set_active(url)

    def _on_error(self, port: int, msg: str):
        row = self._rows.get(port)
        if row:
            row.set_error(msg)
        self._sessions.pop(port, None)

    def _on_stopped(self, port: int):
        row = self._rows.get(port)
        if row:
            row.set_stopped()
        self._sessions.pop(port, None)

    # ── Auto-download cloudflared ─────────────────────────────────────────────

    def _auto_download_then(self, port: int):
        """Download cloudflared in the background, then start the tunnel."""
        # Disable all Start buttons while downloading
        for row in self._rows.values():
            row._toggle_btn.set_disabled(True)

        self._dl_progress["value"] = 0
        self._dl_progress.pack(fill="x", padx=14, pady=(0, 6))
        self._cf_label.configure(
            fg=COLORS["accent"],
            text="Downloading cloudflared...",
        )
        self._cf_dot.set_state(StatusDot.BUSY, pulsing=True)

        def worker():
            try:
                def on_progress(done, total):
                    if total > 0:
                        pct = done / total * 100
                        self.after(0, lambda: self._dl_progress.configure(value=pct))

                download_cloudflared(progress_callback=on_progress)
                self.after(0, lambda: self._on_dl_done(port))
            except Exception as exc:
                self.after(0, lambda: self._on_dl_error(str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_dl_done(self, trigger_port: int):
        self._dl_progress.pack_forget()
        ver = get_version()
        self._set_cf_ok(f"cloudflared installed  |  {ver or ''}")
        # Re-enable all rows, then start the trigger port
        for row in self._rows.values():
            row._toggle_btn.set_disabled(False)
        self._launch(trigger_port)

    def _on_dl_error(self, msg: str):
        self._dl_progress.pack_forget()
        self._cf_dot.set_state(StatusDot.ERROR, pulsing=False)
        self._cf_label.configure(fg=COLORS["red"],
                                 text=f"Download failed: {msg}")
        for row in self._rows.values():
            row._toggle_btn.set_disabled(False)
        messagebox.showerror("Download Error", msg)

    # ── Window close ──────────────────────────────────────────────────────────

    def _on_close(self):
        active = [p for p, s in self._sessions.items() if s.is_running]
        if active:
            ports = ", ".join(str(p) for p in active)
            if not messagebox.askyesno(
                "Quit",
                f"Active tunnels on port(s): {ports}\nQuit anyway?",
            ):
                return
        for session in self._sessions.values():
            session.stop()
        self.destroy()


def run_gui():
    app = App()
    app.mainloop()
