# MediGuard — AI Medication Safety Concierge

MediGuard is a personal medication safety agent designed to simplify and protect patient lives by automating medication parsing, schedule management, and drug-drug interaction validation. All sensitive health data (PII/PHI) is secured at rest using application-level cryptographic encryption.

Developed as a capstone project for Kaggle's **5-Day AI Agents: Intensive Vibe Coding Course with Google**.

---

## 🚀 Key Features

1. **Prescription Parsing (Multimodal Vision)**: Scan handwritten prescriptions, pharmacy labels, or medication bottles to extract medication names, dosages, frequencies, and instructions.
2. **Fuzzy Drug-Drug Interaction Check**: Checks complete regimens against a database of critical, moderate, and mild interactions using string matching and generic/brand name resolution.
3. **Daily Schedule Tracker**: Renders timelines categorized into morning, afternoon, evening, and night slots, allowing users to log doses taken and visualize compliance metrics.
4. **Medical-Grade Security**:
   - **PHI Encryption at Rest**: AES-256-GCM encryption for patient profiles, drug names, and dosages.
   - **PII Log Redaction**: Replaces emails, SSNs, phone numbers, and names with redaction filters in logging records.
   - **Web Protection**: Comprehensive sanitizers to block Cross-Site Scripting (XSS) and SQL injection attempts.

---

## 🏗️ Architecture Design

MediGuard follows a decoupled, Model Context Protocol (MCP) server-driven architecture:

```mermaid
graph TD
    Client[Web UI / HTML5 & CSS] <--> Server[FastAPI Server]
    Server <--> Agent[Google GenAI Agent - Gemini 2.5 Flash]
    
    subgraph MCP Tooling
        Agent --> |Call| VisionTool[Vision Parser MCP Server]
        Agent --> |Call| InteractionTool[Drug Interaction MCP Server]
        Agent --> |Call| ScheduleTool[Schedule Manager MCP Server]
    end
    
    subgraph Data & Encryption
        ScheduleTool --> |Read/Write| DB[(SQLite Database - mediguard.db)]
        DB -.-> Encryption[AES-256-GCM Crypter]
    end
```

---

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.10+ (Recommended: Python 3.11/3.12/3.14)
- A Google Gemini API Key

### 1. Clone & Prepare Environment
Create a `.env` file in the project root:
```env
GOOGLE_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.5-flash
ENCRYPTION_KEY=generate-a-strong-random-key-here
JWT_SECRET=generate-a-strong-jwt-secret-here
DATABASE_URL=sqlite:///./mediguard.db
```

### 2. Install Dependencies
```bash
pip install -r backend/requirements.txt
```

### 3. Run the Application
Start the FastAPI server:
```bash
python backend/main.py
```
Open your browser and navigate to **`http://localhost:8000/`** to interact with the application.

---

## 🔒 Security Design

- **AES-256-GCM Authenticated Encryption**: Implemented in `backend/security/encryption.py` to ensure data integrity and confidentiality.
- **Log redaction**: Automatically processes logging dicts to filter out any sensitive variables.
- **SQL / XSS Sanitizers**: Pre-validates all endpoint data payloads.
