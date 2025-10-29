"""
Copyright 2019-2022 DataRobot, Inc. and its affiliates.
All rights reserved.
"""

from __future__ import annotations

import logging
import os
import posixpath
import textwrap
from collections import Counter
from typing import Mapping

from mkdocs import utils
from mkdocs.config import config_options
from mkdocs.plugins import BasePlugin
from mkdocs.structure.files import File

log = logging.getLogger("mkdocs.plugin.redirects")

LINK_NODE_TEMPLATE = """
<link rel="canonical" href="{html_url}">
"""


REDIRECT_HTML_FULL_PAGE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Redirecting...</title>
    {link_node}
    {script_node}
    <meta id="meta-refresh" http-equiv="refresh" content="">
</head>
<body>
You're being redirected to a <a id="redirect" href="">new destination</a>.
</body>
</html>
"""


def write_html(site_dir: str, source_page: str, content: str) -> None:
    """Write an HTML file in the site_dir"""
    source_path = os.path.join(site_dir, source_page)
    with open(source_path, "w", encoding="utf-8") as f:
        f.write(content)


class RedirectPlugin(BasePlugin):
    # Any options that this plugin supplies should go here.
    config_scheme = (
        ("redirect_maps", config_options.Type(dict, default={})),  # note the trailing comma
    )

    # Build a list of redirects on file generation
    def on_files(self, files, config, **kwargs):
        # Determine if 'use_directory_urls' is set
        use_directory_urls: bool = config.get("use_directory_urls")

        redirect_maps = self.config.get("redirect_maps", {})

        # Ensure no duplicate source pages
        for source_page, count in Counter(redirect_maps.keys()).items():
            if count > 1:
                log.warning("redirects plugin: source '%s' is duplicated!", source_page)

        # Ensure source pages are markdown
        for page_redirects in self.redirects.values():
            if not utils.is_markdown_file(page_redirects.get_source_page()):
                log.warning(
                    "redirects plugin: '%s' is not a valid markdown file!",
                    page_redirects.get_source_page(),
                )

        self.redirects = build_all_page_redirects(redirect_maps, use_directory_urls)

        # Build a dict of known document pages to validate against later
        self.doc_pages = {}
        for page in files.documentation_pages():  # object type: mkdocs.structure.files.File
            self.doc_pages[page.src_path.replace(os.sep, "/")] = page

    # Handles redirection for source pages that continue existing. Adds JS
    # redirection script to existing HTML.
    def on_page_content(self, html: str, page, config, files, **kwargs):
        # Find this page's PageRedirects object.
        source_page = page.file.src_path.replace(os.sep, "/")
        page_redirects = self.redirects[source_page]

        if page_redirects.has_canonical_redirect():
            # The source page exists in the output, and there is an explicit
            # canonical redirection. This will result in the source page
            # being unreachable by its bare url and it not being indexable
            # by search engines. So, emit warning.
            log.warning(
                (
                    "redirects plugin: source page '%s' exists in output but explicitly redirects to page '%s'! ",
                    "Source page may be unreachable. ",
                    "To fix, remove the explicit redirection from redirect_maps.",
                ),
                page_redirects.get_source_page(),
                page_redirects.get_canonical_page(),
            )

        # Add script node just after head node opening tag, ensures redirect
        # runs first.
        script_node = page_redirects.to_script_node()
        pre, head_opening_tag, post = html.partition("<head>")
        return f"{pre}{head_opening_tag}\n{script_node}\n{post}"

    # Handles redirection for source pages that no longer exist. Create HTML
    # files to redirect after site dir has been built.
    def on_post_build(self, config, **kwargs):
        # Walk through the redirect maps and write their HTML files
        for page_redirects in self.redirects.values():
            if self._exists(page_redirects.get_source_page()):
                # Existing pages have been dealt with in on_page_content().
                continue

            if page_redirects.has_canonical_redirect():
                # Source page no longer exists and explicit canonical
                # redirection. Add link tag.
                canonical_html_url = page_redirects.get_canonical_html_url()
                link_node = LINK_NODE_TEMPLATE.format(html_url=canonical_html_url)
            else:
                # Source page no longer exists and no explicit canonical
                # redirection. Do not add link tag and emit warning. Users who
                # want canonical redirection can explicitly set one.
                link_node = ""
                log.warning(
                    (
                        "redirects plugin: source page '%s' does not exist in output and has no explicit canonical redirect page!",
                        "Create one by adding an entry to redirect_maps from the source page to a destination page with no anchor.",
                    ),
                    page_redirects.get_source_page(),
                )

            script_node = page_redirects.to_script_node()
            redirect_html = REDIRECT_HTML_FULL_PAGE_TEMPLATE.format(
                link_node=link_node, script_node=script_node
            )
            write_html(config["site_dir"], page_redirects.get_source_page(), redirect_html)

    def _exists(self, _source_page: str) -> bool:
        # Hitting this before doc_pages exists is a programming error, so no
        # exception handling needed. Should be validated as part of development.
        return _source_page in self.doc_pages


def build_all_page_redirects(
    redirects: Mapping[str, str], use_directory_urls: bool
) -> dict[str, PageRedirects]:
    raw_anchor_maps = split_anchor_dict(redirects)
    return {
        source_page: PageRedirects(source_page, anchor_map, use_directory_urls)
        for source_page, anchor_map in raw_anchor_maps.items()
    }


def split_anchor_dict(_v: Mapping[str, str]) -> Mapping[str, dict[str, str]]:
    """
    Transforms

    {
        "foo#bar": "new",
        "foo#baz": "new",
        "qux#corge": "new",
    }

    Into

    {
        "foo": {
            "#bar": "new",
            "#baz": "new",
        },
        "qux": {
            "#corge": "new"
        }
    }
    """
    out: dict[str, dict[str, str]] = {}
    for source, destination in _v.items():
        source_page, source_anchor = _split_anchor(source)
        if source_page not in out:
            out[source_page] = {}
        anchor_map = out[source_page]
        anchor_map[source_anchor] = destination
    return out


class PageRedirects:
    CANONICAL_DESTINATION_ANCHOR = ""

    def __init__(
        self, source_page: str, anchor_map: dict[str, str], use_directory_urls: bool
    ) -> None:
        self._has_canonical_redirect: bool = self.CANONICAL_DESTINATION_ANCHOR in anchor_map

        self._source_page: str = source_page
        self._anchor_map: dict[str, str] = anchor_map
        self._use_directory_urls: bool = use_directory_urls

    def to_script_node(self, _compress: bool = True) -> str:
        anchor_html_dict = self.to_anchor_html_dict()
        node = _generate_script_node(anchor_html_dict)
        if _compress:
            node = _minify(node)
        else:
            node = textwrap.dedent(node)
        return node

    def get_source_page(self) -> str:
        return self._source_page

    def has_canonical_redirect(self) -> bool:
        return self._has_canonical_redirect

    def get_canonical_html_url(self) -> str:
        if not self.has_canonical_redirect():
            raise AssertionError
        canonical_page = self.get_canonical_page()
        return self._get_relative_html_url(self._source_page, canonical_page)

    def get_canonical_page(self) -> str:
        if not self.has_canonical_redirect():
            raise AssertionError
        return self._anchor_map[self.CANONICAL_DESTINATION_ANCHOR]

    def to_anchor_html_dict(self) -> dict[str, str]:
        return {
            source_anchor: self._get_relative_html_url(self._source_page, destination)
            for source_anchor, destination in self._anchor_map.items()
        }

    def _get_relative_html_url(self, source_page: str, destination: str) -> str:
        """Return the relative path from the old html url to the new html url"""

        source_url = _get_html_url(source_page, self._use_directory_urls)
        destination_page, destination_anchor = _split_anchor(destination)
        destination_url = _get_html_url(destination_page, self._use_directory_urls)

        relative_url = posixpath.relpath(destination_url, start=posixpath.dirname(source_url))
        if self._use_directory_urls:
            x = relative_url[::-1]
            x = x.replace("lmth.xedni", "", 1)  # index.html backwards
            relative_url = x[::-1]

        return relative_url + destination_anchor


# canonical destination URLs can have anchors
# consider the case where a page is made a subsection of another page


def _generate_script_node(anchor_html_dict: dict[str, str]) -> str:
    # Convert the anchor-html mapping into a JS object.
    object_items: list[str] = [
        f"'{source_anchor}':'{destination_html}'"
        for source_anchor, destination_html in anchor_html_dict.items()
    ]
    js_object = "{\n" + "\n  ,".join(object_items) + "\n  };"

    # Script has conditional redirection and is closure-wrapped for security.
    script = """
    <script>
        (function(){{
            var map={js_object};
            var hash=window.location.hash.substr(1);
            if (map.has(hash)) {{
                const url=map[hash];
                window.location.replace(url));

                const link = document.getElementById("redirect");
                link.href = url;

                const meta = document.getElementById("meta-refresh");
                meta.content = "0; url=" + url
            }}
        }})();
    </script>
    """
    node = script.format(js_object=js_object)
    return node


def _get_html_url(path: str, use_directory_urls: bool) -> str:
    """Return the HTML URL for a given markdown file"""

    f = File(path, "", "", use_directory_urls)
    return f.dest_path.replace(os.sep, "/")


def _split_anchor(path: str):
    """
    Returns (path, anchor)

    "path/to/file#anchor" => ("/path/to/file", "#anchor")
    "path/to/file"      => ("/path/to/file", "")
    """
    path, anchor, after = path.partition("#")
    return path, anchor + after


def _minify(js: str) -> str:
    js = "".join([line.strip() for line in js.splitlines()])
    return js.replace("\n", "")
