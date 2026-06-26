"""
gui.py
OpenTunnel — Tkinter GUI (dark theme with glassmorphism-inspired style)
Single toggle button that switches between "Start Tunnel" and "Stop".
"""

import sys
import time
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional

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
    "accent":     "#F48120",     # Cloudflare orange
    "accent2":    "#FBAD41",
    "green":      "#2ECC71",
    "red":        "#E74C3C",
    "text":       "#E8EAF6",
    "text_muted": "#7B83A8",
    "border":     "#2A2E45",
    "log_bg":     "#0A0C17",
}


# ── Custom widget classes ─────────────────────────────────────────────────────

class RoundedButton(tk.Canvas):
    """A rounded-corner canvas button with hover animation."""

    def __init__(self, parent, text, command=None,
                 bg=COLORS["accent"], fg="#000000",
                 hover_bg=COLORS["accent2"],
                 radius=12, font_size=11, **kwargs):
        super().__init__(
            parent,
            highlightthickness=0,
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
        w = max(self.winfo_width(),  100)
        h = max(self.winfo_height(), 36)
        r = self._radius
        self.create_arc(0,     0,     2*r,   2*r,   start=90,  extent=90,  fill=fill, outline=fill)
        self.create_arc(w-2*r, 0,     w,     2*r,   start=0,   extent=90,  fill=fill, outline=fill)
        self.create_arc(0,     h-2*r, 2*r,   h,     start=180, extent=90,  fill=fill, outline=fill)
        self.create_arc(w-2*r, h-2*r, w,     h,     start=270, extent=90,  fill=fill, outline=fill)
        self.create_rectangle(r, 0,   w-r,   h,     fill=fill, outline=fill)
        self.create_rectangle(0, r,   w,     h-r,   fill=fill, outline=fill)
        color = COLORS["text_muted"] if self._disabled else self._fg
        self.create_text(w//2, h//2, text=self._text,
                         fill=color, font=self._font, anchor="center")

    def _redraw(self):
        self._draw(self._bg)

    def _on_enter(self, _):
        if not self._disabled:
            self._draw(self._hover_bg)

    def _on_leave(self, _):
        if not self._disabled:
            self._draw(self._bg)

    def set_disabled(self, val: bool):
        self._disabled = val
        self._draw(self._bg)

    def _on_click(self, _):
        if self._command and not self._disabled:
            self._command()


class StatusDot(tk.Canvas):
    """Small animated status indicator dot."""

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
        self._size    = size
        self._color   = COLORS["text_muted"]
        self._oval    = None
        self._anim_id = None
        self._draw()

    def _draw(self):
        self.delete("all")
        s = self._size
        self._oval = self.create_oval(2, 2, s-2, s-2, fill=self._color, outline="")

    def set_color(self, color: str, pulsing: bool = False):
        self._color = color
        self._draw()
        if self._anim_id:
            self.after_cancel(self._anim_id)
            self._anim_id = None
        if pulsing:
            self._pulse()

    def _pulse(self):
        self._anim_id = self.after(700, self._pulse_step)

    def _pulse_step(self):
        try:
            self.itemconfig(self._oval, fill=self._color)
        except tk.TclError:
            return
        self._anim_id = self.after(700, self._pulse)


# ── Main application window ───────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("OpenTunnel — Cloudflare Quick Tunnel")
        self.configure(bg=COLORS["bg"])
        self.resizable(True, True)
        self.minsize(600, 540)

        self._session: Optional[TunnelSession] = None
        self._public_url: Optional[str] = None
        self._tunnel_running = False     # tracks toggle button state

        self._build_ui()
        self._check_cloudflared_status()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._center_window(660, 620)

    # ── Window helpers ────────────────────────────────────────────────────────

    def _center_window(self, w: int, h: int):
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        # Header bar
        header = tk.Frame(self, bg=COLORS["surface"], pady=14)
        header.pack(fill="x")

        title_f = tk.Frame(header, bg=COLORS["surface"])
        title_f.pack()

        tk.Label(title_f, text="O", font=("Segoe UI", 22, "bold"),
                 bg=COLORS["surface"], fg=COLORS["accent"]).pack(side="left", padx=(0, 4))
        tk.Label(title_f, text="penTunnel",
                 font=("Segoe UI", 18, "bold"),
                 bg=COLORS["surface"], fg=COLORS["text"]).pack(side="left")
        tk.Label(title_f, text="powered by Cloudflare",
                 font=("Segoe UI", 10),
                 bg=COLORS["surface"], fg=COLORS["text_muted"]).pack(
                     side="left", padx=(8, 0), pady=(6, 0))

        # Accent divider line
        tk.Frame(self, bg=COLORS["accent"], height=2).pack(fill="x")

        # Main content area
        content = tk.Frame(self, bg=COLORS["bg"])
        content.pack(fill="both", expand=True, padx=24, pady=20)

        # ── cloudflared status card ───────────────────────────────────────────
        self._cf_card = self._make_card(content)
        self._cf_card.pack(fill="x", pady=(0, 14))

        cf_row = tk.Frame(self._cf_card, bg=COLORS["surface"])
        cf_row.pack(fill="x", padx=16, pady=12)

        self._status_dot = StatusDot(cf_row, size=14)
        self._status_dot.pack(side="left", padx=(0, 8), pady=2)

        self._cf_label = tk.Label(
            cf_row, text="Checking cloudflared status...",
            font=("Segoe UI", 10),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        )
        self._cf_label.pack(side="left", fill="x", expand=True)

        # Hidden placeholder — keeps _set_cf_status pack_forget() from erroring
        self._dl_btn = tk.Frame(cf_row, bg=COLORS["surface"], width=0, height=0)
        self._dl_btn.pack_forget()

        # Download progress bar (hidden until a download starts)
        self._progress = ttk.Progressbar(
            self._cf_card, mode="determinate",
            style="Accent.Horizontal.TProgressbar",
        )
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor=COLORS["surface2"],
            background=COLORS["accent"],
            bordercolor=COLORS["surface2"],
            lightcolor=COLORS["accent"],
            darkcolor=COLORS["accent"],
        )

        # ── Port input card ───────────────────────────────────────────────────
        port_card = self._make_card(content)
        port_card.pack(fill="x", pady=(0, 14))

        port_inner = tk.Frame(port_card, bg=COLORS["surface"])
        port_inner.pack(fill="x", padx=16, pady=14)

        tk.Label(port_inner, text="Local Port",
                 font=("Segoe UI", 10, "bold"),
                 bg=COLORS["surface"], fg=COLORS["text"]).pack(anchor="w")
        tk.Label(port_inner, text="Tunnel will expose http://localhost:<PORT>",
                 font=("Segoe UI", 9),
                 bg=COLORS["surface"], fg=COLORS["text_muted"]).pack(
                     anchor="w", pady=(2, 8))

        port_row = tk.Frame(port_inner, bg=COLORS["surface"])
        port_row.pack(fill="x")

        self._port_var = tk.StringVar(value="8080")
        self._port_entry = tk.Entry(
            port_row, textvariable=self._port_var,
            font=("Consolas", 14), width=8,
            bg=COLORS["surface2"], fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat", bd=0,
            highlightbackground=COLORS["border"],
            highlightthickness=2,
            highlightcolor=COLORS["accent"],
        )
        self._port_entry.pack(side="left", ipady=6, ipadx=4)

        # Quick-pick port labels
        for p in [80, 3000, 5000, 8080, 8000]:
            btn = tk.Label(
                port_row, text=str(p),
                font=("Segoe UI", 9),
                bg=COLORS["surface2"], fg=COLORS["text_muted"],
                padx=8, pady=4, cursor="hand2",
            )
            btn.pack(side="left", padx=(6, 0))
            btn.bind("<Button-1>", lambda e, port=p: self._port_var.set(str(port)))
            btn.bind("<Enter>",    lambda e, w=btn: w.configure(fg=COLORS["accent"]))
            btn.bind("<Leave>",    lambda e, w=btn: w.configure(fg=COLORS["text_muted"]))

        # ── Single toggle button (Start Tunnel ↔ Stop) ────────────────────────
        action_row = tk.Frame(content, bg=COLORS["bg"])
        action_row.pack(fill="x", pady=(0, 14))

        self._toggle_btn = RoundedButton(
            action_row, text="Start Tunnel",
            command=self._on_toggle,
            bg=COLORS["green"], fg="#fff",
            hover_bg="#27AE60",
            width=170, height=40, font_size=11,
        )
        self._toggle_btn.pack(side="left")

        # ── Public URL card ───────────────────────────────────────────────────
        url_card = self._make_card(content)
        url_card.pack(fill="x", pady=(0, 14))

        url_inner = tk.Frame(url_card, bg=COLORS["surface"])
        url_inner.pack(fill="x", padx=16, pady=12)

        self._url_label = tk.Label(
            url_inner, text="Waiting for public URL...",
            font=("Consolas", 11),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
            wraplength=500, anchor="w",
        )
        self._url_label.pack(side="left", fill="x", expand=True)

        self._copy_btn = RoundedButton(
            url_inner, text="Copy",
            command=self._copy_url,
            bg=COLORS["surface2"], fg=COLORS["text"],
            hover_bg=COLORS["border"],
            width=80, height=30, font_size=9,
        )
        self._copy_btn.pack(side="right", padx=(8, 0))
        self._copy_btn.set_disabled(True)

        self._open_btn = RoundedButton(
            url_inner, text="Open",
            command=self._open_url,
            bg=COLORS["accent"], fg="#000",
            hover_bg=COLORS["accent2"],
            width=70, height=30, font_size=9,
        )
        self._open_btn.pack(side="right", padx=(0, 4))
        self._open_btn.set_disabled(True)

        # ── Log area ──────────────────────────────────────────────────────────
        tk.Label(content, text="LOG",
                 font=("Segoe UI", 8, "bold"),
                 bg=COLORS["bg"], fg=COLORS["text_muted"]).pack(anchor="w")

        log_frame = tk.Frame(content, bg=COLORS["border"], padx=1, pady=1)
        log_frame.pack(fill="both", expand=True)

        self._log_text = tk.Text(
            log_frame,
            font=("Consolas", 9),
            bg=COLORS["log_bg"], fg=COLORS["text_muted"],
            insertbackground=COLORS["accent"],
            relief="flat", bd=0,
            wrap="word", state="disabled",
        )
        scrollbar = tk.Scrollbar(log_frame, command=self._log_text.yview,
                                 bg=COLORS["surface"])
        self._log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._log_text.pack(fill="both", expand=True, padx=8, pady=6)

        # Log color tags
        self._log_text.tag_config("url",   foreground=COLORS["green"])
        self._log_text.tag_config("error", foreground=COLORS["red"])
        self._log_text.tag_config("info",  foreground=COLORS["accent"])
        self._log_text.tag_config("dim",   foreground=COLORS["text_muted"])

    # ── Card factory ──────────────────────────────────────────────────────────

    def _make_card(self, parent) -> tk.Frame:
        return tk.Frame(
            parent, bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )

    # ── cloudflared status ────────────────────────────────────────────────────

    def _check_cloudflared_status(self):
        if is_cloudflared_installed():
            ver = get_version()
            self._set_cf_status(True, f"cloudflared ready  |  {ver or ''}")
        else:
            self._set_cf_status(
                False,
                "cloudflared not found — will auto-download when you start the tunnel",
            )

    def _set_cf_status(self, ok: bool, msg: str):
        color = COLORS["green"] if ok else COLORS["accent"]
        self._status_dot.set_color(color, pulsing=not ok)
        self._cf_label.configure(fg=color, text=msg)
        self._dl_btn.pack_forget()
        self._toggle_btn.set_disabled(False)

    # ── Auto-download then start ──────────────────────────────────────────────

    def _auto_download_then_start(self, port: int):
        """Download cloudflared in the background, then launch the tunnel."""
        self._toggle_btn.set_disabled(True)
        self._progress["value"] = 0
        self._progress.pack(fill="x", padx=16, pady=(0, 8))
        self._url_label.configure(text="Downloading cloudflared...", fg=COLORS["accent"])
        self._log("Downloading cloudflared...", "info")

        def worker():
            try:
                def on_progress(done, total):
                    if total > 0:
                        pct = done / total * 100
                        self.after(0, lambda: self._progress.configure(value=pct))

                download_cloudflared(
                    progress_callback=on_progress,
                    log_callback=lambda m: self.after(0, lambda: self._log(m)),
                )
                self.after(0, lambda: self._on_download_done(port))
            except Exception as exc:
                self.after(0, lambda: self._on_download_error(str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_done(self, port: int):
        self._progress.pack_forget()
        ver = get_version()
        self._set_cf_status(True, f"cloudflared installed  |  {ver or ''}")
        self._toggle_btn.set_disabled(False)
        self._log("cloudflared ready — starting tunnel...", "info")
        self._url_label.configure(text="Starting tunnel...", fg=COLORS["text_muted"])
        self._launch_session(port)

    def _on_download_error(self, msg: str):
        self._progress.pack_forget()
        self._log(f"Download failed: {msg}", "error")
        messagebox.showerror("Download Error", msg)
        self._reset_ui()

    # ── Toggle handler ────────────────────────────────────────────────────────

    def _on_toggle(self):
        """Dispatch to start or stop depending on current tunnel state."""
        if self._tunnel_running:
            self._do_stop()
        else:
            self._do_start()

    # ── Tunnel start ──────────────────────────────────────────────────────────

    def _do_start(self):
        port_str = self._port_var.get().strip()
        try:
            port = int(port_str)
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Port",
                                 "Please enter a valid port between 1 and 65535.")
            return

        self._port_entry.configure(state="disabled")
        self._set_toggle_state(running=True)

        # If cloudflared is missing, download it first then start
        if not is_cloudflared_installed():
            self._log("cloudflared not found — auto-downloading...", "info")
            self._auto_download_then_start(port)
            return

        self._url_label.configure(text="Starting tunnel...", fg=COLORS["text_muted"])
        self._log(f"Starting tunnel -> localhost:{port}", "info")
        self._launch_session(port)

    def _launch_session(self, port: int):
        """Create and start the TunnelSession (called once cloudflared is ready)."""
        self._session = TunnelSession(
            port     = port,
            on_url   = lambda u: self.after(0, lambda: self._on_url(u)),
            on_log   = lambda m: self.after(0, lambda: self._log(m)),
            on_error = lambda e: self.after(0, lambda: self._on_tunnel_error(e)),
            on_stop  = lambda:   self.after(0, self._on_tunnel_stopped),
        )
        self._session.start()

    # ── Toggle state switch ───────────────────────────────────────────────────

    def _set_toggle_state(self, running: bool):
        """Switch the button label and color between Start and Stop."""
        self._tunnel_running = running
        if running:
            self._toggle_btn._text     = "Stop"
            self._toggle_btn._bg       = COLORS["red"]
            self._toggle_btn._hover_bg = "#C0392B"
            self._toggle_btn._fg       = "#fff"
        else:
            self._toggle_btn._text     = "Start Tunnel"
            self._toggle_btn._bg       = COLORS["green"]
            self._toggle_btn._hover_bg = "#27AE60"
            self._toggle_btn._fg       = "#fff"
        self._toggle_btn.set_disabled(False)  # triggers a redraw

    # ── Tunnel events ─────────────────────────────────────────────────────────

    def _on_url(self, url: str):
        self._public_url = url
        self._url_label.configure(text=url, fg=COLORS["green"])
        self._copy_btn.set_disabled(False)
        self._open_btn.set_disabled(False)
        self._status_dot.set_color(COLORS["green"], pulsing=True)
        self._log(f"Public URL: {url}", "url")

    def _on_tunnel_error(self, msg: str):
        self._log(f"Tunnel error: {msg}", "error")
        self._reset_ui()
        messagebox.showerror("Tunnel Error", msg)

    def _on_tunnel_stopped(self):
        self._reset_ui()
        self._log("Tunnel stopped.", "dim")

    # ── Tunnel stop ───────────────────────────────────────────────────────────

    def _do_stop(self):
        if self._session:
            self._session.stop()
            self._session = None

    # ── UI reset ──────────────────────────────────────────────────────────────

    def _reset_ui(self):
        self._set_toggle_state(running=False)
        self._port_entry.configure(state="normal")
        self._url_label.configure(text="Waiting for public URL...",
                                  fg=COLORS["text_muted"])
        self._copy_btn.set_disabled(True)
        self._open_btn.set_disabled(True)
        self._public_url = None
        if is_cloudflared_installed():
            self._status_dot.set_color(COLORS["green"], pulsing=False)

    # ── Clipboard / browser helpers ───────────────────────────────────────────

    def _copy_url(self):
        if self._public_url:
            self.clipboard_clear()
            self.clipboard_append(self._public_url)
            self._log("URL copied to clipboard.", "info")

    def _open_url(self):
        if self._public_url:
            webbrowser.open(self._public_url)

    # ── Log helper ────────────────────────────────────────────────────────────

    def _log(self, msg: str, tag: str = ""):
        self._log_text.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self._log_text.insert("end", f"[{timestamp}] {msg}\n", tag or "dim")
        self._log_text.see("end")
        self._log_text.configure(state="disabled")

    # ── Window close ──────────────────────────────────────────────────────────

    def _on_close(self):
        if self._session and self._session.is_running:
            if messagebox.askyesno("Quit", "An active tunnel is running. Quit anyway?"):
                self._session.stop()
                self.destroy()
        else:
            self.destroy()


def run_gui():
    app = App()
    app.mainloop()
