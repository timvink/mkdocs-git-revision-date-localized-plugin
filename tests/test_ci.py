"""Unit tests for the CI shallow clone warnings."""

import logging

import pytest
from git import GitCommandError
from helpers import capture_plugin_logs

from mkdocs_git_revision_date_localized_plugin.ci import is_shallow_clone, raise_ci_warnings

CI_VARIABLES = ["GITLAB_CI", "GITHUB_ACTIONS", "BITBUCKET_BUILD_NUMBER", "TF_BUILD"]


class FakeGit:
    """Stands in for a GitPython `Repo.git`, answering the two queries ci.py makes."""

    def __init__(self, shallow: bool, n_commits: int = 1):
        self.shallow = shallow
        self.n_commits = n_commits

    def rev_parse(self, *args):
        assert args == ("--is-shallow-repository",)
        return "true\n" if self.shallow else "false\n"

    def rev_list(self, *args):
        return str(self.n_commits)


@pytest.fixture(autouse=True)
def no_ci(monkeypatch):
    """Tests may run on a CI runner, so start without any CI variables."""
    for name in CI_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    "variable, n_commits, message",
    [
        ("GITLAB_CI", 49, "Running on a GitLab runner"),
        ("GITHUB_ACTIONS", 1, "Running on GitHub Actions"),
        ("BITBUCKET_BUILD_NUMBER", 49, "Running on bitbucket pipelines"),
        ("TF_BUILD", 1000, "Running on Azure pipelines"),
    ],
)
@pytest.mark.parametrize("strict, level", [(True, "WARNING"), (False, "INFO")])
def test_shallow_clone_on_ci_warns(monkeypatch, variable, n_commits, message, strict, level):
    monkeypatch.setenv(variable, "1")
    with capture_plugin_logs(logging.INFO) as logs:
        raise_ci_warnings(FakeGit(shallow=True, n_commits=n_commits), strict=strict)
    assert logs.getvalue().startswith(level)
    assert message in logs.getvalue()


@pytest.mark.parametrize(
    "variable, n_commits",
    [
        ("GITLAB_CI", 50),
        ("GITHUB_ACTIONS", 2),
        ("BITBUCKET_BUILD_NUMBER", 50),
    ],
)
def test_deep_enough_shallow_clone_on_ci_does_not_warn(monkeypatch, variable, n_commits):
    monkeypatch.setenv(variable, "1")
    with capture_plugin_logs(logging.INFO) as logs:
        raise_ci_warnings(FakeGit(shallow=True, n_commits=n_commits))
    assert logs.getvalue() == ""


@pytest.mark.parametrize("variable", ["GITLAB_CI", "GITHUB_ACTIONS", "BITBUCKET_BUILD_NUMBER", "TF_BUILD"])
def test_full_clone_on_ci_does_not_warn(monkeypatch, variable):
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
