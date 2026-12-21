# 🚀 RegulaFlow AI

### Smart Compliance. Simplified Business.

<p align="center">
  <img src="https://img.shields.io/badge/AI-Powered-7C3AED?style=for-the-badge" alt="AI-Powered" />&nbsp;
  <img src="https://img.shields.io/badge/RAG-Enabled-2563EB?style=for-the-badge" alt="RAG-Enabled" />&nbsp;
  <img src="https://img.shields.io/badge/Agentic_AI-Ready-0D9488?style=for-the-badge" alt="AgenticAI-Ready" />&nbsp;
  <img src="https://img.shields.io/badge/Region-Punjab%2C%20Pakistan-16A34A?style=for-the-badge" alt="Punjab-Pakistan" />
</p>

<p align="center">
  <b>An AI-powered regulatory compliance assistant designed to simplify complex regulations for small and medium-sized food businesses in Punjab, Pakistan.</b>
</p>

---

## 📌 Overview

Navigating regulatory requirements can be complicated and time-consuming for small and medium-sized businesses. Business owners often struggle to identify applicable laws, understand licensing requirements, manage documentation, and keep track of compliance obligations.

**RegulaFlow AI** aims to simplify this process through AI-powered regulatory intelligence.

The platform brings verified regulatory information, intelligent document analysis, personalized compliance planning, and an AI assistant into one centralized system.

Instead of manually searching through lengthy legal documents, businesses can interact with relevant regulatory information and receive structured, source-backed guidance.

### 🎯 Our Mission

To make regulatory compliance more accessible, understandable, and manageable for businesses through AI.

---

## ✨ Key Features

### 1. 🏢 Business Onboarding & Profiling

- Secure user authentication.
- Business registration and profile management.
- Collect business type, location, size, and operational details.
- Build a business-specific compliance profile.

### 2. 📚 Regulatory Knowledge Base

- Centralized collection of verified regulatory documents.
- Punjab-specific and relevant federal regulations.
- Organized regulatory information from PFA, EPA, PRA, PERA, and FBR.
- Document metadata, source URLs, and verification information.
- Semantic search using Retrieval-Augmented Generation (RAG).

### 3. 🤖 AI Regulatory Assistant

- Ask questions in natural language.
- Retrieve relevant regulatory provisions.
- Generate answers using retrieved document context.
- Provide supporting sources with regulatory responses.
- Identify when relevant information is unavailable instead of inventing an answer.

### 4. 🔍 Requirement Discovery Agent

- Analyze business profiles.
- Identify potentially applicable regulatory requirements.
- Classify requirements as:
  - Mandatory
  - Conditionally Applicable
  - Not Applicable
  - Informational
  - Needs Verification

### 5. 📄 Document Intelligence

- Upload relevant business documents.
- Extract information from PDFs and images.
- Identify document details and important dates.
- Flag missing, expired, or uncertain information.
- Highlight documents requiring further verification.

### 6. 📋 Personalized Compliance Planning

- Generate business-specific compliance checklists.
- Organize requirements by priority.
- Identify relevant deadlines where verified.
- Create actionable compliance tasks.
- Help businesses track their progress.

### 7. 📊 Compliance Dashboard

- Centralized business compliance overview.
- Task and requirement tracking.
- Document status visibility.
- Progress monitoring.

---

## 🧠 How RegulaFlow AI Works

The platform follows a modular AI-powered workflow.

```mermaid
flowchart TD
    A["Business Registration"] --> B["Business Profile"]
    B --> C["Requirement Discovery"]
    C --> D["Regulatory Knowledge Base"]
    D --> E["RAG Retrieval Engine"]
    E --> F["AI Regulatory Assistant"]
    F --> G["Personalized Compliance Plan"]
    H["Business Document Upload"] --> I["Document Intelligence"]
    I --> J["Document Review"]
    J --> G
    G --> K["Compliance Dashboard"]
```

### 🔎 RAG Pipeline

The regulatory knowledge base uses Retrieval-Augmented Generation to ground AI responses in verified regulatory documents.

```mermaid
flowchart TD
    A["Official Regulatory PDFs"] --> B["Text Extraction"]
    B --> C["Text Cleaning"]
    C --> D["Document Chunking"]
    D --> E["Sentence Transformers Embeddings"]
    E --> F["ChromaDB Vector Store"]
    G["User Question"] --> H["Semantic Retrieval"]
    F --> H
    H --> I["Relevant Regulatory Context"]
    I --> J["Groq LLM"]
    J --> K["Source-Backed Answer"]
```

**Core RAG principles:**

- Use verified regulatory sources only.
- Preserve document metadata.
- Retrieve relevant passages before generating answers.
- Include supporting source information.
- Avoid unsupported regulatory claims.

---

## 🏛️ Regulatory Coverage

The initial knowledge base focuses on Punjab, Pakistan, and relevant federal requirements.

| Department | Regulatory Focus                                       |
| ---------- | ------------------------------------------------------ |
| PFA        | Food safety, licensing, food standards and regulations |
| EPA        | Environmental protection and applicable requirements   |
| PRA        | Punjab sales tax on services                           |
| PERA       | Relevant enforcement and regulatory framework          |
| FBR        | Federal taxation and registration requirements         |

*Regulatory applicability depends on the business profile, location, and relevant legal provisions. Coverage will be limited to verified documents and supported locations.*

---

## 🛠️ Technology Stack

| Component                   | Technology                |
| --------------------------- | ------------------------- |
| Frontend                    | Streamlit                 |
| Backend / Application Logic | Python                    |
| Database                    | Supabase PostgreSQL       |
| ORM                         | SQLAlchemy                |
| LLM                         | Groq API                  |
| Embeddings                  | Sentence Transformers     |
| Vector Database             | ChromaDB                  |
| RAG Framework               | LangChain                 |
| PDF Processing              | PyMuPDF                   |
| OCR                         | Tesseract OCR             |
| Data Validation             | Pydantic                  |
| Version Control             | Git & GitHub              |
| Deployment                  | Streamlit Community Cloud |

---

## 🏗️ Development Roadmap

The project is organized into modular development phases.

| Phase | Development Area                | Scope                                                            |
| ----- | ------------------------------- | ---------------------------------------------------------------- |
| 0     | Project Foundation              | Project structure, configuration, UI foundation                  |
| 1     | Authentication & Database       | User authentication and database integration                     |
| 2     | Business Onboarding             | Business profiles and onboarding workflow                        |
| 3     | Regulatory Knowledge Base & RAG | PDF ingestion, embeddings, retrieval and source-backed responses |
| 4     | Requirement Discovery Agent     | Business-specific regulatory requirement identification          |
| 5     | Document Intelligence           | Document extraction, analysis and verification flags             |
| 6     | Compliance Planning Agent       | Personalized checklists and action plans                         |
| 7     | Dashboard & AI Assistant        | Integrated dashboard and regulatory assistant                    |
| 8     | Testing & Deployment            | Validation, security, testing and deployment                     |

---

## 📂 Project Structure

```text
RegulaFlowAI/
│
├── app.py
├── requirements.txt
├── .env.example
├── README.md
├── packages.txt
│
├── agents/
|   ├── ...
|
├── core/
│   ├── config.py
│   └── ...
│
├── data/
│   ├── regulatory_docs/
│   │   ├── sources.json
│   │   ├── eval_questions.json
│   │   └── ...
│   │
│   └── chroma/
│       └── regulatory/
│
├── db/
|   ├── ...
|
├── documents/
|   ├── ...
|
├── rag/
|   ├── ...
|
├── scripts/
│   ├── ...
│
├── ui/
│   └── ...
│
└── views/
    └── ...
```

*The structure above represents the main project organization; additional modules may be added as development progresses.*

---

## ⚙️ Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/JiyaSheikh06/RegulaFlow-AI.git
cd RegulaFlowAI
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file using `.env.example` as a reference.

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

Add other required database settings as the relevant modules are configured.

**Important:** Never commit API keys, passwords, or other secrets to GitHub.

### 5. Run the Application

```bash
streamlit run app.py
```

---

## 🧪 Testing & Validation

RegulaFlow AI emphasizes reliable and source-grounded regulatory information.

Testing includes:

- Regulatory document extraction and ingestion.
- Metadata validation.
- Semantic retrieval relevance.
- Answer accuracy against retrieved context.
- Source attribution and traceability.
- Handling questions with no relevant regulatory evidence.
- Business-specific requirement classification.
- Document extraction and validation.
- Authentication and data isolation.
- Application functionality and deployment checks.

---

## 🔐 Responsible AI & Data Reliability

Regulatory information must be handled carefully.

RegulaFlow AI follows these principles:

- **Verified Sources:** Use official regulatory documents and verified sources.
- **Source Traceability:** Provide supporting regulatory references.
- **No Fabricated Information:** Never invent laws, fees, deadlines, dates, or source URLs.
- **Uncertainty Handling:** Flag incomplete, conflicting, or uncertain information.
- **Human Review:** Refer uncertain cases for human or professional verification.
- **Data Separation:** Keep public regulatory knowledge separate from customer-uploaded documents.
- **Privacy:** Protect business information and user data.

> RegulaFlow AI is an informational compliance-support platform, not a government authority or a substitute for professional legal advice. It does not certify legal compliance or guarantee regulatory approval.

---

## 🌟 Future Scope

- Expanded regulatory coverage across additional cities and provinces.
- Urdu-language regulatory assistance.
- Automated regulatory updates and change detection.
- More advanced multi-agent coordination.
- Improved compliance analytics and reporting.
- Government portal integrations, subject to official access and authorization.
- Enhanced document verification workflows.

---

## 👥 Team

**RegulaFlow AI** is developed collaboratively by a team working across research, development, and project presentation.

| Team Member              | Contribution                   |
| ------------------       | ------------------------------ |
| Javairiya Naeem          | Team Lead & AI Developer       |
| Syed Imad Uddin          | AI implementation Developer    |
| Muhammad Musa khan Niazi | Full Stack Developer           |
| Haseeb Ahmad             | Regulatory Research Lead       |
| Adeeba Khalid            | Technical Documentation        |
| Hasham ur Rahman         | Presentation and pitch Support |

---

## 💡 Why RegulaFlow AI?

Regulatory compliance should not require business owners to spend hours navigating complicated legal documents.

By combining verified regulatory knowledge, RAG-based intelligence, document analysis, and personalized compliance workflows, RegulaFlow AI aims to turn complex regulatory information into clear and actionable guidance.

<p align="center">
  <strong>RegulaFlow AI</strong><br>
  <em>Understand Regulations. Simplify Compliance. Focus on Your Business.</em>
</p>

<hr>


---

## 👩‍💻 Project Lead & Developer

**Javairiya Naeem**

Team Lead & AI Developer — RegulaFlow AI

Computer Science graduate passionate about Generative AI, Agentic AI, and building intelligent applications.

- Led the collaborative development of RegulaFlow AI.
- Contributed to AI application development and RAG-based regulatory knowledge retrieval.
- Worked on integrating AI-powered solutions for regulatory compliance.

🔗 **GitHub:** [@JiyaSheikh06](https://github.com/JiyaSheikh06)