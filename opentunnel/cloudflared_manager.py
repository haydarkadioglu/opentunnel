"""
cloudflared_manager.py
Download and manage the cloudflared binary automatically.
Supported platforms: Windows, macOS, Linux (x64 and ARM64)
"""

import os
import sys
import platform
import stat
import shutil
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, Callable

# ── Constants ─────────────────────────────────────────────────────────────────

CLOUDFLARE_RELEASE_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
)

# Maps (system, machine) -> download filename
BINARY_MAP = {
    ("Windows", "AMD64"):   "cloudflared-windows-amd64.exe",
    ("Windows", "x86_64"):  "cloudflared-windows-amd64.exe",
    ("Windows", "ARM64"):   "cloudflared-windows-arm64.exe",
    ("Darwin",  "x86_64"):  "cloudflared-darwin-amd64",
    ("Darwin",  "arm64"):   "cloudflared-darwin-arm64",
    ("Linux",   "x86_64"):  "cloudflared-linux-amd64",
    ("Linux",   "aarch64"): "cloudflared-linux-arm64",
    ("Linux",   "armv7l"):  "cloudflared-linux-arm",
    ("Linux",   "ARM64"):   "cloudflared-linux-arm64",
}

# ── Path helpers ──────────────────────────────────────────────────────────────

def get_app_dir() -> Path:
    """Return the directory where application data is stored."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    app_dir = base / "opentunnel"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_cloudflared_path() -> Path:
    """Return the expected path of the local cloudflared binary."""
    name = "cloudflared.exe" if sys.platform == "win32" else "cloudflared"
    return get_app_dir() / name


def detect_platform() -> tuple[str, str]:
    """Return the current platform system and machine architecture."""
    return platform.system(), platform.machine()


def get_download_filename() -> Optional[str]:
    """Return the correct cloudflared filename for this platform, or None if unsupported."""
    system, machine = detect_platform()
    return BINARY_MAP.get((system, machine))


# ── Detection ─────────────────────────────────────────────────────────────────

def is_cloudflared_installed() -> bool:
    """Return True if cloudflared is available locally or on PATH."""
    if get_cloudflared_path().exists():
        return True
    return shutil.which("cloudflared") is not None


def get_cloudflared_executable() -> str:
    """Return the path to the cloudflared executable to use.

    Raises:
        FileNotFoundError: if cloudflared is not found anywhere.
    """
    local = get_cloudflared_path()
    if local.exists():
        return str(local)
    found = shutil.which("cloudflared")
    if found:
        return found
    raise FileNotFoundError(
        "cloudflared not found. Please start the tunnel to trigger auto-download."
    )


def get_version() -> Optional[str]:
    """Return the installed cloudflared version string, or None on failure."""
    try:
        exe = get_cloudflared_executable()
        result = subprocess.run(
            [exe, "--version"],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout.strip() or result.stderr.strip()
    except Exception:
        return None


# ── Download ──────────────────────────────────────────────────────────────────

def download_cloudflared(
    progress_callback: Optional[Callable[[int, int], None]] = None,
    log_callback: Optional[Callable[[str], None]] = None,
) -> Path:
    """Download the cloudflared binary and save it to the app directory.

    Args:
        progress_callback: Called with (downloaded_bytes, total_bytes) during download.
        log_callback: Called with a log message string.

    Returns:
        The Path of the downloaded binary.

    Raises:
        RuntimeError: If the platform is not supported.
        urllib.error.URLError: If the download fails.
    """

    def log(msg: str):
        if log_callback:
            log_callback(msg)
        else:
            print(msg)

    filename = get_download_filename()
    if not filename:
        system, machine = detect_platform()
        raise RuntimeError(
            f"Unsupported platform: {system} {machine}\n"
            "Supported: Windows / macOS / Linux on x64 and ARM64"
        )

    url  = CLOUDFLARE_RELEASE_URL + filename
    dest = get_cloudflared_path()

    log(f"Platform : {platform.system()} {platform.machine()}")
    log(f"Downloading: {url}")

    def reporthook(block_num: int, block_size: int, total_size: int):
        downloaded = block_num * block_size
        if progress_callback:
            progress_callback(min(downloaded, total_size), total_size)

    tmp_path = dest.with_suffix(".tmp")
    try:
        urllib.request.urlretrieve(url, tmp_path, reporthook)

        # Grant execute permission on Unix systems
        if sys.platform != "win32":
            tmp_path.chmod(
                tmp_path.stat().st_mode
                | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            )

        # Atomic replace
        tmp_path.replace(dest)
        log(f"Installed : {dest}")
        return dest

    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
