# AI Invoice Processor

[![CI](https://github.com/GD-A-150880/ai-invoice-processor/actions/workflows/ci.yml/badge.svg)](https://github.com/GD-A-150880/ai-invoice-processor/actions/workflows/ci.yml)

An AI system that reads invoices (PDFs or photos), checks them for mistakes, and files clean data into Google Sheets. Anything doubtful goes to a review screen, where a person can fix it in one click.

Invoices arrive two ways: **bulk upload** in the web app, or **by email** through a Make.com scenario. Nobody types invoice data by hand.

![Dashboard](docs/dashboard.png)

## Why not just upload the PDF to ChatGPT or Claude?

A chat works for one document with a person sitting there. A business with hundreds of invoices a month needs more:

| Chat with an AI | This system |
|---|---|
| Someone uploads each file | Invoices are picked up from email automatically |
| Answer is text in a chat | Data lands in Google Sheets in a fixed format |
| Different wording each time | Same fields every time, validated against a schema |
| Nobody checks the maths | Line items, subtotal, tax and total are checked in code |
| Duplicates slip through | Same vendor + invoice number is flagged |
| Mistakes get copied blindly | Doubtful invoices wait in a review queue |

## How it works

```
Upload in the web app ─┐
                       ├─> AI reads the invoice ─> code checks it ─> saved in Supabase ─┬─> approved: added to Google Sheets
Email (Make.com) ──────┘   (OpenAI, fixed schema)  (maths, dates,      (data + original    └─> needs review: waits in the Inbox
                                                    duplicates)          file)
```

1. **Extract:** each page is turned into an image and sent to OpenAI with a strict schema (vendor, invoice number, dates, line items, subtotal, tax, total). The AI is told to copy numbers exactly as printed, never fix them, and to list any field it couldn't read.
2. **Check:** code verifies quantity × price for every line, that line items add up to the subtotal, that subtotal + tax equals the total, that required fields and dates are valid, and that the invoice isn't a duplicate. A few cents of rounding are allowed.
3. **Save:** the data, check results and original file are stored in Supabase (Postgres + private storage).
4. **Route:** clean invoices go straight to Google Sheets. Anything else waits in the Inbox with the reason in plain English.
5. **Review:** a person sees the invoice next to its fields, with problems highlighted and a live check while editing, then approves or rejects.

## Screens

| Upload (live status) | Review (invoice next to its fields) |
|---|---|
| ![Upload](docs/upload.png) | ![Review](docs/review.png) |

The sample invoices include two deliberate problems:
- **Summit Print & Signs:** the printed total is $1,250.00 but subtotal + tax is $822.70, so it goes to review.
- **Brightline duplicate:** the same invoice sent twice, so the second copy is flagged.

## Features

- PDF and photo invoices (PNG, JPG), up to 10 MB
- Structured extraction with a fixed Pydantic schema
- Validation: line maths, subtotal, total, required fields, dates, duplicates, fields the AI was unsure about
- Web app: dashboard, drag-and-drop upload with live status, inbox with filters and search, review screen
- Approve with edits, or reject; remaining issues are shown before approving anyway
- Approved invoices appended to Google Sheets automatically
- Email intake through Make.com, protected by an API key
- Password protection for the online app
- 13 automated tests (the AI, database and Google are replaced with fakes) running on GitHub Actions

## Built with

Python · FastAPI · OpenAI (structured outputs) · Pydantic · pypdfium2 · Supabase (Postgres + Storage) · Google Sheets API · Make.com · Docker · Railway · pytest · GitHub Actions

## Project structure

| File | What it does |
|---|---|
| `schema.py` | The fields every invoice must return |
| `extractor.py` | Turns PDFs/photos into images and asks the AI for structured data |
| `validation.py` | All the checks, returning `approved` or `needs_review` with reasons |
| `pipeline.py` | One invoice end to end: extract, check, save, send to Sheets |
| `store.py` | Supabase: save, list, update, files, duplicate keys |
| `sheets.py` | Appends approved invoices to Google Sheets |
| `server.py` | FastAPI web app and API, including the email intake endpoint |
| `static/index.html` | The web interface |
| `process.py` | Command-line version: process files without the web app |
| `make/email_intake_blueprint.json` | The Make.com scenario (API key removed) |
| `samples/` | Six sample invoices, including the wrong total and the duplicate |

## Run it yourself

### 1. Install
```bash
git clone https://github.com/GD-A-150880/ai-invoice-processor.git
cd ai-invoice-processor
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac/Linux
pip install -r requirements.txt
```

### 2. Supabase
Create a project, then in **SQL Editor** run `schema.sql` followed by `schema_update.sql`. Copy the Project URL and the service role (secret) key.

### 3. Google Sheets
Create a Google Cloud service account, enable the **Google Sheets API**, download its JSON key as `google-key.json`, and share your Google Sheet with the service account email as Editor.

### 4. Settings
Create a `.env` file:
```
OPENAI_API_KEY=sk-...
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SERVICE_KEY=...
GOOGLE_KEY_FILE=google-key.json
GOOGLE_SHEET_ID=...
```
Never commit `.env` or `google-key.json`; both are in `.gitignore`.

### 5. Run
```bash
uvicorn server:app --reload     # web app at http://127.0.0.1:8000
python process.py               # or process the samples from the command line
python store.py --reset         # clear saved invoices for a fresh demo
```

## Deploy (Railway)

The included Dockerfile runs the app on Railway or any Docker host. Set these variables:

| Variable | Value |
|---|---|
| `OPENAI_API_KEY` | OpenAI key |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Supabase project |
| `GOOGLE_SHEET_ID` | The sheet to append to |
| `GOOGLE_KEY_JSON` | The full contents of the service account JSON key |
| `APP_PASSWORD` | Password the browser asks for |
| `INTAKE_API_KEY` | Secret key Make.com sends with emailed invoices |

## Email intake (Make.com)

Import `make/email_intake_blueprint.json` into Make, then:
1. Connect Gmail. The trigger watches `to:(you+invoices@gmail.com) has:attachment`, a Gmail plus address, so no new mailbox is needed.
2. In the HTTP module, set the URL to `https://YOUR-APP/api/intake` and the `X-API-Key` header to your `INTAKE_API_KEY`.
3. Turn the scenario on. Emailed invoices show up in the Inbox marked "📧 from (sender)".

The endpoint works with any automation tool (Zapier, n8n, a script): `POST /api/intake` with multipart fields `file` and optional `sender`, plus the `X-API-Key` header.

## Tests
```bash
python -m pytest -v
```
13 tests cover the validation rules, the web app flow (upload, fix and approve, reject, stats), the intake API key and the app password. The AI, Supabase and Google are replaced with fakes, so tests never touch real accounts.

## Next steps

- QuickBooks export alongside Google Sheets
- Receipts and purchase orders
- Direct Outlook and Gmail inbox connections
- Per-vendor rules (expected VAT rate, approval limits)

## Author

**Muhammad Hisham Akram**, automation developer, HighLevel Certified Admin and Make.com Level 5 certified.
[LinkedIn](https://www.linkedin.com/in/muhammad-hisham-akram-a33071188/) · [YouTube](https://www.youtube.com/@MuhammadHishamAkram)
