import argparse
import os
import sys
import time
from datetime import datetime, timezone
from typing import List

from scraper import NewsScraper, Article
from storage import ArticleStore
from reporter import ArticleSummarizer, ReportWriter


def ensure_directories_exist(paths: List[str]) -> None:
    for path in paths:
        os.makedirs(path, exist_ok=True)


def run_once(state_file: str, reports_dir: str, max_articles: int) -> str:
    ensure_directories_exist([os.path.dirname(state_file), reports_dir])

    store = ArticleStore(state_file)
    scraper = NewsScraper(max_articles_per_run=max_articles)
    summarizer = ArticleSummarizer()
    reporter = ReportWriter(reports_dir)

    fetched_articles: List[Article] = scraper.search_and_extract()

    new_articles: List[Article] = []
    for article in fetched_articles:
        if store.is_new(article.url):
            new_articles.append(article)
            store.add(article)

    if not new_articles:
        # Still create an empty report so it is clear nothing new was found today
        report_path = reporter.write_report(
            report_date=datetime.now(timezone.utc),
            articles=[],
            summarizer=summarizer,
        )
        store.save()
        return report_path

    report_path = reporter.write_report(
        report_date=datetime.now(timezone.utc),
        articles=new_articles,
        summarizer=summarizer,
    )

    store.save()
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily energy converter equipment news monitor")
    parser.add_argument("--state-file", default=os.path.join("data", "state.json"), help="Path to JSON state file")
    parser.add_argument("--reports-dir", default=os.path.join("reports"), help="Directory to write Markdown reports")
    parser.add_argument("--max-articles", type=int, default=30, help="Maximum number of articles to process per run")
    parser.add_argument("--schedule", default=None, help="Optional daily schedule time in HH:MM (24h) to run. If omitted, runs once and exits.")

    args = parser.parse_args()

    if not args.schedule:
        report_path = run_once(args.state_file, args.reports_dir, args.max_articles)
        print(f"Report written to: {report_path}")
        return

    try:
        import schedule
    except Exception as exc:
        print("schedule package is required for --schedule mode. Install dependencies from requirements.txt.")
        sys.exit(1)

    run_job = lambda: print(f"Report written to: {run_once(args.state_file, args.reports_dir, args.max_articles)}")
    schedule.clear()
    schedule.every().day.at(args.schedule).do(run_job)
    print(f"Scheduled daily run at {args.schedule}. Press Ctrl+C to stop.")

    # Run immediately once at startup as well
    run_job()

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping scheduler...")


if __name__ == "__main__":
    main()