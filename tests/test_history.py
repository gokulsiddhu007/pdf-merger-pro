"""Unit tests for UndoHistory."""

from pdf_merger.history import UndoHistory


def test_undo_redo_roundtrip():
    hist: UndoHistory[str] = UndoHistory(max_depth=10)
    state = ["a", "b"]

    hist.record("Add c", state)
    state = ["a", "b", "c"]
    assert hist.can_undo
    assert not hist.can_redo
    assert hist.undo_label == "Add c"

    hist.record("Reorder", state)
    state = ["c", "a", "b"]
    assert hist.undo_label == "Reorder"

    label, state = hist.undo(state)
    assert label == "Reorder"
    assert state == ["a", "b", "c"]
    assert hist.can_redo
    assert hist.redo_label == "Reorder"

    label, state = hist.undo(state)
    assert label == "Add c"
    assert state == ["a", "b"]
    assert not hist.can_undo

    label, state = hist.redo(state)
    assert label == "Add c"
    assert state == ["a", "b", "c"]


def test_new_mutation_clears_redo_stack():
    hist: UndoHistory[str] = UndoHistory()
    hist.record("First", ["a"])
    _, state = hist.undo(["a", "b"])
    assert hist.can_redo

    hist.record("Branch", state)
    assert not hist.can_redo
    assert hist.undo_label == "Branch"


def test_max_depth_bounds_history():
    hist: UndoHistory[int] = UndoHistory(max_depth=3)
    for i in range(6):
        hist.record(f"op-{i}", [i])

    seen = []
    cur = [99]
    while hist.can_undo:
        label, cur = hist.undo(cur)
        seen.append(label)
    assert seen == ["op-5", "op-4", "op-3"]
