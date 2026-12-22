# 🚀 RegulaFlow AI

### Smart Compliance. Simplified Business.

<p align="center">
  <img src="https://img.shields.io/badge/AI-Powered-7C3AED?style=for-the-badge" alt="AI-Powered" />&nbsp;
  <img src="https://img.shields.io/badge/RAG-Enabled-2563EB?style=for-the-badge" alt="RAG-Enabled" />&nbsp;
  <img src="https://img.shields.io/badge/Agentic_AI-Ready-0D9488?style=for-the-badge" alt="Agentic AI Ready" />&nbsp;
  <img src="https://img.shields.io/badge/Region-Punjab%2C%20Pakistan-16A34A?style=for-the-badge" alt="Punjab, Pakistan" />
</p>

<p align="center">
  <b>An AI-assisted regulatory compliance helper for food businesses in Punjab, Pakistan: restaurants, cafes, bakeries, catering and food manufacturing.</b>
</p>

> **Important:** RegulaFlow AI is a hackathon MVP that gives guidance only, based on the official documents listed in `data/regulatory_docs/sources.json`. It is not a government authority or legal advice. It cannot certify that a business is compliant, or confirm that a document is genuine or legally valid. AI can make mistakes. Anything uncertain is marked **Needs Verification** and should be confirmed with the relevant authority.

---

## 📌 Overview

Small and medium-sized food businesses often struggle to identify applicable laws, understand licensing requirements, manage documents and track obligations.

**RegulaFlow AI** brings official regulatory information, document review, compliance planning and an AI assistant into one system, so businesses get structured, source-backed guidance instead of searching lengthy legal documents.

**Our mission:** make regulatory compliance more accessible, understandable and manageable through AI.

---

## ✨ Key Features

### 🏢 Business Onboarding
- Sign up and sign in, with passwords stored as bcrypt hashes.
- Business profile built through a 4-step onboarding wizard.

### 🔍 Compliance Assessment
- Finds requirements that may apply, using retrieval from official sources.
- Shows why each item may apply, its conditions and its source.
- Statuses: Mandatory, Conditionally Applicable, Not Applicable, Informational, Needs Verification.

### 📄 My Documents (optional)
- Upload PDF, JPG or PNG files.
- Text is read with PyMuPDF or Tesseract OCR and given an automatic review.

### 📋 Action Plan
- Tasks generated from the assessment and documents, with priorities, sources and status tracking.
- Due dates appear only when an official source states one. User reminders are not legal deadlines.

### 📊 Dashboard
- Figures calculated from the signed-in user's own records.

### 🤖 AI Assistant
- Answers questions from official sources and the user's own records.
- Says when information is unavailable instead of inventing an answer.

---

## 🧠 How It Works

```mermaid
flowchart TD
    A["Business Registration"] --> B["Business Profile"]
    B --> C["Requirement Discovery"]
    K["Regulatory Knowledge Base"] --> C
    C --> G["Action Plan"]
    H["Document Upload (optional)"] --> I["Document Review"]
    I --> G
    G --> D["Dashboard"]
    K --> F["AI Assistant"]
```

### 🔎 RAG Pipeline

```mermaid
flowchart TD
    A["Official Regulatory PDFs"] --> B["Text Extraction"]
    B --> C["Text Cleaning"]
    C --> D["Chunking"]
    D --> E["Sentence Transformers Embeddings"]
    E --> F["ChromaDB Vector Store"]
    G["User Question"] --> H["Semantic Retrieval"]
    F --> H
    H --> I["Relevant Context"]
    I --> J["Groq LLM"]
    J --> K["Source-Backed Answer"]
```

---

## 🏛️ Regulatory Coverage

| Department | Regulatory Focus |
| --- | --- |
| PFA | Food safety, licensing, food standards and regulations |
| EPA | Environmental protection requirements |
| PRA | Punjab sales tax on services |
| PERA | Relevant enforcement and regulatory framework |
| FBR | Federal taxation and registration requirements |

### Known Limitations
- Sources are **Punjab-wide and federal**. City authority rules are **not covered**. Lahore, Faisalabad, Rawalpindi and Multan are planned. Other cities are accepted, but the app states that verified coverage has not been added.
- Some regulations are scanned images and are not searchable yet, so questions about them show Needs Verification.
- Document reading is English only, and OCR and AI can make mistakes.
- Refreshing the browser signs the user out.
- No email verification or password reset.
- Login lockout is per account, not per IP address.
- Free-tier hosting limits apply. The first question after a restart is slow.

---

## 🛠️ Technology Stack

| Component | Technology |
| --- | --- |
| Frontend | Streamlit |
| Application Logic | Python |
| Database | Supabase PostgreSQL |
| ORM | SQLAlchemy |
| Data Validation | Pydantic |
| LLM | Groq API |
| RAG Framework | LangChain |
| Embeddings | Sentence Transformers (local) |
| Vector Database | ChromaDB |
| PDF and OCR | PyMuPDF, Tesseract OCR |
| Deployment | Streamlit Community Cloud |

---

## ⚙️ Installation & Setup

**Requirements:** Python 3.10 or newer, Git, a Supabase project, a Groq API key, and Tesseract OCR (optional but recommended).

### 1. Clone and install

```bash
git clone https://github.com/JiyaSheikh06/RegulaFlow-AI.git
cd RegulaFlow-AI
python -m venv .venv
```

Activate the environment:

```powershell
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

The first install is large because Sentence Transformers includes PyTorch.

### 2. Environment variables

Copy `.env.example` to `.env` and fill it in. Never commit `.env`.

| Variable | Meaning |
| --- | --- |
| `APP_ENV` | `development` or `production` |
| `DATABASE_URL` | Supabase **Session pooler** connection string |
| `GROQ_API_KEY` | Your Groq API key |
| `GROQ_MODEL` | A model available in your Groq console, for example `openai/gpt-oss-120b` |
| `TESSERACT_CMD` | Windows only: full path to `tesseract.exe`, without quotes |

### 3. Supabase
1. Create a project at supabase.com. Use a database password with letters and numbers only.
2. Click **Connect** and choose the **Session pooler** string (host contains `pooler.supabase.com`, user is `postgres.<project-ref>`). The direct connection can fail on IPv4-only networks.
3. Add it to `.env`, replacing `[YOUR-PASSWORD]` (including the brackets) with your password.
4. Create the tables and enable row-level security:
   ```bash
   python -m scripts.check_db
   python -m scripts.init_db
   ```
5. For a database created in an earlier version, run `python -m scripts.check_deployment` to find missing tables or columns.

### 4. Groq
Create an API key in the Groq console. Models are retired over time, so confirm `GROQ_MODEL` against the console list. Use **Settings > Test AI connection** in the app to check it.

### 5. Tesseract OCR
- Windows: install the UB Mannheim build with English data and set `TESSERACT_CMD`.
- Streamlit Cloud: `packages.txt` installs it automatically.
- Without Tesseract, text-based PDFs still work, but scans and photos cannot be read.

### 6. Knowledge base (ChromaDB)
1. Put official government PDFs under `data/regulatory_docs/`.
2. List each one in `data/regulatory_docs/sources_master.json` with its title, department and source URL. Set `"verified": true` only after checking it on the official site.
3. Build and test the index:
   ```bash
   python -m scripts.build_sources
   python -m rag.ingest
   python -m scripts.ask "your question" --retrieval-only
   ```

The index in `data/chroma/regulatory/` contains public regulation text only. Re-run `rag.ingest` when sources change, then restart the app.

### 7. Run

```bash
streamlit run app.py
```

---

## 🧪 Testing

```bash
python -m scripts.run_all_tests              # offline, security and deployment checks
python -m scripts.run_all_tests --with-live  # also runs real Groq checks
python -m scripts.check_security
python -m scripts.check_deployment
```

Reports are saved in `data/test_reports/` (git-ignored). Tests create and delete throwaway users in your database.

---

## ☁️ Deploying to Streamlit Community Cloud

1. Run `python -m scripts.check_deployment` and fix any FAIL.
2. Run `python -m scripts.check_deployment --pins` and paste the exact versions into `requirements.txt`.
3. Make sure `data/chroma/` is **not** in `.gitignore`, then run `git add data/chroma`.
4. Run `python -m scripts.check_security`, then push to GitHub.
5. At share.streamlit.io, create an app from your repository and set the main file to `app.py`.
6. In **Advanced settings**, choose a Python version and add your secrets (see `.streamlit/secrets.toml.example`):
   ```toml
   APP_ENV = "production"
   DATABASE_URL = "postgresql://postgres.<project-ref>:<your-password>@<pooler-host>:5432/postgres"
   GROQ_API_KEY = "<your key>"
   GROQ_MODEL = "openai/gpt-oss-120b"
   ```
7. Deploy, then check System readiness and **Test AI connection** under **Settings**.
8. Before a demo, wake the app and ask one question so the embedding model downloads.

---

## 🔐 Security, Privacy & Responsible AI

- **Verified sources:** official documents only, with traceable references. No invented laws, fees, deadlines or links.
- **Human review:** uncertain cases are flagged for professional verification.
- **Secrets:** kept in `.env` locally and Streamlit secrets in production, never displayed.
- **Accounts:** bcrypt password hashes; five wrong attempts lock an account for 15 minutes.
- **User isolation:** customer data queries are filtered by the server-side session's user id. Row-level security blocks Supabase's public API; the app uses a server credential, so isolation is enforced in code and checked by tests.
- **Uploads:** PDF, JPG, JPEG or PNG, checked by content, maximum 5 MB and 20 PDF pages, no password-protected PDFs. Files are stored privately in the database; extracted text is not stored.
- **AI processing:** if "Use AI" is ticked during upload, up to 8,000 characters of document text are sent to Groq.

---

## 🌟 Future Scope

- Coverage for more cities and provinces.
- Urdu-language assistance.
- Automated regulatory updates and change detection.
- Advanced multi-agent coordination and analytics.
- Government portal integrations, subject to official authorization.
- Stronger document verification workflows.

---

## 👥 Team

| Team Member | Contribution |
| --- | --- |
| Javairiya Naeem ([@JiyaSheikh06](https://github.com/JiyaSheikh06)) | Team Lead & AI Developer |
| Syed Imad Uddin | AI Implementation Developer |
| Muhammad Musa Khan Niazi | Full Stack Developer |
| Haseeb Ahmad | Regulatory Research Lead |
| Adeeba Khalid | Technical Documentation |
| Hasham ur Rahman | Presentation and Pitch Support |

---

## 📄 Licences

PyMuPDF is released under the AGPL or a commercial licence. Check its terms before any commercial launch.

<p align="center">
  <strong>RegulaFlow AI</strong><br>
  <em>Understand Regulations. Simplify Compliance. Focus on Your Business.</em>
</p>