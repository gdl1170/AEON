"""Web acquisition integrity checks.

These tests exercise the scanner boundary without network access: repeated
cached evidence is not emitted twice, while changed content at the same URL is
new evidence. The store callback remains the only hand-off into acquisition.
"""

import asyncio

from core.web_scanner import WebScanner


def test_same_url_and_content_emitted_once_changed_content_is_new():
    emitted = []
    scanner = WebScanner(lambda _text: [1.0])
    scanner.set_store_callback(lambda **payload: emitted.append(payload))
    article = {
        "title": "Nuova evidenza",
        "main_content": "Testo web nuovo semanticamente utile.",
        "snippet": "",
        "url": "https://Example.com/page#fragment",
        "source": "Example.com",
    }

    async def fake_fetch(*_args, **_kwargs):
        return [article]

    scanner._fetch_articles = fake_fetch
    asyncio.run(scanner.scan(query="x", country="IT", max_results=1))
    asyncio.run(scanner.scan(query="x", country="IT", max_results=1))
    assert len(emitted) == 1

    article["main_content"] = "Testo web cambiato e nuovo."
    asyncio.run(scanner.scan(query="x", country="IT", max_results=1))
    assert len(emitted) == 2


def test_content_key_ignores_fragment_and_whitespace():
    first = {"url": "https://Example.com/page#one"}
    second = {"url": "https://example.com/page#two"}
    assert WebScanner._content_key(first, "A  web\npage") == WebScanner._content_key(
        second, "a web page"
    )
