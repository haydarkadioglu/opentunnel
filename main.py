"""
main.py — OpenTunnel entry point

Usage:
  python main.py              -> opens GUI
  python main.py gui          -> opens GUI
  python main.py download     -> download cloudflared binary
  python main.py start 8080   -> start tunnel from CLI
  python main.py status       -> show installation status
"""

import sys


def main():
    # Check whether pywebview is available
    try:
        import webview  # noqa: F401
        _has_webview = True
    except ImportError:
        _has_webview = False

    args = sys.argv[1:]

    # GUI mode: no arguments, or explicit "gui" flag
    if not args or args[0] in ("gui", "--gui"):
        if not _has_webview:
            print("ERROR: pywebview is not installed.")
            print("Please install it using: pip install pywebview")
            print("CLI usage: python main.py start <port>")
            sys.exit(1)
        from opentunnel.gui import run_gui
        run_gui()
    else:
        from opentunnel.cli import run_cli
        run_cli()


if __name__ == "__main__":
    main()
