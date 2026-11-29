#!/usr/bin/env python3
"""
Bangladesh Job Circular Auto-Scraper
Fetches latest job circulars from sources.json (RSS feeds, govt notice tables,
and job portal HTML pages), deduplicates, classifies, retains a rolling 45-day
archive in data/jobs.json, records source health in data/status.json, and
optionally sends a Telegram digest for newly discovered circulars.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import feedparser
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent
SOURCES_FILE = BASE_DIR / "sources.json"
DATA_DIR = BASE_DIR / "data"
JOBS_FILE = DATA_DIR / "jobs.json"
STATUS_FILE = DATA_DIR / "status.json"

BST = timezone(timedelta(hours=6))
RETENTION_DAYS = 45
MAX_ITEMS_PER_SOURCE = 25
REQUEST_TIMEOUT = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "bn-BD,bn;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Keywords that indicate a link is likely a job circular / recruitment notice
JOB_KEYWORDS = [
    "নিয়োগ", "নিয়োগ", "বিজ্ঞপ্তি", "সার্কুলার", "চাকরি", "চাকরির", "বিসিএস",
    "ব্যাংক", "পরীক্ষা", "পদ", "পদে", "অধিদপ্তর", "মন্ত্রণালয়", "মন্ত্রণালয়",
    "কমিশন", "আবেদন", "ফলাফল", "প্রবেশপত্র", "কার্যালয়", "কার্যালয়",
    "job", "circular", "recruitment", "vacancy", "career", "bcs", "psc",
    "bank", "officer", "assistant", "engineer", "manager", "teacher",
    "ministry", "directorate", "notice", "admit", "exam", "apply", "post",
]

# Boilerplate navigation texts to ignore
IGNORE_TEXTS = {
    "home", "login", "register", "sign in", "sign up", "contact", "contact us",
    "about", "about us", "privacy policy", "terms", "sitemap", "menu", "search",
    "read more", "view all", "see more", "next", "previous", "prev", "হোম",
    "লগইন", "যোগাযোগ", "আমাদের সম্পর্কে", "আরও পড়ুন", "বিস্তারিত", "দেখুন",
    "সব দেখুন", "ডাউনলোড", "পিডিএফ", "প্রথম পাতা", "সর্বশেষ",
}

IGNORE_URL_PARTS = [
    "/login", "/register", "/contact", "/about", "/privacy", "/terms",
    "/tag/", "/author/", "/page/", "facebook.com", "twitter.com", "youtube.com",
    "instagram.com", "linkedin.com", "play.google.com", "mailto:", "tel:",
    "javascript:", "#",
]

DEADLINE_PATTERNS = [
    re.compile(r"(?:শেষ\s*তারিখ|আবেদনের\s*শেষ\s*সময়|আবেদনের\s*শেষ\s*তারিখ)\s*[:ঃ-]?\s*([^\n,|।]{4,30})", re.I),
    re.compile(r"(?:deadline|last\s*date|apply\s*before|closing\s*date)\s*[:ঃ-]?\s*([^\n,|]{4,30})", re.I),
]


def now_bst() -> datetime:
    return datetime.now(BST)


def make_job_id(url: str, title: str) -> str:
    canonical = url.strip().rstrip("/") if url else title.strip().lower()
    return hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:14]


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def extract_deadline(text: str) -> str:
    if not text:
        return ""
    for pattern in DEADLINE_PATTERNS:
        m = pattern.search(text)
        if m:
            return clean_text(m.group(1))
    return ""


def infer_category(title: str, default_category: str) -> str:
    t = title.lower()
    if any(k in t for k in ["বিসিএস", "bcs", "bpsc", "পিএসসি", "নন-ক্যাডার", "non-cadre"]):
        return "bcs_psc"
    if any(k in t for k in ["ব্যাংক", "bank", "sonali", "janata", "agrani", "rupali", "bb.org"]):
        return "bank"
    if any(k in t for k in ["সরকারি", "govt", "government", "মন্ত্রণালয়", "মন্ত্রণালয়", "অধিদপ্তর", "teletalk", "ntrca", "dpe", "রেলওয়ে", "পুলিশ", "সেনাবাহিনী"]):
        return "govt"
    if default_category in {"bcs_psc", "bank", "govt", "private"}:
        return default_category
    return "private"


def is_valid_job_link(title: str, href: str, strict_keywords: bool = True) -> bool:
    t = clean_text(title)
    if len(t) < 12 or len(t) > 260:
        return False
    tl = t.lower()
    if tl in IGNORE_TEXTS:
        return False
    hl = (href or "").lower()
    if not hl or any(part in hl for part in IGNORE_URL_PARTS):
        return False
    if strict_keywords and not any(kw in tl for kw in JOB_KEYWORDS):
        return False
    return True


def fetch_url(url: str) -> requests.Response:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp
    except requests.exceptions.SSLError:
        # Many .gov.bd portals have incomplete intermediate SSL chains on Linux runners
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT, verify=False)
        resp.raise_for_status()
        return resp


def parse_rss_source(source: dict[str, Any], rss_text: str) -> list[dict[str, Any]]:
    feed = feedparser.parse(rss_text)
    items: list[dict[str, Any]] = []
    for entry in feed.entries[:MAX_ITEMS_PER_SOURCE]:
        title = clean_text(getattr(entry, "title", ""))
        link = clean_text(getattr(entry, "link", ""))
        if not title or not link:
            continue
        summary_html = getattr(entry, "summary", "") or ""
        summary_text = clean_text(BeautifulSoup(summary_html, "lxml").get_text(" "))[:220]
        published = ""
        if getattr(entry, "published_parsed", None):
            dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).astimezone(BST)
            published = dt.strftime("%Y-%m-%d")
        elif getattr(entry, "published", ""):
            published = clean_text(entry.published)[:25]
        deadline = extract_deadline(f"{title} {summary_text}")
        items.append({
            "id": make_job_id(link, title),
            "title": title,
            "url": link,
            "source_id": source["id"],
            "source_name": source["name"],
            "category": infer_category(title, source["category"]),
            "published_date": published,
            "deadline": deadline,
            "summary": summary_text,
        })
    return items


def parse_govt_table_html(source: dict[str, Any], html: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Inspect table rows (BPSC, DPE, NTRCA, Bangladesh Bank eRecruitment)
    for tr in soup.select("table tr"):
        if not tr.find_all("td"):
            continue
        cells = [clean_text(td.get_text(" ")) for td in tr.find_all("td")]
        if len(cells) < 2:
            continue
        links = tr.find_all("a", href=True)
        # Pick the best link in the row
        best_href = ""
        best_link_text = ""
        for a in links:
            href = urljoin(base_url, a["href"].strip())
            txt = clean_text(a.get_text(" "))
            if any(p in href.lower() for p in ["javascript:", "#"]):
                continue
            if not best_href or len(txt) > len(best_link_text):
                best_href = href
                best_link_text = txt

        # Pick the longest descriptive cell as title
        candidate_cells = [c for c in cells if len(c) >= 12 and not re.fullmatch(r"[\d০-৯.\-/:\s]+", c)]
        if not candidate_cells:
            continue
        title = max(candidate_cells, key=len)
        if title.lower() in IGNORE_TEXTS or title.lower().startswith("শিরোনাম") or title.lower().startswith("sl"):
            continue
        url = best_href or base_url
        key = make_job_id(url, title)
        if key in seen:
            continue
        seen.add(key)

        row_text = " | ".join(cells)
        date_match = re.search(r"(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|[০-৯]{1,2}[-/][০-৯]{1,2}[-/][০-৯]{2,4})", row_text)
        published = date_match.group(1) if date_match else ""
        deadline = extract_deadline(row_text)

        items.append({
            "id": key,
            "title": title[:240],
            "url": url,
            "source_id": source["id"],
            "source_name": source["name"],
            "category": infer_category(title, source["category"]),
            "published_date": published,
            "deadline": deadline,
            "summary": row_text[:200],
        })
        if len(items) >= MAX_ITEMS_PER_SOURCE:
            break

    # 2. Fallback to general links if table parsing found fewer than 3 items
    if len(items) < 3:
        for item in parse_html_links(source, html, base_url):
            if item["id"] not in seen:
                seen.add(item["id"])
                items.append(item)
            if len(items) >= MAX_ITEMS_PER_SOURCE:
                break

    return items


def parse_html_links(source: dict[str, Any], html: str, base_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    base_domain = urlparse(base_url).netloc.replace("www.", "")

    # Prefer heading/article links first, then general links
    selectors = [
        "article h1 a[href], article h2 a[href], article h3 a[href]",
        "h2 a[href], h3 a[href], h4 a[href]",
        ".job-title a[href], .card a[href], .notice a[href], li a[href]",
        "a[href]",
    ]

    for idx, sel in enumerate(selectors):
        for a in soup.select(sel):
            href = urljoin(base_url, a.get("href", "").strip())
            title = clean_text(a.get_text(" ")) or clean_text(a.get("title", ""))
            # Require keyword match on fallback broad selector
            strict = idx >= 2
            if not is_valid_job_link(title, href, strict_keywords=strict):
                continue
            # Prefer same-domain or pdf/circular links
            link_domain = urlparse(href).netloc.replace("www.", "")
            if link_domain and base_domain and base_domain not in link_domain and not href.lower().endswith(".pdf"):
                continue

            key = make_job_id(href, title)
            if key in seen:
                continue
            seen.add(key)

            parent_text = clean_text(a.parent.get_text(" "))[:220] if a.parent else ""
            items.append({
                "id": key,
                "title": title[:240],
                "url": href,
                "source_id": source["id"],
                "source_name": source["name"],
                "category": infer_category(title, source["category"]),
                "published_date": "",
                "deadline": extract_deadline(f"{title} {parent_text}"),
                "summary": parent_text if parent_text != title else "",
            })
            if len(items) >= MAX_ITEMS_PER_SOURCE:
                return items

    return items


def scrape_source(source: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    started = time.time()
    status_entry: dict[str, Any] = {
        "id": source["id"],
        "name": source["name"],
        "url": source["url"],
        "category": source["category"],
        "ok": False,
        "count": 0,
        "method": "",
        "error": "",
        "checked_at": now_bst().isoformat(),
    }

    try:
        items: list[dict[str, Any]] = []
        stype = source.get("type", "html_links")

        if stype == "rss_or_html" and source.get("rss_url"):
            try:
                rss_resp = fetch_url(source["rss_url"])
                items = parse_rss_source(source, rss_resp.text)
                if items:
                    status_entry["method"] = "rss"
            except Exception:
                items = []

        if not items:
            resp = fetch_url(source["url"])
            resp.encoding = resp.apparent_encoding or "utf-8"
            if stype == "govt_table":
                items = parse_govt_table_html(source, resp.text, source["url"])
                status_entry["method"] = "govt_table"
            else:
                items = parse_html_links(source, resp.text, source["url"])
                status_entry["method"] = "html_links"

        status_entry["ok"] = True
        status_entry["count"] = len(items)
        status_entry["elapsed_sec"] = round(time.time() - started, 2)
        return items, status_entry
    except Exception as exc:
        status_entry["ok"] = False
        status_entry["error"] = str(exc)[:180]
        status_entry["elapsed_sec"] = round(time.time() - started, 2)
        return [], status_entry


def load_existing_jobs() -> dict[str, dict[str, Any]]:
    if not JOBS_FILE.exists():
        return {}
    try:
        payload = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
        jobs = payload.get("jobs", [])
        return {j["id"]: j for j in jobs if isinstance(j, dict) and j.get("id")}
    except Exception:
        return {}


def send_telegram_digest(new_jobs: list[dict[str, Any]]) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id or not new_jobs:
        return

    lines = [f"📢 *নতুন চাকরির সার্কুলার ({len(new_jobs)}টি)*\n"]
    for idx, job in enumerate(new_jobs[:15], 1):
        title = job["title"].replace("*", "").replace("_", "")
        src = job["source_name"]
        dl = f" | শেষ তারিখ: {job['deadline']}" if job.get("deadline") else ""
        lines.append(f"{idx}. [{title}]({job['url']})\n   _{src}{dl}_")
    if len(new_jobs) > 15:
        lines.append(f"\n...এবং আরও {len(new_jobs) - 15}টি সার্কুলার অ্যাপে দেখুন।")

    text = "\n".join(lines)
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "Markdown",
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
    except Exception as exc:
        print(f"[Telegram] Warning: {exc}")


def run() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    active_sources = [s for s in sources if s.get("enabled", True)]

    existing = load_existing_jobs()
    current_time = now_bst()
    current_iso = current_time.isoformat()
    cutoff = current_time - timedelta(days=RETENTION_DAYS)

    all_scraped: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(scrape_source, src): src for src in active_sources}
        for fut in as_completed(futures):
            items, st = fut.result()
            all_scraped.extend(items)
            statuses.append(st)

    # Preserve source order in status report
    order_map = {s["id"]: i for i, s in enumerate(active_sources)}
    statuses.sort(key=lambda s: order_map.get(s["id"], 999))

    newly_found: list[dict[str, Any]] = []
    merged: dict[str, dict[str, Any]] = {}

    # Retain recent existing jobs (within RETENTION_DAYS)
    for jid, job in existing.items():
        if job.get("is_seed"):
            continue
        try:
            first_seen = datetime.fromisoformat(job.get("first_seen", current_iso))
            if first_seen.tzinfo is None:
                first_seen = first_seen.replace(tzinfo=BST)
        except Exception:
            first_seen = current_time
        if first_seen >= cutoff:
            merged[jid] = job

    # Merge newly scraped items
    for item in all_scraped:
        jid = item["id"]
        if jid in merged:
            # Update deadline/summary if newly extracted, keep original first_seen
            merged[jid]["last_seen"] = current_iso
            if item.get("deadline") and not merged[jid].get("deadline"):
                merged[jid]["deadline"] = item["deadline"]
        else:
            item["first_seen"] = current_iso
            item["last_seen"] = current_iso
            merged[jid] = item
            newly_found.append(item)

    # Sort newest first
    final_jobs = sorted(
        merged.values(),
        key=lambda x: (x.get("first_seen", ""), x.get("published_date", "")),
        reverse=True,
    )

    jobs_payload = {
        "updated_at": current_iso,
        "total_jobs": len(final_jobs),
        "new_in_last_run": len(newly_found),
        "jobs": final_jobs,
    }
    status_payload = {
        "updated_at": current_iso,
        "total_sources": len(statuses),
        "healthy_sources": sum(1 for s in statuses if s["ok"]),
        "sources": statuses,
    }

    JOBS_FILE.write_text(json.dumps(jobs_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    STATUS_FILE.write_text(json.dumps(status_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    send_telegram_digest(newly_found)
    print(
        f"Done! {len(final_jobs)} total circulars ({len(newly_found)} new) "
        f"across {status_payload['healthy_sources']}/{len(statuses)} healthy sources."
    )
    return jobs_payload


if __name__ == "__main__":
    run()
