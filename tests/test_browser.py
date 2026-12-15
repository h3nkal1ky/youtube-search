"""Offline Chromium tests. No YouTube connection required."""
import unittest
from threading import Event
from unittest.mock import patch
from playwright.sync_api import BrowserContext
from ytsearch.browser_search import scrape, SearchError


class ChromiumTests(unittest.TestCase):
    def run_page(self, markup, **kwargs):
        original = BrowserContext.new_page

        def fixture(context):
            page = original(context)
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=markup))
            return page

        with patch.object(BrowserContext, "new_page", fixture):
            return scrape(topic="fixture", count=1, **kwargs)

    def test_classic(self):
        rows, _, _ = self.run_page('<ytd-video-renderer><a id="video-title" href="/watch?v=abcdefghijk">Classic</a></ytd-video-renderer>')
        self.assertEqual(rows[0].title, "Classic")

    def test_delayed_modern(self):
        rows, _, _ = self.run_page("""<body><script>setTimeout(()=>document.body.innerHTML='<yt-lockup-view-model><a href="/watch?v=abcde123456">Late</a></yt-lockup-view-model>',400)</script>""")
        self.assertEqual(rows[0].video_id, "abcde123456")

    def test_cancel_before_start(self):
        stop = Event()
        stop.set()
        with self.assertRaises(SearchError):
            scrape(topic="fixture", cancelled=stop)

    def test_cancel_during_load(self):
        stop = Event()
        with self.assertRaisesRegex(SearchError, "остановлен"):
            self.run_page("<body>Loading</body>", cancelled=stop, on_progress=lambda *args: stop.set())

    def test_invalid_inputs(self):
        for params in ({"count": 0}, {"region": "ZZ"}, {"max_scrolls": 101}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                scrape(topic="fixture", **params)
