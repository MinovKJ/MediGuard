# MediGuard — AI Medication Safety Concierge

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/Framework-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Agent](https://img.shields.io/badge/Agent-Google%20ADK%20%2F%20Gemini-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

MediGuard is an AI-powered medication safety concierge that automates prescription parsing, daily schedule management, and drug-drug interaction validation. It protects sensitive health data (PII/PHI) at rest with application-level cryptographic encryption.

Built as a capstone project for Kaggle's **5-Day AI Agents: Intensive Vibe Coding Course with Google**.

---

## Table of Contents

- [Key Features](#key-features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [API Reference](#api-reference)
- [Security Design](#security-design)
- [Project Structure](#project-structure)
- [Roadmap](#roadmap)
- [Disclaimer](#disclaimer)

---

## Key Features

### 1. Prescription Parsing (Multimodal Vision)
Scan handwritten prescriptions, pharmacy labels, or medication bottles and automatically extract medication names, dosages, frequencies, and instructions using the Gemini 2.5 Flash vision model.

### 2. Drug-Drug Interaction Validation
Checks complete regimens against a database of critical, moderate, and mild interactions. Uses fuzzy string matching with generic and brand name resolution, so you can enter medications by any common name.

### 3. Daily Schedule Tracker
Renders a timeline organized into morning, afternoon, evening, and night slots. Log doses as taken and track adherence metrics over time.

### 4. Medical-Grade Security
- **PHI Encryption at Rest** — AES-256-GCM authenticated encryption for patient profiles, drug names, and dosages.
- **PII Log Redaction** — Emails, SSNs, phone numbers, and names are redacted from logging records.
- **Web Protection** — Comprehensive sanitizers block XSS and SQL injection attempts on all endpoint payloads.

---

## Architecture

MediGuard follows a decoupled, **Model Context Protocol (MCP) server-driven architecture**. A FastAPI server exposes REST endpoints to a static web frontend, while a Google GenAI agent (Gemini 2.5 Flash) coordinates dedicated MCP tools:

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

## Tech Stack

| Layer       | Technology                                                        |
| ----------- | ----------------------------------------------------------------- |
| Agent       | Google ADK, Gemini 2.5 Flash                                      |
| Backend     | FastAPI, Uvicorn, Pydantic                                        |
| MCP Servers | `mcp[cli]` (Vision Parser, Drug Interaction, Schedule Manager)    |
| Database    | SQLAlchemy + SQLite (aiosqlite)                                   |
| Security    | AES-256-GCM (cryptography), PyJWT, bleach sanitizers              |
| Frontend    | HTML5, CSS, JavaScript (served as static files)                   |
| Deployment  | Docker, Docker Compose                                            |

---

## Getting Started

### Prerequisites

- Python 3.10+ (recommended: 3.11/3.12/3.14)
- A [Google Gemini API key](https://aistudio.google.com/app/apikey)

### Local Setup

#### 1. Clone and configure

```bash
git clone https://github.com/MinovKJ/MediGuard.git
cd MediGuard
```

Create a `.env` file in the project root (see `.env.example`):

```env
GOOGLE_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.5-flash
ENCRYPTION_KEY=generate-a-strong-random-key-here
JWT_SECRET=generate-a-strong-jwt-secret-here
DATABASE_URL=sqlite:///./mediguard.db
```

> **Security note:** The `.env` file is git-ignored — never commit it.

#### 2. Install dependencies

```bash
pip install -r backend/requirements.txt
```

#### 3. Run the application

```bash
python backend/main.py
```

Then open your browser:

- **Application:** <http://localhost:8000/>
- **Interactive API docs (Swagger UI):** <http://localhost:8000/docs>

### Docker Setup

```bash
docker compose up --build
```

The container exposes port `8000`, persists data in a named volume, and includes a built-in health check (`/api/health`).

---

## API Reference

| Method | Endpoint                  | Description                                  |
| ------ | ------------------------- | -------------------------------------------- |
| GET    | `/api/health`             | Health check                                 |
| POST   | `/api/chat`               | Send a message to the MediGuard agent        |
| POST   | `/api/upload`             | Upload a prescription image for parsing      |
| POST   | `/api/medications`        | Add a medication to the schedule             |
| GET    | `/api/medications`        | List a patient's active medications          |
| DELETE | `/api/medications/{id}`   | Remove a medication                          |
| GET    | `/api/schedule`           | Get the daily medication schedule            |
| POST   | `/api/dose/taken`         | Record a dose as taken                       |
| GET    | `/api/interactions`       | Check interactions across the full regimen   |
| POST   | `/api/interactions/check` | Check a specific drug pair                   |
| GET    | `/api/adherence`          | Get the adherence report                     |
| GET    | `/api/drugs/search`       | Search the drug database                     |
| GET    | `/api/drugs/{name}`       | Get information about a drug                 |
| POST   | `/api/session/reset`      | Reset a chat session                         |

---

## Security Design

- **AES-256-GCM Authenticated Encryption** — implemented in `backend/security/encryption.py` to ensure confidentiality and integrity of stored health data.
- **Log Redaction** — logging records are automatically processed to filter out sensitive variables.
- **SQL / XSS Sanitizers** — all endpoint payloads are pre-validated via `backend/security/sanitizer.py`.
- **JWT Authentication** — token-based auth primitives in `backend/security/auth.py` for protected routes.

---

## Project Structure

```
MediGuard/
├── backend/
│   ├── agents/              # Google ADK agent orchestrator
│   ├── data/                # Drug interaction database (JSON)
│   ├── database/            # SQLAlchemy models & session management
│   ├── mcp_servers/         # MCP tool servers (vision, interactions, schedule)
│   ├── security/            # Encryption, auth, and input sanitizers
│   ├── main.py              # FastAPI application entry point
│   ├── config.py            # Application configuration
│   └── requirements.txt     # Python dependencies
├── frontend/
│   ├── css/                 # Stylesheets
│   ├── js/                  # API client & UI logic
│   └── index.html           # Main page
├── Dockerfile               # Container build
├── docker-compose.yml       # Orchestration
├── .env.example             # Environment template
└── README.md
```

---

## Roadmap

- [ ] Add end-to-end test coverage (backend and frontend)
- [ ] Multi-user support with persistent auth sessions
- [ ] Adherence notifications and reminders
- [ ] Support for additional regions and drug databases

---

## Disclaimer

MediGuard is an educational capstone project. It is **not** a substitute for professional medical advice, and its outputs should always be verified by a qualified healthcare provider. Never change a medication regimen without consulting a physician or pharmacist.
