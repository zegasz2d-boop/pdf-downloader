# Bulk PDF Downloader (Windows)

Reads an Excel file with two columns (company name and link), opens every link in a real
Chromium browser, downloads the PDF it finds, and writes a report.

This is the v5 build: the PDFs go straight into a `pdf_downloads` folder next to the tool,
and the report is a separate `download_log.csv`. No ZIP step.

## What is in this repo

| File | Purpose |
| --- | --- |
| `pdf_downloader.py` | The tool (v5). |
| `requirements.txt` | Python packages it needs. |
| `.github/workflows/build-windows-exe.yml` | GitHub Actions workflow that builds `PDFDownloader.exe` on a Windows runner. |
| `build_exe.bat` | Local build on a Windows PC that has Python installed (alternative to GitHub). |
| `run.bat` | Run the tool from source on Windows, without building an EXE. |

## Build the EXE on GitHub (no Python needed on your machine)

### 1. Create the repo

On GitHub: **New repository** -> name it `pdf-downloader` -> Private or Public -> **do not**
add a README or .gitignore (they are already here) -> **Create repository**.

### 2. Get the files into the repo

Pick one route.

**Route A, git command line (most reliable, keeps the `.github` folder):**

```bash
cd path\to\PDF_Downloader_GitHub
git init
git add .
git commit -m "PDF downloader v5"
git branch -M main
git remote add origin https://github.com/<your-user>/pdf-downloader.git
git push -u origin main
```

**Route B, GitHub web upload:**

1. On the repo page click **Add file** -> **Upload files**.
2. Drag in `pdf_downloader.py`, `requirements.txt`, `build_exe.bat`, `run.bat`, `README.md`,
   `.gitignore`. Leave the `.github` folder out of the drag: the web upload often skips dot folders.
3. Commit.
4. Click **Add file** -> **Create new file**, type the path
   `.github/workflows/build-windows-exe.yml` in the filename box, paste the contents of that
   file from this folder, then **Commit changes**.

GitHub Desktop works too: **File -> Add local repository** -> point at the folder -> **Publish
repository**. It uploads dot folders correctly.

### 3. Run the build

The workflow starts by itself on the first push. To run it again later: **Actions** tab ->
**Build Windows EXE** (left side) -> **Run workflow** -> **Run workflow**.

A build takes about 2 to 3 minutes.

### 4. Download the EXE

1. **Actions** tab -> click the newest green run.
2. Bottom of the run page, **Artifacts** -> **PDFDownloader-windows**.
3. Download it (you must be signed in), unzip, and you have `PDFDownloader.exe`.

Artifacts expire after 90 days by default; rebuilding gives you a fresh one.

### 5. Optional: a permanent download link (Release)

Push a tag and the workflow attaches the EXE to a GitHub Release:

```bash
git tag v5.0
git push origin v5.0
```

Then **Releases** on the repo page has `PDFDownloader.exe` as a direct download. Handy if you
want to install it on another PC without signing in to GitHub.

## First run on Windows

1. Put `PDFDownloader.exe` in its own folder, for example `C:\Tools\PDFDownloader`.
2. Double-click it. The first run downloads the Chromium browser (about 150 MB, one time) into
   a `playwright-browsers` folder next to the EXE. Keep that folder with the EXE: after this,
   the whole folder works on any PC with no install and no further download.
3. Windows may show **"Windows protected your PC"** because the EXE is unsigned. Click
   **More info** -> **Run anyway**. On a company machine, IT policy may still block unsigned
   executables; the source is in the repo so it can be reviewed or signed.

If the Chromium download fails or stalls (common on flaky connections), open PowerShell in the
EXE folder and run:

```powershell
$env:PLAYWRIGHT_DOWNLOAD_HOST="https://npmmirror.com/mirrors/playwright"
.\PDFDownloader.exe
```

## Usage

- Double-click `PDFDownloader.exe`, then paste the Excel path or drag the file into the window.
- Or drag your `.xlsx` file onto `PDFDownloader.exe` directly.
- Columns: one with the company name, one with the link. Arabic or English headers both work
  (`Company Name`/`URL`, `اسم الشركة`/`اللينك`); the tool detects them. If detection is wrong,
  set `COMPANY_COL` / `LINK_COL` at the top of `pdf_downloader.py`.

Output, next to the EXE:

- `pdf_downloads\` : the downloaded PDFs, named after the company (`001_Name.pdf`, duplicates get `_2`).
- `download_log.csv` : one row per Excel row (Row, Company, URL, File Name, Status, Note, Time).
  Failed rows say why (`HTTP error 404`, timeout, no PDF found on the page).

Settings at the top of `pdf_downloader.py`: `CONCURRENCY` (default 4), `NAV_TIMEOUT_MS` (45000),
`RETRIES` (2).

## Limitations

- Links behind a login or a paid subscription cannot be downloaded; they show as FAILED in the log.
- The output folder is cleared at the start of every run, so copy old results elsewhere first.
- Pages that build the PDF link with heavy JavaScript, or that need a CAPTCHA, may fail.

## Local build (alternative to GitHub)

On a Windows PC with Python 3.10+ installed (check "Add python.exe to PATH"):

1. Double-click `build_exe.bat`.
2. The EXE appears at `dist\PDFDownloader.exe`.

`run.bat` runs the tool from source without building anything.
