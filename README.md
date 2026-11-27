# ClauseGuard

**Agentic RAG & Commercial Governance-as-a-Service (GaaS) Platform** for **Commercial Construction, Builders, Interior Designers, and Real Estate Developers & Agencies**.

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/ndia4343/clauseguard)

---

## Part 1: Commercial & Client Overview

### What Problem ClauseGuard Solves
Construction builders, interior design studios, and real estate teams lose profit margin in three predictable places: one-sided contracts signed under deadline pressure, unverified variation markups during execution, and front-loaded payment applications released without valid lien waivers.

Generic chat tools give inconsistent answers in an open text box and cannot enforce company rules or check payment schedule math. ClauseGuard combines **Agentic RAG contract retrieval** with a **locked Company Playbook**, **DuckDB SQL payment audits**, and **Director-level sign-off governance**.

### Who Uses ClauseGuard

- **General Contractors & Builders:** Audits subcontractor tenders before signing, catches *pay-if-paid* traps and uncapped liquidated damages, and verifies monthly AIA G702/G703 payment applications.
- **Interior Designers & Fit-Out Studios:** Reviews joinery, MEP, and FF&E vendor agreements, controls client design-revision variation markups, and verifies building-management insurance certificates (COIs) before site mobilization.
- **Real Estate Developers & Commercial Estate Agents:** Audits main contractor tenders, variation orders, draw releases, tenant improvement (TI) fit-out clauses, and Sale & Purchase Agreement (SPA) milestone terms.

### Core Commercial Modules

1. **Pre-Bid & Subcontracts**
   - Reviews incoming construction, fit-out, and vendor contracts prior to execution.
   - Flags contingent *pay-if-paid* wording, uncapped daily delay penalties, unilateral back-charges without cure notice, broad-form indemnification, and ambiguous site cleanup or temporary power scope.
   - Generates inline visual redlines (struck text + replacement wording) and calculates financial exposure in the active project currency.

2. **Change Orders & Variations**
   - Audits variation and design-revision quotes against the contract's **Baseline Scope of Work (SOW)**.
   - Catches duplicate base-scope billing, markup percentages exceeding house limits, and unverified schedule extensions.

3. **COI & Insurance Compliance**
   - Checks subcontractor and fit-out vendor **ACORD 25** certificates against project insurance requirements.
   - Verifies General Liability and Umbrella coverage limits, Additional Insured endorsements, Waiver of Subrogation clauses, and policy expiration dates.

4. **Pay Apps & Draw Releases (AIA G702 / G703)**
   - Validates monthly Schedule of Values (SOV) billing line by line using an in-memory **DuckDB** SQL engine.
   - Flags front-loaded line items, calculates retainage withholdings, and blocks payment certification when a statutory lien waiver is missing.

### Governance, Roles & Multi-Currency Controls

- **Company Playbook (`PRO`):** Commercial Directors lock company-wide risk thresholds—maximum liquidated damages cap, maximum variation markup %, minimum General Liability coverage, and standard retainage %. Every document is scored against those rules.
- **Role-Based Access Control (RBAC):**
  - **Commercial Director (Admin):** Full portfolio access, edits Company Playbook rules, manages workspace seats, signs off on Critical/High risks, and dispatches outward riders.
  - **Quantity Surveyor / Estimator:** Uploads tenders, variations, and pay apps; approves Moderate amendments; drafts transmittals; escalates Critical/High items to the Director.
  - **Site Project Manager:** Uploads ACORD 25 COIs and site variation quotes for compliance checks with view-only access to contract margins and external dispatch.
- **Maker-Checker Sign-Off Gate:** External transmittal dispatch stays locked until every Critical or High-risk item receives Commercial Director sign-off.
- **Commercial Transmittal & Rider:** Every approved amendment automatically populates a formal qualification letter ready to copy, export as `.TXT`, print as an Audit PDF Dossier, or send via email.
- **Multi-Currency Support:** Converts exposures, SOV tables, and margin-protected totals across `USD`, `GBP`, `AED`, `SAR`, `AUD`, and `PKR`.

---

## Part 2: Technical Architecture & Setup

### System Architecture

```mermaid
flowchart TD
    User["Commercial Director / QS / Designer / Site PM"] -->|Browser HTTPS| NextApp

    subgraph VercelNext["Next.js App Router (Unified Domain)"]
        NextApp["ClauseGuard Commercial Control UI"]
        NextApp --> Mod1["4-Module Audit & Redline Workspace"]
        NextApp --> Mod2["DuckDB SOV & Rate Card Matrix"]
        NextApp --> Mod3["Director Sign-Off & Commercial Transmittal"]
    end

    NextApp -->|Route: /api/*| FastAPI

    subgraph VercelPython["Python FastAPI Serverless (/api/index.py via vercel.json)"]
        FastAPI["FastAPI Engine (api/index.py)"]
        FastAPI -->|POST /api/margin-check| DuckDB["DuckDB Engine (/tmp Ephemeral)"]
        DuckDB --> Rates["Baseline Rate Card & SOV Rules"]
        FastAPI -->|POST /api/audit-contract| Pipeline["Agentic RAG Audit Pipeline"]
        Pipeline --> Extract["pypdf Text Extraction"]
        Extract --> FAISS["FAISS-CPU Vector Indexer"]
        FAISS --> Gemini["Google Gemini API (Structured Extraction)"]
        FastAPI -->|POST /api/send-brief| Resend["Resend API Dispatcher"]
    end
```

### Core API Endpoints

All endpoints run on the same domain under `/api/*` configured via `vercel.json`:

1. **`POST /api/audit-contract`**
   - Accepts multipart file uploads (`.pdf`, `.docx`, `.txt`) or `contract_text_override` alongside `project_reference` and active Playbook rules.
   - Extracts document text (`pypdf`), indexes clauses in `faiss-cpu` (`IndexFlatIP`), evaluates clauses against Playbook thresholds, and returns structured risk findings, financial exposure, and inline redline diffs.
2. **`POST /api/margin-check`**
   - Accepts tender unit rates or AIA G702/G703 Schedule of Values line items.
   - Runs SQL validation against ephemeral **DuckDB** (`/tmp/clauseguard_rates.duckdb`) to compute unit-rate variance, line-item overbilling, retainage math, and net certified payment.
3. **`POST /api/send-brief`**
   - Formats and dispatches the Commercial Rider and qualification notice via **Resend API** (`resend.Emails.send`), returning a structured preview payload if `RESEND_API_KEY` is not configured in local development.

### Tech Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend** | Next.js (App Router), TypeScript, Tailwind CSS | Commercial workspace, redline diff viewer, RBAC controls, and transmittal builder |
| **Backend** | Python FastAPI (`api/index.py`) | REST endpoints for contract parsing, SOV validation, and email dispatch |
| **Deployment** | Vercel Serverless (`vercel.json`) | Single-domain routing serving Next.js and Python serverless functions |
| **Document Parsing** | `pypdf` & `faiss-cpu` | Clause segmentation and in-memory vector similarity retrieval |
| **Data & SOV Engine** | `duckdb` | Ephemeral columnar SQL validation for rate cards and AIA G702/G703 schedules |
| **Agentic Audit Engine** | Google Gemini API | Structured clause risk classification and redline synthesis |
| **Email Delivery** | `resend` | Outbound commercial transmittal and audit brief delivery |

---

## Local Development

### 1. Prerequisites
- Node.js 18+ and `pnpm` (or `npm`)
- Python 3.10+

### 2. Clone and Install
```bash
git clone https://github.com/ndia4343/clauseguard.git
cd clauseguard

# Install Next.js frontend dependencies
pnpm install

# Install Python backend dependencies
pip install -r requirements.txt
```

### 3. Environment Variables
Copy `.env.example` to `.env.local`:
```bash
cp .env.example .env.local
```

Configure your keys:
```env
GEMINI_API_KEY=AIzaSy...
RESEND_API_KEY=re_...
RESEND_FROM_EMAIL=ClauseGuard Alerts <onboarding@resend.dev>
DUCKDB_PATH=/tmp/clauseguard_rates.duckdb
```

### 4. Running Locally
In terminal 1, run the FastAPI backend:
```bash
uvicorn api.index:app --reload --port 8000
```

In terminal 2, run the Next.js development server:
```bash
pnpm dev
```

Open `http://localhost:3000` in your browser. Next.js proxies `/api/*` requests to `http://127.0.0.1:8000/api/*` during local development.

---

## Vercel Deployment

1. Push your repository to GitHub (`ndia4343/clauseguard`).
2. In the [Vercel Dashboard](https://vercel.com/new), import the repository.
3. Add the **Environment Variables** in project settings:
   - `GEMINI_API_KEY`: Your Google AI Studio Gemini API key.
   - `RESEND_API_KEY`: Your Resend API key.
   - `RESEND_FROM_EMAIL`: Sender address (e.g., `onboarding@resend.dev` or your verified domain).
4. Click **Deploy**. Vercel detects `next.config.mjs`, builds the Next.js frontend, packages `/api/index.py` as a Python Serverless Function, and applies routing via `vercel.json`.

---

## License

Commercial Enterprise License. Built for commercial construction builders, interior design studios, and real estate developers & agencies.
