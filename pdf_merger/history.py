"""Snapshot-based undo/redo history manager."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class HistoryEntry(Generic[T]):
    """Stores a named snapshot before an operation was performed."""

    label: str
    snapshot: tuple[T, ...]


class UndoHistory(Generic[T]):
    """Bounded undo/redo stack for ordered document lists.

    Each call to ``record(label, previous_state)`` pushes the *before* state
    so ``undo(current_state)`` returns the restored state and pushes
    ``current_state`` onto the redo stack.
    """

    def __init__(self, max_depth: int = 50) -> None:
        self.max_depth = max(1, max_depth)
        self._undo: list[HistoryEntry[T]] = []
        self._redo: list[HistoryEntry[T]] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def undo_label(self) -> str | None:
        return self._undo[-1].label if self._undo else None

    @property
    def redo_label(self) -> str | None:
        return self._redo[-1].label if self._redo else None

    def record(self, label: str, before_state: list[T] | tuple[T, ...]) -> None:
        """Record state captured immediately before a mutation."""
        self._undo.append(HistoryEntry(label=label, snapshot=tuple(before_state)))
        if len(self._undo) > self.max_depth:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self, current_state: list[T] | tuple[T, ...]) -> tuple[str, list[T]] | None:
        """Undo the most recent action, returning (label, restored_list) or None."""
        if not self._undo:
            return None
        entry = self._undo.pop()
        self._redo.append(HistoryEntry(label=entry.label, snapshot=tuple(current_state)))
        return entry.label, list(entry.snapshot)

    def redo(self, current_state: list[T] | tuple[T, ...]) -> tuple[str, list[T]] | None:
        """Redo the most recently undone action, returning (label, restored_list) or None."""
        if not self._redo:
            return None
        entry = self._redo.pop()
        self._undo.append(HistoryEntry(label=entry.label, snapshot=tuple(current_state)))
        return entry.label, list(entry.snapshot)

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
