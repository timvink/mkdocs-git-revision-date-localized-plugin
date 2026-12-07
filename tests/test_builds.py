"""
Tests running builds on different fresh mkdocs projects.

Note that pytest offers a `tmp_path` fixture that we use here.
You can reproduce locally with:
>>> import tempfile
>>> from pathlib import Path
>>> tmp_path = Path(tempfile.gettempdir()) / 'pytest-testname'
>>> os.mkdir(tmp_path)

"""

# standard lib
import itertools
import logging
import os
import re
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

# other 3rd party
import git
import pytest
from click.testing import CliRunner
from helpers import capture_plugin_logs, init_test_repo, set_ci_env

# MkDocs
from mkdocs.__main__ import build_command
from mkdocs.commands.build import build
from mkdocs.config import load_config
from mkdocs.structure.files import File
from mkdocs.structure.pages import Page

from mkdocs_git_revision_date_localized_plugin.ci import is_shallow_clone
from mkdocs_git_revision_date_localized_plugin.dates import get_date_formats

# package module
from mkdocs_git_revision_date_localized_plugin.util import Util

# ##################################
# ######## Globals #################
# ##################################

# custom log level to get plugin info messages
logging.basicConfig(level=logging.INFO)


# ##################################
# ########## Helpers ###############
# ##################################


@contextmanager
def working_directory(path):
    """
    Temporarily change working directory.
    A context manager which changes the working directory to the given
    path, and then changes it back to its previous value on exit.
    Usage:
    ```python
    # Do something in original directory
    with working_directory('/my/new/path'):
        # Do something in new directory
    # Back to old directory
    ```
    """
    prev_cwd = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(prev_cwd)


def get_plugin_config_from_mkdocs(mkdocs_path) -> dict:
    # instanciate plugin
    cfg_mkdocs = load_config(mkdocs_path)

    plugins = cfg_mkdocs.get("plugins")
    plugin_loaded = plugins.get("git-revision-date-localized")

    cfg = plugin_loaded.on_config(cfg_mkdocs)
    logging.info("Fixture configuration loaded: " + str(cfg))

    if plugin_loaded.config.get("enabled"):
        assert plugin_loaded.config.get("locale") is not None, "Locale should never be None after plugin is loaded"

        logging.info("Locale '{}' determined from {}".format(plugin_loaded.config.get("locale"), mkdocs_path))
    return plugin_loaded.config


def setup_clean_mkdocs_folder(mkdocs_yml_path, output_path):
    """
    Sets up a clean mkdocs directory

    outputpath/testproject
    ├── docs/
    └── mkdocs.yml

    Args:
        mkdocs_yml_path (Path): Path of mkdocs.yml file to use
        output_path (Path): Path of folder in which to create mkdocs project

    Returns:
        testproject_path (Path): Path to test project
    """

    testproject_path = output_path / "testproject"

    # Create empty 'testproject' folder
    if os.path.exists(str(testproject_path)):
        logging.warning(
            """This command does not work on windows.
        Refactor your test to use setup_clean_mkdocs_folder() only once"""
        )
        shutil.rmtree(str(testproject_path))

    # shutil.copytree(str(Path(mkdocs_yml_path).parent), testproject_path)

    # Copy correct mkdocs.yml file and our test 'docs/'
    if "i18n" in mkdocs_yml_path:
        shutil.copytree("tests/fixtures/i18n/docs", str(testproject_path / "docs"))
    else:
        shutil.copytree("tests/fixtures/basic_project/docs", str(testproject_path / "docs"))

    shutil.copyfile("tests/fixtures/basic_project/gen_files.py", str(testproject_path / "gen_files.py"))
    shutil.copyfile(mkdocs_yml_path, str(testproject_path / "mkdocs.yml"))

    if "gen-files" in mkdocs_yml_path:
        shutil.copyfile(str(Path(mkdocs_yml_path).parent / "gen_pages.py"), str(testproject_path / "gen_pages.py"))

    # Copy monorepo files
    if "monorepo" in mkdocs_yml_path:
        shutil.copytree("tests/fixtures/monorepo", str(testproject_path), dirs_exist_ok=True)

    return testproject_path


def setup_commit_history(testproject_path):
    """
    Initializes and creates a git commit history
    in a new mkdocs testproject.

    We commit the pages one by one in order
    to create some git depth.

    Args:
        testproject_path (Path): Path to test project

    Returns:
        repo (repo): git.Repo object
    """
    assert not (testproject_path / ".git").exists()

    repo = init_test_repo(testproject_path)
    repo.git.checkout("-b", "master")
    author = "Test Person <testtest@gmail.com>"

    with working_directory(testproject_path):
        # page_with_tags contains tags we replace and test
        if os.path.exists("docs/page_with_tag.md"):
            repo.git.add("docs/page_with_tag.md")
            repo.git.commit(
                message="add homepage", author=author, date="1500854705"
            )  # Mon Jul 24 2017 00:05:05 GMT+0000

            file_name = testproject_path / "docs/page_with_tag.md"
            with open(file_name, "a") as the_file:
                the_file.write("test\n")
            repo.git.add("docs/page_with_tag.md")
            repo.git.commit(
                message="update homepage #1", author=author, date="1525475836"
            )  # 	Fri May 04 2018 23:17:16 GMT+0000

            with open(file_name, "a") as the_file:
                the_file.write("awa\n")
            repo.git.add("docs/page_with_tag.md")
            repo.git.commit(
                message="update homepage #2", author=author, date="1642911026"
            )  # 	Sun Jan 23 2022 04:10:26 GMT+0000

        if os.path.exists("docs/page_with_renamed.md"):
            bf_file_name = testproject_path / "docs/page_with_renamed.md"
            af_file_name = testproject_path / "docs/subfolder/page_with_renamed.md"
            # Since git.mv would actually remove the file, move page_with_renamed.md back to docs if it has been moved
            if af_file_name.exists():
                os.replace(af_file_name, bf_file_name)
            repo.git.add("docs/page_with_renamed.md")
            repo.git.commit(
                message="page_with_renamed.md before renamed", author=author, date="1655229469"
            )  #  Tue Jun 14 2022 17:57:49 GMT+0000
            repo.git.mv("docs/page_with_renamed.md", "docs/subfolder/page_with_renamed.md")
            repo.git.commit(
                message="page_with_renamed.md after renamed", author=author, date="1655229515"
            )  #  Tue Jun 14 2022 17:58:35 GMT+0000

        if os.path.exists("docs/first_page.md"):
            repo.git.add("docs/first_page.md")
            repo.git.commit(message="first page", author=author, date="1500854705")  # Mon Jul 24 2017 00:05:05 GMT+0000
            file_name = testproject_path / "docs/first_page.md"
            with open(file_name, "w+") as the_file:
                the_file.write("Hello\n")
            repo.git.add("docs/first_page.md")
            repo.git.commit(
                message="first page update 1", author=author, date="1519964705"
            )  # 	Fri Mar 02 2018 04:25:05 GMT+0000
            with open(file_name, "w") as the_file:
                the_file.write("# First Test Page Edited\n\nSome Lorem text")
            repo.git.add("docs/first_page.md")
            repo.git.commit(
                message="first page update 2", author=author, date="1643911026"
            )  # 	Thu Feb 03 2022 17:57:06 GMT+0000

        repo.git.add("mkdocs.yml")
        repo.git.commit(
            message="add mkdocs", author=author, date="1500854705 -0700"
        )  # Mon Jul 24 2017 00:05:05 GMT+0000

        if Path("docs/second_page.md").exists():
            repo.git.add("docs/second_page.md")
            repo.git.commit(
                message="second page", author=author, date="1643911026"
            )  # 	Thu Feb 03 2022 17:57:06 GMT+0000

        repo.git.add("docs/index.md")
        repo.git.commit(message="homepage", author=author, date="1643911026")  # 	Thu Feb 03 2022 17:57:06 GMT+0000

    return repo


def page_revision_date(html_file: Path) -> str:
    """Return the page revision date from a page built from page_with_tag.md.

    The page renders the page revision date first, and the site revision date after it.
    """
    match = re.search(r"renders as: <span[^>]*>([^<]*)</span>", html_file.read_text(encoding="utf8"))
    assert match, f"No rendered revision date found in {html_file}"
    return match.group(1)


def build_docs_setup(testproject_path):
    """
    Runs the `mkdocs build` command

    Args:
        testproject_path (Path): Path to test project

    Returns:
        command: Object with results of command
    """

    # TODO: Try specifying path in CliRunner, this function could be one-liner
    cwd = os.getcwd()
    os.chdir(str(testproject_path))

    try:
        runner = CliRunner()
        run = runner.invoke(build_command)
        os.chdir(cwd)
        return run
    except:
        os.chdir(cwd)
        raise


def validate_build(testproject_path, plugin_config: dict = {}):
    """
    Validates a build from a testproject

    Args:
        testproject_path (Path): Path to test project
    """
    assert os.path.exists(str(testproject_path / "site"))

    # Make sure index file exists
    index_file = testproject_path / "site/index.html"
    assert index_file.exists(), f"{index_file} does not exist"

    # Make sure with markdown tag has valid
    # git revision date tag
    if not plugin_config.get("enabled"):
        return

    page_with_tag = testproject_path / "site/page_with_tag/index.html"
    contents = page_with_tag.read_text(encoding="utf8")
    assert re.search(r"renders as\:\s[<span>|\w].+", contents)

    repo = Util(config=plugin_config, mkdocs_dir=testproject_path)
    commit_hash, commit_timestamp = repo.get_git_commit_timestamp(
        path=str(testproject_path / "docs/page_with_tag.md"),
        is_first_commit=False,
    )
    date_formats = repo.get_date_formats_for_timestamp(
        commit_timestamp,
        locale=plugin_config["locale"],
        add_spans=True,
    )

    searches = [x in contents for x in date_formats.values()]
    assert any(searches), "No correct revision date formats output was found"

    if plugin_config.get("enable_creation_date"):
        commit_hash, commit_timestamp = repo.get_git_commit_timestamp(
            path=str(testproject_path / "docs/page_with_tag.md"),
            is_first_commit=True,
        )
        assert commit_timestamp == 1500854705
        date_formats = repo.get_date_formats_for_timestamp(
            commit_timestamp=commit_timestamp,
            locale=plugin_config["locale"],
            add_spans=True,
        )

        searches = [x in contents for x in date_formats.values()]
        assert any(searches), "No correct creation date formats output was found"

        if os.path.exists(str(testproject_path / "docs/subfolder/page_with_renamed.md")):
            commit_hash, commit_timestamp = repo.get_git_commit_timestamp(
                path=str(testproject_path / "docs/subfolder/page_with_renamed.md"), is_first_commit=True
            )
            assert commit_timestamp == 1655229469


def validate_mkdocs_file(temp_path: str, mkdocs_yml_file: str):
    """
    Creates a clean mkdocs project
    for a mkdocs YML file, builds and validates it.

    Args:
        temp_path (PosixPath): Path to temporary folder
        mkdocs_yml_file (PosixPath): Path to mkdocs.yml file
    """
    testproject_path = setup_clean_mkdocs_folder(mkdocs_yml_path=mkdocs_yml_file, output_path=temp_path)
    setup_commit_history(testproject_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f {mkdocs_yml_file}'"
    )

    # validate build with locale retrieved from mkdocs config file
    validate_build(testproject_path, plugin_config=get_plugin_config_from_mkdocs(mkdocs_yml_file))

    return testproject_path


MKDOCS_FILES = [
    "basic_project/mkdocs_creation_date.yml",
    "basic_project/mkdocs_custom_type.yml",
    "basic_project/mkdocs_datetime.yml",
    "basic_project/mkdocs_exclude.yml",
    "basic_project/mkdocs_fallback_to_build_date.yml",
    "basic_project/mkdocs_meta.yml",
    "basic_project/mkdocs_no_parallel.yml",
    "basic_project/mkdocs_plugin_locale.yml",
    "basic_project/mkdocs.yml",
    "basic_project/mkdocs_theme_timeago_locale.yml",
    "basic_project/mkdocs_theme_language.yml",
    "basic_project/mkdocs_theme_locale_and_language_5char.yml",
    "basic_project/mkdocs_theme_locale_and_language.yml",
    "basic_project/mkdocs_theme_locale_disabled.yml",
    "basic_project/mkdocs_theme_timeago.yml",
    "basic_project/mkdocs_theme_locale.yml",
    "basic_project/mkdocs_theme_no_locale.yml",
    "basic_project/mkdocs_theme_timeago_override.yml",
    "basic_project/mkdocs_theme_timeago_instant.yml",
    "basic_project/mkdocs_timeago_locale.yml",
    "basic_project/mkdocs_timeago.yml",
    "basic_project/mkdocs_with_override.yml",
    "techdocs-core/mkdocs.yml",
    # 'i18n/mkdocs.yml'
]

INVALID_MKDOCS_FILES = [
    ("basic_project/mkdocs_unknown_type.yml", "Expected one of"),
    ("i18n/mkdocs_wrong_order.yml", "should be defined after the i18n plugin in your mkdocs.yml"),
]


# ##################################
# ########### Tests ################
# ##################################


@pytest.mark.parametrize("mkdocs_file", MKDOCS_FILES, ids=lambda x: f"mkdocs file: {x}")
def test_tags_are_replaced(tmp_path, mkdocs_file):
    """
    Make sure the {{ }} tags are replaced properly.
    """
    if sys.platform.startswith("win") and ("monorepo" in mkdocs_file or "techdocs" in mkdocs_file):
        pytest.skip("monorepo plugin windows issue (even without this plugin)")
    testproject_path = setup_clean_mkdocs_folder(mkdocs_yml_path=f"tests/fixtures/{mkdocs_file}", output_path=tmp_path)
    setup_commit_history(testproject_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f tests/fixtures/{mkdocs_file}'"
    )

    plugin_config = get_plugin_config_from_mkdocs(str(testproject_path / "mkdocs.yml"))
    tags_file = testproject_path / "site/page_with_tag/index.html"
    contents = tags_file.read_text(encoding="utf8")

    # validate the build
    validate_build(testproject_path, plugin_config=plugin_config)

    if not plugin_config.get("enabled"):
        return True

    if plugin_config.get("type") == "timeago":
        pytest.skip("Not necessary to test the JS library")

    # the revision date was in 'setup_commit_history' was set to 1642911026 (Sun Jan 23 2022 04:10:26 GMT+0000)
    # Assert {{ git_revision_date_localized }} is replaced
    date_formats_revision_date = get_date_formats(
        1642911026,
        locale=plugin_config.get("locale"),
        time_zone=plugin_config.get("timezone"),
        custom_format=plugin_config.get("custom_format"),
    )
    for k, v in date_formats_revision_date.items():
        assert v is not None

    date = date_formats_revision_date.get(plugin_config.get("type"))
    assert re.search(rf"{date}\<\/span.+", contents)

    # The last site revision was set in setup_commit_history to 1643911026 (Thu Feb 03 2022 17:57:06 GMT+0000)
    # Assert {{ git_site_revision_date_localized }} is replaced
    date_formats_revision_date = get_date_formats(
        1643911026,
        locale=plugin_config.get("locale"),
        time_zone=plugin_config.get("timezone"),
        custom_format=plugin_config.get("custom_format"),
    )
    for k, v in date_formats_revision_date.items():
        assert v is not None
    date = date_formats_revision_date.get(plugin_config.get("type"))
    assert re.search(rf"{date}\<\/span.+", contents)

    # Note {{ git_creation_date_localized }} is only replaced when configured in the config
    if plugin_config.get("enable_creation_date"):
        # The creation of page_with_tag.md was set in setup_commit_history to 1500854705 ( Mon Jul 24 2017 00:05:05 GMT+0000 )
        date_formats_revision_date = get_date_formats(
            1500854705,
            locale=plugin_config.get("locale"),
            time_zone=plugin_config.get("timezone"),
            custom_format=plugin_config.get("custom_format"),
        )
        for k, v in date_formats_revision_date.items():
            assert v is not None
        date = date_formats_revision_date.get(plugin_config.get("type"))
        assert re.search(rf"{date}\<\/span.+", contents)


def test_git_not_available(tmp_path, recwarn):
    """
    When there is no GIT repo, this should fail
    """

    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 1, "'mkdocs build' command succeeded while there is no GIT repo"

    # assert there's a no error when fallback to build date is set to true
    testproject_path = setup_clean_mkdocs_folder(
        "tests/fixtures/basic_project/mkdocs_fallback_to_build_date.yml", tmp_path
    )
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0


def test_build_material_theme(tmp_path):
    """
    When using mkdocs-material theme, test correct working
    """
    # theme set to 'material' with 'language' set to 'de'
    testproject_path = validate_mkdocs_file(tmp_path, "tests/fixtures/basic_project/mkdocs_theme_language.yml")

    # In mkdocs-material, a 'last update' should appear
    # in German because locale is set to 'de'
    index_file = testproject_path / "site/index.html"
    contents = index_file.read_text(encoding="utf8")
    assert re.search(r"Letztes Update", contents)


def test_material_theme_locale(tmp_path):
    """
    When using mkdocs-material theme, test correct working
    """
    # theme set to 'material' with 'locale' set to 'de'
    testproject_path = validate_mkdocs_file(tmp_path, "tests/fixtures/basic_project/mkdocs_theme_locale.yml")

    # In mkdocs-material, a 'last update' should appear in english instead of German
    # because material reads 'language' and not 'locale'. The dates are in English too,
    # because material's default 'language: en' takes priority over 'locale'.
    index_file = testproject_path / "site/index.html"
    contents = index_file.read_text(encoding="utf8")
    assert re.search(r"Last update", contents)


def test_material_theme_locale_disabled(tmp_path):
    """
    When using mkdocs-material theme, test correct working
    """
    # theme set to 'material' with 'locale' set to 'de'
    testproject_path = validate_mkdocs_file(tmp_path, "tests/fixtures/basic_project/mkdocs_theme_locale_disabled.yml")

    # In mkdocs-material, a 'last update' should appear
    # in english instead of German because you should use 'language' and not locale.
    # The date will be in german though
    index_file = testproject_path / "site/index.html"
    contents = index_file.read_text(encoding="utf8")
    assert re.search(r"Last update", contents) is None


def test_material_theme_no_locale(tmp_path):
    """
    When using mkdocs-material theme, test correct working
    """
    # theme set to 'material' with 'language' set to 'de'
    testproject_path = validate_mkdocs_file(tmp_path, "tests/fixtures/basic_project/mkdocs_theme_no_locale.yml")

    # In mkdocs-material, a 'last update' should appear
    # in english because default locale is set to 'en'
    index_file = testproject_path / "site/index.html"
    contents = index_file.read_text(encoding="utf8")
    assert re.search(r"Last update", contents)


@pytest.mark.parametrize("mkdocs_file, error", INVALID_MKDOCS_FILES)
def test_type_unknown(mkdocs_file, error, tmp_path):
    """
    Make sure invalid mkdocs.yml specification raise the correct errors.
    """
    testproject_path = setup_clean_mkdocs_folder(
        mkdocs_yml_path=f"tests/fixtures/{mkdocs_file}",  # mkdocs_file, # tmp_path, ,
        output_path=tmp_path,
    )
    # Setup git commit history
    assert not os.path.exists(str(testproject_path / ".git"))
    testproject_path = str(testproject_path)

    repo = init_test_repo(testproject_path)
    author = "Test Person <testtest@gmail.com>"

    with working_directory(testproject_path):
        # page_with_tags contains tags we replace and test
        repo.git.add(".")
        repo.git.commit(message="add all", author=author, date="1500854705")  # Mon Jul 24 2017 00:05:05 GMT+0000

    result = build_docs_setup(testproject_path)
    assert result.exit_code == 1

    assert error in result.output or error in str(result.exc_info[0])


def test_exclude_pages(tmp_path):
    """
    When using mkdocs-material theme, test correct working
    """
    # theme set to 'material' with 'locale' set to 'de'
    testproject_path = validate_mkdocs_file(tmp_path, "tests/fixtures/basic_project/mkdocs_exclude.yml")

    # Make sure revision date does not exist in excluded pages
    first_page = testproject_path / "site/first_page/index.html"
    contents = first_page.read_text(encoding="utf8")
    assert not re.search(r"Last update\:\s[<span class].+", contents)

    sub_page = testproject_path / "site/subfolder/page_in_subfolder/index.html"
    contents = sub_page.read_text(encoding="utf8")
    assert not re.search(r"Last update\:\s[<span class].+", contents)


def test_git_in_docs_dir(tmp_path):
    """
    In https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/pull/31
    a use case is described where `.git` dir lives in `docs/`
    """

    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)

    # Setup git repo in the 'docs' dir
    testproject_docs = str(testproject_path / "docs")
    repo = init_test_repo(testproject_docs)
    author = "Test Person <testtest@gmail.com>"

    # Change the working directory
    cwd = os.getcwd()
    os.chdir(testproject_docs)

    try:
        repo.git.add("page_with_tag.md")
        repo.git.commit(message="homepage", author=author)
        os.chdir(cwd)
    except:
        os.chdir(cwd)
        raise

    # Build project
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0
    validate_build(
        testproject_path,
        plugin_config=get_plugin_config_from_mkdocs(str(testproject_path / "mkdocs.yml")),
    )


def test_low_fetch_depth(tmp_path, monkeypatch):
    """
    A shallow clone, as CI runners often make, misses commits.
    This should log informative warnings.
    """

    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    repo = setup_commit_history(testproject_path)

    # Create a second, clean folder to clone to
    cloned_folder = str(tmp_path.parent / "clonedrepo")
    if os.path.exists(cloned_folder):
        shutil.rmtree(cloned_folder)
    # os.mkdir(cloned_folder)

    # Clone the local repo with fetch depth of 1
    repo = init_test_repo(cloned_folder)
    try:
        repo.heads.main.rename("master", force=True)
    except:
        pass
    origin = repo.create_remote("origin", str(testproject_path))
    origin.fetch(depth=1, prune=True)
    repo.create_head("master", origin.refs.master)  # create local branch "master" from remote "master"
    repo.heads.master.set_tracking_branch(origin.refs.master)  # set local "master" to track remote "master
    repo.heads.master.checkout()  # checkout local "master" to working tree

    # A shallow clone warns outside CI too, also when the tests run on a CI runner
    set_ci_env(monkeypatch)
    with capture_plugin_logs() as logs:
        result = build_docs_setup(cloned_folder)
    assert result.exit_code == 0
    assert "shallow clone" in logs.getvalue()
    assert "git fetch --unshallow" in logs.getvalue()

    # On CI the warning says how to fetch the full history there
    set_ci_env(monkeypatch, "GITLAB_CI")
    with capture_plugin_logs() as logs:
        result = build_docs_setup(cloned_folder)
    assert result.exit_code == 0
    assert "set GIT_DEPTH to 0" in logs.getvalue()

    set_ci_env(monkeypatch, "GITHUB_ACTIONS")
    with capture_plugin_logs() as logs:
        result = build_docs_setup(cloned_folder)
    assert result.exit_code == 0
    assert "set `fetch-depth: 0`" in logs.getvalue()


@pytest.mark.parametrize(
    "mkdocs_yml, aborts",
    [
        ("tests/fixtures/basic_project/mkdocs.yml", True),
        ("tests/fixtures/basic_project/mkdocs_not_strict.yml", False),
    ],
)
def test_low_fetch_depth_follows_strict(tmp_path, monkeypatch, mkdocs_yml, aborts):
    """
    The CI warning about a low fetch depth fails `mkdocs build --strict`,
    unless the plugin is set to `strict: false`, like the other fallback messages.
    """
    testproject_path = setup_clean_mkdocs_folder(mkdocs_yml, tmp_path)
    setup_commit_history(testproject_path)

    cloned_folder = tmp_path.parent / f"{tmp_path.name}-clone"
    git.Repo.clone_from(testproject_path.as_uri(), str(cloned_folder), depth=1)

    set_ci_env(monkeypatch, "GITHUB_ACTIONS")
    cwd = os.getcwd()
    os.chdir(cloned_folder)
    try:
        result = CliRunner().invoke(build_command, ["--strict"])
    finally:
        os.chdir(cwd)

    assert (result.exit_code != 0) == aborts, result.output


@pytest.mark.parametrize(
    "mkdocs_yml",
    ["tests/fixtures/basic_project/mkdocs.yml", "tests/fixtures/basic_project/mkdocs_no_parallel.yml"],
)
def test_shallow_clone_warns_once_per_repository(tmp_path, monkeypatch, mkdocs_yml):
    """
    A depth of 2 on GitHub Actions used to pass without a warning. The docs have
    pages in several folders, which must not each repeat the warning.
    """
    testproject_path = setup_clean_mkdocs_folder(mkdocs_yml, tmp_path)
    setup_commit_history(testproject_path)
    cloned_folder = tmp_path.parent / f"{tmp_path.name}-clone"
    git.Repo.clone_from(testproject_path.as_uri(), str(cloned_folder), depth=2)

    set_ci_env(monkeypatch, "GITHUB_ACTIONS")
    with capture_plugin_logs() as logs:
        result = build_docs_setup(str(cloned_folder))
    assert result.exit_code == 0
    assert logs.getvalue().count("is a shallow clone") == 1


@pytest.mark.parametrize(
    "start_method",
    [
        "spawn",
        pytest.param("fork", marks=pytest.mark.skipif(sys.platform == "win32", reason="fork is not available")),
    ],
)
@pytest.mark.parametrize(
    "mkdocs_yml, level, aborts",
    [
        ("tests/fixtures/basic_project/mkdocs.yml", "WARNING", True),
        ("tests/fixtures/basic_project/mkdocs_not_strict.yml", "INFO", False),
    ],
)
def test_parallel_processing_logs_reach_mkdocs(tmp_path, monkeypatch, start_method, mkdocs_yml, level, aborts):
    """
    Messages logged in the worker processes of parallel processing are logged by
    MkDocs once, so the warning for an uncommitted page fails `mkdocs build --strict`.
    """
    testproject_path = setup_committed_project(mkdocs_yml, tmp_path)
    (testproject_path / "docs/uncommitted.md").write_text("# Uncommitted\n")
    use_start_method(monkeypatch, start_method)

    with working_directory(testproject_path):
        result = CliRunner().invoke(build_command, ["--strict"])

    output = plain_output(result)
    if aborts:
        assert result.exit_code == 1, output
        assert "Aborted with 1 warnings in strict mode!" in output
    else:
        assert result.exit_code == 0, output
    message = "uncommitted.md' has no git logs, using current timestamp"
    assert output.count(message) == 1, output
    assert re.search(rf"{level} - mkdocs_git_revision_date_localized_plugin: '[^']*{message}", output), output


@pytest.mark.parametrize("option", ["exclude_docs", "draft_docs"])
def test_parallel_processing_skips_excluded_pages(tmp_path, monkeypatch, option):
    """Like a build without parallel processing, an uncommitted page that is not built does not warn."""
    testproject_path = setup_committed_project("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    (testproject_path / "docs/uncommitted.md").write_text("# Uncommitted\n")
    with open(testproject_path / "mkdocs.yml", "a") as f:
        f.write(f"{option}: uncommitted.md\n")

    with working_directory(testproject_path):
        result = CliRunner().invoke(build_command, ["--strict"])

    assert result.exit_code == 0, result.output
    assert "uncommitted.md" not in result.output


def setup_committed_project(mkdocs_yml, tmp_path) -> Path:
    """A test project with the commit history of setup_commit_history(), and every page committed."""
    testproject_path = setup_clean_mkdocs_folder(mkdocs_yml, tmp_path)
    repo = setup_commit_history(testproject_path)
    repo.git.add(".")
    repo.git.commit(message="commit every page")
    return testproject_path


def use_start_method(monkeypatch, start_method: str) -> None:
    """Make parallel processing start its worker processes with `start_method`."""
    import multiprocessing

    monkeypatch.setattr(multiprocessing, "Pool", multiprocessing.get_context(start_method).Pool)


def plain_output(result) -> str:
    """The output of a CliRunner result without colors, and with all whitespace as single spaces."""
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", result.output).split())


@pytest.mark.skipif(sys.platform == "win32", reason="fork is not available")
def test_parallel_processing_errors_are_logged_then_raised(tmp_path, monkeypatch):
    """
    What every worker logged is logged once, in file order, then the first exception
    aborts the build, also when later pages still finished.
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    setup_commit_history(testproject_path)
    # Forked workers inherit the patch below, spawned ones would not
    use_start_method(monkeypatch, "fork")
    get_git_commit_timestamp = Util.get_git_commit_timestamp

    def fail_for_index(self, path, is_first_commit=False):
        # index.md is the first page, subpage.md comes later and is not committed
        if path.endswith("index.md"):
            logging.getLogger("mkdocs.plugins.mkdocs_git_revision_date_localized_plugin.util").error("worker failed")
            raise RuntimeError("boom")
        return get_git_commit_timestamp(self, path, is_first_commit)

    monkeypatch.setattr(Util, "get_git_commit_timestamp", fail_for_index)
    with working_directory(testproject_path):
        result = CliRunner().invoke(build_command)

    assert isinstance(result.exception, RuntimeError), result.output
    # Raised from the traceback in the worker, like multiprocessing does
    assert "fail_for_index" in str(result.exception.__cause__)
    output = plain_output(result)
    assert output.count("worker failed") == 1, output
    assert output.count("subpage.md' has no git logs") == 1, output
    assert output.index("worker failed") < output.index("subpage.md' has no git logs")
    assert "Could not read the git history in parallel: RuntimeError: boom" in output


@pytest.mark.parametrize(
    "start_method",
    [
        "spawn",
        pytest.param("fork", marks=pytest.mark.skipif(sys.platform == "win32", reason="fork is not available")),
    ],
)
def test_parallel_processing_logs_ci_warnings_once_per_directory(tmp_path, monkeypatch, start_method):
    """Like a build without parallel processing, workers do not warn about a shallow clone again for every page."""
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    repo = setup_commit_history(testproject_path)
    for name in ["sub/a.md", "sub/b.md", "sub/c.md"]:
        (testproject_path / "docs" / name).parent.mkdir(exist_ok=True)
        (testproject_path / "docs" / name).write_text("# Page\n")
    shutil.copy("tests/fixtures/basic_project/mkdocs_no_parallel.yml", testproject_path)
    repo.git.add(".")
    repo.git.commit(message="add pages")
    cloned_folder = tmp_path.parent / f"{tmp_path.name}-clone"
    git.Repo.clone_from(testproject_path.as_uri(), str(cloned_folder), depth=1)

    set_ci_env(monkeypatch, "GITHUB_ACTIONS")
    use_start_method(monkeypatch, start_method)
    counts = []
    with working_directory(cloned_folder):
        for config_file in ["mkdocs.yml", "mkdocs_no_parallel.yml"]:
            result = CliRunner().invoke(build_command, ["--config-file", config_file])
            assert result.exit_code == 0, result.output
            counts.append(plain_output(result).count("is a shallow clone"))

    assert counts == [1, 1]


def test_mkdocs_genfiles_plugin(tmp_path):
    """
    Make sure the mkdocs-gen-files plugin works correctly.
    """
    testproject_path = setup_clean_mkdocs_folder(
        mkdocs_yml_path="tests/fixtures/mkdocs-gen-files/mkdocs.yml", output_path=tmp_path
    )
    setup_commit_history(testproject_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f tests/fixtures/mkdocs-gen-files/mkdocs.yml'"
    )

    # validate the build
    plugin_config = get_plugin_config_from_mkdocs(str(testproject_path / "mkdocs.yml"))
    validate_build(testproject_path, plugin_config)


def test_ignored_commits(tmp_path):
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_ignored_commits.yml", tmp_path)
    repo = setup_commit_history(testproject_path)

    # First test that the middle commit doesn't show up by default
    # January 23, 2022 is the date of the most recent commit
    with open(str(testproject_path / "ignored-commits.txt"), "w", encoding="utf-8") as fp:
        fp.write("")

    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0

    page_with_tag = testproject_path / "site/page_with_tag/index.html"
    contents = page_with_tag.read_text(encoding="utf8")
    assert "January 23, 2022" in contents

    # Now mark the most recent change to page_with_tag as ignored
    # May 4, 2018 is the date of the second most recent commit
    commit_hash = repo.git.log("docs/page_with_tag.md", format="%H", n=1)

    with open(str(testproject_path / "ignored-commits.txt"), "w", encoding="utf-8") as fp:
        fp.write(commit_hash)

    # should not raise warning
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0

    page_with_tag = testproject_path / "site/page_with_tag/index.html"
    contents = page_with_tag.read_text(encoding="utf8")
    assert "May 4, 2018" in contents


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="monorepo plugin did not work for me on windows (even without this plugin)"
)
def test_monorepo_compat(tmp_path):
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/monorepo/mkdocs.yml", tmp_path)
    setup_commit_history(testproject_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f tests/fixtures/monorepo/mkdocs.yml'"
    )


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="monorepo plugin did not work for me on windows (even without this plugin)"
)
def test_monorepo_compat_reverse_order(tmp_path):
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/monorepo/mkdocs_reverse_order.yml", tmp_path)
    setup_commit_history(testproject_path)
    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f tests/fixtures/monorepo/mkdocs_reverse_order.yml'"
    )


def test_genfiles_plugin(tmp_path):
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_plugin_genfiles.yml", tmp_path)
    setup_commit_history(testproject_path)

    result = build_docs_setup(testproject_path)
    assert result.exit_code == 0, (
        f"'mkdocs build' command failed with:\n{result.stdout}\nReplicate with 'uv run mkdocs serve -f tests/fixtures/basic_project/mkdocs_plugin_genfiles.yml'"
    )

    page_with_tag = testproject_path / "site/foo/index.html"
    contents = page_with_tag.read_text(encoding="utf8")
    assert "Bar, world!" in contents


def test_creation_commit_hash_is_returned(tmp_path):
    """
    The creation date lookup should report the commit hash, not an empty string.

    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/225
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    repo = setup_commit_history(testproject_path)

    util = Util(config={"strict": False}, mkdocs_dir=str(testproject_path))
    page = str(testproject_path / "docs/page_with_tag.md")

    creation_hash, creation_timestamp = util.get_git_commit_timestamp(path=page, is_first_commit=True)
    assert creation_timestamp == 1500854705
    assert creation_hash, "No commit hash returned for the creation commit"

    # It should be the commit that actually created the file, not the latest one
    with working_directory(testproject_path):
        expected = repo.git.log("docs/page_with_tag.md", format="%H", diff_filter="A").strip()
    assert creation_hash == expected

    revision_hash, _ = util.get_git_commit_timestamp(path=page, is_first_commit=False)
    assert revision_hash != creation_hash, "Creation commit should differ from the most recent commit"


def test_creation_date_hash_and_tag_in_page_meta(tmp_path):
    """The creation hash and tag should reach page.meta, so themes can use them."""
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    repo = setup_commit_history(testproject_path)

    with working_directory(testproject_path):
        creation_hash = repo.git.log("docs/page_with_tag.md", format="%H", diff_filter="A").strip()
        repo.git.tag("v1.0.0", creation_hash)

        config = load_config("mkdocs.yml")
        plugin = config["plugins"]["git-revision-date-localized"]
        plugin.on_config(config)

        file = File("page_with_tag.md", str(testproject_path / "docs"), str(testproject_path / "site"), True)
        page = Page(title=None, file=file, config=config)
        page.meta = {}
        plugin.on_page_markdown("", page, config, files=None)

    assert page.meta["git_creation_date_localized_hash"] == creation_hash
    assert page.meta["git_creation_date_localized_tag"] == "v1.0.0"
    assert page.meta["git_revision_date_localized_hash"], "No commit hash for the last revision"


def test_is_shallow_clone_outside_working_directory(tmp_path):
    """
    is_shallow_clone() should inspect the repository it is given, not the
    current working directory.

    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/226
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    setup_commit_history(testproject_path)

    shallow_folder = str(tmp_path / "shallowrepo")
    shallow_repo = init_test_repo(shallow_folder)
    origin = shallow_repo.create_remote("origin", str(testproject_path))
    origin.fetch(depth=1, prune=True)
    shallow_repo.create_head("master", origin.refs.master)
    shallow_repo.heads.master.checkout()

    full = Util(config={}, mkdocs_dir=str(testproject_path))._get_repo(str(testproject_path))
    shallow = Util(config={}, mkdocs_dir=shallow_folder)._get_repo(shallow_folder)

    # The current working directory is the repo of this plugin itself, so a
    # cwd-relative '.git/shallow' check would report False for both repos.
    assert is_shallow_clone(shallow) is True
    assert is_shallow_clone(full) is False


def test_generated_page_dates_do_not_depend_on_clock_ticks(tmp_path):
    """
    A generated page has no git history, so both of its dates come from the clock.
    Reading the clock once per date lets the creation date land a second after the
    last revision date, which logs a warning that fails `mkdocs build --strict`.

    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/231
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    setup_commit_history(testproject_path)

    with working_directory(testproject_path):
        config = load_config("mkdocs.yml")
        plugin = config["plugins"]["git-revision-date-localized"]

        file = File("generated.md", src_dir=None, dest_dir=str(testproject_path / "site"), use_directory_urls=True)
        file.generated_by = "mkdocs-gen-files"
        page = Page(title=None, file=file, config=config)
        page.meta = {}

        # Every clock read returns a later second than the one before
        clock = itertools.count(1700000000)
        with patch("time.time", side_effect=lambda: next(clock)), capture_plugin_logs() as logs:
            plugin.on_config(config)
            plugin.on_page_markdown("", page, config, files=None)

    assert "First revision timestamp is older" not in logs.getvalue()
    assert (
        page.meta["git_creation_date_localized_raw_iso_datetime"]
        == (page.meta["git_revision_date_localized_raw_iso_datetime"])
    )


def test_uncommitted_page_dates_do_not_depend_on_clock_ticks(tmp_path):
    """
    Like generated pages, a page that is not committed yet has no git history.

    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/246
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    setup_commit_history(testproject_path)
    (testproject_path / "docs/uncommitted.md").write_text("# Uncommitted\n")

    with working_directory(testproject_path):
        config = load_config("mkdocs.yml")
        plugin = config["plugins"]["git-revision-date-localized"]

        file = File(
            "uncommitted.md",
            src_dir=str(testproject_path / "docs"),
            dest_dir=str(testproject_path / "site"),
            use_directory_urls=True,
        )
        page = Page(title=None, file=file, config=config)
        page.meta = {}

        # Every clock read returns a later second than the one before
        clock = itertools.count(1700000000)
        with patch("time.time", side_effect=lambda: next(clock)), capture_plugin_logs() as logs:
            plugin.on_config(config)
            plugin.on_page_markdown("", page, config, files=None)

    assert "First revision timestamp is older" not in logs.getvalue()
    assert (
        page.meta["git_creation_date_localized_raw_iso_datetime"]
        == (page.meta["git_revision_date_localized_raw_iso_datetime"])
    )


@pytest.mark.parametrize(
    "last_revision_hash,creation_hash,warns",
    [
        # Uncommitted page: on_files() read the clock once per batch, a second apart (#246)
        pytest.param("", "", False, id="no-history"),
        # Real history where git follow found a later creation commit (#111)
        pytest.param("last", "created", True, id="git-follow-quirk"),
    ],
)
def test_creation_date_later_than_last_revision_from_parallel_batches(
    tmp_path, last_revision_hash, creation_hash, warns
):
    """
    With parallel processing, on_files() looks up both dates in separate batches.
    A creation date later than the last revision date is clamped to it, and only warns
    when git history produced it.
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    setup_commit_history(testproject_path)

    with working_directory(testproject_path):
        config = load_config("mkdocs.yml")
        plugin = config["plugins"]["git-revision-date-localized"]
        plugin.on_config(config)

        file = File("page_with_tag.md", str(testproject_path / "docs"), str(testproject_path / "site"), True)
        cache_key = str(Path(file.abs_src_path).absolute())
        plugin.last_revision_commits[cache_key] = (last_revision_hash, 1700000000)
        plugin.created_commits[cache_key] = (creation_hash, 1700000001)

        page = Page(title=None, file=file, config=config)
        page.meta = {}
        with capture_plugin_logs() as logs:
            plugin.on_page_markdown("", page, config, files=None)

    assert ("First revision timestamp is older" in logs.getvalue()) is warns
    assert page.meta["git_creation_date_localized_hash"] == last_revision_hash
    assert (
        page.meta["git_creation_date_localized_raw_iso_datetime"]
        == page.meta["git_revision_date_localized_raw_iso_datetime"]
    )


@pytest.mark.parametrize("amend", [False, True], ids=["new-commit", "amend"])
@pytest.mark.parametrize("dirty", [False, True], ids=["serve", "serve-dirty"])
def test_serve_rebuild_picks_up_new_commits(tmp_path, dirty, amend):
    """
    `mkdocs serve` keeps the plugin object across rebuilds. A commit made while
    serve runs should show up on the next rebuild, not only after a restart.
    Amending rewrites history, which takes a different path than a new commit.

    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/215
    """
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    repo = setup_commit_history(testproject_path)
    page = testproject_path / "site/page_with_tag/index.html"

    with working_directory(testproject_path):
        # Mimic mkdocs.commands.serve: on_startup runs once, then every rebuild
        # loads a fresh config that reuses the same plugin objects.
        config = load_config("mkdocs.yml")
        config.plugins.on_startup(command="serve", dirty=dirty)
        build(config, dirty=dirty)
        assert page_revision_date(page) == "January 23, 2022"

        # Mark a page the commit below does not touch, to see whether its cache entry survives
        plugin = config.plugins["git-revision-date-localized"]
        untouched_key = str((testproject_path / "docs/index.md").absolute())
        plugin.last_revision_commits[untouched_key] = ("untouched", 0)

        with open("docs/page_with_tag.md", "a") as f:
            f.write("edited while serving\n")
        repo.git.add("docs/page_with_tag.md")
        repo.git.commit(
            message="edit while serving", author="Test Person <testtest@gmail.com>", date="1700000000", amend=amend
        )

        build(load_config("mkdocs.yml"), dirty=dirty)
        assert page_revision_date(page) == "November 14, 2023"
        # The page is cached again, so later rebuilds do not ask git for it
        assert str((testproject_path / "docs/page_with_tag.md").absolute()) in plugin.last_revision_commits
        # A new commit only drops the pages it touched; rewriting history clears everything
        assert (plugin.last_revision_commits.get(untouched_key) == ("untouched", 0)) is not amend


def test_serve_rebuild_picks_up_new_commits_for_non_ascii_filenames(tmp_path):
    """git quotes non-ASCII paths by default, which must not hide them from cache invalidation."""
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs.yml", tmp_path)
    repo = setup_commit_history(testproject_path)
    author = "Test Person <testtest@gmail.com>"

    with working_directory(testproject_path):
        shutil.copy("docs/page_with_tag.md", "docs/café.md")
        repo.git.add("docs/café.md")
        repo.git.commit(message="add café", author=author, date="1600000000")

        config = load_config("mkdocs.yml")
        config.plugins.on_startup(command="serve", dirty=False)
        build(config)

        with open("docs/café.md", "a", encoding="utf8") as f:
            f.write("edited while serving\n")
        repo.git.add("docs/café.md")
        repo.git.commit(message="edit café", author=author, date="1700000000")

        build(load_config("mkdocs.yml"))

    assert page_revision_date(testproject_path / "site/café/index.html") == "November 14, 2023"


def test_serve_rebuild_picks_up_ignored_commits_changes(tmp_path):
    """Editing the ignored commits file while serving should apply on the next rebuild."""
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_ignored_commits.yml", tmp_path)
    repo = setup_commit_history(testproject_path)
    page = testproject_path / "site/page_with_tag/index.html"
    ignored_commits = testproject_path / "ignored-commits.txt"
    ignored_commits.write_text("", encoding="utf-8")

    with working_directory(testproject_path):
        config = load_config("mkdocs.yml")
        config.plugins.on_startup(command="serve", dirty=False)
        build(config)
        assert page_revision_date(page) == "January 23, 2022"

        ignored_commits.write_text(repo.git.log("docs/page_with_tag.md", format="%H", n=1), encoding="utf-8")
        build(load_config("mkdocs.yml"))
        assert page_revision_date(page) == "May 4, 2018"


@pytest.mark.parametrize(
    "mkdocs_file, expect_creation_lookups",
    [
        ("tests/fixtures/basic_project/mkdocs.yml", False),
        ("tests/fixtures/basic_project/mkdocs_creation_date.yml", True),
    ],
)
def test_creation_commits_only_looked_up_when_enabled(tmp_path, mkdocs_file, expect_creation_lookups):
    """
    Looking up creation commits runs an extra `git log` per page, so a build should
    only do it when `enable_creation_date` is set.
    """
    from mkdocs.commands.build import build

    testproject_path = setup_clean_mkdocs_folder(mkdocs_file, tmp_path)
    setup_commit_history(testproject_path)

    with working_directory(testproject_path):
        config = load_config("mkdocs.yml")
        # MkDocs reuses plugin instances across load_config() calls; start a clean
        # build like `mkdocs build` does so no commit cache leaks in from other tests
        config.plugins.on_startup(command="build", dirty=False)
        build(config)
    plugin = config["plugins"]["git-revision-date-localized"]

    assert plugin.last_revision_commits, "Last revision commits should always be looked up"
    assert bool(plugin.created_commits) is expect_creation_lookups


DAY = 86400
START = 1577836800  # 2020-01-01


def make_history_where_follow_stops_at_renames(testproject_path, repo, names, stalls=None):
    """
    Commit a page under each of names in turn, so `git log --follow` stops at every rename on git >= 2.56.0.

    Since git commit 304812ed33 ("log: improve --follow following renames for
    non-linear history", git 2.56.0), --follow stops at a rename when the parent of
    the rename commit also has an older child on a side branch that is merged after
    the file has changed too much to match its old name. The creation query
    (`--diff-filter=Ar`) then returns nothing. On older git, --follow reaches "add".
    See https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/241

    History per rename, one day apart, starting 2020-01-01 with "add" of names[0]:
        side branch from HEAD (other.txt) | rename (15 of 20 lines kept) -> rewrite -> merge side
    For a rename with stalls[i] False, only the rename commit is made, so --follow crosses it.

    Returns:
        dict: commit message -> author timestamp.
    """
    timestamps = {}
    clock = itertools.count(START, DAY)

    def commit(message, *args, merge=None):
        timestamp = next(clock)
        timestamps[message] = timestamp
        env = {"GIT_AUTHOR_DATE": f"{timestamp} +0000", "GIT_COMMITTER_DATE": f"{timestamp} +0000"}
        with repo.git.custom_environment(**env):
            if merge:
                repo.git.merge("--no-ff", merge, "-m", message)
            else:
                repo.git.commit("-m", message, *args)

    def write(path, content):
        (testproject_path / path).write_text("".join(f"{line}\n" for line in content))

    content = list(range(1, 21))
    write(names[0], content)
    write("other.txt", ["side 0"])
    repo.git.add(".")
    commit("add")
    main = repo.active_branch.name

    stalls = stalls or [True] * (len(names) - 1)
    for i, (old, new) in enumerate(itertools.pairwise(names), start=1):
        if stalls[i - 1]:
            repo.git.checkout("-b", f"side{i}")
            write("other.txt", [f"side {i}"])
            commit(f"side{i}", "-a")
            repo.git.checkout(main)

        (testproject_path / new).parent.mkdir(parents=True, exist_ok=True)
        repo.git.mv(old, new)
        # 15 of 20 lines kept: detected as a rename by the commit itself
        content = content[:15] + list(range(i * 1000, i * 1000 + 5))
        write(new, content)
        commit(f"rename{i}", "-a")
        if not stalls[i - 1]:
            continue
        # Too different from the old name for a rename between the side branch and the merge
        content = list(range(i * 1000 + 100, i * 1000 + 120))
        write(new, content)
        commit(f"rewrite{i}", "-a")
        commit(f"merge{i}", merge=f"side{i}")
    return timestamps


def _creation_and_revision(testproject_path, page, enable_git_follow=True):
    util = Util(config={"strict": True, "enable_git_follow": enable_git_follow}, mkdocs_dir=str(testproject_path))
    page = str(testproject_path / page)
    creation = util.get_git_commit_timestamp(path=page, is_first_commit=True)
    revision = util.get_git_commit_timestamp(path=page, is_first_commit=False)
    return creation, revision


@pytest.fixture
def project_with_repo(tmp_path):
    testproject_path = setup_clean_mkdocs_folder("tests/fixtures/basic_project/mkdocs_creation_date.yml", tmp_path)
    repo = init_test_repo(testproject_path)
    with working_directory(testproject_path):
        yield testproject_path, repo


def test_creation_date_not_after_revision_when_follow_stops_at_rename(project_with_repo):
    """The creation date comes from git history, not the build time, so --strict builds pass."""
    testproject_path, repo = project_with_repo
    timestamps = make_history_where_follow_stops_at_renames(testproject_path, repo, ["docs/old.md", "docs/new.md"])
    (_, creation_timestamp), (_, revision_timestamp) = _creation_and_revision(testproject_path, "docs/new.md")

    assert creation_timestamp <= revision_timestamp == timestamps["rewrite1"]

    with capture_plugin_logs() as logs:
        build(load_config("mkdocs.yml"))
    assert "docs/new.md" not in logs.getvalue()
    assert "First revision timestamp is older" not in logs.getvalue()


@pytest.mark.parametrize(
    "names,stalls",
    [
        pytest.param(["docs/old.md", "docs/new.md"], None, id="one rename"),
        # Non-ASCII and spaces: git quotes such paths unless -z is used
        pytest.param(["docs/a.md", "docs/b é.md", "docs/sub/c.md"], None, id="two renames"),
        # --follow crosses b -> c, then stops at a -> b, whose new name is b, not c
        pytest.param(["docs/a.md", "docs/b.md", "docs/c.md"], [True, False], id="crossed rename after stop"),
        # A glob pattern as a pathspec would also match the older docs/old1.md
        pytest.param(["docs/old[1].md", "docs/new.md"], None, id="glob characters"),
    ],
)
def test_creation_date_continues_past_renames_when_follow_stops(project_with_repo, names, stalls):
    """The creation date is that of the commit that added the file under its first name."""
    testproject_path, repo = project_with_repo
    # A file that only a glob pattern for "old[1].md" matches, created before it
    (testproject_path / "docs/old1.md").write_text("decoy\n")
    repo.git.add("docs/old1.md")
    with repo.git.custom_environment(GIT_AUTHOR_DATE=f"{START - DAY} +0000", GIT_COMMITTER_DATE=f"{START - DAY} +0000"):
        repo.git.commit("-m", "decoy")

    timestamps = make_history_where_follow_stops_at_renames(testproject_path, repo, names, stalls)
    (creation_hash, creation_timestamp), _ = _creation_and_revision(testproject_path, names[-1])

    assert creation_timestamp == timestamps["add"]
    assert creation_hash == repo.git.log("--format=%H", "--grep=^add$").strip()


def test_creation_date_without_follow_is_the_rename(project_with_repo):
    """Without enable_git_follow, a renamed page is created by the rename, and the workaround does not run."""
    testproject_path, repo = project_with_repo
    timestamps = make_history_where_follow_stops_at_renames(testproject_path, repo, ["docs/old.md", "docs/new.md"])
    with patch(
        "mkdocs_git_revision_date_localized_plugin.util.find_creation_past_renames",
        side_effect=AssertionError("workaround should not run"),
    ):
        (_, creation_timestamp), _ = _creation_and_revision(testproject_path, "docs/new.md", enable_git_follow=False)

    assert creation_timestamp == timestamps["rename1"]


def test_creation_date_of_uncommitted_page_is_build_time(project_with_repo):
    """A page with no history at all still falls back to the build time, also through the workaround."""
    testproject_path, repo = project_with_repo
    make_history_where_follow_stops_at_renames(testproject_path, repo, ["docs/old.md", "docs/new.md"])
    (testproject_path / "docs/draft.md").write_text("# Draft\n")

    before = time.time()
    (creation_hash, creation_timestamp), _ = _creation_and_revision(testproject_path, "docs/draft.md")

    assert creation_hash == ""
    assert creation_timestamp >= int(before)
