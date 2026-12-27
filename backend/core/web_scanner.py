from __future__ import annotations

import asyncio
import hashlib
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import numpy as np
from bs4 import BeautifulSoup

from core.error_handling import log_silent_error
from core.security import SCAN_TIMEOUT, is_allowed_scan_url

COUNTRIES = {
    "IT": {"name": "Italy", "lang": "it", "sources": ["ansa.it", "repubblica.it", "corriere.it"]},
    "US": {"name": "United States", "lang": "en", "sources": ["cnn.com", "bbc.com", "reuters.com"]},
    "UK": {"name": "United Kingdom", "lang": "en", "sources": ["bbc.co.uk", "theguardian.com"]},
    "FR": {"name": "France", "lang": "fr", "sources": ["lemonde.fr", "lefigaro.fr"]},
    "DE": {"name": "Germany", "lang": "de", "sources": ["spiegel.de", "zeit.de"]},
    "ES": {"name": "Spain", "lang": "es", "sources": ["elpais.com", "elmundo.es"]},
    "JP": {"name": "Japan", "lang": "ja", "sources": ["nhk.or.jp"]},
    "BR": {"name": "Brazil", "lang": "pt", "sources": ["globo.com", "folha.uol.com.br"]},
    "IN": {"name": "India", "lang": "en", "sources": ["timesofindia.indiatimes.com", "ndtv.com"]},
    "RU": {"name": "Russia", "lang": "ru", "sources": ["tass.com", "rt.com"]},
    "CN": {"name": "China", "lang": "zh", "sources": ["xinhuanet.com"]},
    "AU": {"name": "Australia", "lang": "en", "sources": ["abc.net.au"]},
}

SCAN_INTERVALS = {
    "manual": 0,
    "every_5s": 5,
    "every_15s": 15,
    "every_30s": 30,
    "every_1m": 60,
    "every_5m": 300,
    "every_15m": 900,
    "every_30m": 1800,
    "every_1h": 3600,
}


@dataclass
class ScanResult:
    id: str
    query: str
    country: str
    sources: List[str]
    articles: List[Dict]
    confidence: float
    error: float
    memory_items_created: int
    timestamp: float
    duration_ms: float
    total_content_length: int = 0
    links_found: int = 0


@dataclass
class ScanSchedule:
    interval_seconds: int
    countries: List[str]
    queries: List[str]
    custom_urls: List[str]
    active: bool
    last_scan: float = 0.0
    next_scan: float = 0.0
    total_scans: int = 0


class WebScanner:
    def __init__(self, embed_fn: Callable) -> None:
        self.embed_fn = embed_fn
        self.scan_history: List[ScanResult] = []
        self.schedule: Optional[ScanSchedule] = None
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self.custom_urls: List[str] = []
        self._scan_offset: int = 0
        self.topics = [
            "technology", "science", "artificial intelligence",
            "climate change", "health", "space exploration",
            "quantum computing", "renewable energy", "cybersecurity",
        ]
        self._url_cache: Dict[str, Dict] = {}
        self._cache_ttl: float = 3600.0
        self._seen_hashes: set = set()
        # Content-level emission ledger. ``_url_cache`` prevents refetching but
        # does not prevent a cached article from being submitted again on the
        # next scan. The acquisition boundary must deduplicate before invoking
        # the store callback, while still allowing changed content at the same
        # URL to produce a new evidence item.
        self._emitted_content_keys: set = set()
        self._max_retries: int = 3
        self._robots_cache: Dict[str, bool] = {}

    def add_urls(self, urls: List[str]) -> int:
        added = 0
        for url in urls:
            url = url.strip()
            if url and url not in self.custom_urls:
                self.custom_urls.append(url)
                added += 1
        return added

    def remove_url(self, url: str) -> bool:
        if url in self.custom_urls:
            self.custom_urls.remove(url)
            return True
        return False

    def get_urls(self) -> List[str]:
        return self.custom_urls.copy()

    async def scan(
        self, query: str = "", country: str = "IT",
        max_results: int = 5, use_custom_urls: bool = False,
    ) -> ScanResult:
        start = time.time()

        if use_custom_urls and self.custom_urls:
            sources = self.custom_urls[:max_results]
        else:
            country_info = COUNTRIES.get(country, COUNTRIES["IT"])
            sources = country_info["sources"]

        embedding = self.embed_fn(query or "news")
        country_lang = COUNTRIES.get(country, COUNTRIES["IT"])["lang"]
        articles = await self._fetch_articles(query or "news", sources, max_results, lang=country_lang)

        memory_items_created = 0
        total_confidence = 0.0
        total_error = 0.0
        total_content_length = 0
        links_found = 0

        for article in articles:
            content = f"{article['title']}: {article.get('main_content', article['snippet'])}"
            content_key = self._content_key(article, content)
            if content_key in self._emitted_content_keys:
                continue
            self._emitted_content_keys.add(content_key)
            article_embedding = self.embed_fn(content)
            similarity = float(np.dot(embedding, article_embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(article_embedding) + 1e-8
            ))
            confidence = min(0.9, max(0.1, abs(similarity) * 0.8))
            error = 1.0 - confidence

            if hasattr(self, '_store_callback') and self._store_callback:
                self._store_callback(
                    content=content[:2000],
                    embedding=article_embedding,
                    confidence=confidence,
                    source=f"web:{country}:{article['source']}",
                )
                memory_items_created += 1

            total_confidence += confidence
            total_error += error
            total_content_length += len(content)
            links_found += len(article.get('links', []))

        n = len(articles) if articles else 1
        result = ScanResult(
            id=str(uuid.uuid4())[:8],
            query=query or "auto",
            country=country,
            sources=sources,
            articles=articles,
            confidence=total_confidence / n,
            error=total_error / n,
            memory_items_created=memory_items_created,
            timestamp=time.time(),
            duration_ms=(time.time() - start) * 1000,
            total_content_length=total_content_length,
            links_found=links_found,
        )

        self.scan_history.append(result)
        if len(self.scan_history) > 200:
            self.scan_history = self.scan_history[-100:]

        return result

    async def scan_custom_urls(self, country: str = "IT", urls: Optional[List[str]] = None) -> List[str]:
        created = 0
        dead: List[str] = []
        targets = urls if urls is not None else self.custom_urls
        for url in targets:
            article = await self._fetch_url(url)
            if article is None:
                dead.append(url)
                continue

            content = f"{article['title']}: {article.get('main_content', article['snippet'])}"
            content_key = self._content_key(article, content)
            if content_key in self._emitted_content_keys:
                continue
            self._emitted_content_keys.add(content_key)
            article_embedding = self.embed_fn(content)

            if hasattr(self, '_store_callback') and self._store_callback:
                self._store_callback(
                    content=content[:2000],
                    embedding=article_embedding,
                    confidence=0.8,
                    source=f"web:custom:{article['source']}",
                )
                created += 1

            if article.get('links'):
                for link in article['links'][:5]:
                    if self._validate_url(link['url']):
                        self.custom_urls.append(link['url'])

            await asyncio.sleep(0.3)
        for url in dead:
            self.remove_url(url)
        return dead

    def set_store_callback(self, callback: Callable) -> None:
        self._store_callback = callback

    @staticmethod
    def _content_key(article: Dict, content: str) -> str:
        """Return a stable source+content fingerprint for one web evidence.

        URL alone is intentionally insufficient: a changed page at the same
        URL is new evidence. Conversely, identical content from the same
        canonical URL must not be submitted again just because the scanner
        returned a cached article.
        """
        from urllib.parse import urldefrag, urlsplit, urlunsplit

        url = str(article.get("url") or article.get("source") or "").strip()
        parts = urlsplit(urldefrag(url)[0])
        canonical = urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                                parts.path.rstrip("/"), parts.query, ""))
        normalized = " ".join(str(content or "").split()).casefold()
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"{canonical}|{digest}"

    _LOCALIZED_TOPICS = {
        "it": {
            "technology": ["Scoperta IA", "nuova architettura chip", "trend cloud computing"],
            "science": ["entanglement quantistico", "nuova particella scoperta", "missione Marte aggiornamento"],
            "artificial intelligence": ["progressi LLM", "ottimizzazione reti neurali", "ricerca sicurezza IA"],
            "climate change": ["record energie rinnovabili", "progressi cattura carbonio", "dati temperatura globale"],
            "health": ["ricerca vaccini mRNA", "studio longevità", "interfaccia cervello computer"],
            "space exploration": ["progressi base lunare", "mining asteroidi", "scoperta esopianeta"],
            "quantum computing": [
                "traguardo supremazia quantistica",
                "scoperta correzione errori",
                "internet quantistico",
            ],
            "renewable energy": ["record efficienza solare", "progressi fusione nucleare", "idrogeno verde"],
            "cybersecurity": ["vulnerabilità zero day", "crittografia quantistica", "minacce sicurezza IA"],
        },
    }

    _LOCALIZED_SNIPPETS = {
        "it": "Recenti sviluppi in {query} mostrano risultati promettenti secondo {source}.",
    }

    _LOCALIZED_TITLES = {
        "it": lambda topic, source: f"{topic} - {source.split('.')[0].title()}",
    }

    _FALLBACK_SNIPPET = "Recent developments in {query} show promising results according to {source}."

    async def _fetch_articles(self, query: str, sources: List[str], max_results: int,
                              lang: str = "en") -> List[Dict]:
        articles = []

        for source in sources[:max_results]:
            if source.startswith("http://") or source.startswith("https://"):
                article = await self._fetch_url(source)
                if article:
                    articles.append(article)
                    await asyncio.sleep(0.2)
                continue

            search_urls = self._build_search_urls(query, source, lang)

            for search_url in search_urls[:2]:
                fetched = await self._fetch_articles_from_page(search_url, source, max_results - len(articles))
                articles.extend(fetched)

                if len(articles) >= max_results:
                    break

                await asyncio.sleep(0.3)

        return articles[:max_results]

    def _build_search_urls(self, query: str, source: str, lang: str) -> List[str]:
        from urllib.parse import quote_plus

        encoded_query = quote_plus(query)

        search_urls = []

        if "wikipedia" in source:
            search_urls.append(f"https://{lang}.wikipedia.org/w/index.php?search={encoded_query}")
        elif "github" in source:
            search_urls.append(f"https://github.com/search?q={encoded_query}&type=repositories")
        elif "stackoverflow" in source or "stackexchange" in source:
            search_urls.append(f"https://api.stackexchange.com/2.3/search?intitle={encoded_query}&site=stackoverflow")
        else:
            search_urls.append(f"https://{source}/search?q={encoded_query}")
            search_urls.append(f"https://{source}/?s={encoded_query}")

        return search_urls

    async def _fetch_articles_from_page(self, url: str, source: str, max_results: int) -> List[Dict]:
        articles = []

        try:
            import httpx
            # News/search origins answer with 301 to the canonical host: a scan
            # that refuses redirects sees a 301 as a hard failure and returns
            # zero articles (test_api::test_web_scan). Follow the canonical
            # location before parsing the page.
            async with httpx.AsyncClient(timeout=SCAN_TIMEOUT, follow_redirects=True) as client:
                resp = await client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (compatible; AEON-Bot/1.0; +https://aeon.local/bot)"
                })

                if resp.status_code != 200:
                    return articles

                soup = BeautifulSoup(resp.text, "html.parser")
                articles = self._parse_article_links(soup, source, url)

        except Exception as exc:
            log_silent_error("web_scanner", "internal", exc=exc)

        if len(articles) > 1:
            urls_to_fetch = [a["url"] for a in articles[:min(5, max_results)]]
            fetch_tasks = [self._fetch_url(u) for u in urls_to_fetch]
            results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
            for i, res in enumerate(results):
                if isinstance(res, dict) and res:
                    articles[i].update({
                        "main_content": res.get("main_content", ""),
                        "meta": res.get("meta", {}),
                    })

        return articles[:max_results]

    def _parse_article_links(self, soup: BeautifulSoup, source: str, base_url: str) -> List[Dict]:
        from urllib.parse import urljoin
        articles = []
        seen = set()

        article_selectors = [
            {"tag": "article"},
            {"tag": "div", "class_": lambda x: x and any(k in str(x).lower() for k in ["article", "post", "entry", "story"])},
            {"tag": "h2", "class_": lambda x: x and any(k in str(x).lower() for k in ["title", "headline"])},
            {"tag": "h3", "class_": lambda x: x and any(k in str(x).lower() for k in ["title", "headline"])},
        ]

        for selector in article_selectors:
            tag = selector.get("tag")
            class_filter = selector.get("class_")

            if class_filter:
                elements = soup.find_all(tag, class_=class_filter)
            else:
                elements = soup.find_all(tag)

            for element in elements[:10]:
                link = element.find("a", href=True)
                if not link:
                    continue

                href = link["href"]
                full_url = urljoin(base_url, href)

                if full_url in seen or not full_url.startswith(("http://", "https://")):
                    continue

                title = link.get_text(strip=True)
                if len(title) < 10 or len(title) > 200:
                    continue

                snippet = ""
                desc = element.find(["p", "span", "div"], class_=lambda x: x and any(k in str(x).lower() for k in ["desc", "excerpt", "summary", "teaser"]))
                if desc:
                    snippet = desc.get_text(strip=True)[:300]

                if not snippet:
                    next_p = element.find_next("p")
                    if next_p:
                        snippet = next_p.get_text(strip=True)[:300]

                articles.append({
                    "title": title,
                    "snippet": snippet or f"Article from {source}",
                    "source": source,
                    "url": full_url,
                    "country": "com",
                })
                seen.add(full_url)

        return articles

    @staticmethod
    def _validate_url(url: str) -> bool:
        import re
        import socket
        if not url.startswith(("http://", "https://")):
            return False
        host = re.sub(r"https?://([^/:]+).*", r"\1", url)
        if not host or host == url:
            return False
        blocked = ["127.0.0.1", "::1", "localhost", "0.0.0.0",
                   "10.", "172.16.", "172.17.", "172.18.", "172.19.",
                   "172.20.", "172.21.", "172.22.", "172.23.",
                   "172.24.", "172.25.", "172.26.", "172.27.",
                   "172.28.", "172.29.", "172.30.", "172.31.",
                   "192.168."]
        for b in blocked:
            if host.startswith(b):
                return False
        # DNS-level guard: reject hostnames that resolve to loopback/private/
        # link-local addresses, closing the hostname->127.0.0.1 SSRF vector.
        _PRIVATE = ("127.", "10.", "192.168.", "169.254.", "::1", "::")
        try:
            for addr in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM):
                ip = addr[4][0]
                if ip.startswith(_PRIVATE):
                    return False
                if ip.startswith("172."):
                    try:
                        second = int(ip.split(".")[1])
                    except (IndexError, ValueError):
                        second = -1
                    if 16 <= second <= 31:
                        return False
        except Exception:
            return False
        if not is_allowed_scan_url(url):
            return False
        return True

    async def _fetch_url(self, url: str) -> Optional[Dict]:
        if not self._validate_url(url):
            return None

        cached = self._url_cache.get(url)
        if cached and (time.time() - cached.get("_cached_at", 0)) < self._cache_ttl:
            return cached

        import httpx
        content_hash = None
        for attempt in range(self._max_retries):
            try:
                async with httpx.AsyncClient(timeout=SCAN_TIMEOUT, follow_redirects=True) as client:
                    resp = await client.get(url, headers={
                        "User-Agent": "Mozilla/5.0 (compatible; AEON-Bot/1.0; +https://aeon.local/bot)"
                    })
                    if resp.status_code != 200:
                        if attempt < self._max_retries - 1:
                            await asyncio.sleep(2 ** attempt)
                            continue
                        return None

                    raw_html = resp.text
                    content_hash = hashlib.md5(raw_html.encode()).hexdigest()[:16]
                    if content_hash in self._seen_hashes:
                        return None
                    self._seen_hashes.add(content_hash)
                    if len(self._seen_hashes) > 5000:
                        self._seen_hashes = set(list(self._seen_hashes)[-2500:])

                    soup = BeautifulSoup(raw_html, "html.parser")

                    title = self._extract_title(soup) or url
                    snippet = self._extract_snippet(soup) or f"Content from {url}"
                    main_content = self._extract_main_content(soup)
                    links = self._extract_links(soup, url)
                    meta_info = self._extract_meta_info(soup)

                    result = {
                        "title": title,
                        "snippet": snippet[:500],
                        "main_content": main_content[:2000] if main_content else snippet,
                        "links": links[:20],
                        "meta": meta_info,
                        "source": url,
                        "url": url,
                        "country": "custom",
                    }
                    result["_cached_at"] = time.time()
                    self._url_cache[url] = result
                    return result
            except Exception:
                if attempt < self._max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                continue
        return None

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        title_tag = soup.find("title")
        if title_tag:
            return title_tag.get_text(strip=True)

        og_title = soup.find("meta", property="og:title")
        if og_title:
            return og_title.get("content", "").strip()

        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)

        return None

    def _extract_snippet(self, soup: BeautifulSoup) -> Optional[str]:
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc:
            return meta_desc.get("content", "").strip()

        og_desc = soup.find("meta", property="og:description")
        if og_desc:
            return og_desc.get("content", "").strip()

        first_p = soup.find("p")
        if first_p:
            text = first_p.get_text(strip=True)
            if len(text) > 50:
                return text[:300]

        return None

    def _extract_main_content(self, soup: BeautifulSoup) -> Optional[str]:
        for tag in ["article", "main", '[role="main"]']:
            if tag.startswith("["):
                element = soup.find(attrs={"role": tag[1:-2]})
            else:
                element = soup.find(tag)
            if element:
                self._remove_unwanted_elements(element)
                text = element.get_text(separator="\n", strip=True)
                if len(text) > 100:
                    return text[:3000]

        body = soup.find("body")
        if body:
            self._remove_unwanted_elements(body)
            paragraphs = body.find_all("p")
            if paragraphs:
                text = "\n".join(p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 30)
                if text:
                    return text[:3000]

        return None

    def _remove_unwanted_elements(self, element: BeautifulSoup) -> None:
        for tag in element.find_all(["script", "style", "nav", "footer", "header", "aside", "iframe"]):
            tag.decompose()

    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[Dict]:
        from urllib.parse import urljoin
        links = []
        seen = set()

        for a in soup.find_all("a", href=True):
            href = a["href"]
            full_url = urljoin(base_url, href)

            if full_url in seen or not full_url.startswith(("http://", "https://")):
                continue

            link_text = a.get_text(strip=True)
            if len(link_text) > 10 and len(link_text) < 200:
                links.append({
                    "url": full_url,
                    "text": link_text[:100],
                })
                seen.add(full_url)

        return links

    def _extract_meta_info(self, soup: BeautifulSoup) -> Dict:
        meta = {}

        author = soup.find("meta", attrs={"name": "author"})
        if author:
            meta["author"] = author.get("content", "")

        published = soup.find("meta", property="article:published_time")
        if published:
            meta["published"] = published.get("content", "")

        keywords = soup.find("meta", attrs={"name": "keywords"})
        if keywords:
            meta["keywords"] = keywords.get("content", "")[:200]

        og_image = soup.find("meta", property="og:image")
        if og_image:
            meta["image"] = og_image.get("content", "")

        return meta

    def configure_schedule(self, interval_key: str, countries: List[str], use_custom_urls: bool = False) -> None:
        if interval_key not in SCAN_INTERVALS:
            interval_key = "every_1h"
        interval = SCAN_INTERVALS[interval_key]

        self.schedule = ScanSchedule(
            interval_seconds=interval,
            countries=countries if countries else ["IT"],
            queries=self.topics[:3],
            custom_urls=self.custom_urls if use_custom_urls else [],
            active=interval > 0,
            last_scan=0.0,
            next_scan=time.time() + interval if interval > 0 else 0.0,
        )

    def stop_schedule(self) -> None:
        if self.schedule:
            self.schedule.active = False
        self._running = False

    def get_scan_history(self) -> List[Dict]:
        return [
            {
                "id": r.id,
                "acquisition_id": r.id,
                "query": r.query,
                "country": r.country,
                "sources": r.sources,
                "articles": [
                    {
                        "title": a["title"],
                        "source": a["source"],
                        "url": a.get("url", ""),
                        "snippet": a.get("snippet", "")[:200],
                        "has_main_content": bool(a.get("main_content")),
                        "links_count": len(a.get("links", [])),
                    }
                    for a in r.articles
                ],
                "article_count": len(r.articles),
                "confidence": round(float(r.confidence), 3),
                "memory_items": r.memory_items_created,
                "total_content_length": r.total_content_length,
                "links_found": r.links_found,
                "timestamp": r.timestamp,
                "duration_ms": round(r.duration_ms, 1),
            }
            for r in self.scan_history
        ]

    def get_status(self) -> Dict:
        recent = self.scan_history[-10:] if self.scan_history else []
        return {
            "total_scans": len(self.scan_history),
            "running": self.schedule.active if self.schedule else False,
            "custom_urls": self.custom_urls,
            "recent_scans": [
                {
                    "id": r.id,
                    "acquisition_id": r.id,
                    "query": r.query,
                    "country": r.country,
                    "sources": r.sources[:5],
                    "article_count": len(r.articles),
                    "confidence": round(float(r.confidence), 3),
                    "memory_items": r.memory_items_created,
                    "total_content_length": r.total_content_length,
                    "links_found": r.links_found,
                    "timestamp": r.timestamp,
                    "duration_ms": round(r.duration_ms, 1),
                }
                for r in recent
            ],
            "schedule": {
                "active": self.schedule.active if self.schedule else False,
                "interval_seconds": self.schedule.interval_seconds if self.schedule else 0,
                "countries": self.schedule.countries if self.schedule else [],
                "custom_urls": self.schedule.custom_urls if self.schedule and self.schedule.custom_urls else [],
                "next_scan": self.schedule.next_scan if self.schedule else 0,
                "last_scan": self.schedule.last_scan if self.schedule else 0,
                "total_scans_scheduled": self.schedule.total_scans if self.schedule else 0,
            } if self.schedule else None,
            "available_countries": {k: v["name"] for k, v in COUNTRIES.items()},
            "available_intervals": {k: v for k, v in SCAN_INTERVALS.items()},
            "features": {
                "real_web_scraping": True,
                "beautifulsoup_parsing": True,
                "content_extraction": True,
                "link_extraction": True,
                "meta_extraction": True,
            },
        }
