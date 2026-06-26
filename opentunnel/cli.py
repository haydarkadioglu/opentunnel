"""
cli.py
OpenTunnel — Command-line interface
"""
import io
# Ensure UTF-8 output on Windows terminals
import sys as _sys
if _sys.platform == "win32" and hasattr(_sys.stdout, "buffer"):
    _sys.stdout = io.TextIOWrapper(_sys.stdout.buffer, encoding="utf-8", errors="replace")
    _sys.stderr = io.TextIOWrapper(_sys.stderr.buffer, encoding="utf-8", errors="replace")

import sys
import signal
import argparse
import threading
import time
from typing import Optional

from opentunnel.cloudflared_manager import (
    is_cloudflared_installed,
    download_cloudflared,
    get_version,
)
from opentunnel.tunnel import TunnelSession


# ── ANSI color codes ──────────────────────────────────────────────────────────

class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    WHITE  = "\033[97m"
    ORANGE = "\033[38;5;208m"
    DIM    = "\033[2m"


def _color_support() -> bool:
    """Detect whether the terminal supports ANSI color codes."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleMode(
                ctypes.windll.kernel32.GetStdHandle(-11), 7
            )
            return True
        except Exception:
            return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


_USE_COLOR = _color_support()


def c(text: str, *codes: str) -> str:
    """Wrap text with ANSI codes (no-op if color is not supported)."""
    if not _USE_COLOR:
        return text
    return "".join(codes) + text + C.RESET


# ── Output helpers ────────────────────────────────────────────────────────────

def banner():
    lines = [
        "+-------------------------------------------+",
        "|        [*]  OpenTunnel  v1.0              |",
        "|    Cloudflare Quick Tunnel Manager        |",
        "+-------------------------------------------+",
    ]
    print(c("\n" + "\n".join(lines) + "\n", C.ORANGE, C.BOLD))


def print_info(msg: str):
    print(c("  [INFO] ", C.CYAN) + msg)


def print_ok(msg: str):
    print(c("  [ OK ] ", C.GREEN) + msg)


def print_err(msg: str):
    print(c("  [ERR]  ", C.RED) + msg, file=sys.stderr)


def print_log(msg: str):
    ts = time.strftime("%H:%M:%S")
    print(c(f"  [{ts}] ", C.DIM) + msg)


# ── Shared download helper ────────────────────────────────────────────────────

def _ensure_cloudflared() -> bool:
    """Download cloudflared if it is not already installed.

    Returns:
        True if cloudflared is ready to use, False on failure.
    """
    if is_cloudflared_installed():
        return True

    print_info("cloudflared not found — downloading automatically...")
    bar_len = 40

    def on_progress(done: int, total: int):
        if total <= 0:
            return
        frac     = done / total
        filled   = int(bar_len * frac)
        bar      = "=" * filled + "-" * (bar_len - filled)
        mb_done  = done  / 1_048_576
        mb_total = total / 1_048_576
        print(
            f"\r  [{bar}] {frac*100:5.1f}%  {mb_done:.1f}/{mb_total:.1f} MB",
            end="", flush=True,
        )

    try:
        download_cloudflared(
            progress_callback=on_progress,
            log_callback=lambda m: None,   # silent during auto-download
        )
        print()  # newline after progress bar
        ver = get_version()
        print_ok(f"cloudflared downloaded: {ver or 'OK'}")
        return True
    except Exception as exc:
        print()
        print_err(f"Download failed: {exc}")
        return False


# ── Sub-commands ──────────────────────────────────────────────────────────────

def cmd_download(args) -> int:
    """Explicitly download the cloudflared binary."""
    if is_cloudflared_installed() and not args.force:
        ver = get_version()
        print_ok(f"cloudflared is already installed: {ver}")
        return 0

    print_info("Downloading cloudflared...")
    bar_len = 40

    def on_progress(done: int, total: int):
        if total <= 0:
            return
        frac     = done / total
        filled   = int(bar_len * frac)
        bar      = "=" * filled + "-" * (bar_len - filled)
        mb_done  = done  / 1_048_576
        mb_total = total / 1_048_576
        print(
            f"\r  [{bar}] {frac*100:5.1f}%  {mb_done:.1f}/{mb_total:.1f} MB",
            end="", flush=True,
        )

    try:
        download_cloudflared(
            progress_callback=on_progress,
            log_callback=print_log,
        )
        print()
        ver = get_version()
        print_ok(f"Installed: {ver or 'OK'}")
        return 0
    except Exception as exc:
        print()
        print_err(str(exc))
        return 1


def cmd_start(args) -> int:
    """Start one or more tunnels. Auto-downloads cloudflared if not installed."""
    if not _ensure_cloudflared():
        return 1

    ports: list[int] = args.ports

    # Validate all ports first
    for p in ports:
        if not (1 <= p <= 65535):
            print_err(f"Invalid port: {p} (must be 1-65535)")
            return 1

    if len(ports) == 1:
        return _run_single(ports[0], args)
    else:
        return _run_multi(ports, args)


def _run_single(port: int, args) -> int:
    """Run a single tunnel session (original behaviour)."""
    print_info(f"Starting tunnel -> http://localhost:{port}")
    print(c("  Press Ctrl+C to stop\n", C.DIM))

    url_ready  = threading.Event()
    stop_event = threading.Event()
    found_url: list[Optional[str]] = [None]

    def on_url(u: str):
        found_url[0] = u
        url_ready.set()
        print()
        print_ok(f"Public URL: {c(u, C.CYAN, C.BOLD)}")
        if args.open:
            import webbrowser
            webbrowser.open(u)

    def on_log(msg: str):
        if args.verbose:
            print_log(msg)

    def on_error(msg: str):
        print_err(msg)
        stop_event.set()
        url_ready.set()

    def on_stop():
        stop_event.set()
        url_ready.set()

    session = TunnelSession(
        port=port,
        on_url=on_url, on_log=on_log,
        on_error=on_error, on_stop=on_stop,
    )
    session.start()

    def _sig_handler(sig, frame):
        print()
        print_info("Stopping...")
        session.stop()

    signal.signal(signal.SIGINT, _sig_handler)
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, _sig_handler)

    spinner = ["-", "\\", "|", "/"]
    i = 0
    while not url_ready.is_set():
        print(f"\r  {c(spinner[i % len(spinner)], C.ORANGE)} Setting up tunnel...",
              end="", flush=True)
        i += 1
        url_ready.wait(timeout=0.12)

    if found_url[0] is None and stop_event.is_set():
        print_err("Failed to start tunnel.")
        return 1

    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=1)
    except KeyboardInterrupt:
        session.stop()

    print_info("Tunnel stopped.")
    return 0


def _run_multi(ports: list[int], args) -> int:
    """Run multiple tunnel sessions in parallel."""
    import threading
    print_info(f"Starting {len(ports)} tunnels: {', '.join(str(p) for p in ports)}")
    print(c("  Press Ctrl+C to stop all\n", C.DIM))

    # Shared state per port
    lock       = threading.Lock()
    stop_all   = threading.Event()
    sessions:  dict[int, TunnelSession] = {}
    url_counts = {"ready": 0, "total": len(ports)}
    all_ready  = threading.Event()

    def on_url(port: int, u: str):
        with lock:
            print()
            print_ok(f":{port}  {c(u, C.CYAN, C.BOLD)}")
            url_counts["ready"] += 1
            if url_counts["ready"] >= url_counts["total"]:
                all_ready.set()
            if args.open:
                import webbrowser
                webbrowser.open(u)

    def on_error(port: int, msg: str):
        with lock:
            print()
            print_err(f":{port}  {msg}")
            url_counts["ready"] += 1
            if url_counts["ready"] >= url_counts["total"]:
                all_ready.set()

    def on_stop(port: int):
        with lock:
            sessions.pop(port, None)
            if not sessions:
                stop_all.set()

    for p in ports:
        s = TunnelSession(
            port=p,
            on_url   = lambda u, port=p: on_url(port, u),
            on_log   = lambda m, port=p: print_log(f":{port} {m}") if args.verbose else None,
            on_error = lambda e, port=p: on_error(port, e),
            on_stop  = lambda port=p:   on_stop(port),
        )
        sessions[p] = s
        s.start()

    def _sig_handler(sig, frame):
        print()
        print_info("Stopping all tunnels...")
        for s in list(sessions.values()):
            s.stop()

    signal.signal(signal.SIGINT, _sig_handler)
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, _sig_handler)

    # Spinner until all URLs are ready
    spinner = ["-", "\\", "|", "/"]
    i = 0
    while not all_ready.is_set():
        ready = url_counts["ready"]
        total = url_counts["total"]
        print(f"\r  {c(spinner[i % len(spinner)], C.ORANGE)}"
              f" Waiting for tunnels ({ready}/{total} ready)...",
              end="", flush=True)
        i += 1
        all_ready.wait(timeout=0.12)

    print()
    print_ok(f"All {len(ports)} tunnels active. Ctrl+C to stop.")

    try:
        while not stop_all.is_set():
            stop_all.wait(timeout=1)
    except KeyboardInterrupt:
        for s in list(sessions.values()):
            s.stop()

    print_info("All tunnels stopped.")
    return 0


def cmd_status(_args) -> int:
    """Show the cloudflared installation status."""
    if is_cloudflared_installed():
        ver = get_version()
        print_ok(f"cloudflared is ready: {ver}")
        return 0
    else:
        print_err("cloudflared is not installed.")
        return 1


# ── Entry point ───────────────────────────────────────────────────────────────

def run_cli():
    banner()

    parser = argparse.ArgumentParser(
        prog="opentunnel",
        description="Cloudflare Quick Tunnel manager",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # download
    p_dl = sub.add_parser("download", help="Download the cloudflared binary")
    p_dl.add_argument("--force", "-f", action="store_true",
                      help="Re-download even if already installed")
    p_dl.set_defaults(func=cmd_download)

    # start (one or more ports)
    p_start = sub.add_parser("start", help="Start tunnel(s) on the given port(s)")
    p_start.add_argument("ports", type=int, nargs="+",
                         help="One or more local ports to expose (e.g. 8080 3000 5000)")
    p_start.add_argument("--open", "-o", action="store_true",
                         help="Open public URL(s) in the browser once ready")
    p_start.add_argument("--verbose", "-v", action="store_true",
                         help="Show all cloudflared output")
    p_start.set_defaults(func=cmd_start)

    # status
    p_st = sub.add_parser("status", help="Show cloudflared installation status")
    p_st.set_defaults(func=cmd_status)

    args = parser.parse_args()
    sys.exit(args.func(args))
