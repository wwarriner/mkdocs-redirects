from __future__ import annotations

import unittest
from re import split

from mkdocs_redirects.plugin import build_all_page_redirects, split_anchor_dict


def _build_redirects(
    v: list[tuple[str, str, str, str]],
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    redirects: dict[str, str] = {}
    udu_false: dict[str, str] = {}
    udu_true: dict[str, str] = {}

    for item in v:
        source_page = item[0]
        destination_page = item[1]
        expected_use_directory_urls_false = item[2]
        expected_use_directory_urls_true = item[3]

        redirects[source_page] = destination_page
        udu_false[source_page] = expected_use_directory_urls_false
        udu_true[source_page] = expected_use_directory_urls_true

    return redirects, udu_false, udu_true


class TestPageRedirects(unittest.TestCase):
    def setUp(self) -> None:
        test_data = [
            ("explicit.md", "new.md", "new.html", "../new/"),
            ("explicit.md#anchor1", "new.md#anchor1", "new.html#anchor1", "../new/#anchor1"),
            ("explicit.md#anchor2", "other.md", "other.html", "../other/"),
            ("implicit.md#anchor3", "other.md#anchor3", "other.html#anchor3", "../other/#anchor3"),
            ("foo/explicit.md", "new.md", "new.html", "../new/"),
            ("foo/explicit.md#anchor1", "new.md#anchor1", "new.html#anchor1", "../new/#anchor1"),
            ("foo/explicit.md#anchor2", "other.md", "other.html", "../other/#anchor2"),
            (
                "foo/implicit.md#anchor3",
                "other.md#anchor3",
                "other.html#anchor3",
                "../other/#anchor3",
            ),
            ("explicit2.md", "bar/new.md", "bar/new.html", "./bar/new/"),
            (
                "explicit2.md#anchor1",
                "bar/new.md#anchor1",
                "bar/new.html#anchor1",
                "./bar/new/#anchor1",
            ),
            ("explicit2.md#anchor2", "bar/other.md", "bar/other.html", "./bar/other/#anchor2"),
            (
                "implicit2.md#anchor3",
                "bar/other.md#anchor3",
                "bar/other.html#anchor3",
                "./bar/other/#anchor3",
            ),
            ("foo/explicit.md", "bar/new.md", "bar/new.html", "../bar/new/"),
            (
                "foo/explicit.md#anchor1",
                "bar/new.md#anchor1",
                "bar/new.html#anchor1",
                "../bar/new/#anchor1",
            ),
            ("foo/explicit.md#anchor2", "bar/other.md", "bar/other.html", "../bar/other/#anchor2"),
            (
                "foo/implicit.md#anchor3",
                "bar/other.md#anchor3",
                "bar/other.html#anchor3",
                "../bar/other/#anchor3",
            ),
        ]

        redirects, udu_true, udu_false = _build_redirects(test_data)
        self.page_redirects_false = build_all_page_redirects(redirects, False)
        self.page_redirects_true = build_all_page_redirects(redirects, True)
        self.udu_true = split_anchor_dict(udu_true)
        self.udu_false = split_anchor_dict(udu_false)

    def test_split_anchor_dict(self):
        v = {
            "foo.md#bar": "new.md",
            "foo.md#baz": "new.md",
            "qux.md#corge": "new.md",
        }
        actual = split_anchor_dict(v)
        expected = {
            "foo.md": {
                "#bar": "new.md",
                "#baz": "new.md",
            },
            "qux.md": {"#corge": "new.md"},
        }
        self.assertEqual(actual, expected)

    def test_build_all_page_redirects(self):
        v = {
            "foo.md#bar": "new.md",
            "foo.md#baz": "new.md",
            "qux.md#corge": "new.md",
        }
        redirects = build_all_page_redirects(v, True)
        actual = {k: v.to_anchor_html_dict() for k, v in redirects.items()}
        expected = {
            "foo.md": {
                "#bar": "../new/",
                "#baz": "../new/",
            },
            "qux.md": {"#corge": "../new/"},
        }
        self.assertEqual(actual, expected)

        redirects = build_all_page_redirects(v, False)
        actual = {k: v.to_anchor_html_dict() for k, v in redirects.items()}
        expected = {
            "foo.md": {
                "#bar": "new.html",
                "#baz": "new.html",
            },
            "qux.md": {"#corge": "new.html"},
        }
        self.assertEqual(actual, expected)

    def test_to_script_node(self):
        for pr in self.page_redirects_true.values():
            print(pr.to_anchor_html_dict(), self.udu_false[pr.get_source_page()])
            self.assertEqual(pr.to_anchor_html_dict(), self.udu_false[pr.get_source_page()])

        for pr in self.page_redirects_false.values():
            self.assertEqual(pr.to_anchor_html_dict(), self.udu_true[pr.get_source_page()])

    def test_get_source_page(self):
        pass

    def test_is_canonical_explicit(self):
        pass

    def test_get_canonical_html_url(self):
        pass

    def test_get_canonical_page(self):
        pass
