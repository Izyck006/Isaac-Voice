from pathlib import Path

import pytest

from isaac.actions import FileActions, run_plan
from isaac.policy import Gate, Result
from isaac.resolver import Resolver
from isaac.storage import Store


def test_file_preview_approval_and_revalidation(tmp_path):
    store = Store(tmp_path / "state.db")
    root = tmp_path / "root"
    root.mkdir()
    source = root / "source.txt"
    source.write_text("fixture")
    resolver = Resolver(store)
    resolver.add_root(root)
    resolver.index()
    target = resolver.resolve("source")["candidates"][0]
    gate = Gate()
    actions = FileActions(resolver, gate)
    destination = root / "copy.txt"
    preview = actions.preview(target, "copy", destination)
    assert not destination.exists()
    assert actions.approve(preview["token"])["status"] == "success"
    assert destination.read_text() == "fixture"
    with pytest.raises(ValueError):
        actions.approve(preview["token"])
    with pytest.raises(ValueError):
        actions.preview(target, "copy", destination)
    with pytest.raises(PermissionError):
        actions.preview(target, "move", tmp_path / "escape.txt")
    preview = actions.preview(target, "rename", root / "renamed.txt")
    gate.cancel()
    with pytest.raises(PermissionError):
        actions.approve(preview["token"])
    preview = actions.preview(target, "rename", root / "renamed.txt")
    source.write_text("changed since preview")
    with pytest.raises(ValueError):
        actions.approve(preview["token"])
    store.close()


def test_plan_stops_at_failed_prerequisite_and_bounds():
    seen = []
    def execute(step):
        seen.append(step)
        return Result("failed" if step == 2 else "success", "fixture")
    result = run_plan([1, 2, 3], Gate(), execute)
    assert result["status"] == "partial"
    assert seen == [1, 2]
    with pytest.raises(ValueError):
        run_plan(list(range(11)), Gate(), execute)
