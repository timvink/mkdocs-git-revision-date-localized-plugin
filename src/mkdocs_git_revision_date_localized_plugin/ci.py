"""
Helper functions related to continuous integration (CI).

This is because often CI runners do not have access to full git history.
"""

import os

from git import GitCommandError
from mkdocs.plugins import get_plugin_logger

logger = get_plugin_logger(__name__)


# Environment variable each CI system sets, and how to fetch the full history there
CI_HINTS = {
    "GITLAB_CI": "On GitLab, set GIT_DEPTH to 0 in your .gitlab-ci.yml file "
    "(see https://docs.gitlab.com/ci/runners/configure_runners/#shallow-cloning).",
    "GITHUB_ACTIONS": "On GitHub Actions, set `fetch-depth: 0` for actions/checkout "
    "(see https://github.com/actions/checkout).",
    "TF_BUILD": "On Azure Pipelines, set `fetchDepth: 0` in your checkout step or turn off Shallow fetch "
    "(see https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/steps-checkout#shallow-fetch).",
    "BITBUCKET_BUILD_NUMBER": "On Bitbucket Pipelines, set `depth: full` under `clone:` "
    "(see https://support.atlassian.com/bitbucket-cloud/docs/git-clone-behavior/).",
}


def raise_ci_warnings(repo, strict: bool = True) -> None:
    """
    Warn when the repository is a shallow clone, as CI runners often make.

    A shallow clone misses older commits, so revision and creation dates can be wrong
    whatever its depth.

    Args:
        repo (GitPython.git.repo): The Git repo object.
        strict (bool): Log at WARNING level. When False, log at INFO level instead,
            like the other fallback messages of the plugin.
    """
    if not is_shallow_clone(repo):
        return

    log = logger.warning if strict else logger.info
    hint = next(
        (hint for variable, hint in CI_HINTS.items() if os.getenv(variable) is not None),
        "Fetch the full git history, for example with `git fetch --unshallow`.",
    )
    top_level = repo.rev_parse("--show-toplevel").strip()
    log(f"The git repository at '{top_level}' is a shallow clone, so revision dates might be wrong. {hint}")


def is_shallow_clone(repo) -> bool:
    """
    Determine if repository is a shallow clone.

    References & Context:
    https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/10
    https://stackoverflow.com/a/37203240/5525118

    Args:
        repo (GitPython.Repo.git): Repository

    Returns:
        bool: If a repo is shallow clone
    """
    # Ask git about the repository itself, rather than looking for a '.git/shallow'
    # relative to the current working directory. The working directory is not
    # necessarily the repository root: the repo can live in `docs/`, or be a
    # temporary checkout created by plugins such as monorepo.
    try:
        answer = repo.rev_parse("--is-shallow-repository").strip()
    except GitCommandError:
        answer = ""
    if answer in ("true", "false"):
        return answer == "true"
    # git < 2.15 (2017) has no '--is-shallow-repository' and echoes it back instead
    return os.path.exists(os.path.join(repo.rev_parse("--absolute-git-dir").strip(), "shallow"))
