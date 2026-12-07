"""Helpers shared by the test modules."""

import io
import logging
from contextlib import contextmanager

import git

from mkdocs_git_revision_date_localized_plugin.ci import CI_HINTS


@contextmanager
def capture_plugin_logs(level: int = logging.WARNING):
    """
    Capture log messages emitted by this plugin, each prefixed with its level name.

    We cannot use pytest's `caplog` fixture here: the plugin logs through the
    'mkdocs' logger tree, and MkDocs sets `propagate = False` on it, so records
    never reach the root logger that `caplog` listens on.

    Usage:
    ```python
    with capture_plugin_logs() as logs:
        build_docs_setup(path)
    assert "some message" in logs.getvalue()
    ```
    """
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))

    logger = logging.getLogger("mkdocs.plugins.mkdocs_git_revision_date_localized_plugin")
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(level)
    try:
        yield stream
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)


def set_ci_env(monkeypatch, name: str | None = None) -> None:
    """Remove the variables of every CI system, then set `name`, so tests behave the same on a CI runner."""
    for variable in CI_HINTS:
        monkeypatch.delenv(variable, raising=False)
    if name:
        monkeypatch.setenv(name, "1")


def init_test_repo(path) -> git.Repo:
    """
    Initializes a git repo with deterministic, isolated configuration for tests.

    The test suite creates many commits in rapid succession. Left to inherit the
    ambient git configuration, this is non-deterministic across machines:
    automatic gc/maintenance can run in the background and repack objects while a
    subsequent commit is reading them, causing the intermittent
    ``error: invalid object ... Error building trees`` failures we have seen in CI.
    Inherited commit signing (``commit.gpgsign=true``) is a further source of
    flakiness and slowness.

    We therefore pin identity, disable signing, and disable automatic
    gc/maintenance on the repository itself so the tests do not depend on the
    contributor's (or CI runner's) global git config.

    Args:
        path: Path in which to initialize the repository

    Returns:
        repo (git.Repo): git.Repo object
    """
    repo = git.Repo.init(path, bare=False)
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "Test Person")
        cw.set_value("user", "email", "testtest@gmail.com")
        cw.set_value("commit", "gpgsign", "false")
        cw.set_value("tag", "gpgsign", "false")
        cw.set_value("gc", "auto", "0")
        cw.set_value("gc", "autoDetach", "false")
        cw.set_value("maintenance", "auto", "false")
    return repo
