"""Console input/output with validation (NFR-01, NFR-02, NFR-03).

Input and output functions are injectable so menus can be tested with scripted input.
"""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Callable, Optional, Sequence

from ..model import ValidationError
from ..model.common import to_date, to_money


class InputCancelled(Exception):
    """The user left a required prompt blank to go back."""


class Console:
    def __init__(self, input_fn: Callable[[str], str] = input,
                 output_fn: Callable[[str], None] = print) -> None:
        self._input = input_fn
        self._output = output_fn

    # --- output -------------------------------------------------------------
    def say(self, text: str = "") -> None:
        self._output(text)

    def error(self, text: str) -> None:
        self._output(f"  ! {text}")

    def success(self, text: str) -> None:
        self._output(f"  ✓ {text}")

    def heading(self, text: str) -> None:
        self._output("")
        self._output(f"=== {text} ===")

    def table(self, headers: Sequence[str], rows: Sequence[Sequence[object]],
              empty: str = "(none)") -> None:
        if not rows:
            self._output(f"  {empty}")
            return
        cells = [[str(c) for c in headers]] + [[("" if c is None else str(c)) for c in r]
                                               for r in rows]
        widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
        line = lambda row: "  " + "  ".join(c.ljust(w) for c, w in zip(row, widths))
        self._output(line(cells[0]))
        self._output("  " + "  ".join("-" * w for w in widths))
        for row in cells[1:]:
            self._output(line(row))

    # --- input --------------------------------------------------------------
    def ask(self, prompt: str, required: bool = True) -> Optional[str]:
        """Required: blank cancels back to the menu. Optional: blank returns None."""
        value = self._input(f"{prompt}{'' if required else ' (blank to skip)'}: ").strip()
        if not value:
            if required:
                raise InputCancelled()
            return None
        return value

    def _ask_parsed(self, prompt: str, parse: Callable[[str], object], required: bool = True):
        while True:
            raw = self.ask(prompt, required)
            if raw is None:
                return None
            try:
                return parse(raw)
            except ValidationError as exc:
                self.error(str(exc))

    def ask_id(self, prompt: str, required: bool = True) -> Optional[str]:
        value = self.ask(prompt, required)
        return value.upper() if value else value

    def ask_date(self, prompt: str = "Date (YYYY-MM-DD)", required: bool = True) -> Optional[date]:
        return self._ask_parsed(prompt, lambda s: to_date(s), required)

    def ask_hour(self, prompt: str = "Hour (0-23, e.g. 14 for 2 PM)") -> int:
        def parse(raw: str) -> int:
            raw = raw.replace(":00", "")
            if not raw.isdigit() or not 0 <= int(raw) <= 23:
                raise ValidationError("Enter a whole hour from 0 to 23.")
            return int(raw)
        return self._ask_parsed(prompt, parse)

    def ask_slot(self) -> datetime:
        day = self.ask_date("Date (YYYY-MM-DD)")
        return datetime.combine(day, time(self.ask_hour()))

    def ask_money(self, prompt: str, required: bool = True) -> Optional[Decimal]:
        return self._ask_parsed(prompt, lambda s: to_money(s.lstrip("$")), required)

    def ask_choice(self, prompt: str, choices: Sequence[tuple[str, str]]) -> str:
        """choices: (key, label). Returns the key."""
        for key, label in choices:
            self._output(f"  [{key}] {label}")
        keys = {k.lower(): k for k, _ in choices}

        def parse(raw: str) -> str:
            if raw.lower() not in keys:
                raise ValidationError(f"Choose one of: {', '.join(k for k, _ in choices)}.")
            return keys[raw.lower()]
        return self._ask_parsed(prompt, parse)

    def confirm(self, prompt: str) -> bool:
        def parse(raw: str) -> bool:
            if raw.lower() in ("y", "yes"):
                return True
            if raw.lower() in ("n", "no"):
                return False
            raise ValidationError("Answer y or n.")
        return self._ask_parsed(f"{prompt} [y/n]", parse)


def money(amount) -> str:
    return "-" if amount is None else f"${amount:,.2f}"


def when(value) -> str:
    if value is None:
        return "-"
    return value.strftime("%Y-%m-%d %H:%M") if isinstance(value, datetime) else value.isoformat()
