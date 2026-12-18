"""SSRF-resistant, bounded HTTP(S) source capture for Batch 7.

Only public DNS/IP destinations are accepted. DNS is resolved and validated,
then the socket connects directly to the validated IP (no second DNS lookup).
Redirects are manual and revalidated at every hop.
"""
from __future__ import annotations

from dataclasses import dataclass
from email.message import Message
from html.parser import HTMLParser
import hashlib
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit


MAX_URL_CHARS = 2048
MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 8
MAX_EXTRACTED_CHARS = 500_000
ALLOWED_CONTENT_TYPES = {"text/html", "text/plain", "application/xhtml+xml"}


class WebResearchError(RuntimeError):
    """Raised when a URL or web response violates fetch safety limits."""


@dataclass(frozen=True)
class CapturedSource:
    source_id: str
    url: str
    title: str
    retrieved_at: float
    content_type: str
    size: int
    sha256: str
    text: str
    links: tuple[dict, ...] = ()


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self.title_parts = []
        self.text_parts = []
        self.links = []
        self._anchor_href = None
        self._anchor_text = []

    def handle_starttag(self, tag, attrs):
        tag = tag.casefold()
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag == "a":
            attributes = dict(attrs)
            href = attributes.get("href")
            if isinstance(href, str) and len(href) <= MAX_URL_CHARS:
                self._anchor_href = href
                self._anchor_text = []
                self._anchor_class = attributes.get("class", "")
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        tag = tag.casefold()
        if tag in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._anchor_href is not None:
            label = " ".join(" ".join(self._anchor_text).split())[:256]
            if label and len(self.links) < 200:
                self.links.append({
                    "href": self._anchor_href, "title": label,
                    "class": getattr(self, "_anchor_class", ""),
                })
            self._anchor_href = None
            self._anchor_text = []
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self.text_parts.append("\n")

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._anchor_href is not None:
            self._anchor_text.append(data)
        self.text_parts.append(data)


def _normalize_url(url: str) -> tuple[str, str, int, str]:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
        raise WebResearchError("URL is empty or exceeds the limit.")
    try:
        parsed = urlsplit(url.strip())
        scheme = parsed.scheme.casefold()
        if scheme not in {"http", "https"}:
            raise WebResearchError("Only HTTP and HTTPS URLs are supported.")
        if parsed.username is not None or parsed.password is not None:
            raise WebResearchError("Credentials in URLs are not allowed.")
        if not parsed.hostname:
            raise WebResearchError("URL hostname is required.")
        host = parsed.hostname.encode("idna").decode("ascii").casefold().rstrip(".")
        port = parsed.port or (443 if scheme == "https" else 80)
        if port != (443 if scheme == "https" else 80):
            raise WebResearchError("Non-standard web ports are not allowed.")
        if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            raise WebResearchError("Local network destinations are not allowed.")
        path = parsed.path or "/"
        try:
            host_ip = ipaddress.ip_address(host)
            netloc_host = f"[{host}]" if host_ip.version == 6 else host
        except ValueError:
            netloc_host = host
        netloc = netloc_host
        if parsed.port:
            netloc = f"{netloc_host}:{port}"
        normalized = urlunsplit((scheme, netloc, path, parsed.query, ""))
        return normalized, host, port, (path + (("?" + parsed.query) if parsed.query else ""))
    except WebResearchError:
        raise
    except (ValueError, UnicodeError):
        raise WebResearchError("Invalid web URL.") from None


def _public_addresses(host: str, port: int) -> list[str]:
    try:
        literal = ipaddress.ip_address(host)
        addresses = [str(literal)]
    except ValueError:
        try:
            addresses = sorted({
                item[4][0]
                for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            })
        except OSError:
            raise WebResearchError("Unable to resolve web host.") from None
    if not addresses:
        raise WebResearchError("Web host has no usable address.")
    for address in addresses:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            raise WebResearchError("Web host returned an invalid address.") from None
        if not parsed.is_global:
            raise WebResearchError("Private, local or reserved network destinations are blocked.")
    return addresses


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host, port, timeout=timeout)
        self._pinned_address = address

    def connect(self):
        self.sock = socket.create_connection((self._pinned_address, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._pinned_address = address

    def connect(self):
        raw = socket.create_connection((self._pinned_address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def _decode_body(body: bytes, content_type: str) -> tuple[str, str, tuple[dict, ...]]:
    message = Message()
    message["content-type"] = content_type
    charset = message.get_content_charset() or "utf-8"
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    if content_type.split(";", 1)[0].strip().casefold() in {"text/html", "application/xhtml+xml"}:
        parser = _TextExtractor()
        try:
            parser.feed(decoded)
            parser.close()
        except Exception:
            raise WebResearchError("Unable to extract web page text.") from None
        title = " ".join(" ".join(parser.title_parts).split())[:256]
        text = " ".join(" ".join(parser.text_parts).split())
        links = tuple(parser.links)
    else:
        title = ""
        text = decoded
        links = ()
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS]
    return title, text, links


class WebResearchAdapter:
    """Fetch public web pages without cookies, proxies or automatic redirects."""

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT_SECONDS,
                 max_response_bytes: int = MAX_RESPONSE_BYTES):
        if type(timeout) not in (int, float) or not 1 <= timeout <= 20:
            raise ValueError("Invalid web fetch timeout.")
        if type(max_response_bytes) is not int or not 1024 <= max_response_bytes <= MAX_RESPONSE_BYTES:
            raise ValueError("Invalid web response limit.")
        self.timeout = float(timeout)
        self.max_response_bytes = max_response_bytes

    def search(self, query: str, *, limit: int = 5) -> dict:
        """Search the public DuckDuckGo HTML results page without an API key."""
        if not isinstance(query, str) or not query.strip() or len(query) > 256:
            raise WebResearchError("Search query is empty or exceeds the limit.")
        if type(limit) is not int or not 1 <= limit <= 10:
            raise WebResearchError("Invalid web search result limit.")
        search_url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query.strip()})
        source = self.fetch(search_url)
        results = []
        seen = set()
        for link in source.links:
            css_class = link.get("class", "")
            if "result__a" not in css_class and "result-link" not in css_class:
                continue
            href = link.get("href", "")
            try:
                parsed = urlsplit(href)
                if not parsed.scheme:
                    href = urljoin(source.url, href)
                    parsed = urlsplit(href)
                if parsed.hostname and (
                    parsed.hostname == "duckduckgo.com"
                    or parsed.hostname.endswith(".duckduckgo.com")
                ):
                    target = parse_qs(parsed.query).get("uddg", [None])[0]
                    if target:
                        href = target
                normalized, host, port, _target = _normalize_url(href)
                _public_addresses(host, port)
            except (ValueError, WebResearchError):
                continue
            if host == "duckduckgo.com" or host.endswith(".duckduckgo.com"):
                continue
            if normalized in seen:
                continue
            seen.add(normalized)
            results.append({"title": link.get("title", host), "url": normalized})
            if len(results) >= limit:
                break
        return {
            "query": query.strip(), "results": results,
            "search_source_id": source.source_id,
            "search_engine": "DuckDuckGo HTML",
        }

    def fetch(self, url: str) -> CapturedSource:
        current = url
        for redirect_count in range(MAX_REDIRECTS + 1):
            normalized, host, port, target = _normalize_url(current)
            address = _public_addresses(host, port)[0]
            scheme = urlsplit(normalized).scheme
            connection_class = _PinnedHTTPSConnection if scheme == "https" else _PinnedHTTPConnection
            connection = connection_class(host, port, address, self.timeout)
            try:
                connection.request("GET", target, headers={
                    "Host": (f"[{host}]" if ":" in host else host),
                    "User-Agent": "Delta-Research/1.0",
                    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                })
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    response.read(min(self.max_response_bytes, 8192))
                    if not location or redirect_count >= MAX_REDIRECTS:
                        raise WebResearchError("Web redirect limit exceeded or Location missing.")
                    current = urljoin(normalized, location)
                    continue
                if response.status < 200 or response.status >= 300:
                    raise WebResearchError(f"Web server returned HTTP {response.status}.")
                content_type = response.getheader("Content-Type", "").strip()
                media_type = content_type.split(";", 1)[0].strip().casefold()
                if media_type not in ALLOWED_CONTENT_TYPES:
                    raise WebResearchError("Unsupported web response content type.")
                encoding = response.getheader("Content-Encoding", "identity").casefold()
                if encoding not in {"", "identity"}:
                    raise WebResearchError("Compressed web responses are not supported.")
                declared = response.getheader("Content-Length")
                if declared:
                    try:
                        declared_size = int(declared)
                        if declared_size < 0:
                            raise ValueError
                        if declared_size > self.max_response_bytes:
                            raise WebResearchError("Web response exceeds the size limit.")
                    except ValueError:
                        raise WebResearchError("Invalid web response length.") from None
                body = response.read(self.max_response_bytes + 1)
                if len(body) > self.max_response_bytes:
                    raise WebResearchError("Web response exceeds the size limit.")
                title, text, links = _decode_body(body, content_type)
                if not text.strip():
                    raise WebResearchError("Web page contains no extractable text.")
                digest = hashlib.sha256(body).hexdigest()
                source_id = hashlib.sha256((normalized + "\n" + digest).encode()).hexdigest()
                return CapturedSource(
                    source_id=source_id, url=normalized, title=title or host,
                    retrieved_at=time.time(), content_type=media_type,
                    size=len(body), sha256=digest, text=text, links=links,
                )
            except WebResearchError:
                raise
            except (OSError, http.client.HTTPException, ssl.SSLError, TimeoutError):
                raise WebResearchError("Web request failed or timed out.") from None
            finally:
                connection.close()
        raise WebResearchError("Web redirect limit exceeded.")
