"""HPMS web interface: the same services as the command line, shown in a browser."""
from .app import create_app

__all__ = ["create_app"]
