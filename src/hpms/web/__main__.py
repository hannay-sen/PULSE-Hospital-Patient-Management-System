"""Run the web app: python -m src.hpms.web   then open http://127.0.0.1:5000"""
from __future__ import annotations

import os
import sys

from ..model import PersistenceError
from .app import create_app


def main() -> int:
    try:
        app = create_app()
    except PersistenceError as exc:
        print(f"! {exc}\n! Fix or move the data file and start again; it was not changed.")
        return 1
    port = int(os.environ.get("PORT", "5000"))
    print(f"PULSE is running. Open http://127.0.0.1:{port} in your browser. Press Ctrl+C to stop.")
    # One request at a time: every change is a single all-or-nothing save.
    app.run(host="127.0.0.1", port=port, debug=False, threaded=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
