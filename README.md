# NAMAHA Smart Order Scanner & Management App

**Developed by NAMAHA — Innovate • Develop • Grow**

A production-ready, mobile-first Progressive Web App (PWA) for Flipkart and Meesho ecommerce sellers to scan shipping parcel barcodes, extract visible shipping label fields via OCR, verify order details, prevent duplicate entries, and export formatted Excel workbooks.

---

## Features

- **Secure Seller Login**: Username/email + password login, bcrypt hashing, HTTP-only signed session cookies, protected routes, password update.
- **Mobile-First Dashboard**: Total Orders, Today's Orders, Flipkart Orders, Meesho Orders, Orders Requiring Verification, 7-day stacked trend chart, and recently scanned orders.
- **Live Camera Barcode Scanner (ZXing)**: Code 128, Code 39, EAN-13, EAN-8, QR Code, UPC-A, and ITF support with camera permission handling, flashlight toggle, camera switching, audio/vibration feedback, and manual barcode entry fallback.
- **Shipping Label OCR (Tesseract.js + Backend Parsers)**: Separate flexible parsers for Flipkart and Meesho labels, image quality validation (no label images saved on disk), strict rule against inventing missing data (`Needs Review` flagging), and **Test Mode** with clearly marked synthetic sample labels.
- **Order Preview & Duplicate Protection**: Review, edit, confirm verification (`Verified` vs `Needs Review`), and block duplicate AWB numbers or marketplace-specific Order IDs.
- **Orders Management & Reports**: Search by AWB or Order ID, filter by platform/status/date, view/edit/delete with confirmation, daily & monthly summary reports.
- **OpenPyXL Excel Export**: Formatted `.xlsx` with all 14 required columns, frozen header row, auto-filter, column widths, date/currency formatting, and scopes (`All`, `Today`, `Date Range`, `Flipkart`, `Meesho`).

---

## Project Structure

```text
smart_order_scanner/
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── models/
│   │   ├── order.py
│   │   └── user.py
│   ├── routers/
│   │   ├── auth.py
│   │   ├── export.py
│   │   ├── orders.py
│   │   ├── pages.py
│   │   ├── reports.py
│   │   └── scanner.py
│   ├── schemas/
│   │   ├── auth.py
│   │   └── order.py
│   ├── services/
│   │   ├── excel_service.py
│   │   ├── image_service.py
│   │   ├── label_parser.py
│   │   ├── order_service.py
│   │   └── security.py
│   ├── static/
│   │   ├── css/style.css
│   │   ├── icons/
│   │   ├── js/
│   │   ├── manifest.json
│   │   └── sw.js
│   └── templates/
├── tests/
├── alembic.ini
├── .env.example
├── render.yaml
└── requirements.txt
```

---

## Local Setup & Run (Windows PowerShell)

```powershell
cd "d:\NAMAHA Order info system\smart_order_scanner"

# 1. Create and activate virtual environment (optional if packages already installed)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create .env from template and edit credentials/SECRET_KEY
Copy-Item .env.example .env

# 4. Run database migrations (creates SQLite DB locally)
alembic upgrade head

# 5. Run automated tests
pytest -v

# 6. Start development server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser and sign in using the `SELLER_USERNAME` / `SELLER_PASSWORD` configured in `.env`.

> **Note on Mobile Camera Testing:** Mobile browsers require **HTTPS** (or `localhost`) for `navigator.mediaDevices.getUserMedia`. On Render, HTTPS is enabled automatically.

---

## Render Deployment Guide

### Render Service Settings

- **Root Directory**: `smart_order_scanner` *(if your Git repository root is the parent folder containing `smart_order_scanner/`; leave blank if `smart_order_scanner/` itself is the repository root)*
- **Runtime**: `Python 3`
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path**: `/health`

### Required Environment Variables on Render

| Variable | Value / Notes |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `COOKIE_SECURE` | `true` |
| `SECRET_KEY` | Strong random secret (auto-generated in `render.yaml`) |
| `DATABASE_URL` | Render PostgreSQL Internal Database URL (`postgresql://...`) |
| `SELLER_USERNAME` | Initial seller login username |
| `SELLER_EMAIL` | Initial seller login email |
| `SELLER_PASSWORD` | Strong initial seller password (change after first login) |
| `SELLER_STORE_NAME` | Your store display name |
| `APP_TIMEZONE` | `Asia/Kolkata` |

### Database Migrations on Render

`alembic upgrade head` is included in the Start Command so schema migrations run automatically before Uvicorn binds to `$PORT`. To run manually in Render Shell:

```bash
alembic upgrade head
```

### HTTPS Deployment

Render provisions TLS/HTTPS certificates automatically for all `*.onrender.com` and custom domains. Ensure `ENVIRONMENT=production` and `COOKIE_SECURE=true` are set so session cookies are transmitted strictly over HTTPS and mobile browsers permit live camera barcode scanning.
