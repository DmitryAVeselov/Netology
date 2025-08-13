import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Dict, Optional

from scraper import Article


class ArticleStore:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.data = self._load()

    def _load(self) -> Dict:
        if not os.path.exists(self.file_path):
            return {"seen": {}}
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"seen": {}}

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        tmp_path = f"{self.file_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.file_path)

    def _key(self, url: str) -> str:
        return url

    def is_new(self, url: str) -> bool:
        return self._key(url) not in self.data.get("seen", {})

    def add(self, article: Article) -> None:
        key = self._key(article.url)
        self.data.setdefault("seen", {})[key] = {
            "title": article.title,
            "url": article.url,
            "published": article.published.isoformat() if article.published else None,
            "source_name": article.source_name,
            "source_domain": article.source_domain,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }