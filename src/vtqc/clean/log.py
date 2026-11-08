"""Cleaning log model and accumulator."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class CleaningLogEntry(BaseModel):
    source_row: int
    field: str
    before: Any
    after: Any
    rule: str


class CleaningLogger:
    """Collects all normalisation and cleaning actions performed across rows."""

    def __init__(self) -> None:
        self.entries: list[CleaningLogEntry] = []

    def log(self, source_row: int, field: str, before: Any, after: Any, rule: str) -> None:
        self.entries.append(
            CleaningLogEntry(
                source_row=source_row,
                field=field,
                before=str(before) if before is not None else None,
                after=str(after) if after is not None else None,
                rule=rule,
            )
        )

    def to_dict_list(self) -> list[dict[str, Any]]:
        return [entry.model_dump() for entry in self.entries]
