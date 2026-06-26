"""
MediGuard — FastAPI Backend Server

Main application server that exposes REST API endpoints
for the frontend to interact with the multi-agent system.

Endpoints:
- POST /api/chat           — Send a message to the MediGuard agent
- POST /api/upload          — Upload a prescription image
- GET  /api/medications     — Get patient's medications
- GET  /api/schedule        — Get daily schedule
- POST /api/dose/taken      — Mark a dose as taken
- GET  /api/interactions    — Check all drug interactions
- GET  /api/adherence       — Get adherence report
- GET  /api/health          — Health check
"""

import os
import sys
import json
import base64
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

load_dotenv()

# Configure logging — NO PII in logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("mediguard.server")

# ============================================================
# Import MediGuard components
# ============================================================
from backend.agents.orchestrator import create_mediguard_agent, create_chat_session
from backend.mcp_servers.drug_interaction_server import (
    check_drug_interaction, check_all_drug_interactions,
    get_drug_information, search_drugs,
)
from backend.mcp_servers.schedule_server import (
    add_medication_to_schedule, get_daily_schedule,
    mark_dose_taken, get_adherence_report,
    get_all_patient_medications, remove_medication_from_schedule,
)
from backend.mcp_servers.vision_server import parse_prescription_image
from backend.security.sanitizer import InputSanitizer

# ============================================================
# App initialization
# ============================================================

app = FastAPI(
    title="MediGuard API",
    description="AI-Powered Medication Safety & Management Agent",
    version="1.0.0",
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# Global state
# ============================================================

# Chat sessions per user (in production, use Redis or database)
chat_sessions = {}
DEFAULT_PATIENT_ID = "default"


def get_chat_session(session_id: str = "default"):
    """Get or create a chat session."""
    if session_id not in chat_sessions:
        model = create_mediguard_agent()
        chat_sessions[session_id] = create_chat_session(model)
    return chat_sessions[session_id]


# ============================================================
# Request/Response Models
# ============================================================

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    response: str
    session_id: str
    timestamp: str

class MedicationRequest(BaseModel):
    drug_name: str
    dosage: str
    frequency: str
    time_slots: list[str]
    instructions: str = ""
    patient_id: str = "default"

class DoseTakenRequest(BaseModel):
    medication_id: str
    patient_id: str = "default"
    time_slot: str = ""
    notes: str = ""

class InteractionCheckRequest(BaseModel):
    drug_a: str
    drug_b: str


# ============================================================
# API Endpoints
# ============================================================

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "MediGuard",
        "version": "1.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    """
    Send a message to the MediGuard AI agent.
    
    The agent can automatically call tools (drug interactions,
    schedule management, etc.) based on the conversation context.
    """
    try:
        # Sanitize input
        message = InputSanitizer.sanitize_text(request.message, max_length=2000)
        if not message:
            raise HTTPException(status_code=400, detail="Message cannot be empty")

        if InputSanitizer.check_sql_injection(message):
            raise HTTPException(status_code=400, detail="Invalid input detected")

        logger.info(f"Chat request from session: {request.session_id}")

        # Get or create chat session
        chat = get_chat_session(request.session_id)

        # Send message to agent
        response = chat.send_message(message)

        return ChatResponse(
            response=response.text,
            session_id=request.session_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat error: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=500,
            detail="I encountered an error processing your request. Please try again."
        )


@app.post("/api/upload")
async def upload_prescription(file: UploadFile = File(...)):
    """
    Upload a prescription image for AI-powered parsing.
    
    Accepts JPEG, PNG, and WebP images up to 10MB.
    Returns extracted medication information.
    """
    try:
        # Validate file
        is_valid, error = InputSanitizer.validate_image_upload(
            file.content_type or "unknown",
            file.size or 0,
        )

        if not is_valid:
            raise HTTPException(status_code=400, detail=error)

        # Read file content
        content = await file.read()

        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large. Max 10MB.")

        # Convert to base64
        image_base64 = base64.b64encode(content).decode("utf-8")

        # Parse using vision service
        result = parse_prescription_image(
            image_base64=image_base64,
            mime_type=file.content_type or "image/jpeg",
        )

        logger.info(f"Prescription parsed: {result.get('medications_found', 0)} medications found")

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload error: {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to process the prescription image. Please try again."
        )


@app.post("/api/medications")
async def add_medication(request: MedicationRequest):
    """Add a medication to the patient's schedule."""
    try:
        drug_name = InputSanitizer.sanitize_drug_name(request.drug_name)
        dosage = InputSanitizer.sanitize_dosage(request.dosage)

        if not drug_name or not dosage:
            raise HTTPException(status_code=400, detail="Drug name and dosage are required")

        # First, check interactions with existing medications
        existing = get_all_patient_medications(request.patient_id)
        existing_drugs = [
            med["drug_name"] for med in existing.get("medications", [])
        ]

        interaction_warnings = []
        if existing_drugs:
            for existing_drug in existing_drugs:
                check = check_drug_interaction(drug_name, existing_drug)
                if check.get("found"):
                    interaction_warnings.append(check["interaction"])

        # Add to schedule
        result = add_medication_to_schedule(
            patient_id=request.patient_id,
            drug_name=drug_name,
            dosage=dosage,
            frequency=request.frequency,
            time_slots=request.time_slots,
            instructions=request.instructions,
        )

        result["interaction_warnings"] = interaction_warnings
        if interaction_warnings:
            critical = [w for w in interaction_warnings if w["severity"] == "critical"]
            result["has_critical_interactions"] = len(critical) > 0

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Add medication error: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail="Failed to add medication")


@app.get("/api/medications")
async def get_medications(patient_id: str = "default"):
    """Get all active medications for a patient."""
    return get_all_patient_medications(patient_id)


@app.delete("/api/medications/{medication_id}")
async def delete_medication(medication_id: str, patient_id: str = "default"):
    """Remove a medication from the schedule."""
    return remove_medication_from_schedule(patient_id, medication_id)


@app.get("/api/schedule")
async def get_schedule(patient_id: str = "default", date: str = None):
    """Get the daily medication schedule."""
    return get_daily_schedule(patient_id, date)


@app.post("/api/dose/taken")
async def record_dose(request: DoseTakenRequest):
    """Record that a dose was taken."""
    return mark_dose_taken(
        patient_id=request.patient_id,
        medication_id=request.medication_id,
        time_slot=request.time_slot,
        notes=request.notes,
    )


@app.get("/api/interactions")
async def check_interactions(patient_id: str = "default"):
    """Check all drug interactions for a patient's medications."""
    existing = get_all_patient_medications(patient_id)
    drug_names = [med["drug_name"] for med in existing.get("medications", [])]

    if len(drug_names) < 2:
        return {
            "total_drugs": len(drug_names),
            "message": "Need at least 2 medications to check interactions.",
            "critical_interactions": [],
            "moderate_interactions": [],
            "mild_interactions": [],
        }

    return check_all_drug_interactions(drug_names)


@app.post("/api/interactions/check")
async def check_two_drugs(request: InteractionCheckRequest):
    """Check interaction between two specific drugs."""
    drug_a = InputSanitizer.sanitize_drug_name(request.drug_a)
    drug_b = InputSanitizer.sanitize_drug_name(request.drug_b)
    return check_drug_interaction(drug_a, drug_b)


@app.get("/api/adherence")
async def get_adherence(patient_id: str = "default", days: int = 7):
    """Get medication adherence report."""
    return get_adherence_report(patient_id, days)


@app.get("/api/drugs/search")
async def drug_search(q: str):
    """Search for drugs by name."""
    query = InputSanitizer.sanitize_drug_name(q)
    return search_drugs(query)


@app.get("/api/drugs/{drug_name}")
async def drug_info(drug_name: str):
    """Get information about a specific drug."""
    name = InputSanitizer.sanitize_drug_name(drug_name)
    return get_drug_information(name)


@app.post("/api/session/reset")
async def reset_session(session_id: str = "default"):
    """Reset a chat session."""
    if session_id in chat_sessions:
        del chat_sessions[session_id]
    return {"success": True, "message": "Session reset successfully."}


# ============================================================
# Serve Frontend (Static Files)
# ============================================================

# Serve frontend files
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dir, "assets")), name="assets")
    app.mount("/css", StaticFiles(directory=os.path.join(frontend_dir, "css")), name="css")
    app.mount("/js", StaticFiles(directory=os.path.join(frontend_dir, "js")), name="js")

    @app.get("/")
    async def serve_frontend():
        """Serve the main frontend page."""
        return FileResponse(os.path.join(frontend_dir, "index.html"))


# ============================================================
# Entry point
# ============================================================

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    print(f"\n{'='*60}")
    print(f"  MediGuard Server Starting on http://localhost:{port}")
    print(f"  API Docs: http://localhost:{port}/docs")
    print(f"  Frontend: http://localhost:{port}/")
    print(f"{'='*60}\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
