import hashlib
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, List, Optional
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl, parse_qs

import feedparser
import requests
import tldextract
import trafilatura
from bs4 import BeautifulSoup
from dateutil import parser as date_parser


SEARCH_QUERIES: List[str] = [
    "energy converter equipment",
    "power converter grid",
    "HVDC converter station",
    "inverter substation",
    "converter transformer energy",
    "power electronics converter energy",
    "STATCOM converter",
    "VSC HVDC converter",
]

GOOGLE_NEWS_RSS_BASE = "https://news.google.com/rss/search"
BING_NEWS_RSS_BASE = "https://www.bing.com/news/search"


@dataclass
class Article:
    title: str
    url: str
    published: Optional[datetime]
    source_name: Optional[str]
    source_domain: Optional[str]
    content: Optional[str]


class NewsScraper:
    def __init__(self, max_articles_per_run: int = 30, request_timeout_s: int = 20):
        self.max_articles_per_run = max_articles_per_run
        self.request_timeout_s = request_timeout_s

    def search_and_extract(self) -> List[Article]:
        entries = self._gather_entries_from_sources()
        articles: List[Article] = []
        seen_final_urls: set[str] = set()
        for entry in entries:
            if len(articles) >= self.max_articles_per_run:
                break
            article = self._build_article_from_entry(entry)
            if not article:
                continue
            if not article.url:
                continue
            if article.url in seen_final_urls:
                continue
            seen_final_urls.add(article.url)
            try:
                content = self._extract_content(article.url)
            except Exception:
                content = None
            article.content = content
            articles.append(article)
            # Be polite
            time.sleep(0.5)
        return articles

    def _gather_entries_from_sources(self) -> List[dict]:
        entries: List[dict] = []
        entries.extend(self._gather_google_news_entries())
        entries.extend(self._gather_bing_news_entries())
        return entries

    def _gather_google_news_entries(self) -> List[dict]:
        all_entries: List[dict] = []
        for query in SEARCH_QUERIES:
            url = self._build_google_news_rss_url(query)
            parsed = feedparser.parse(url)
            if parsed and parsed.entries:
                all_entries.extend(parsed.entries)
        # Deduplicate by google link
        seen_urls = set()
        unique_entries = []
        for e in all_entries:
            link = getattr(e, 'link', None) or e.get('link')
            if not link:
                continue
            link = self._normalize_url(link)
            if link in seen_urls:
                continue
            seen_urls.add(link)
            e.link = link
            e._source = 'google'
            unique_entries.append(e)
        return unique_entries

    def _gather_bing_news_entries(self) -> List[dict]:
        all_entries: List[dict] = []
        for query in SEARCH_QUERIES:
            params = {"q": query, "format": "rss", "mkt": "en-US"}
            url = f"{BING_NEWS_RSS_BASE}?{urlencode(params)}"
            parsed = feedparser.parse(url)
            if parsed and parsed.entries:
                for e in parsed.entries:
                    e._source = 'bing'
                all_entries.extend(parsed.entries)
        # Deduplicate by bing link
        seen_urls = set()
        unique_entries = []
        for e in all_entries:
            link = getattr(e, 'link', None) or e.get('link')
            if not link:
                continue
            link = self._normalize_url(link)
            if link in seen_urls:
                continue
            seen_urls.add(link)
            e.link = link
            unique_entries.append(e)
        return unique_entries

    def _build_google_news_rss_url(self, query: str) -> str:
        params = {
            "q": query,
            "hl": "en-US",
            "gl": "US",
            "ceid": "US:en",
        }
        return f"{GOOGLE_NEWS_RSS_BASE}?{urlencode(params)}"

    def _build_article_from_entry(self, entry: dict) -> Optional[Article]:
        title = getattr(entry, 'title', None) or entry.get('title')
        link = getattr(entry, 'link', None) or entry.get('link')
        published: Optional[datetime] = None
        published_raw = getattr(entry, 'published', None) or entry.get('published') or getattr(entry, 'updated', None) or entry.get('updated')
        if published_raw:
            try:
                published = date_parser.parse(published_raw)
            except Exception:
                published = None
        link = self._normalize_url(link) if link else None
        # Resolve to original publisher link by source
        source = getattr(entry, '_source', None)
        if source == 'google':
            candidate = self._extract_original_link_from_google_entry(entry) or link
        elif source == 'bing':
            candidate = self._extract_original_link_from_bing_entry(entry) or link
        else:
            candidate = link
        candidate = self._normalize_url(candidate) if candidate else candidate
        # Follow redirects to canonical URL
        final_url = self._follow_redirects(candidate) if candidate else candidate
        final_url = self._normalize_url(final_url) if final_url else final_url
        source_domain = self._extract_domain(final_url) if final_url else None
        source_name = source_domain.split('.')[-2].capitalize() if source_domain else None
        return Article(
            title=title or "",
            url=final_url or (link or ""),
            published=published,
            source_name=source_name,
            source_domain=source_domain,
            content=None,
        )

    def _extract_original_link_from_google_entry(self, entry: dict) -> Optional[str]:
        # Try summary HTML first
        summary_html = getattr(entry, 'summary', None) or entry.get('summary')
        if summary_html:
            try:
                soup = BeautifulSoup(summary_html, 'html.parser')
                for a in soup.find_all('a'):
                    href = a.get('href')
                    if href and 'news.google.com' not in href:
                        return href
            except Exception:
                pass
        # Try url= param
        link = getattr(entry, 'link', None) or entry.get('link')
        if link and 'news.google.com' in link:
            try:
                parsed = urlparse(link)
                qs = parse_qs(parsed.query)
                if 'url' in qs and qs['url']:
                    return qs['url'][0]
            except Exception:
                pass
        return None

    def _extract_original_link_from_bing_entry(self, entry: dict) -> Optional[str]:
        link = getattr(entry, 'link', None) or entry.get('link')
        if not link:
            return None
        try:
            parsed = urlparse(link)
            qs = parse_qs(parsed.query)
            if 'url' in qs and qs['url']:
                return qs['url'][0]
        except Exception:
            return None
        return None

    def _follow_redirects(self, url: str) -> str:
        if not url:
            return url
        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; NewsMonitor/1.0)"}
            # Try HEAD first
            resp = requests.head(url, allow_redirects=True, timeout=self.request_timeout_s, headers=headers)
            if resp.ok and resp.url:
                return resp.url
            # Fallback to GET
            resp = requests.get(url, allow_redirects=True, timeout=self.request_timeout_s, headers=headers, stream=True)
            final_url = resp.url
            try:
                resp.close()
            except Exception:
                pass
            return final_url or url
        except Exception:
            return url

    def _normalize_url(self, url: str) -> str:
        if not url:
            return url
        try:
            parsed = urlparse(url)
            query_params = [(k, v) for (k, v) in parse_qsl(parsed.query, keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}]
            cleaned = parsed._replace(query=urlencode(query_params, doseq=True))
            normalized = urlunparse(cleaned)
            return normalized
        except Exception:
            return url

    def _extract_domain(self, url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        extraction = tldextract.extract(url)
        if not extraction.domain:
            return None
        domain = f"{extraction.domain}.{extraction.suffix}" if extraction.suffix else extraction.domain
        return domain

    def _extract_content(self, url: str) -> Optional[str]:
        downloaded = trafilatura.fetch_url(url, timeout=self.request_timeout_s)
        if not downloaded:
            return None
        extracted = trafilatura.extract(
            downloaded,
            include_comments=False,
            include_images=False,
            favor_recall=True,
            with_metadata=False,
            no_fallback=False,
            output_format="txt",
        )
        if not extracted:
            return None
        extracted = re.sub(r"\s+", " ", extracted).strip()
        return extracted if extracted else None