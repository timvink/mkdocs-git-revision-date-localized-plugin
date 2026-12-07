"""Unit tests for the CI shallow clone warnings."""

import logging

import pytest
from git import GitCommandError
from helpers import capture_plugin_logs

from mkdocs_git_revision_date_localized_plugin.ci import is_shallow_clone, raise_ci_warnings

CI_VARIABLES = ["GITLAB_CI", "GITHUB_ACTIONS", "BITBUCKET_BUILD_NUMBER", "TF_BUILD"]


class FakeGit:
    """Stands in for a GitPython `Repo.git`, answering the queries ci.py makes."""

    def __init__(self, shallow: bool):
        self.shallow = shallow

    def rev_parse(self, *args):
        if args == ("--show-toplevel",):
            return "/repo\n"
        assert args == ("--is-shallow-repository",)
        return "true\n" if self.shallow else "false\n"


@pytest.fixture(autouse=True)
def no_ci(monkeypatch):
    """Tests may run on a CI runner, so start without any CI variables."""
    for name in CI_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    "variable, hint",
    [
        ("GITLAB_CI", "set GIT_DEPTH to 0"),
        ("GITHUB_ACTIONS", "set `fetch-depth: 0`"),
        ("BITBUCKET_BUILD_NUMBER", "set `depth: full` under `clone:`"),
        ("TF_BUILD", "set `fetchDepth: 0`"),
        (None, "git fetch --unshallow"),
    ],
)
@pytest.mark.parametrize("strict, level", [(True, "WARNING"), (False, "INFO")])
def test_shallow_clone_warns(monkeypatch, variable, hint, strict, level):
    """A shallow clone misses older commits whatever its depth, also outside CI."""
    if variable:
        monkeypatch.setenv(variable, "1")
    with capture_plugin_logs(logging.INFO) as logs:
        raise_ci_warnings(FakeGit(shallow=True), strict=strict)
    [message] = logs.getvalue().splitlines()
    assert message.startswith(level)
    assert "repository at '/repo' is a shallow clone" in message
    assert hint in message


@pytest.mark.parametrize("variable", ["GITLAB_CI", "GITHUB_ACTIONS", "BITBUCKET_BUILD_NUMBER", "TF_BUILD", None])
def test_full_clone_does_not_warn(monkeypatch, variable):
    if variable:
        monkeypatch.setenv(variable, "1")
    with capture_plugin_logs(logging.INFO) as logs:
        raise_ci_warnings(FakeGit(shallow=False))
    assert logs.getvalue() == ""


@pytest.mark.parametrize("shallow", [True, False])
@pytest.mark.parametrize("unknown_flag", ["echoed", "error"])
def test_is_shallow_clone_without_is_shallow_repository(tmp_path, shallow, unknown_flag):
    """git < 2.15 has no '--is-shallow-repository', so look for the 'shallow' file in the git dir."""

    class OldGit:
        def rev_parse(self, *args):
            if args == ("--is-shallow-repository",):
                # git 2.14 prints the unknown flag back and exits 0
                if unknown_flag == "echoed":
                    return "--is-shallow-repository\n"
                raise GitCommandError("rev-parse", 128)
            assert args == ("--absolute-git-dir",)
            return f"{tmp_path}\n"

    if shallow:
        (tmp_path / "shallow").write_text("")
    assert is_shallow_clone(OldGit()) is shallow
