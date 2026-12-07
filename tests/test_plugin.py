"""Unit tests for the plugin events, without running a full `mkdocs build`."""

import logging
import logging.handlers
import pickle
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from helpers import init_test_repo
from mkdocs.config import load_config
from mkdocs.structure.files import File
from mkdocs.structure.pages import Page

from mkdocs_git_revision_date_localized_plugin.dates import get_date_formats
from mkdocs_git_revision_date_localized_plugin.plugin import PACKAGE_LOGGER_NAME, _get_git_commit_timestamp_in_worker
from mkdocs_git_revision_date_localized_plugin.util import Util

PLUGIN = "git-revision-date-localized"
DATE_TYPES = ["date", "datetime", "datetime-timezone", "iso_date", "iso_datetime", "timeago", "custom"]


def load_plugin(config_file):
    """Load a config and run the plugin's on_config, like the start of a fresh `mkdocs build`."""
    config = load_config(str(config_file))
    # MkDocs reuses plugin instances across load_config() calls; start clean like `mkdocs build`
    config.plugins.on_startup(command="build", dirty=False)
    plugin = config.plugins[PLUGIN]
    config = plugin.on_config(config)
    return config, plugin


def make_project(tmp_path, plugin_config: dict | None = None, theme: dict | None = None) -> Path:
    """Write a mkdocs.yml with an empty docs dir. There is no git repository, so fall back to the build date."""
    (tmp_path / "docs").mkdir(exist_ok=True)
    mkdocs_yml = {
        "site_name": "test",
        "theme": theme or {"name": "mkdocs"},
        "plugins": [{PLUGIN: {"fallback_to_build_date": True, "strict": False, **(plugin_config or {})}}],
    }
    config_file = tmp_path / "mkdocs.yml"
    config_file.write_text(yaml.safe_dump(mkdocs_yml))
    return config_file


@pytest.mark.parametrize(
    "mkdocs_file, locale",
    [
        ("mkdocs.yml", "en"),  # Default locale of the mkdocs theme
        ("mkdocs_plugin_locale.yml", "nl"),
        ("mkdocs_theme_language.yml", "de"),
        ("mkdocs_theme_no_locale.yml", "en"),  # Default language of the material theme
        ("mkdocs_theme_locale_and_language.yml", "zh"),  # The theme's 'language' wins over its 'locale'
        ("mkdocs_theme_locale_and_language_5char.yml", "pt-BR"),  # The plugin wins over the theme
    ],
)
def test_site_locale_from_fixtures(mkdocs_file, locale):
    _, plugin = load_plugin(Path("tests/fixtures/basic_project") / mkdocs_file)
    assert plugin.config["locale"] == locale


@pytest.mark.parametrize(
    "plugin_config, theme, locale",
    [
        pytest.param({}, {"name": "mkdocs", "locale": "de"}, "de", id="theme-locale"),
        pytest.param({"locale": "nl"}, {"name": "mkdocs", "locale": "de"}, "nl", id="plugin-over-theme-locale"),
        pytest.param({"locale": "nl"}, {"name": "material", "language": "de"}, "nl", id="plugin-over-theme-language"),
    ],
)
def test_site_locale_priority(tmp_path, plugin_config, theme, locale):
    _, plugin = load_plugin(make_project(tmp_path, plugin_config, theme))
    assert plugin.config["locale"] == locale


@pytest.mark.parametrize(
    "i18n_locale, meta_locale, locale",
    [
        pytest.param("fr", "de", "fr", id="i18n-over-front-matter"),
        pytest.param(None, "de", "de", id="front-matter-over-site"),
        pytest.param(None, None, "nl", id="site"),
    ],
)
def test_page_locale_priority(tmp_path, i18n_locale, meta_locale, locale):
    _, plugin = load_plugin(make_project(tmp_path, {"locale": "nl"}))
    page = SimpleNamespace(
        file=SimpleNamespace(locale=i18n_locale),
        meta={"locale": meta_locale} if meta_locale else {},
    )
    assert plugin._get_locale(page) == locale


def test_page_meta_and_tags(tmp_path):
    """Every date the plugin computes reaches page.meta, and every tag in the markdown is replaced."""
    repo = init_test_repo(tmp_path)
    author = "Test Person <testtest@gmail.com>"
    config_file = make_project(tmp_path, {"enable_creation_date": True, "fallback_to_build_date": False})
    page_path = tmp_path / "docs/page.md"
    page_path.write_text("v1\n")
    repo.git.add(".")
    repo.git.commit(message="create", author=author, date="1500000000")
    created = repo.git.rev_parse("HEAD")
    page_path.write_text("v2\n")
    repo.git.add(".")
    repo.git.commit(message="update", author=author, date="1600000000")
    revised = repo.git.rev_parse("HEAD")
    (tmp_path / "docs/other.md").write_text("another page\n")
    repo.git.add(".")
    repo.git.commit(message="site update", author=author, date="1650000000")
    site_revised = repo.git.rev_parse("HEAD")
    (tmp_path / "other.txt").write_text("outside the docs\n")
    repo.git.add(".")
    repo.git.commit(message="outside update", author=author, date="1700000000")
    outside = repo.git.rev_parse("HEAD")
    repo.git.tag("v1.0", revised)

    config, plugin = load_plugin(config_file)
    file = File("page.md", str(tmp_path / "docs"), str(tmp_path / "site"), True)
    page = Page(title=None, file=file, config=config)
    # A hyphenated front matter locale, as written by mkdocs-static-i18n users
    page.meta = {"locale": "pt-BR"}
    variables = ["git_revision_date_localized", "git_site_revision_date_localized", "git_creation_date_localized"]
    markdown = plugin.on_page_markdown(" | ".join("{{ " + v + " }}" for v in variables), page, config, files=None)

    # The site revision date only counts commits that touch the docs dir
    expected = {
        "git_revision_date_localized": (revised, "v1.0", 1600000000),
        "git_site_revision_date_localized": (site_revised, "", 1650000000),
        "git_creation_date_localized": (created, "", 1500000000),
    }
    assert outside not in page.meta.values()
    for variable, (commit_hash, tag, timestamp) in expected.items():
        raw = get_date_formats(timestamp, locale="pt-BR")
        assert page.meta[f"{variable}_hash"] == commit_hash
        assert page.meta[f"{variable}_tag"] == tag
        assert {t: page.meta[f"{variable}_raw_{t}"] for t in DATE_TYPES} == raw
        assert raw["date"] in page.meta[variable]
    assert markdown == " | ".join(page.meta[v] for v in variables)
    assert get_date_formats(1600000000, locale="pt-BR")["date"] == "13 de setembro de 2020"


def test_timeago_assets(tmp_path):
    """type: timeago needs its javascript and css on every page, and in the built site."""
    config, plugin = load_plugin(make_project(tmp_path, {"type": "timeago"}))

    assert [str(js) for js in config["extra_javascript"]][:2] == ["js/timeago.min.js", "js/timeago_mkdocs_material.js"]
    assert config["extra_css"][0] == "css/timeago.css"

    plugin.on_post_build(config=config)
    for asset in ["js/timeago.min.js", "js/timeago_mkdocs_material.js", "css/timeago.css"]:
        assert (Path(config["site_dir"]) / asset).stat().st_size > 0


def test_no_timeago_assets_for_other_types(tmp_path):
    config, plugin = load_plugin(make_project(tmp_path, {"type": "date"}))

    assert not config["extra_javascript"]
    assert not config["extra_css"]
    plugin.on_post_build(config=config)
    assert not (Path(config["site_dir"]) / "js").exists()


@pytest.mark.parametrize("strict, level", [(True, logging.WARNING), (False, logging.INFO)])
def test_worker_collects_log_records(tmp_path, strict, level):
    """
    A worker returns its log records instead of logging them through handlers it
    inherited (fork), and leaves the logger as it found it, for the next task in the pool.
    """
    repo = init_test_repo(tmp_path)
    repo.git.commit(message="init", allow_empty=True)
    page = tmp_path / "page.md"
    page.write_text("# Uncommitted\n")
    util = Util(config={"strict": strict}, mkdocs_dir=str(tmp_path))

    inherited = logging.handlers.BufferingHandler(capacity=100)
    logging.getLogger("mkdocs").addHandler(inherited)
    package_logger = logging.getLogger(PACKAGE_LOGGER_NAME)
    state = (list(package_logger.handlers), package_logger.propagate, package_logger.level)
    try:
        (commit_hash, _), records = _get_git_commit_timestamp_in_worker(util, str(page), False, logging.INFO)
    finally:
        logging.getLogger("mkdocs").removeHandler(inherited)

    assert commit_hash == ""
    assert not inherited.buffer
    assert (list(package_logger.handlers), package_logger.propagate, package_logger.level) == state
    assert [(r.name, r.levelno) for r in records] == [(f"{PACKAGE_LOGGER_NAME}.util", level)]
    assert records[0].getMessage() == (
        f"mkdocs_git_revision_date_localized_plugin: '{page}' has no git logs, using current timestamp"
    )


def test_worker_log_records_pickle(tmp_path):
    """
    Records with a traceback or arguments that do not pickle still reach the main
    process, with their message and traceback as text.
    """
    util_logger = logging.getLogger(f"{PACKAGE_LOGGER_NAME}.util")

    def log_with_traceback(self, path, is_first_commit=False):
        try:
            raise ValueError("bad value")
        except ValueError:
            util_logger.exception("lock %s failed", threading.Lock())
        return "", 0

    util = Util(config={"strict": True}, mkdocs_dir=str(tmp_path))
    with patch.object(Util, "get_git_commit_timestamp", log_with_traceback):
        _, records = _get_git_commit_timestamp_in_worker(util, str(tmp_path / "page.md"), False, logging.INFO)

    [record] = pickle.loads(pickle.dumps(records))
    formatted = logging.Formatter("%(message)s").format(record)
    assert formatted.startswith("lock <unlocked _thread.lock object")
    assert "Traceback (most recent call last)" in formatted
    assert "ValueError: bad value" in formatted


def test_worker_exceptions_carry_log_records(tmp_path):
    """The main process logs what a failing worker logged, then raises its exception."""
    util = Util(config={"strict": True}, mkdocs_dir=str(tmp_path))
    with patch.object(Util, "_get_repo", side_effect=RuntimeError("boom")), pytest.raises(RuntimeError) as err:
        _get_git_commit_timestamp_in_worker(util, str(tmp_path / "page.md"), False, logging.INFO)

    assert [(r.levelno, "boom" in r.getMessage()) for r in err.value.log_records] == [(logging.ERROR, True)]
