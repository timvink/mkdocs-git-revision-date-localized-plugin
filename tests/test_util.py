"""Unit tests for Util.get_git_commit_timestamp()."""

import logging
from unittest.mock import patch

import pytest
from git import GitCommandError, GitCommandNotFound, InvalidGitRepositoryError, NoSuchPathError
from helpers import capture_plugin_logs, init_test_repo

from mkdocs_git_revision_date_localized_plugin.util import Util

BUILD_TIME = 1800000000
AUTHOR = "Test Person <testtest@gmail.com>"


@pytest.fixture
def page_history(tmp_path):
    """A repository with page.md committed twice. Returns (repo, page path, [newest hash, oldest hash])."""
    repo = init_test_repo(tmp_path)
    page = tmp_path / "page.md"
    page.write_text("v1\n")
    repo.git.add("page.md")
    repo.git.commit(message="create", author=AUTHOR, date="1500000000")
    page.write_text("v2\n")
    repo.git.add("page.md")
    repo.git.commit(message="update", author=AUTHOR, date="1600000000")
    hashes = repo.git.log("--format=%H", "--", "page.md").split("\n")
    return repo, page, hashes


def make_util(tmp_path, ignored: list[str] = (), **config) -> Util:
    if ignored:
        (tmp_path / "ignored.txt").write_text("\n".join(ignored) + "\n")
        config["ignored_commits_file"] = "ignored.txt"
    return Util(config={"strict": True, "enable_git_follow": True, **config}, mkdocs_dir=str(tmp_path))


@pytest.mark.parametrize(
    "ignore, expected_index, expected_timestamp",
    [
        pytest.param([], 0, 1600000000, id="none-ignored"),
        pytest.param([0], 1, 1500000000, id="newest-ignored"),
        pytest.param([1], 0, 1600000000, id="oldest-ignored"),
    ],
)
def test_ignored_commits_pick_newest_remaining_commit(
    page_history, tmp_path, ignore, expected_index, expected_timestamp
):
    _, page, hashes = page_history
    util = make_util(tmp_path, ignored=[hashes[i] for i in ignore])

    assert util.get_git_commit_timestamp(str(page)) == (hashes[expected_index], expected_timestamp)


def test_ignored_commits_match_abbreviated_hashes(page_history, tmp_path):
    _, page, hashes = page_history
    util = make_util(tmp_path, ignored=[hashes[0][:10]])

    assert util.get_git_commit_timestamp(str(page)) == (hashes[1], 1500000000)


def test_all_commits_ignored_falls_back_to_build_time(page_history, tmp_path):
    """With every commit of a page ignored, there is no revision date in git, so use the build time."""
    _, page, hashes = page_history
    util = make_util(tmp_path, ignored=hashes)

    with patch("time.time", return_value=BUILD_TIME), capture_plugin_logs() as logs:
        assert util.get_git_commit_timestamp(str(page)) == ("", BUILD_TIME)
    assert "has no git logs, using current timestamp (ignored 2 commits)" in logs.getvalue()


def test_ignored_commits_do_not_affect_creation_date(page_history, tmp_path):
    _, page, hashes = page_history
    util = make_util(tmp_path, ignored=hashes)

    assert util.get_git_commit_timestamp(str(page), is_first_commit=True) == (hashes[1], 1500000000)


@pytest.mark.parametrize("follow", [True, False])
@pytest.mark.parametrize("is_first_commit", [True, False])
def test_page_name_is_not_read_as_glob_pattern(tmp_path, follow, is_first_commit):
    """'page[1].md' as a pattern matches 'page1.md', which is both older and more recently updated."""
    repo = init_test_repo(tmp_path)
    for name, content, date in [
        ("page1.md", "Another page\n", 1400000000),
        ("page[1].md", "The page to look up\n", 1500000000),
        ("page1.md", "Another page, updated\n", 1600000000),
    ]:
        (tmp_path / name).write_text(content)
        repo.git.add(all=True)
        repo.git.commit(message=name, author=AUTHOR, date=str(date))

    util = make_util(tmp_path, enable_git_follow=follow)

    _, timestamp = util.get_git_commit_timestamp(str(tmp_path / "page[1].md"), is_first_commit)
    assert timestamp == 1500000000


@pytest.mark.parametrize("strict, level", [(True, "WARNING"), (False, "INFO")])
def test_strict_sets_level_of_no_git_logs_message(page_history, tmp_path, strict, level):
    """Only strict mode logs warnings, which `mkdocs build --strict` turns into errors."""
    uncommitted = tmp_path / "uncommitted.md"
    uncommitted.write_text("new\n")
    util = make_util(tmp_path, strict=strict)

    with patch("time.time", return_value=BUILD_TIME), capture_plugin_logs(logging.INFO) as logs:
        assert util.get_git_commit_timestamp(str(uncommitted)) == ("", BUILD_TIME)
    [message] = logs.getvalue().splitlines()
    assert message.startswith(f"{level} ")
    assert message.endswith(f"'{uncommitted}' has no git logs, using current timestamp")


GIT_ERRORS = [
    pytest.param(InvalidGitRepositoryError("no repo"), id="no-repository"),
    pytest.param(NoSuchPathError("no path"), id="no-such-path"),
    pytest.param(GitCommandError("log", 128), id="git-command-error"),
    pytest.param(GitCommandNotFound("git", "not installed"), id="git-not-found"),
    pytest.param(RuntimeError("boom"), id="unexpected-error"),
]


@pytest.mark.parametrize("error", GIT_ERRORS)
def test_git_errors_fall_back_to_build_date(tmp_path, error):
    util = make_util(tmp_path, fallback_to_build_date=True)

    with patch.object(Util, "_get_repo", side_effect=error), patch("time.time", return_value=BUILD_TIME):
        assert util.get_git_commit_timestamp(str(tmp_path / "page.md")) == ("", BUILD_TIME)


def test_dubious_ownership_raises_despite_fallback_to_build_date(tmp_path):
    util = make_util(tmp_path, fallback_to_build_date=True)
    error = GitCommandError("rev-parse", 128, stderr="fatal: detected dubious ownership in repository")

    with patch.object(Util, "_get_repo", side_effect=error), pytest.raises(GitCommandError):
        util.get_git_commit_timestamp(str(tmp_path / "page.md"))


def test_dubious_ownership_in_path_still_falls_back(tmp_path):
    """Only git's own diagnostic counts, not the words appearing in the command line."""
    util = make_util(tmp_path, fallback_to_build_date=True)
    error = GitCommandError(["git", "log", "detected dubious ownership.md"], 128, stderr="fatal: bad revision")

    with patch.object(Util, "_get_repo", side_effect=error), patch("time.time", return_value=BUILD_TIME):
        assert util.get_git_commit_timestamp(str(tmp_path / "page.md")) == ("", BUILD_TIME)


@pytest.mark.parametrize("error", GIT_ERRORS)
def test_git_errors_raise_without_fallback_to_build_date(tmp_path, error):
    util = make_util(tmp_path, fallback_to_build_date=False)

    with patch.object(Util, "_get_repo", side_effect=error), pytest.raises(type(error)):
        util.get_git_commit_timestamp(str(tmp_path / "page.md"))
