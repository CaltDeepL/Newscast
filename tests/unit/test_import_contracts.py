"""import-linter の契約が、違反を実際に検知することのテスト。

リポジトリのコピーに違反コードを 1 つ足して lint-imports を動かし、失敗することを確かめる。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

LINT_IMPORTS = "from importlinter.cli import lint_imports_command; lint_imports_command()"

# (説明, 違反コードを置く場所, 中身, 壊れるはずの契約名の一部)
VIOLATIONS = [
    (
        "domain が application を参照する",
        "newscast/curation/domain/bad.py",
        "from newscast.curation.application import x\n",
        "domain → application → infrastructure",
    ),
    (
        "application が infrastructure を参照する",
        "newscast/scripting/application/bad.py",
        "from newscast.scripting.infrastructure import x\n",
        "domain → application → infrastructure",
    ),
    (
        "他のコンテキストの内部を参照する",
        "newscast/curation/application/bad.py",
        "from newscast.collection.domain import x\n",
        "shared を通じてしか",
    ),
    (
        "shared がコンテキストを参照する",
        "newscast/shared/bad.py",
        "from newscast.ops import x\n",
        "shared は他のコンテキストを参照しない",
    ),
    (
        "domain が外部ライブラリを使う",
        "newscast/synthesis/domain/bad.py",
        "import httpx\n",
        "domain は外部ライブラリに依存しない",
    ),
]


def _run_lint_imports(workdir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(workdir / "src")}
    return subprocess.run(
        [sys.executable, "-c", LINT_IMPORTS],
        cwd=workdir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repo_copy(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "src", tmp_path / "src")
    shutil.copy(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    return tmp_path


def test_clean_tree_passes(repo_copy: Path) -> None:
    """違反がなければ、すべての契約が守られる。"""
    result = _run_lint_imports(repo_copy)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(("label", "location", "code", "contract"), VIOLATIONS)
def test_violation_is_detected(
    repo_copy: Path, label: str, location: str, code: str, contract: str
) -> None:
    """違反コードを足すと lint-imports が失敗し、該当する契約が壊れたと報告する。"""
    target = repo_copy / "src" / location
    target.write_text(code, encoding="utf-8")

    result = _run_lint_imports(repo_copy)

    assert result.returncode != 0, f"{label}が検知されなかった"
    broken = [line for line in result.stdout.splitlines() if "BROKEN" in line]
    assert any(contract in line for line in broken), result.stdout
