#!/usr/bin/env python3
# ============================================================
# Bulk PDF Downloader: Excel -> Playwright -> ZIP + Log
# Windows desktop tool (console)
# ============================================================
#
# Reads an XLSX file with two columns (company name + link),
# downloads every PDF with a real browser (Chromium via Playwright),
# and saves them in the pdf_downloads folder + download_log.csv (no ZIP).
#
# First run downloads the Chromium browser automatically (~150 MB, one time).

import asyncio
import csv
import os
import re
import random
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

# Keep the Chromium browser in a persistent folder next to the EXE/script,
# so the one-time download is not wiped with the PyInstaller temp folder
# and the whole folder can be copied to another PC as-is.
if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(sys.executable)
else:
    _APP_DIR = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(_APP_DIR, "playwright-browsers"))

# ----- Settings (edit as needed) -----
OUTPUT_DIR = "pdf_downloads"      # folder for the downloaded files
LOG_PATH = "download_log.csv"     # report file
ZIP_NAME = "pdf_results.zip"      # final archive
CONCURRENCY = 4                   # how many downloads run in parallel
NAV_TIMEOUT_MS = 45000            # page load timeout (milliseconds)
DOWNLOAD_EVENT_TIMEOUT_MS = 15000  # wait time for a direct download event
RETRIES = 2                       # attempts per link

# ----- Manual column selection (optional, e.g. "Company Name" / "URL") -----
COMPANY_COL = None
LINK_COL = None

COMPANY_HINTS = ["شركة", "اسم", "company", "name"]
LINK_HINTS = ["لينك", "رابط", "link", "url", "pdf", "download", "تحميل", "موقع"]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


def ensure_chromium():
    """Download the Chromium browser on first run if it is missing."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
        return
    except Exception:
        pass
    print("First run: downloading the Chromium browser (~150 MB, one time only)...")
    from playwright.__main__ import main as playwright_cli
    argv_backup = sys.argv
    sys.argv = ["playwright", "install", "chromium"]
    try:
        playwright_cli()
    except SystemExit:
        pass
    finally:
        sys.argv = argv_backup
    # Verify it worked
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        browser.close()
    print("Chromium is ready.")


def sanitize(name, maxlen=80):
    # Safe file name that keeps Arabic letters and removes forbidden characters
    if name is None or str(name) == "nan":
        name = ""
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(name))
    name = re.sub(r"\s+", "_", name).strip("._ ")
    return name[:maxlen] or "file"


used_names = set()


def unique_filename(base):
    # Never overwrite an existing file; duplicates get a sequence number
    name = base
    i = 2
    while name in used_names:
        stem, ext = os.path.splitext(base)
        name = f"{stem}_{i}{ext}"
        i += 1
    used_names.add(name)
    return name


def normalize_url(u):
    if u is None or str(u) == "nan":
        return None
    u = str(u).strip()
    if not u:
        return None
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", u):
        u = "https://" + u
    return u


def find_pdf_candidates(html, page_url):
    # Rank candidate links: ends with .pdf first, then contains .pdf, then link text like download/pdf
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    scored = []
    for tag in soup.find_all(["a", "iframe", "embed"]):
        href = (tag.get("href") or tag.get("src") or "").strip()
        if not href or href.lower().startswith(("#", "javascript", "mailto:", "tel:")):
            continue
        full = urljoin(page_url, href)
        path = urlparse(full).path.lower()
        text = (tag.get_text() or "").strip().lower()
        if path.endswith(".pdf"):
            score = 3
        elif ".pdf" in full.lower():
            score = 2
        elif "pdf" in text or "download" in text or "تحميل" in text:
            score = 1
        else:
            continue
        scored.append((score, full))
    scored.sort(key=lambda x: -x[0])
    seen, out = set(), []
    for _, u in scored:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out[:3]


async def try_download(page, url, out_path):
    from playwright.async_api import TimeoutError as PWTimeout
    # Attempt 1: a real browser download event (the link starts a file download directly)
    try:
        async with page.expect_download(timeout=DOWNLOAD_EVENT_TIMEOUT_MS) as dl_info:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            except Exception:
                pass  # expected when the navigation itself triggers the download
        dl = await dl_info.value
        await dl.save_as(out_path)
        with open(out_path, "rb") as f:
            head = f.read(5)
        if head == b"%PDF-":
            return True, "direct browser download"
        os.remove(out_path)  # the downloaded file was not a PDF
    except Exception:
        pass

    # Attempt 2: the page response itself is a PDF
    try:
        resp = await page.goto(url, wait_until="networkidle", timeout=NAV_TIMEOUT_MS)
    except PWTimeout:
        return False, "page load timed out"
    except Exception as e:
        return False, f"could not open page: {type(e).__name__}"
    if resp is None:
        return False, "no response from the page"
    if resp.status >= 400:
        return False, f"HTTP error {resp.status}"
    ctype = (resp.headers or {}).get("content-type", "").lower()
    if "pdf" in ctype:
        try:
            body = await resp.body()
        except Exception:
            body = b""
        if body[:5] == b"%PDF-":
            with open(out_path, "wb") as f:
                f.write(body)
            return True, "direct PDF response"

    # Attempt 3: a normal web page; search its rendered HTML (after JavaScript runs) for a PDF link
    try:
        html = await page.content()
    except Exception:
        html = ""
    for cand in find_pdf_candidates(html, page.url):
        try:
            r2 = await page.request.get(cand, timeout=NAV_TIMEOUT_MS)
            if r2.ok:
                body = await r2.body()
                if body[:5] == b"%PDF-":
                    with open(out_path, "wb") as f:
                        f.write(body)
                    return True, "PDF link extracted from page"
        except Exception:
            continue
    return False, f"no PDF found on page (content-type: {ctype or 'unknown'})"


log_rows = []


async def process_row(context, idx, company, url, semaphore):
    async with semaphore:
        excel_row = idx + 1  # the first Excel row is the header
        company_s = "" if company is None or str(company) == "nan" else str(company)
        url_clean = normalize_url(url)
        if not url_clean:
            log_rows.append({"Row": excel_row, "Company": company_s, "URL": "",
                             "File Name": "", "Status": "FAILED",
                             "Note": "no link in this cell",
                             "Time": datetime.now(timezone.utc).isoformat()})
            print(f"[FAILED] row {excel_row} {company_s or '(no name)'}: no link in this cell")
            return
        fname = unique_filename(f"{idx:03d}_{sanitize(company)}.pdf")
        out_path = os.path.join(OUTPUT_DIR, fname)
        page = await context.new_page()
        status, note = "FAILED", ""
        try:
            for _ in range(RETRIES):
                ok, note = await try_download(page, url_clean, out_path)
                if ok:
                    status = "OK"
                    break
                await asyncio.sleep(1.5)
        except Exception as e:
            note = f"unexpected error: {type(e).__name__}"
        finally:
            await page.close()
        log_rows.append({"Row": excel_row, "Company": company_s, "URL": url_clean,
                         "File Name": fname if status == "OK" else "",
                         "Status": status, "Note": note,
                         "Time": datetime.now(timezone.utc).isoformat()})
        print(f"[{status}] row {excel_row} {company_s or '(no name)'}: {note if status != 'OK' else fname}")


async def run_all(df, company_col, link_col):
    from playwright.async_api import async_playwright
    used_names.clear()
    log_rows.clear()
    semaphore = asyncio.Semaphore(CONCURRENCY)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            accept_downloads=True,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
        )
        tasks = [
            process_row(context, i + 1, row.get(company_col), row.get(link_col), semaphore)
            for i, row in df.iterrows()
        ]
        await asyncio.gather(*tasks)
        await context.close()
        await browser.close()


def pick_col(df, hints, exclude=None):
    for col in df.columns:
        c = str(col).strip().lower()
        if col != exclude and any(h in c for h in hints):
            return col
    return None


def main():
    print("=" * 60)
    print("Bulk PDF Downloader: Excel -> Playwright -> ZIP + Log")
    print("=" * 60)

    # 1. Get the Excel file path
    xlsx_path = sys.argv[1] if len(sys.argv) > 1 else ""
    if not xlsx_path:
        try:
            xlsx_path = input("Enter the path of the Excel file (or drag it into this window): ").strip().strip('"')
        except EOFError:
            xlsx_path = ""
    if not xlsx_path or not os.path.exists(xlsx_path):
        print("ERROR: Excel file not found:", xlsx_path or "(none given)")
        return 1

    # 2. Read the file and detect the two columns (Arabic or English headers)
    import pandas as pd
    df = pd.read_excel(xlsx_path, dtype=str)
    df = df.dropna(how="all").reset_index(drop=True)

    company_col = COMPANY_COL or pick_col(df, COMPANY_HINTS)
    link_col = LINK_COL or pick_col(df, LINK_HINTS, exclude=company_col)
    cols = list(df.columns)
    if company_col is None:
        company_col = cols[0]
    if link_col is None or link_col == company_col:
        others = [c for c in cols if c != company_col]
        link_col = others[0] if others else cols[0]

    print("Company column:", company_col)
    print("Link column:", link_col)
    print("Rows:", len(df))

    # 3. Prepare a clean output folder
    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)

    # 4. Make sure the browser is available (first run downloads it)
    ensure_chromium()

    # 5. Download everything
    asyncio.run(run_all(df, company_col, link_col))

    ok_count = sum(1 for r in log_rows if r["Status"] == "OK")
    print(f"\nFinished: {ok_count} succeeded / {len(log_rows) - ok_count} failed out of {len(log_rows)}")

    # 6. Write the report and the ZIP
    LOG_FIELDS = ["Row", "Company", "URL", "File Name", "Status", "Note", "Time"]
    with open(LOG_PATH, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Arabic names show correctly in Excel
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        writer.writeheader()
        writer.writerows(log_rows)

    print("PDFs saved in:", os.path.abspath(OUTPUT_DIR))

    failed = [r for r in log_rows if r["Status"] != "OK"]
    print(f"Failed rows ({len(failed)}):")
    for r in failed:
        print(f" - row {r['Row']} | {r['Company'] or '(no name)'} | {r['URL']} | {r['Note']}")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        code = 130
    except Exception as e:
        print("ERROR:", type(e).__name__, e)
        code = 1
    if sys.stdin.isatty():
        try:
            input("\nPress Enter to close...")
        except EOFError:
            pass
    sys.exit(code)
