# ClauseGuard

> **Commercial Construction & Solar Subcontract Risk and Tender Audit SaaS Platform**  
> *Ready for 1-Click Vercel Deployment with Unified Next.js App Router + Python FastAPI on a Single Permanent Domain.*

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fyour-org%2Fclauseguard&env=GEMINI_API_KEY,RESEND_API_KEY,RESEND_FROM_EMAIL)

---

## 🏗️ Overview

**ClauseGuard** is a domain-specialized commercial procurement intelligence platform engineered specifically for **commercial construction general contractors, utility-scale solar EPCs, and specialized trade subcontractors**.

Rather than relying on generic LLM chatbots, ClauseGuard executes a deterministic, multi-stage legal and commercial procurement pipeline that audits unexecuted subcontracts, extracts high-risk clauses, detects scope omissions, cross-references tender unit rates against trade rate cards stored in **DuckDB**, and dispatches executive briefs to commercial directors via the **Resend API**.

---

## 🏛️ System Architecture

```mermaid
graph TD
    User["Commercial Bid Manager / Subcontractor"] -->|Browser HTTPS| VercelDomain["ClauseGuard on Vercel (Unified Domain)"]
    
    subgraph "Next.js 14 App Router"
        VercelDomain -->|Route: /| Dashboard["Commercial Mission Control"]
        Dashboard --> AuditView["Tender Risk & Redline Explorer"]
        Dashboard --> MarginView["DuckDB Rate Card Variance Matrix"]
        Dashboard --> BriefView["Executive Brief & Resend Dispatch Modal"]
    end

    subgraph "Python FastAPI Serverless (/api/index.py via vercel.json)"
        VercelDomain -->|Route: /api/*| FastAPIEngine["FastAPI Engine (api/index.py)"]
        
        FastAPIEngine -->|POST /api/audit-contract| StageAudit["3-Stage Commercial Audit Pipeline"]
        StageAudit --> PyPDF["pypdf Text Extraction"]
        PyPDF --> FAISS["FAISS-CPU Vector Indexer"]
        FAISS --> Gemini["Google Gemini API (3-Stage Analysis)"]
        
        FastAPIEngine -->|POST /api/margin-check| DuckDBEngine["DuckDB Engine (/tmp Ephemeral)"]
        DuckDBEngine --> RateCard["Subcontractor Baseline Rate Card"]
        
        FastAPIEngine -->|POST /api/send-brief| ResendEngine["Resend API Dispatcher"]
    end
```

---

## ⚡ Core API Endpoints

All endpoints run on the same permanent domain under `/api/*` mapped via `vercel.json`:

### 1. `POST /api/audit-contract`
* **Input**: Multipart file upload (`.pdf`) or `contract_text_override` + `project_reference`.
* **Execution**:
  1. **Stage 1 (Ingestion & Indexing)**: `pypdf` extracts page text and segments clauses by Articles and Sections. Chunks are converted into normalized semantic feature vectors and indexed in `faiss-cpu` (`IndexFlatIP`).
  2. **Stage 2 (Risk & Gap Identification)**: Queries FAISS index for high-hazard contract domains:
     - **Liquidated Damages & Delay Escalation**: Uncapped daily penalties, milestone backcharges.
     - **Pay-When-Paid / Pay-If-Paid Traps**: Conditions precedent shifting owner insolvency risk.
     - **Uncapped Liabilities & Indemnity Imbalances**: Broad-form indemnity covering GC negligence.
     - **Missing Scope & Compliance Gaps**: Omitted geotechnical rock refusal protocols, crane pad allocations, utility interconnection demarcation boundaries.
  3. **Stage 3 (Negotiation Synthesis)**: Google Gemini API formats structured JSON containing verbatim excerpts, commercial risk analysis, exposure estimates, and plain-English strike-through / insert redlines.

### 2. `POST /api/margin-check`
* **Input**: Tender line items containing trade discipline, scope description, quantity, and unit rate.
* **Execution**:
  - Connects to **DuckDB** using ephemeral storage in `/tmp/clauseguard_rates.duckdb`.
  - Queries pre-seeded trade baseline cost cards (e.g., ground-mount pile driving, bifacial module mechanical clipping, 1500V DC collection trenching, 34.5kV MV transformer setting).
  - Computes unit rate variance percentage, dollar shortfall exposure, and risk classification (`CRITICAL_DEFICIT`, `MARGIN_COMPRESSION`, `COMMERCIALLY_VIABLE`, `PROFIT_SURPLUS`).

### 3. `POST /api/send-brief`
* **Input**: Recipient email, project name, risk score, red-flag clauses, margin warnings, and negotiation priorities.
* **Execution**:
  - Formats a commercial HTML email tailored for Executive Directors and Legal Counsel.
  - Dispatches the brief via **Resend API** (`resend.Emails.send`).
  - Graceful fallback: If `RESEND_API_KEY` is not yet configured, returns a simulated response with delivery ID and full HTML preview.

---

## 💻 Tech Stack

| Component | Technology | Description |
| :--- | :--- | :--- |
| **Frontend** | Next.js 14 (App Router) | High-performance React framework with TypeScript and Tailwind CSS |
| **Backend** | Python FastAPI | Asynchronous Python REST API configured inside `/api/index.py` |
| **Deployment** | Vercel Serverless | Single-domain unified routing configured via `vercel.json` |
| **AI Legal Engine** | Google Gemini API | 3-stage contract audit, risk categorization, and redline markup generation |
| **PDF Extraction** | `pypdf` | Serverless-safe PDF parsing and page-level text extraction |
| **Vector Search** | `faiss-cpu` | In-memory semantic chunk indexing and high-speed similarity retrieval |
| **Data Engine** | `duckdb` | Ephemeral columnar database in `/tmp` for trade rate card benchmarks |
| **Email Dispatch** | `resend` | Formatted executive brief email delivery system |

---

## 🛠️ Local Development

### 1. Prerequisites
- Node.js 18+ and `pnpm` (or `npm`)
- Python 3.10+

### 2. Clone and Install
```bash
git clone https://github.com/your-org/clauseguard.git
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
pnpm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser. Next.js automatically rewrites `/api/*` to `http://127.0.0.1:8000/api/*` in development!

---

## 🚀 1-Click Vercel Deployment

1. Push your repository to GitHub, GitLab, or Bitbucket.
2. In the [Vercel Dashboard](https://vercel.com/new), import the repository.
3. Add the following **Environment Variables** in project settings:
   - `GEMINI_API_KEY`: Your Google AI Studio Gemini API key.
   - `RESEND_API_KEY`: Your Resend API key.
   - `RESEND_FROM_EMAIL`: Sender address (e.g. `onboarding@resend.dev` or your verified domain).
4. Click **Deploy**. Vercel will automatically detect `next.config.mjs`, build the Next.js frontend, package `/api/index.py` as a Python Serverless Function, and configure routing via `vercel.json` on your custom domain!

---

## 🛡️ Commercial Focus & Terminology

ClauseGuard adheres strictly to **commercial construction, EPC procurement, and contract law terminology**:
- **Pay-When-Paid vs Pay-If-Paid**: Identifies conditional payment wording shifting upstream insolvency.
- **Liquidated Damages Caps**: Enforces standard commercial ceilings (e.g., maximum 5% to 10% of Subcontract Value).
- **Subsurface Differing Conditions**: Flags geotechnical omission hazards (rock refusal, pre-drilling).
- **Demarcation of Responsibility**: Clarifies solar utility witness testing, NETA commissioning, and crane pad furnishing.
- **Plain-English Redlines**: Provides exact STRIKE / INSERT clauses ready to paste into subcontract addenda.

---

## 📄 License
Commercial Enterprise License. Built for commercial construction contractors and solar EPC builders.
