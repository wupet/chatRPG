"""The key scan looks at what will be committed, not at what is on disk."""

import subprocess
from pathlib import Path

import pytest

from scripts import secret_scan


@pytest.mark.parametrize("on_disk", ["clean", "deleted"])
@pytest.mark.parametrize(
    "secret",
    ["sk-or-v1-" + "0123456789abcdef" * 4, 'password = "' + "hunter2hunter2" + '"'],
)
def test_a_staged_secret_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, secret: str, on_disk: str
) -> None:
    monkeypatch.setattr(secret_scan, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["secret_scan.py"])
    file = tmp_path / "folder" / "settings.py"
    file.parent.mkdir()
    file.write_text(secret + "\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    if on_disk == "clean":
        file.write_text("nothing\n")
    else:
        file.unlink()
    assert secret_scan.main() == 1
