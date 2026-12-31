import pytest


@pytest.fixture(autouse=True)
def outside_github_actions(monkeypatch):
    """Let the output of review be the same on GitHub's computers as anywhere else."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
