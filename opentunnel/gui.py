"""
gui.py
OpenTunnel — pywebview GUI with multi-tunnel support.
Each port runs as an independent Cloudflare Quick Tunnel managed via an HTML interface.
"""

import sys
import threading
import webbrowser
from typing import Dict
import webview

from opentunnel.cloudflared_manager import (
    is_cloudflared_installed,
    download_cloudflared,
    get_version,
)
from opentunnel.tunnel import TunnelSession


# ── HTML Template ─────────────────────────────────────────────────────────────

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OpenTunnel</title>
    <style>
        :root {
            --bg: #0C0D14;
            --surface: #141722;
            --surface-card: #1B1F2F;
            --border: #2D334A;
            --accent: #F48120;
            --accent-hover: #FBAD41;
            --green: #2ECC71;
            --green-hover: #27AE60;
            --red: #E74C3C;
            --red-hover: #C0392B;
            --text: #C5C9DB;
            --text-white: #FFFFFF;
            --text-muted: #6B7293;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            user-select: none;
            scrollbar-width: thin;
            scrollbar-color: var(--border) transparent;
        }

        /* Custom Scrollbar */
        ::-webkit-scrollbar {
            width: 6px;
            height: 6px;
        }
        ::-webkit-scrollbar-track {
            background: transparent;
        }
        ::-webkit-scrollbar-thumb {
            background: var(--border);
            border-radius: 3px;
        }
        ::-webkit-scrollbar-thumb:hover {
            background: var(--text-muted);
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background-color: var(--bg);
            color: var(--text);
            padding: 20px;
            display: flex;
            flex-direction: column;
            height: 100vh;
            overflow: hidden;
        }

        /* Header */
        header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 2px solid var(--accent);
            flex-shrink: 0;
        }

        .logo-container {
            display: flex;
            align-items: center;
            gap: 2px;
        }

        .logo-bold {
            color: var(--accent);
            font-size: 24px;
            font-weight: 800;
        }

        .logo-light {
            color: var(--text-white);
            font-size: 24px;
            font-weight: 600;
        }

        .subtitle {
            font-size: 11px;
            color: var(--text-muted);
            margin-left: 8px;
            align-self: flex-end;
            margin-bottom: 3px;
        }

        /* Status card */
        .status-card {
            background-color: var(--surface-card);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 12px 16px;
            margin-bottom: 16px;
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
        }

        .status-row {
            display: flex;
            align-items: center;
            gap: 10px;
            font-size: 13px;
        }

        .dot {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            display: inline-block;
        }

        .dot-grey { background-color: var(--text-muted); }
        .dot-green { background-color: var(--green); box-shadow: 0 0 8px var(--green); }
        .dot-amber {
            background-color: var(--accent);
            box-shadow: 0 0 8px var(--accent);
            animation: pulse-dot 1.5s infinite ease-in-out;
        }
        .dot-red { background-color: var(--red); box-shadow: 0 0 8px var(--red); }

        @keyframes pulse-dot {
            0% { transform: scale(0.9); opacity: 0.6; }
            50% { transform: scale(1.1); opacity: 1; }
            100% { transform: scale(0.9); opacity: 0.6; }
        }

        .status-text {
            font-weight: 500;
            color: var(--text-white);
            flex-grow: 1;
        }

        /* Progress Bar */
        .progress-container {
            width: 100%;
            background-color: var(--bg);
            border-radius: 4px;
            height: 6px;
            margin-top: 10px;
            overflow: hidden;
            display: none;
        }

        .progress-bar {
            height: 100%;
            background-color: var(--accent);
            width: 0%;
            transition: width 0.1s ease;
        }

        /* Setup / Add Tunnel Panel */
        .setup-panel {
            background-color: var(--surface-card);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 16px;
            margin-bottom: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
            flex-shrink: 0;
        }

        .add-row {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .panel-label {
            font-size: 11px;
            font-weight: 700;
            color: var(--text-white);
            letter-spacing: 0.5px;
            text-transform: uppercase;
        }

        .port-input-wrapper {
            background-color: var(--bg);
            border: 2px solid var(--border);
            border-radius: 6px;
            padding: 6px 12px;
            display: flex;
            align-items: center;
            width: 100px;
        }

        .port-input-wrapper:focus-within {
            border-color: var(--accent);
        }

        .port-input-wrapper input {
            background: transparent;
            border: none;
            color: var(--text-white);
            font-family: monospace;
            font-size: 16px;
            width: 100%;
            outline: none;
            text-align: center;
        }

        .chips {
            display: flex;
            gap: 6px;
        }

        .chip {
            background-color: var(--bg);
            color: var(--text-muted);
            font-size: 12px;
            font-weight: 600;
            padding: 6px 12px;
            border-radius: 14px;
            cursor: pointer;
            border: 1px solid var(--border);
            transition: all 0.2s ease;
        }

        .chip:hover {
            color: var(--accent);
            border-color: var(--accent);
            background-color: rgba(244, 81, 32, 0.05);
        }

        /* Buttons */
        .btn {
            padding: 8px 16px;
            font-size: 13px;
            font-weight: 600;
            border-radius: 6px;
            border: 1px solid var(--border);
            cursor: pointer;
            background-color: var(--surface);
            color: var(--text-white);
            display: inline-flex;
            align-items: center;
            gap: 6px;
            transition: all 0.2s ease;
            outline: none;
        }

        .btn:hover:not(.btn-disabled) {
            border-color: var(--text-muted);
            background-color: var(--border);
        }

        .btn:active:not(.btn-disabled) {
            transform: scale(0.98);
        }

        .btn-accent {
            background-color: var(--accent);
            color: #000;
            border: none;
        }

        .btn-accent:hover:not(.btn-disabled) {
            background-color: var(--accent-hover);
        }

        .btn-green {
            background-color: var(--green);
            color: #fff;
            border: none;
        }

        .btn-green:hover:not(.btn-disabled) {
            background-color: var(--green-hover);
        }

        .btn-red {
            background-color: var(--red);
            color: #fff;
            border: none;
        }

        .btn-red:hover:not(.btn-disabled) {
            background-color: var(--red-hover);
        }

        .btn-sm {
            padding: 5px 10px;
            font-size: 11px;
        }

        .btn-danger-outline {
            background: transparent;
            color: var(--red);
            border-color: rgba(231, 76, 60, 0.3);
        }

        .btn-danger-outline:hover:not(.btn-disabled) {
            background-color: rgba(231, 76, 60, 0.1);
            border-color: var(--red);
            color: var(--text-white);
        }

        .btn-disabled {
            opacity: 0.4;
            cursor: not-allowed;
            pointer-events: none;
        }

        /* Global Control Row */
        .global-controls {
            display: flex;
            gap: 8px;
            margin-bottom: 12px;
            flex-shrink: 0;
        }

        /* Scrollable List Container */
        .list-container {
            display: flex;
            flex-direction: column;
            flex-grow: 1;
            overflow-y: auto;
            border: 1px solid var(--border);
            border-radius: 8px;
            background-color: rgba(0,0,0,0.2);
            padding: 12px;
        }

        .list-header {
            font-size: 11px;
            font-weight: 700;
            color: var(--text-muted);
            letter-spacing: 1px;
            margin-bottom: 10px;
            text-transform: uppercase;
        }

        .empty-state {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            flex-grow: 1;
            color: var(--text-muted);
            padding: 40px 20px;
            text-align: center;
            gap: 8px;
        }

        .empty-icon {
            font-size: 32px;
            opacity: 0.4;
        }

        /* Tunnel Cards */
        .tunnel-card {
            background-color: var(--surface-card);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 12px 16px;
            margin-bottom: 10px;
            display: flex;
            flex-direction: column;
            gap: 10px;
            transition: all 0.2s ease;
        }

        .tunnel-card:hover {
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
            border-color: var(--text-muted);
        }

        .tunnel-row-1 {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
        }

        .tunnel-port-badge {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .tunnel-port-text {
            font-family: monospace;
            font-size: 16px;
            font-weight: 700;
            color: var(--accent);
        }

        .tunnel-url {
            font-family: monospace;
            font-size: 13px;
            color: var(--text-muted);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            max-width: 70%;
            text-align: right;
            user-select: text;
        }

        .tunnel-url.active {
            color: var(--green);
            text-decoration: underline;
            cursor: pointer;
        }

        .tunnel-url.connecting {
            color: var(--accent);
            animation: pulse-text 1.5s infinite;
        }

        .tunnel-url.error {
            color: var(--red);
        }

        @keyframes pulse-text {
            0% { opacity: 0.6; }
            50% { opacity: 1; }
            100% { opacity: 0.6; }
        }

        .tunnel-row-2 {
            display: flex;
            align-items: center;
            justify-content: flex-end;
            gap: 8px;
            border-top: 1px solid rgba(255,255,255,0.05);
            padding-top: 8px;
        }
    </style>
</head>
<body>
    <header>
        <div class="logo-container">
            <span class="logo-bold">O</span><span class="logo-light">penTunnel</span>
            <span class="subtitle">Multi-Tunnel Manager · powered by Cloudflare</span>
        </div>
    </header>

    <!-- Cloudflared Status -->
    <div class="status-card">
        <div class="status-row">
            <span id="cf-dot" class="dot dot-grey"></span>
            <span id="cf-status-text" class="status-text">Checking cloudflared status...</span>
        </div>
        <div id="cf-progress-container" class="progress-container">
            <div id="cf-progress-bar" class="progress-bar"></div>
        </div>
    </div>

    <!-- Add Tunnel Card -->
    <div class="setup-panel">
        <div class="panel-label">Add Tunnel</div>
        <div class="add-row">
            <div class="port-input-wrapper">
                <input type="text" id="port-input" placeholder="8080" maxlength="5">
            </div>
            <div class="chips">
                <span class="chip" onclick="setPort(80)">80</span>
                <span class="chip" onclick="setPort(3000)">3000</span>
                <span class="chip" onclick="setPort(5000)">5000</span>
                <span class="chip" onclick="setPort(8000)">8000</span>
                <span class="chip" onclick="setPort(8080)">8080</span>
            </div>
            <div style="flex-grow: 1;"></div>
            <button class="btn btn-accent" id="add-btn" onclick="handleAdd()">+ Add</button>
        </div>
    </div>

    <!-- Global Controls -->
    <div class="global-controls">
        <button class="btn btn-green btn-sm" onclick="startAll()">▶ Start All</button>
        <button class="btn btn-danger-outline btn-sm" onclick="stopAll()">■ Stop All</button>
    </div>

    <!-- Tunnel List -->
    <div class="list-container">
        <div class="list-header">Tunnels</div>
        <div id="tunnel-list">
            <!-- Tunnels loaded dynamically -->
        </div>
    </div>

    <script>
        // Clipboard utilities
        function copyToClipboard(text, btnElement) {
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(text).then(() => {
                    showCopied(btnElement);
                }).catch(err => {
                    console.error("Clipboard API failed: ", err);
                    fallbackCopyTextToClipboard(text, btnElement);
                });
            } else {
                fallbackCopyTextToClipboard(text, btnElement);
            }
        }

        function fallbackCopyTextToClipboard(text, btnElement) {
            const textArea = document.createElement("textarea");
            textArea.value = text;
            textArea.style.top = "0";
            textArea.style.left = "0";
            textArea.style.position = "fixed";
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            try {
                const successful = document.execCommand('copy');
                if (successful) showCopied(btnElement);
            } catch (err) {
                console.error('Fallback: unable to copy', err);
            }
            document.body.removeChild(textArea);
        }

        function showCopied(btn) {
            const orig = btn.innerText;
            btn.innerText = "Copied!";
            btn.classList.add("btn-disabled");
            setTimeout(() => {
                btn.innerText = orig;
                btn.classList.remove("btn-disabled");
            }, 1500);
        }

        // Port Input Helpers
        function setPort(port) {
            document.getElementById('port-input').value = port;
        }

        // UI trigger methods
        function handleAdd() {
            const input = document.getElementById('port-input');
            const portVal = input.value.trim();
            if (!portVal) {
                alert("Please enter a port number.");
                return;
            }
            const port = parseInt(portVal, 10);
            if (isNaN(port) || port < 1 || port > 65535) {
                alert("Please enter a valid port between 1 and 65535.");
                return;
            }
            window.pywebview.api.add_tunnel(port).then(success => {
                if (success) {
                    input.value = "";
                } else {
                    alert("Tunnel on port " + port + " is already in the list.");
                }
            });
        }

        function removeTunnel(port) {
            window.pywebview.api.remove_tunnel(port);
        }

        function toggleTunnel(port, isRunning, status) {
            if (isRunning || status === 'connecting') {
                window.pywebview.api.stop_tunnel(port);
            } else {
                window.pywebview.api.start_tunnel(port);
            }
        }

        function startAll() {
            window.pywebview.api.start_all();
        }

        function stopAll() {
            window.pywebview.api.stop_all();
        }

        function openUrl(url) {
            if (url) {
                window.pywebview.api.open_url(url);
            }
        }

        // Render functions
        function updateUI(state) {
            // Update cloudflared card
            const cf = state.cloudflared;
            const dot = document.getElementById('cf-dot');
            const text = document.getElementById('cf-status-text');
            const progressContainer = document.getElementById('cf-progress-container');
            const progressBar = document.getElementById('cf-progress-bar');

            dot.className = "dot";
            if (cf.downloading) {
                dot.classList.add('dot-amber');
                text.innerText = "Downloading cloudflared (" + cf.progress.toFixed(1) + "%)...";
                progressContainer.style.display = 'block';
                progressBar.style.width = cf.progress + '%';
            } else if (cf.error) {
                dot.classList.add('dot-red');
                text.innerText = "Download Error: " + cf.error;
                progressContainer.style.display = 'none';
            } else if (cf.installed) {
                dot.classList.add('dot-green');
                text.innerText = "cloudflared ready | " + cf.version;
                progressContainer.style.display = 'none';
            } else {
                dot.classList.add('dot-amber');
                text.innerText = "cloudflared not found — will auto-download on first tunnel start";
                progressContainer.style.display = 'none';
            }

            // Update tunnel list
            const list = document.getElementById('tunnel-list');
            const tunnels = state.tunnels;

            if (tunnels.length === 0) {
                list.innerHTML = `
                    <div class="empty-state">
                        <span class="empty-icon">🛜</span>
                        <div>No tunnels added yet.</div>
                        <div style="font-size: 12px; font-weight: normal;">Enter a port above and click Add to start.</div>
                    </div>
                `;
                return;
            }

            let html = "";
            tunnels.forEach(t => {
                let dotClass = "dot-grey";
                let urlClass = "";
                let urlText = "—";
                let toggleLabel = "Start";
                let toggleClass = "btn-green";

                if (t.status === 'connecting') {
                    dotClass = "dot-amber";
                    urlClass = "connecting";
                    urlText = "Connecting...";
                    toggleLabel = "Stop";
                    toggleClass = "btn-red";
                } else if (t.status === 'active') {
                    dotClass = "dot-green";
                    urlClass = "active";
                    urlText = t.url;
                    toggleLabel = "Stop";
                    toggleClass = "btn-red";
                } else if (t.status === 'error') {
                    dotClass = "dot-red";
                    urlClass = "error";
                    urlText = "Error: " + t.error;
                    toggleLabel = "Start";
                    toggleClass = "btn-green";
                }

                const displayUrl = t.url ? t.url.replace("https://", "") : urlText;

                // Build card row by row
                html += `
                    <div class="tunnel-card">
                        <div class="tunnel-row-1">
                            <div class="tunnel-port-badge">
                                <span class="dot ${dotClass}"></span>
                                <span class="tunnel-port-text">:${t.port}</span>
                            </div>
                            <div class="tunnel-url ${urlClass}" onclick="openUrl('${t.url}')" title="${t.url || ''}">
                                ${displayUrl}
                            </div>
                        </div>
                        <div class="tunnel-row-2">
                            <button class="btn btn-sm ${t.url ? '' : 'btn-disabled'}" onclick="copyToClipboard('${t.url}', this)">Copy</button>
                            <button class="btn btn-sm ${t.url ? '' : 'btn-disabled'}" onclick="openUrl('${t.url}')">Open</button>
                            <button class="btn btn-sm ${toggleClass} ${cf.downloading ? 'btn-disabled' : ''}" onclick="toggleTunnel(${t.port}, ${t.is_running}, '${t.status}')">${toggleLabel}</button>
                            <button class="btn btn-sm btn-danger-outline" onclick="removeTunnel(${t.port})">✕</button>
                        </div>
                    </div>
                `;
            });
            list.innerHTML = html;
        }

        // State polling loop
        async function pollState() {
            try {
                if (window.pywebview && window.pywebview.api) {
                    const state = await window.pywebview.api.get_state();
                    updateUI(state);
                }
            } catch (err) {
                console.error("Error polling state:", err);
            }
        }

        window.addEventListener('pywebviewready', () => {
            setInterval(pollState, 300);
            pollState();
        });
    </script>
</body>
</html>
"""


# ── Python API Bridge ─────────────────────────────────────────────────────────

class Api:
    """Methods exposed to Javascript side."""

    def __init__(self):
        self._lock = threading.Lock()
        self._window = None
        self._sessions: Dict[int, TunnelSession] = {}
        
        # port -> dict representing tunnel status
        self._tunnel_states: Dict[int, dict] = {}
        
        self._download_state = {
            "installed": False,
            "version": "",
            "downloading": False,
            "progress": 0.0,
            "error": ""
        }
        self._pending_start_port = None
        self._update_cloudflared_status()

    def set_window(self, window):
        self._window = window

    def _update_cloudflared_status(self):
        with self._lock:
            installed = is_cloudflared_installed()
            self._download_state["installed"] = installed
            if installed:
                self._download_state["version"] = get_version() or "unknown version"
                self._download_state["error"] = ""

    def get_state(self):
        with self._lock:
            # Lazy check if it became installed outside
            if not self._download_state["installed"] and is_cloudflared_installed():
                self._download_state["installed"] = True
                self._download_state["version"] = get_version() or "unknown version"
                self._download_state["error"] = ""

            tunnels_list = []
            for port, state in self._tunnel_states.items():
                tunnels_list.append({
                    "port": state["port"],
                    "is_running": state["is_running"],
                    "url": state["url"],
                    "error": state["error"],
                    "status": state["status"]
                })
            
            # Sort by port number
            tunnels_list.sort(key=lambda t: t["port"])

            return {
                "cloudflared": {
                    "installed": self._download_state["installed"],
                    "version": self._download_state["version"],
                    "downloading": self._download_state["downloading"],
                    "progress": self._download_state["progress"],
                    "error": self._download_state["error"]
                },
                "tunnels": tunnels_list
            }

    def start_download(self):
        with self._lock:
            if self._download_state["downloading"]:
                return
            self._download_state["downloading"] = True
            self._download_state["progress"] = 0.0
            self._download_state["error"] = ""

        def worker():
            try:
                def progress_callback(done, total):
                    with self._lock:
                        if total > 0:
                            self._download_state["progress"] = (done / total) * 100

                download_cloudflared(progress_callback=progress_callback)
                with self._lock:
                    self._download_state["downloading"] = False
                    self._download_state["installed"] = True
                    self._download_state["version"] = get_version() or "unknown version"
                    pending_port = self._pending_start_port
                    self._pending_start_port = None
                
                if pending_port is not None:
                    self.start_tunnel(pending_port)
            except Exception as e:
                with self._lock:
                    self._download_state["downloading"] = False
                    self._download_state["error"] = str(e)
                    self._pending_start_port = None

        threading.Thread(target=worker, daemon=True).start()

    def add_tunnel(self, port: int) -> bool:
        port = int(port)
        with self._lock:
            if port in self._tunnel_states:
                return False
            self._tunnel_states[port] = {
                "port": port,
                "is_running": False,
                "url": "",
                "error": "",
                "status": "idle"
            }
        # Start immediately after adding
        self.start_tunnel(port)
        return True

    def remove_tunnel(self, port: int):
        port = int(port)
        self.stop_tunnel(port)
        with self._lock:
            self._tunnel_states.pop(port, None)

    def start_tunnel(self, port: int) -> bool:
        port = int(port)
        with self._lock:
            if not self._download_state["installed"]:
                self._pending_start_port = port
                self.start_download()
                return False

            if port not in self._tunnel_states:
                self._tunnel_states[port] = {
                    "port": port,
                    "is_running": False,
                    "url": "",
                    "error": "",
                    "status": "idle"
                }

            state = self._tunnel_states[port]
            if state["status"] in ("connecting", "active"):
                return True

            state["status"] = "connecting"
            state["is_running"] = True
            state["url"] = ""
            state["error"] = ""

            def on_url(url):
                with self._lock:
                    if port in self._tunnel_states:
                        self._tunnel_states[port]["url"] = url
                        self._tunnel_states[port]["status"] = "active"

            def on_error(err):
                with self._lock:
                    if port in self._tunnel_states:
                        self._tunnel_states[port]["error"] = err
                        self._tunnel_states[port]["status"] = "error"
                        self._tunnel_states[port]["is_running"] = False
                        self._sessions.pop(port, None)

            def on_stop():
                with self._lock:
                    if port in self._tunnel_states:
                        if self._tunnel_states[port]["status"] != "error":
                            self._tunnel_states[port]["status"] = "idle"
                            self._tunnel_states[port]["is_running"] = False
                        self._sessions.pop(port, None)

            session = TunnelSession(
                port=port,
                on_url=on_url,
                on_error=on_error,
                on_stop=on_stop
            )
            self._sessions[port] = session
            session.start()
            return True

    def stop_tunnel(self, port: int):
        port = int(port)
        session = None
        with self._lock:
            if port in self._sessions:
                session = self._sessions[port]
        if session:
            session.stop()

    def start_all(self):
        ports = []
        with self._lock:
            ports = list(self._tunnel_states.keys())
        for port in ports:
            self.start_tunnel(port)

    def stop_all(self):
        ports = []
        with self._lock:
            ports = list(self._sessions.keys())
        for port in ports:
            self.stop_tunnel(port)

    def open_url(self, url: str):
        if url:
            webbrowser.open(url)


# ── Run GUI ───────────────────────────────────────────────────────────────────

def run_gui():
    api = Api()
    window = webview.create_window(
        title="OpenTunnel — Cloudflare Quick Tunnel",
        html=HTML_TEMPLATE,
        js_api=api,
        width=720,
        height=580,
        min_size=(640, 460),
    )
    api.set_window(window)

    def on_closed():
        api.stop_all()

    window.events.closed += on_closed
    webview.start()
