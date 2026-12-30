from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    Request,
    build_opener,
)

from PIL import Image


MAX_RESPONSE_BYTES = 15 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 20
ARABFINANCE_DOMAIN = "arabfinance.com"


@dataclass(frozen=True)
class NewsArticle:
    title: str
    image: bytes


class _MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metadata: dict[str, str] = {}

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag.lower() != "meta":
            return

        attributes = dict(attrs)
        key = attributes.get("property") or attributes.get("name")
        value = attributes.get("content")
        if key and value:
            self.metadata[key.lower()] = value.strip()


class _ArabFinanceRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        file_pointer: object,
        code: int,
        message: str,
        headers: object,
        new_url: str,
    ) -> Request | None:
        _validate_arabfinance_url(urljoin(request.full_url, new_url))
        return super().redirect_request(
            request,
            file_pointer,
            code,
            message,
            headers,
            new_url,
        )


def _validate_arabfinance_url(url: str) -> None:
    parsed = urlsplit(url)
    hostname = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not (hostname == ARABFINANCE_DOMAIN or hostname.endswith(f".{ARABFINANCE_DOMAIN}"))
    ):
        raise ValueError(f"Expected an HTTPS Arab Finance URL, got: {url}")


def _read_url(url: str) -> tuple[bytes, str | None, str]:
    _validate_arabfinance_url(url)
    request = Request(url, headers={"User-Agent": "PriceReport/1.0"})
    opener = build_opener(_ArabFinanceRedirectHandler())
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            final_url = response.geturl()
            _validate_arabfinance_url(final_url)
            content = response.read(MAX_RESPONSE_BYTES + 1)
            if len(content) > MAX_RESPONSE_BYTES:
                raise ValueError(f"Arab Finance response exceeds {MAX_RESPONSE_BYTES} bytes")
            charset = response.headers.get_content_charset()
    except URLError as error:
        raise RuntimeError(f"Could not retrieve Arab Finance resource: {url}") from error
    return content, charset, final_url


def fetch_article(url: str) -> NewsArticle:
    html, charset, final_url = _read_url(url)
    parser = _MetadataParser()
    parser.feed(html.decode(charset or "utf-8", errors="replace"))

    title = parser.metadata.get("og:title")
    image_url = parser.metadata.get("og:image")
    if not title or not image_url:
        raise ValueError(f"Article is missing Open Graph title or image metadata: {url}")

    title = title.removesuffix(" | آراب فاينانس").strip()
    image_url = urljoin(final_url, image_url)
    image_data, _, _ = _read_url(image_url)
    try:
        with Image.open(BytesIO(image_data)) as image:
            image.verify()
    except (OSError, ValueError) as error:
        raise ValueError(f"Arab Finance returned an invalid article image: {image_url}") from error

    return NewsArticle(title=title, image=image_data)
