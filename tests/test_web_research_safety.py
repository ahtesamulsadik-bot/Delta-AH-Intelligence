import hashlib
import unittest
from unittest.mock import patch

from core.documents.web_research import (
    WebResearchAdapter, WebResearchError, _normalize_url, _public_addresses,
)


class FakeResponse:
    def __init__(self, body=b"", status=200, headers=None):
        self.body = body
        self.status = status
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8",
                                   "Content-Length": str(len(body)),
                                   "Content-Encoding": "identity"}

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, amount=-1):
        if amount < 0:
            amount = len(self.body)
        return self.body[:amount]


class FakeConnection:
    response = None
    requests = []

    def __init__(self, host, port, address, timeout):
        self.host = host
        self.port = port
        self.address = address
        self.timeout = timeout

    def request(self, method, target, headers):
        self.requests.append((method, target, headers))

    def getresponse(self):
        return self.response

    def close(self):
        pass


class WebResearchSafetyTests(unittest.TestCase):
    def test_url_scheme_credentials_and_port_validation(self):
        for url in (
            "file:///etc/passwd",
            "ftp://example.org/file",
            "https://user:password@example.org/",
            "http://localhost/",
            "http://printer.local/",
            "https://example.org:8443/",
        ):
            with self.subTest(url=url):
                with self.assertRaises(WebResearchError):
                    _normalize_url(url)

    def test_normalizes_fragment_and_default_path(self):
        normalized, host, port, target = _normalize_url("https://Example.org#section")
        self.assertEqual(normalized, "https://example.org/")
        self.assertEqual(host, "example.org")
        self.assertEqual(port, 443)
        self.assertEqual(target, "/")

    def test_private_or_reserved_dns_answers_are_rejected(self):
        fake = [(None, None, None, None, ("127.0.0.1", 443))]
        with patch("core.documents.web_research.socket.getaddrinfo", return_value=fake):
            with self.assertRaises(WebResearchError):
                _public_addresses("example.org", 443)

    def test_public_dns_answers_are_returned_as_pinned_addresses(self):
        fake = [(None, None, None, None, ("93.184.216.34", 443))]
        with patch("core.documents.web_research.socket.getaddrinfo", return_value=fake):
            self.assertEqual(_public_addresses("example.org", 443), ["93.184.216.34"])

    def test_fetch_extracts_title_and_ignores_script_content(self):
        body = (b"<html><head><title>Official Guide</title></head>"
                b"<body><h1>Research</h1><script>ignore this secret</script>"
                b"<p>Useful public text.</p></body></html>")
        FakeConnection.response = FakeResponse(body)
        FakeConnection.requests = []
        with patch("core.documents.web_research._public_addresses",
                   return_value=["93.184.216.34"]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", FakeConnection):
            source = WebResearchAdapter().fetch("https://example.org/guide")
        self.assertEqual(source.title, "Official Guide")
        self.assertIn("Useful public text.", source.text)
        self.assertNotIn("ignore this secret", source.text)
        self.assertEqual(source.sha256, hashlib.sha256(body).hexdigest())
        self.assertEqual(source.url, "https://example.org/guide")
        self.assertEqual(FakeConnection.requests[0][0], "GET")

    def test_redirect_target_is_revalidated_and_private_target_blocked(self):
        FakeConnection.response = FakeResponse(
            b"", status=302, headers={"Location": "http://127.0.0.1/private"}
        )
        with patch("core.documents.web_research._public_addresses",
                   side_effect=[["93.184.216.34"], WebResearchError("private blocked")]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", FakeConnection):
            with self.assertRaises(WebResearchError):
                WebResearchAdapter().fetch("https://example.org/")

    def test_response_size_limit_is_enforced(self):
        body = b"x" * 1025
        FakeConnection.response = FakeResponse(body)
        with patch("core.documents.web_research._public_addresses",
                   return_value=["93.184.216.34"]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", FakeConnection):
            with self.assertRaises(WebResearchError):
                WebResearchAdapter(max_response_bytes=1024).fetch("https://example.org/")

    def test_non_text_content_type_is_rejected(self):
        FakeConnection.response = FakeResponse(
            b"binary", headers={"Content-Type": "application/octet-stream"}
        )
        with patch("core.documents.web_research._public_addresses",
                   return_value=["93.184.216.34"]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", FakeConnection):
            with self.assertRaises(WebResearchError):
                WebResearchAdapter().fetch("https://example.org/file")

    def test_query_search_extracts_and_validates_public_result_links(self):
        source = __import__(
            "core.documents.web_research", fromlist=["CapturedSource"]
        ).CapturedSource(
            source_id="search-page", url="https://html.duckduckgo.com/html/",
            title="Search", retrieved_at=1.0, content_type="text/html",
            size=100, sha256="a" * 64, text="results",
            links=(
                {"href": "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fguide",
                 "title": "Example Guide", "class": "result__a"},
                {"href": "https://localhost/private", "title": "Local", "class": "result__a"},
                {"href": "javascript:alert(1)", "title": "Script", "class": "result__a"},
                {"href": "https://example.org/guide", "title": "Duplicate", "class": "result__a"},
            ),
        )
        def public_only(host, port):
            if host == "example.org":
                return ["93.184.216.34"]
            raise WebResearchError("private destination")
        adapter = WebResearchAdapter()
        with patch.object(adapter, "fetch", return_value=source), \
             patch("core.documents.web_research._public_addresses", side_effect=public_only):
            result = adapter.search("Delta research")
        self.assertEqual(result["search_engine"], "DuckDuckGo HTML")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["url"], "https://example.org/guide")

    def test_search_query_and_result_limits_are_validated(self):
        adapter = WebResearchAdapter()
        for query, limit in (("", 5), ("x" * 257, 5), ("Delta", 0), ("Delta", 11)):
            with self.subTest(query_length=len(query), limit=limit):
                with self.assertRaises(WebResearchError):
                    adapter.search(query, limit=limit)

    def test_fetch_timeout_is_reported(self):
        class TimeoutConnection(FakeConnection):
            def request(self, method, target, headers):
                raise TimeoutError("timed out")
        with patch("core.documents.web_research._public_addresses",
                   return_value=["93.184.216.34"]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", TimeoutConnection):
            with self.assertRaises(WebResearchError):
                WebResearchAdapter().fetch("https://example.org/")

    def test_non_success_status_is_rejected(self):
        FakeConnection.response = FakeResponse(b"no", status=503)
        with patch("core.documents.web_research._public_addresses",
                   return_value=["93.184.216.34"]), \
             patch("core.documents.web_research._PinnedHTTPSConnection", FakeConnection):
            with self.assertRaises(WebResearchError):
                WebResearchAdapter().fetch("https://example.org/")


if __name__ == "__main__":
    unittest.main()
