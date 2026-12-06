import os

import pytest

from mkdocs_git_revision_date_localized_plugin.exclude import exclude


def test_exclude():
    with pytest.raises(AssertionError):
        exclude("fsdfs", "not a list")

    globs = ["index.md"]
    assert exclude("index.md", globs)

    globs = ["*.md"]
    assert exclude("index.md", globs)
    assert exclude("folder/index.md", globs)
    assert exclude("folder\\index.md", globs)

    globs = ["folder/*"]
    assert exclude("folder/index.md", globs)
    assert not exclude("subfolder/index.md", globs)


def test_exclude_windows_paths(monkeypatch):
    """On Windows, src_path uses backslashes, but globs in mkdocs.yml use forward slashes."""
    monkeypatch.setattr(os, "sep", "\\")

    assert exclude("folder\\index.md", ["folder/*"])
    assert exclude("folder\\sub\\index.md", ["folder/sub/*.md"])
    assert not exclude("subfolder\\index.md", ["folder/*"])


def test_exclude_backslashes_are_literal_on_posix(monkeypatch):
    """A backslash is a valid filename character on POSIX, so it is not read as a separator."""
    monkeypatch.setattr(os, "sep", "/")

    assert not exclude("folder\\index.md", ["folder/*"])
