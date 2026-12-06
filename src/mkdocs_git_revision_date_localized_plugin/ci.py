"""
Helper functions related to continuous integration (CI).

This is because often CI runners do not have access to full git history.
"""

import os

from git import GitCommandError
from mkdocs.plugins import get_plugin_logger

logger = get_plugin_logger(__name__)


def raise_ci_warnings(repo, strict: bool = True) -> None:
    """
    Raise warnings when users use plugin on CI build runners.

    Args:
        repo (GitPython.git.repo): The Git repo object.
        strict (bool): Log at WARNING level. When False, log at INFO level instead,
            like the other fallback messages of the plugin.
    """
    if not is_shallow_clone(repo):
        return None

    log = logger.warning if strict else logger.info

    n_commits = commit_count(repo)

    # Gitlab Runners
    if os.getenv("GITLAB_CI") is not None and n_commits < 50:
        # Default is GIT_DEPTH of 50 for gitlab
        log(
            """
                Running on a GitLab runner might lead to wrong
                Git revision dates due to a shallow git fetch depth.

                Make sure to set GIT_DEPTH to 0 in your .gitlab-ci.yml file
                (see https://docs.gitlab.com/ee/user/project/repository/monorepos/index.html#shallow-cloning).
                """
        )

    # Github Actions
    elif os.getenv("GITHUB_ACTIONS") is not None and n_commits == 1:
        # See also https://docs.github.com/en/actions/learn-github-actions/variables#default-environment-variables
        # Default is fetch-depth of 1 for github actions
        log(
            """
                Running on GitHub Actions might lead to wrong
                Git revision dates due to a shallow git fetch depth.

                Try setting `fetch-depth: 0` in your GitHub Action.
                See https://github.com/actions/checkout for more information.
                """
        )

    # Azure Devops Pipeline, which sets TF_BUILD. New pipelines fetch with a depth of 1 by default.
    elif os.getenv("TF_BUILD") is not None:
        log(
            """
                Running on Azure pipelines with limited
                fetch-depth might lead to wrong git revision dates due to a shallow git fetch depth.

                Set `fetchDepth: 0` in your checkout step, or turn off Shallow fetch in the pipeline settings
                (see https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/steps-checkout#shallow-fetch).
                """
        )

    # Bitbucket pipelines
    elif os.getenv("BITBUCKET_BUILD_NUMBER") is not None and n_commits < 50:
        # Default is fetch-depth of 50 for bitbucket pipelines
        log(
            """
                Running on bitbucket pipelines might lead to wrong
                Git revision dates due to a shallow git fetch depth.

                Try setting "clone: depth" to "full" in your pipeline
                (see https://support.atlassian.com/bitbucket-cloud/docs/configure-bitbucket-pipelinesyml/
                and search 'depth').
                """
        )


def commit_count(repo) -> int:
    """
    Determine the number of commits in a repository.

    Args:
        repo (GitPython.Repo.git): Repository.

    Returns:
        count (int): Number of commits.
    """
    return int(repo.rev_list("--count", "HEAD"))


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
