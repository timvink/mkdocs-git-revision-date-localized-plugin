# Customize a theme

You can [customize an existing theme](https://www.mkdocs.org/user-guide/styling-your-docs/#customizing-a-theme) by overriding blocks or partials. You might want to do this because your theme is not natively supported, or you would like more control on the formatting. Below are some examples to help get you started.

## Example: default `mkdocs` theme

To add a revision date to the default `mkdocs` theme, add an `overrides` folder to your `docs` folder and update your `mkdocs.yml` file.
Then you can extend the base `mkdocs` theme by adding a new file `docs/overrides/content.html`:

=== ":octicons-file-code-16: mkdocs.yml"

    ```yaml
    theme:
        name: mkdocs
        custom_dir: docs/overrides
    ```

=== ":octicons-file-code-16: docs/overrides/content.html"

    ```html
    <!-- Overwrites content.html base mkdocs theme, taken from mkdocs 1.6.1,
    https://github.com/mkdocs/mkdocs/blob/1.6.1/mkdocs/themes/mkdocs/content.html -->

    {% if page.meta.source %}
        <div class="source-links">
        {% for filename in page.meta.source %}
            <span class="label label-primary">{{ filename }}</span>
        {% endfor %}
        </div>
    {% endif %}

    {{ page.content }}

    <!-- This section adds support for localized revision dates -->
    {% if page and page.meta.git_revision_date_localized %}
        <small>Last update: {{ page.meta.git_revision_date_localized }}</small>
    {% endif %}
    {% if page and page.meta.git_creation_date_localized %}
        <small>Created: {{ page.meta.git_creation_date_localized }}</small>
    {% endif %}
    ```

## Example: `mkdocs-material` theme

[mkdocs-material](https://squidfunk.github.io/mkdocs-material/) has built-in support for `git_revision_date_localized` and `git_creation_date_localized`. You can see that when viewing their [`source-file.html`](https://github.com/squidfunk/mkdocs-material/blob/9.8.2/src/templates/partials/source-file.html) partial.

If you want, you can customize further by [extending the mkdocs-material theme](https://squidfunk.github.io/mkdocs-material/customization/#extending-the-theme) and overriding the `source-file.html` partial. The override below is the partial from mkdocs-material 9.8.2, unchanged except for one comment that marks where the plugin's variables are used. Material strips the HTML comments when it builds its theme, but your override keeps them, so they show up in the page source. To avoid that, change them to Jinja comments (`{# ... #}`). Keep the license notice, which the MIT license requires in copies:

=== ":octicons-file-code-16: mkdocs.yml"

    ```yaml
    theme:
        name: 'material'
        custom_dir: docs/overrides
    ```

=== ":octicons-file-code-16: docs/overrides/partials/source-file.html"

    ```html
    <!--
      Copyright (c) 2016-2025 Martin Donath <martin.donath@squidfunk.com>

      Permission is hereby granted, free of charge, to any person obtaining a copy
      of this software and associated documentation files (the "Software"), to
      deal in the Software without restriction, including without limitation the
      rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
      sell copies of the Software, and to permit persons to whom the Software is
      furnished to do so, subject to the following conditions:

      The above copyright notice and this permission notice shall be included in
      all copies or substantial portions of the Software.

      THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
      IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
      FITNESS FOR A PARTICULAR PURPOSE AND NON-INFRINGEMENT. IN NO EVENT SHALL THE
      AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
      LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
      FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
      IN THE SOFTWARE.
    -->

    <!-- Render date of last update -->
    {% macro render_updated(date) %}
      <span class="md-source-file__fact">
        <span class="md-icon" title="{{ lang.t('source.file.date.updated') }}">
          {% include ".icons/material/clock-edit-outline.svg" %}
        </span>
        {{ date }}
      </span>
    {% endmacro %}

    <!-- Render date of creation -->
    {% macro render_created(date) %}
      <span class="md-source-file__fact">
        <span class="md-icon" title="{{ lang.t('source.file.date.created') }}">
          {% include ".icons/material/clock-plus-outline.svg" %}
        </span>
        {{ date }}
      </span>
    {% endmacro %}

    <!-- ---------------------------------------------------------------------- -->

    <!-- Render authors -->
    {% macro render_authors(authors) %}
      {% set git_authors = config.plugins["git-authors"] %}
      <span class="md-source-file__fact">
        <span class="md-icon" title="{{ lang.t('source.file.contributors') }}">
          {% if authors | length == 1 %}
            {% include ".icons/material/account.svg" %}
          {% else %}
            {% include ".icons/material/account-group.svg" %}
          {% endif %}
        </span>
        <nav>
          {% for author in authors %}
            {%- if git_authors.config.show_email_address %}
            <a href="mailto:{{ author.email }}">
              {{- author.name -}}
            </a>
            {%- else -%}
              {{- author.name -}}
            {% endif -%}
            {%- if loop.revindex > 1 %}, {% endif -%}
          {% endfor %}
        </nav>
      </span>
    {% endmacro %}

    <!-- ---------------------------------------------------------------------- -->

    <!-- Render committers from GitHub -->
    {% macro render_committers_github(title) %}
      <span class="md-icon" title="{{ lang.t('source.file.contributors') }}">
        {% include ".icons/material/github.svg" %}
      </span>
      <span>{{ title }}</span>
    {% endmacro %}

    <!-- Render committers from GitLab -->
    {% macro render_committers_gitlab(title) %}
      <span class="md-icon" title="{{ lang.t('source.file.contributors') }}">
        {% include ".icons/material/gitlab.svg" %}
      </span>
      <span>{{ title }}</span>
    {% endmacro %}

    <!-- Render committers -->
    {% macro render_committers(authors) %}
      <span class="md-source-file__fact">
        {% if committers_source == "gitlab" %}
          {{ render_committers_gitlab("GitLab") }}
        {% else %}
          {{ render_committers_github("GitHub") }}
        {% endif %}
        <nav>
          {% for author in authors[:4] %}
            <a
              href="{{ author.url }}"
              class="md-author"
              title="@{{ author.login }}"
            >
              {% set separator = "&" if "?" in author.avatar else "?" %}
              <img
                src="{{ author.avatar }}{{ separator }}size=72"
                alt="{{ author.name or 'GitHub user' }}"
              />
            </a>
          {% endfor %}

          <!-- More authors -->
          {% set more = authors[4:] | length %}
          {% if more > 0 %}
            {% if page.edit_url %}
              <a
                href="{{ page.edit_url | replace('edit', 'blob') }}"
                class="md-author md-author--more"
              >
                +{{ more }}
              </a>
            {% else %}
              <span class="md-author md-author--more">
                +{{ more }}
              </span>
            {% endif %}
          {% endif %}
        </nav>
      </span>
    {% endmacro %}

    <!-- ---------------------------------------------------------------------- -->

    {# mkdocs-git-revision-date-localized-plugin: the page.meta.git_*_localized
       variables below hold the dates this plugin adds #}
    <!-- Determine date of last update -->
    {% if page.meta %}
      {% if page.meta.git_revision_date_localized %}
        {% set updated = page.meta.git_revision_date_localized %}
      {% elif page.meta.revision_date %}
        {% set updated = page.meta.revision_date %}
      {% endif %}

      <!-- Determine date of creation -->
      {% if page.meta.git_creation_date_localized %}
        {% set created = page.meta.git_creation_date_localized %}
      {% endif %}
    {% endif %}

    <!-- Source file information -->
    {% if updated or created or git_info or committers %}
      <aside class="md-source-file">

        <!-- Date of last update -->
        {% if updated %}
          {{ render_updated(updated) }}
        {% endif %}

        <!-- Date of creation -->
        {% if created %}
          {{ render_created(created) }}
        {% endif %}

        <!-- Authors (git-authors plugin) -->
        {% if git_info %}
          {{ render_authors(git_info["page_authors"]) }}
        {% endif %}

        <!-- Authors (git-committers plugin) -->
        {% if committers %}
          {{ render_committers(committers) }}
        {% endif %}
      </aside>
    {% endif %}
    ```

[mkdocs-material](https://squidfunk.github.io/mkdocs-material/) also supports [custom translations](https://squidfunk.github.io/mkdocs-material/setup/changing-the-language/#custom-translations) that you can use to specify alternative translations for `source.file.date.updated` ("Last update") and `source.file.date.created` ("Created"). The partial uses them as the tooltips of the icons.

## Example: List last updated pages

Let's say we want to insert a list of the last 10 updated pages into our home page.

We can use the [mkdocs template variables](https://www.mkdocs.org/dev-guide/themes/#template-variables) together with [jinja2 filters](https://jinja.palletsprojects.com/en/latest/templates/#filters) to
[extend the mkdocs-material theme](https://squidfunk.github.io/mkdocs-material/customization/#extending-the-theme). [@simbo](https://github.com/simbo) provided this example that overrides `main.html`:

=== ":octicons-file-code-16: mkdocs.yml"

    ```yaml
    theme:
        name: 'material'
        custom_dir: docs/overrides
    ```

=== ":octicons-file-code-16: docs/overrides/main.html"

    ```jinja2
    {% extends "base.html" %}
    {% block site_nav %}
    {{ super() }}
    {% if page and page.file and page.file.src_path == "index.md" %}
        <div class="md-sidebar md-sidebar--secondary" data-md-component="sidebar" data-md-type="navigation">
        <div class="md-sidebar__scrollwrap">
            <div class="md-sidebar__inner">
            <nav class="md-nav md-nav--secondary md-nav--integrated" aria-label="Recently updated" data-md-level="0">
                <div class="md-nav__title">Recently updated</div>
                <ul class="md-nav__list" data-md-scrollfix>
                {% for file in (
                    pages
                    | selectattr("page.meta.git_revision_date_localized_raw_iso_datetime")
                    | selectattr("page.meta.git_creation_date_localized_raw_iso_datetime")
                    | sort(attribute="page.title")
                    | sort(attribute="page.meta.git_creation_date_localized_raw_iso_datetime", reverse=true)
                    | sort(attribute="page.meta.git_revision_date_localized_raw_iso_datetime", reverse=true)
                    )[:10]
                %}
                    <li class="md-nav__item">
                    <a class="md-nav__link" href="{{ file.url }}" style="display:block">
                        {{ file.page.title }}
                        <br/>
                        <small>
                        <span class="git-revision-date-localized-plugin git-revision-date-localized-plugin-timeago">
                            <span class="timeago" datetime="{{ file.page.meta.git_revision_date_localized_raw_iso_datetime }}" locale="en"></span>
                        </span>
                        </small>
                    </a>
                    </li>
                {% endfor %}
                </ul>
            </nav>
            </div>
        </div>
        </div>
    {% endif %}
    {% endblock %}
    ```

## Example: Populate `sitemap.xml`

Having a correct lastmod in your `sitemap.xml` is important for SEO, as it indicates to Search engines when to re-index pages, see [this blog from Bing](https://blogs.bing.com/webmaster/february-2023/The-Importance-of-Setting-the-lastmod-Tag-in-Your-Sitemap).

[`@thesuperzapper`](https://github.com/thesuperzapper) shared this [override](https://squidfunk.github.io/mkdocs-material/customization/#extending-the-theme) in [mkdocs-git-revision-date-localized-plugin#120](https://github.com/timvink/mkdocs-git-revision-date-localized-plugin/issues/120):

The `+00:00` offset in this example is only correct with the default `timezone: UTC`, because the raw dates are in the [`timezone`](../options.md#timezone) you set.

```html
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{%- for file in pages -%}
    {% if not file.page.is_link and (file.page.abs_url or file.page.canonical_url) %}
    <url>
        <loc>{% if file.page.canonical_url %}{{ file.page.canonical_url|e }}{% else %}{{ file.page.abs_url|e }}{% endif %}</loc>
        {#- NOTE: we exclude `lastmod` for pages using a template, as their update time is not correctly detected #}
        {%- if not file.page.meta.template and file.page.meta.git_revision_date_localized_raw_iso_datetime %}
        <lastmod>{{ (file.page.meta.git_revision_date_localized_raw_iso_datetime + "+00:00") | replace(" ", "T") }}</lastmod>
        {%- endif %}
        <changefreq>daily</changefreq>
        {#- NOTE: You can add a priority to the front matter (meta) for a page. #}
        {#- Valid values range from 0.0 to 1.0, if no value is set the default is 0.5. #}
        {#- reference: https://www.sitemaps.org/protocol.html #}
        {%- if file.page.meta.priority %}
        <priority>{{ file.page.meta.priority }}</priority>
        {%- endif %}
    </url>
    {%- endif -%}
{% endfor %}
</urlset>
```
