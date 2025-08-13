import os
from datetime import datetime
from typing import List

import tldextract

try:
    from summa.summarizer import summarize as textrank_summarize  # type: ignore
    _HAS_TEXTRANK = True
except Exception:
    textrank_summarize = None  # type: ignore
    _HAS_TEXTRANK = False

from scraper import Article


class ArticleSummarizer:
    def __init__(self, target_sentences: int = 4):
        self.target_sentences = target_sentences

    def summarize_text(self, text: str) -> str:
        if not text:
            return ""
        summary = ""
        # Try TextRank first if available
        if _HAS_TEXTRANK and textrank_summarize is not None:
            try:
                summary = textrank_summarize(text, ratio=0.2, split=False)
            except Exception:
                summary = ""
        if not summary:
            # Fallback: take first N sentences approximately
            summary = self._fallback_head_sentences(text, max_sentences=self.target_sentences)
        return summary

    def _fallback_head_sentences(self, text: str, max_sentences: int) -> str:
        sentences = []
        current = []
        for token in text.split():
            current.append(token)
            if token.endswith(('.', '!', '?')):
                sentences.append(' '.join(current))
                current = []
                if len(sentences) >= max_sentences:
                    break
        if not sentences and text:
            return ' '.join(text.split()[:120])
        return ' '.join(sentences)


class ReportWriter:
    def __init__(self, reports_dir: str):
        self.reports_dir = reports_dir

    def write_report(self, report_date: datetime, articles: List[Article], summarizer: ArticleSummarizer) -> str:
        os.makedirs(self.reports_dir, exist_ok=True)
        date_str = report_date.strftime("%Y-%m-%d")
        file_path = os.path.join(self.reports_dir, f"report-{date_str}.md")

        lines: List[str] = []
        lines.append(f"# Energy Converter Equipment — Daily Report ({date_str})\n")
        if not articles:
            lines.append("No new articles found today.\n")
        else:
            lines.append(f"New articles found: {len(articles)}\n")
            for idx, article in enumerate(articles, start=1):
                domain = article.source_domain or self._extract_domain(article.url) or ""
                published_str = article.published.strftime("%Y-%m-%d %H:%M %Z") if article.published else "Unknown date"
                lines.append(f"\n## {idx}. {article.title}\n")
                lines.append(f"- Source: {domain}\n")
                lines.append(f"- URL: {article.url}\n")
                lines.append(f"- Published: {published_str}\n")
                summary = summarizer.summarize_text(article.content or "")
                lines.append("\n### Summary\n")
                lines.append(f"{summary}\n" if summary else "(No extractable content to summarize)\n")

        with open(file_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return file_path

    def _extract_domain(self, url: str) -> str:
        extraction = tldextract.extract(url)
        domain = f"{extraction.domain}.{extraction.suffix}" if extraction.suffix else extraction.domain
        return domain