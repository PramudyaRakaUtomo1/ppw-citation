import unittest
import urllib.error
import urllib.request
from unittest.mock import Mock, patch

import server


class UrlValidationTests(unittest.TestCase):
    def test_canonicalize_removes_fragment_and_normalizes_host(self):
        self.assertEqual(
            server.canonicalize_url("HTTPS://Example.COM/path#section"),
            "https://example.com/path",
        )

    def test_canonicalize_escapes_spaces_in_path_and_query(self):
        self.assertEqual(
            server.canonicalize_url(
                "https://example.com/assets/Pengumuman UPA Bahasa.jpeg"
                "?title=UPA Bahasa#preview"
            ),
            "https://example.com/assets/Pengumuman%20UPA%20Bahasa.jpeg"
            "?title=UPA%20Bahasa",
        )

    def test_canonicalize_rejects_non_web_and_nonstandard_ports(self):
        for url in ("file:///etc/passwd", "https://example.com:8443/"):
            with self.subTest(url=url), self.assertRaises(server.CrawlError):
                server.canonicalize_url(url)

    def test_site_domain_uses_public_suffix_and_private_suffix_rules(self):
        self.assertEqual(
            server.site_domain_for_host("www2.trunojoyo.ac.id"),
            "trunojoyo.ac.id",
        )
        self.assertEqual(server.site_domain_for_host("alice.github.io"), "alice.github.io")

    def test_same_site_check_accepts_subdomains_and_rejects_external_links(self):
        self.assertEqual(
            server.ensure_same_site(
                "https://news.trunojoyo.ac.id/page", "trunojoyo.ac.id"
            ),
            "https://news.trunojoyo.ac.id/page",
        )
        with self.assertRaises(server.CrawlError):
            server.ensure_same_site(
                "https://trunojoyo.ac.id.attacker.com/path", "trunojoyo.ac.id"
            )
        with self.assertRaises(server.CrawlError):
            server.ensure_same_site("https://bob.github.io/", "alice.github.io")

    @patch("server.socket.getaddrinfo")
    def test_public_host_rejects_private_dns_answers(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("203.0.113.10", 443)),
            (2, 1, 6, "", ("10.0.0.4", 443)),
        ]
        with self.assertRaises(server.CrawlError):
            server.validate_public_host("https://example.com/")

    @patch("server.validate_public_host", side_effect=server.CrawlError("IP privat"))
    def test_redirect_to_subdomain_still_validates_public_ip(self, validate_host):
        handler = server.SameSiteRedirectHandler("trunojoyo.ac.id")
        request = urllib.request.Request("https://www.trunojoyo.ac.id/")

        with self.assertRaises(urllib.error.HTTPError):
            handler.redirect_request(
                request,
                Mock(),
                302,
                "Found",
                {},
                "https://news.trunojoyo.ac.id/",
            )

        validate_host.assert_called_once_with("https://news.trunojoyo.ac.id/")

    @patch("server.validate_public_host")
    def test_redirect_escapes_spaces_before_creating_request(self, validate_host):
        handler = server.SameSiteRedirectHandler("example.com")
        request = urllib.request.Request("https://example.com/start")

        redirected = handler.redirect_request(
            request,
            Mock(),
            302,
            "Found",
            {},
            "/assets/Pengumuman UPA Bahasa.jpeg",
        )

        self.assertIsNotNone(redirected)
        self.assertEqual(
            redirected.full_url,
            "https://example.com/assets/Pengumuman%20UPA%20Bahasa.jpeg",
        )
        validate_host.assert_called_once_with(
            "https://example.com/assets/Pengumuman%20UPA%20Bahasa.jpeg"
        )


class PageRankTests(unittest.TestCase):
    def test_linked_page_ranks_above_unlinked_page(self):
        scores = server.calculate_pagerank(
            ["start", "popular", "isolated"],
            [("start", "popular"), ("popular", "start")],
        )
        self.assertGreater(scores["popular"], scores["isolated"])
        self.assertAlmostEqual(sum(scores.values()), 1.0)

    def test_empty_graph_has_no_scores(self):
        self.assertEqual(server.calculate_pagerank([], []), {})


class CrawlTests(unittest.TestCase):
    def test_crawl_follows_site_subdomains_but_not_external_links(self):
        class PermissiveRobots:
            @staticmethod
            def can_fetch(user_agent, url):
                return True

        pages = {
            "https://www.trunojoyo.ac.id/": (
                "Home",
                ["/a", "https://news.trunojoyo.ac.id/b", "https://other.example/out"],
            ),
            "https://www.trunojoyo.ac.id/a": ("A", []),
            "https://news.trunojoyo.ac.id/b": ("B", []),
        }
        robots_urls = []

        def load_host_robots(url, opener):
            robots_urls.append(url)
            return PermissiveRobots(), 1.0

        with (
            patch("server.validate_public_host") as validate_host,
            patch("server.load_robots", side_effect=load_host_robots),
            patch("server.fetch_page", side_effect=lambda url, opener: pages.get(url)),
            patch("server.time.sleep"),
        ):
            with server.JOBS_LOCK:
                server.JOBS["crawl-test"] = {
                    "attempted": 0,
                    "current": "",
                }
            try:
                result = server.crawl(
                    "https://www.trunojoyo.ac.id/", 1, "crawl-test"
                )
            finally:
                with server.JOBS_LOCK:
                    del server.JOBS["crawl-test"]

        self.assertEqual(
            {node["url"] for node in result["nodes"]},
            {
                "https://www.trunojoyo.ac.id/",
                "https://www.trunojoyo.ac.id/a",
                "https://news.trunojoyo.ac.id/b",
            },
        )
        self.assertEqual(
            result["edges"],
            [
                {
                    "source": "https://www.trunojoyo.ac.id/",
                    "target": "https://news.trunojoyo.ac.id/b",
                },
                {
                    "source": "https://www.trunojoyo.ac.id/",
                    "target": "https://www.trunojoyo.ac.id/a",
                },
            ],
        )
        self.assertEqual(
            set(robots_urls),
            {"https://www.trunojoyo.ac.id/", "https://news.trunojoyo.ac.id/b"},
        )
        validate_host.assert_any_call("https://news.trunojoyo.ac.id/b")
        self.assertNotIn(
            "https://other.example/out",
            [call.args[0] for call in validate_host.call_args_list],
        )

    def test_crawl_visits_more_than_fifty_pages_within_depth(self):
        class PermissiveRobots:
            @staticmethod
            def can_fetch(user_agent, url):
                return True

        child_urls = [
            "https://example.com/page-{}".format(index) for index in range(51)
        ]
        pages = {
            "https://example.com/": (
                "Home",
                ["/page-{}".format(index) for index in range(51)],
            )
        }
        pages.update(
            {url: ("Page {}".format(index), []) for index, url in enumerate(child_urls)}
        )

        with (
            patch("server.validate_public_host"),
            patch("server.load_robots", return_value=(PermissiveRobots(), 1.0)),
            patch("server.fetch_page", side_effect=lambda url, opener: pages.get(url)),
            patch("server.time.sleep"),
        ):
            with server.JOBS_LOCK:
                server.JOBS["unlimited-crawl-test"] = {
                    "attempted": 0,
                    "current": "",
                }
            try:
                result = server.crawl(
                    "https://example.com/", 1, "unlimited-crawl-test"
                )
            finally:
                with server.JOBS_LOCK:
                    del server.JOBS["unlimited-crawl-test"]

        self.assertEqual(len(result["nodes"]), 52)
        self.assertEqual(result["attempted"], 52)


if __name__ == "__main__":
    unittest.main()
