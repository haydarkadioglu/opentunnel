# 🌐 OpenTunnel

> A lightweight Python app that automatically downloads and manages Cloudflare Quick Tunnels.
> **Zero external dependencies** — uses only the Python standard library.

---

## ✨ Features

| Feature | Status |
|---------|--------|
| Auto-download `cloudflared` | ✅ |
| GUI (Tkinter, dark theme) | ✅ |
| CLI (colored output, spinner, progress bar) | ✅ |
| Windows / macOS / Linux | ✅ |
| x64 + ARM64 support | ✅ |
| Zero external dependencies | ✅ |
| One-click URL copy | ✅ |
| Auto-download on tunnel start | ✅ |

---

## 🚀 Quick Start

### GUI

```bash
python main.py
# or explicitly
python main.py gui
```

### CLI

```bash
# Check installation status
python main.py status

# Download cloudflared (if not already installed)
python main.py download

# Start a tunnel on port 8080
python main.py start 8080

# Start and open the URL in the browser automatically
python main.py start 8080 --open

# Start with verbose cloudflared output
python main.py start 8080 --verbose

# Force re-download even if already installed
python main.py download --force
```

> **Note:** Running `start` without `download` is perfectly fine —
> OpenTunnel will auto-download cloudflared the first time it is needed.

---

## 📦 Optional Installation

Install as a package so you can run it from anywhere:

```bash
pip install -e .
opentunnel gui
opentunnel start 8080
```

---

## 🗂 Project Structure

```
opentunnel/
├── main.py                        ← Entry point (selects GUI or CLI)
├── pyproject.toml
├── README.md
└── opentunnel/
    ├── __init__.py
    ├── cloudflared_manager.py     ← Download & installation logic
    ├── tunnel.py                  ← TunnelSession (subprocess wrapper)
    ├── gui.py                     ← Tkinter GUI (dark theme)
    └── cli.py                     ← Argparse CLI
```

---

## 🖥 Supported Platforms

| OS | Architecture |
|----|-------------|
| Windows 10 / 11 | x64, ARM64 |
| macOS 12+ | Intel (x64), Apple Silicon (ARM64) |
| Linux | x64, ARM64, ARMv7 |

---

## 🔒 Security

- The binary is downloaded directly from the official
  [Cloudflare GitHub release](https://github.com/cloudflare/cloudflared/releases/latest).
- It is saved to the local app data directory — no system directories are modified.
- Tunnels run as anonymous **Quick Tunnels**; no Cloudflare account is required.


