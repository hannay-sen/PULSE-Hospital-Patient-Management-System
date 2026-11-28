"""Entry point: python -m src.hpms.main"""
from __future__ import annotations

import sys
from typing import Optional

from . import config
from .interface import Console, MainMenu
from .model import PersistenceError
from .services import Services, open_hospital
from .storage import JsonRepository


def main(data_file: Optional[str] = None, console: Optional[Console] = None) -> int:
    console = console or Console()
    repository = JsonRepository(data_file or config.DATA_FILE)
    try:
        hospital = open_hospital(repository)
    except PersistenceError as exc:
        console.error(str(exc))
        console.error("Fix or move the data file and start again; it was not changed.")
        return 1
    try:
        MainMenu(Services.build(hospital, repository), console).run()
    except (EOFError, KeyboardInterrupt):
        console.say("\nGoodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
