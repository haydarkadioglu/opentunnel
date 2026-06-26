"""
tunnel.py
Start a Cloudflare Quick Tunnel and capture the public URL from its output.
"""

import subprocess
import threading
import re
import sys
import signal
from typing import Optional, Callable

from opentunnel.cloudflared_manager import get_cloudflared_executable

# Regex to capture the trycloudflare.com URL from cloudflared output
_URL_PATTERN = re.compile(r"https://[a-zA-Z0-9\-]+\.trycloudflare\.com")


class TunnelSession:
    """Represents a single Cloudflare Quick Tunnel session."""

    def __init__(
        self,
        port: int,
        on_url: Optional[Callable[[str], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        on_stop: Optional[Callable[[], None]] = None,
    ):
        self.port     = port
        self.on_url   = on_url
        self.on_log   = on_log
        self.on_error = on_error
        self.on_stop  = on_stop

        self._process: Optional[subprocess.Popen] = None
        self._public_url: Optional[str] = None
        self._running = False
        self._reader_thread: Optional[threading.Thread] = None

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def public_url(self) -> Optional[str]:
        """The public tunnel URL once the tunnel is active, or None."""
        return self._public_url

    @property
    def is_running(self) -> bool:
        """True if the tunnel process is currently running."""
        return self._running and (
            self._process is not None and self._process.poll() is None
        )

    # ── Start / Stop ──────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the tunnel subprocess in the background."""
        if self._running:
            return

        exe = get_cloudflared_executable()
        cmd = [
            exe, "tunnel", "--no-autoupdate",
            "--url", f"http://localhost:{self.port}",
        ]
        self._log(f"Command: {' '.join(cmd)}")

        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,   # merge stderr into stdout
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
            )
        except FileNotFoundError as exc:
            self._emit_error(f"cloudflared not found: {exc}")
            return
        except OSError as exc:
            self._emit_error(f"Failed to start process: {exc}")
            return

        self._running = True
        self._reader_thread = threading.Thread(
            target=self._read_output, daemon=True
        )
        self._reader_thread.start()

    def stop(self) -> None:
        """Stop the tunnel process gracefully."""
        self._running = False
        if self._process and self._process.poll() is None:
            try:
                if sys.platform == "win32":
                    self._process.terminate()
                else:
                    self._process.send_signal(signal.SIGTERM)
                try:
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()
            except Exception as exc:
                self._log(f"Stop error: {exc}")
        self._public_url = None
        if self.on_stop:
            self.on_stop()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _read_output(self) -> None:
        """Read subprocess output line by line and capture the public URL."""
        assert self._process and self._process.stdout
        try:
            for line in self._process.stdout:
                line = line.rstrip()
                if not line:
                    continue
                self._log(line)
                # Capture the public URL on first match
                if self._public_url is None:
                    match = _URL_PATTERN.search(line)
                    if match:
                        self._public_url = match.group()
                        self._log(f"Public URL ready: {self._public_url}")
                        if self.on_url:
                            self.on_url(self._public_url)
        except ValueError:
            pass  # Closed pipe — expected on shutdown
        finally:
            if self._running:
                # Process exited unexpectedly
                rc = self._process.wait() if self._process else -1
                self._log(f"Process exit code: {rc}")
                if rc not in (0, -15):  # -15 = SIGTERM (normal shutdown)
                    self._emit_error(
                        f"cloudflared exited unexpectedly (code: {rc})"
                    )
            self._running = False
            if self.on_stop:
                self.on_stop()

    def _log(self, msg: str) -> None:
        if self.on_log:
            self.on_log(msg)

    def _emit_error(self, msg: str) -> None:
        if self.on_error:
            self.on_error(msg)
        else:
            print(f"[ERROR] {msg}", file=sys.stderr)
