# StockSaathi — AI MSME Inventory & Demand Intelligence

> **"Buy the right stock with the money you have, and see proof on your own past sales."**

StockSaathi helps small Indian retail and wholesale shop owners upload `sales.csv`, `inventory.csv`, and `products.csv` and immediately learn **what to reorder, how much, what is not selling, and why** — with deterministic financial math, competing ML models, full row-level data auditing, and an explanation layer that cannot invent numbers.

---

## Current Build Status

- **Phase 1 (Complete & verified):** Seeded synthetic dataset generator (50 Indian grocery products over 18 months), planted test cases, broken CSV fixtures, and `data/expected_findings.csv` answer key.
- **UI/UX Layer (Built & verified via `21st review` + `vite build`):** Complete React + Vite + TypeScript + Tailwind dark glassmorphic UI (`#0B0D12`, `#5EEAD4` Mint accent, `Inter` tabular numerals, 21st.dev-adapted FileDropzone & KPI GlassCards) covering Today (with Auto-Planned Warehouse WhatsApp Dispatch & Simple Visual Cards), Upload & Column Mapping, Money Planner, State-Aware Festive Prep (`/festivals`), Price Watch & Margin Guard (`/price-watch`), Time Machine, Product Detail & "Why?" (with Weekday Demand Rhythm), Test Report, My Sales (with Shop Weekday Pattern & Unusual Changes feed), Slow Stock, Market Dues, Employee Floor Stock (with Hindi/Odia Voice Stock Entry), and Shop Owner Login & State Setup.
- **Phase 2 (Complete & verified):** SQLite persistence, CSV upload & column-mapping inspector, strict row-level validation (`rows_read == accepted + flagged + rejected`), 28-day moving average baseline, `<14d` / `14–59d` short-history guards, `Dead → Slow → Critical → Reorder → Healthy` priority rules, pack-rounded order quantities, FastAPI endpoints, and end-to-end Today & Upload screens.
- **Phase 3 (Complete & verified):** Multi-model tournament (28-day MA, weekly seasonal Holt-Winters, global pooled LightGBM for `>=90d`, Croston SBA), local-window MAD z-score (`>3.5`) anomaly despiking, `>30%` trend flags, stockout zero-run censoring, NVIDIA NIM LLM explainer with strict numeric verification guardrail, and `POST /plan` Money Planner & Shock Test.
- **Phase 4 (Complete & verified):** Zero-leakage Time Machine 30-day counterfactual replay (`POST /replay`), full Test & Coverage Report (`GET /test-report` verifying row accounting, rupee reconciliation, holdout WAPE vs. baseline, and `expected_findings.csv` comparison), plus Read-Aloud voice synthesis (`en-IN` / `hi-IN` / `or-IN`), **Simple Visual Cards** mode with Stock Tank Gauges, Box/Carton counters, 3-step visual "Why?", and verified Hindi & Odia templates for low-literacy shopkeepers.
- **Phase 5 & Indian Merchant Automation (Complete & verified):** Money Leak Meter (`GET /money-leak` with explicitly labelled estimated missed sales), **Shop Owner Login & Real-Time State Adaptation** (`POST /login`, `GET /profile` saving owner name, shop name, state, warehouse WhatsApp & password), **2027 Odisha/Regional State Festival Calendar** (`GET /festive-timeline` with all 11 Odisha/India 2027 occasions + regional festivals for WB, MH, GJ, TN, KA & North India), **Price Watch, Margin Guard & Expiry Alerts** (`GET /price-watch` backed by saved `13 Dec 2026` DoCA & MoSPI price snapshot in `data/market/price_snapshot_2026_12_13.json`, MRP ceiling guard, Buy Slightly Earlier / Smaller Lots hints, and shelf-life warnings), **Auto-Planned Warehouse WhatsApp Dispatch** (`GET /warehouse-dispatch`, `POST /warehouse-dispatch/approve` combining shortages + festival needs with delivery-by dates awaiting 1-tap owner approval), **Hindi/Odia/English Voice Stock Entry** + reactive UI auto-sync (`GET /sync-status`, `useAutoSync`), **Weekday Patterns & Unusual Changes Feed**, Shock Test 1-click scenarios, Tell It What's Coming, Stock Add/Edit/Receive/Archive, Stock Rescue clearance floor (`>= unit_cost`), Market Dues ledger, Employee redaction, and deduped Mini Autonomous Agent.
- **All PRD Features F1–F10 & Extras Complete.**

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, pandas, SQLite, statsmodels (Holt-Winters), LightGBM, Croston
- **Frontend:** React 19 (Vite), TypeScript, Tailwind CSS v4, Recharts, Lucide, 21st.dev components (`FileDropzone`, Glass KPI pattern)
- **LLM Explanation Layer:** Optional OpenAI-compatible client (configured for NVIDIA NIM `nvidia/nemotron-3-ultra-550b-a55b` via `NVIDIA_API_KEY`); falls back to deterministic templates if no key is configured or if numeric verification fails.

---

## Setup & Running

### 1. Clone & Configure Environment

```powershell
cp .env.example .env
```

Optional: set `NVIDIA_API_KEY` in `.env` when LLM explanations are enabled, and optionally set Meta WhatsApp Cloud API credentials (`WHATSAPP_PROVIDER=meta_cloud`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`) for live WhatsApp delivery. Without those keys, StockSaathi runs cleanly offline with deterministic templates and the **Sandbox WhatsApp Bot Simulator** (`/whatsapp-bot`).

### 2. Backend Python Environment

Using an existing Python 3.12+ environment or a dedicated virtual environment:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Generate Phase 1 Synthetic Data & Answer Key

```powershell
python backend/scripts/generate_data.py
```

Outputs:
- `data/synthetic/products.csv`
- `data/synthetic/inventory.csv`
- `data/synthetic/sales.csv`
- `data/expected_findings.csv` *(test answer key — never read by the application)*
- `data/fixtures/broken/` *(broken CSV edge-case fixtures)*

### 4. Run Full Test Suite (Phases 1–5)

```powershell
cd backend
pytest -v
```

### 5. Run Backend & Frontend End-to-End

Terminal 1 (Backend API on port `8000`):

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

Terminal 2 (Frontend UI on port `5173`):

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`, configure your store name & state on `/login`, and click **"Load Sample Grocery Dataset (50 SKUs)"** or drag-and-drop your CSVs on `/upload`.

### 6. GitHub Pages Deployment Note

`.github/workflows/deploy.yml` runs backend `pytest -v` and deploys the Vite frontend bundle (`frontend/dist`) to GitHub Pages (`https://skm127.github.io/Stock-sathi/`). Because GitHub Pages hosts static frontend assets only, pair it with a running FastAPI backend URL via `VITE_API_BASE_URL` or run `uvicorn app.main:app --port 8000` locally.

### 7. Vercel Deployment (Vercel Services — Beta)

`vercel.json` configures [Vercel Services (Beta)](https://vercel.com/docs/services) to deploy both `frontend` (`frontend/`) and FastAPI `backend` (`backend/`, entrypoint `main:app`) together under one domain with `/api/(.*)` routed to the Python backend.

```bash
npm i -g vercel
vercel login
vercel link
vercel --prod
```

- **Database on Vercel Functions:** When running on Vercel (`VERCEL=1`), SQLite automatically falls back to ephemeral `/tmp/stocksaathi.db` because the function bundle filesystem is read-only. For durable multi-instance persistence in production, attach a Vercel Marketplace database (such as Neon Postgres or Turso SQLite).
- **Large ML dependencies:** New Vercel projects support up to **5 GB** bundles by default (`VERCEL_SUPPORT_LARGE_FUNCTIONS=1` can be added via `vercel env add VERCEL_SUPPORT_LARGE_FUNCTIONS` for existing projects if Python ML libraries exceed 500 MB).

---

## Key Business Assumptions

1. Single business with one stock location; all currency values are in **INR (₹)**.
2. Daily demand is totalled per product per day; days with no rows represent zero sales.
3. Lead time `L` is in days (assumed `7` days and flagged if blank); stock review period `R = 7` days; service factor `z = 1.65` (~95% service level).
4. Negative `quantity` in `sales.csv` represents a customer return.
5. `inventory.csv` represents a stock snapshot taken on the final sales date.
6. Short history rules: `< 14` days → no forecast (`"not enough data"`); `14–59` days → moving average marked low confidence.
7. Status priority (first match wins): `Dead` → `Slow` → `Critical` → `Reorder` → `Healthy`. Dead and Slow items never receive order recommendations.
8. Every uploaded row is strictly accounted for: `rows_read == accepted + flagged + rejected`.
