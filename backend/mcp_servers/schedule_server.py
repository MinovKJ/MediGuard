"""
MediGuard — MCP Server: Medication Schedule Manager

Provides tools for creating, managing, and tracking medication schedules.
Handles adherence logging, schedule optimization, and reporting.

Tools:
- add_medication_to_schedule: Add a new medication with timing
- get_daily_schedule: Get today's medication schedule
- mark_dose_taken: Record that a dose was taken
- get_adherence_report: Calculate adherence statistics
- get_missed_doses: List recently missed doses
"""
import json
import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

# Import DB and security components
from backend.database.db import get_database, get_session
from backend.database.models import Patient, Medication, DoseLog
from backend.security.encryption import encrypt, decrypt, hash_identifier

logger = logging.getLogger("mediguard.mcp.schedule")


class ScheduleService:
    """
    Medication schedule management service.
    
    Uses an encrypted SQLite database via SQLAlchemy.
    """

    def __init__(self, database_url: str = None):
        # Initialize database tables
        self._db = get_database(database_url)
        self._db.create_tables()

    def _get_or_create_patient(self, session, patient_id: str) -> Patient:
        """Retrieve a patient profile or create one if it doesn't exist."""
        patient = session.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            # Encrypt and hash patient display name
            patient_name = f"Patient {patient_id}"
            name_encrypted = encrypt(patient_name)
            name_hash = hash_identifier(patient_name)
            patient = Patient(
                id=patient_id,
                name_encrypted=name_encrypted,
                name_hash=name_hash
            )
            session.add(patient)
            session.commit()
        return patient

    def add_medication(
        self,
        patient_id: str,
        drug_name: str,
        dosage: str,
        frequency: str,
        time_slots: list[str],
        instructions: str = ""
    ) -> dict:
        """
        Add a medication to a patient's schedule.
        """
        with get_session() as session:
            self._get_or_create_patient(session, patient_id)

            import uuid
            med_id = str(uuid.uuid4())[:8]

            # Encrypt sensitive fields
            drug_name_encrypted = encrypt(drug_name)
            dosage_encrypted = encrypt(dosage)
            drug_key = drug_name.lower().strip().replace(" ", "_")

            medication = Medication(
                id=med_id,
                patient_id=patient_id,
                drug_name_encrypted=drug_name_encrypted,
                drug_key=drug_key,
                dosage_encrypted=dosage_encrypted,
                frequency=frequency,
                time_slots=time_slots,
                instructions=instructions,
                is_active=True,
                start_date=datetime.now(timezone.utc)
            )
            session.add(medication)
            session.commit()

            response_medication = {
                "id": med_id,
                "patient_id": patient_id,
                "drug_name": drug_name,
                "dosage": dosage,
                "frequency": frequency,
                "time_slots": time_slots,
                "instructions": instructions,
                "is_active": True,
                "added_at": medication.start_date.isoformat(),
            }

            return {
                "success": True,
                "medication_id": med_id,
                "message": f"Added {drug_name} {dosage} ({frequency}) to schedule. "
                           f"Scheduled times: {', '.join(time_slots)}."
                           + (f" Instructions: {instructions}" if instructions else ""),
                "medication": response_medication,
            }

    def get_daily_schedule(self, patient_id: str, date: str = None) -> dict:
        """
        Get a patient's medication schedule for a specific date.
        """
        if date is None:
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        with get_session() as session:
            # Query all active medications for this patient
            medications = session.query(Medication).filter(
                Medication.patient_id == patient_id,
                Medication.is_active == True
            ).all()

            schedule = []
            for med in medications:
                # Decrypt drug_name and dosage
                drug_name = decrypt(med.drug_name_encrypted)
                dosage = decrypt(med.dosage_encrypted)

                for time_slot in (med.time_slots or []):
                    # Check if this dose was taken
                    taken = self._check_dose_taken(session, patient_id, med.id, date, time_slot)

                    # Determine status
                    status = "taken" if taken else self._get_dose_status(date, time_slot)

                    schedule.append({
                        "medication_id": med.id,
                        "drug_name": drug_name,
                        "dosage": dosage,
                        "time": time_slot,
                        "instructions": med.instructions or "",
                        "status": status,
                        "taken_at": taken,
                    })

            # Sort by time
            schedule.sort(key=lambda x: x["time"])

            # Group by time period
            periods = {
                "morning": [s for s in schedule if "05:00" <= s["time"] < "12:00"],
                "afternoon": [s for s in schedule if "12:00" <= s["time"] < "17:00"],
                "evening": [s for s in schedule if "17:00" <= s["time"] < "21:00"],
                "night": [s for s in schedule if s["time"] >= "21:00" or s["time"] < "05:00"],
            }

            total = len(schedule)
            taken = sum(1 for s in schedule if s["status"] == "taken")

            return {
                "patient_id": patient_id,
                "date": date,
                "total_doses": total,
                "taken_doses": taken,
                "pending_doses": total - taken,
                "completion_percentage": round((taken / total * 100) if total > 0 else 0, 1),
                "schedule": schedule,
                "by_period": periods,
                "message": f"Schedule for {date}: {taken}/{total} doses taken "
                           f"({round((taken / total * 100) if total > 0 else 0)}% complete).",
            }

    def mark_dose_taken(
        self,
        patient_id: str,
        medication_id: str,
        time_slot: str = None,
        notes: str = ""
    ) -> dict:
        """
        Record that a patient took a dose.
        """
        now = datetime.now(timezone.utc)
        date = now.strftime("%Y-%m-%d")

        with get_session() as session:
            med = session.query(Medication).filter(Medication.id == medication_id).first()
            if not med:
                return {
                    "success": False,
                    "message": f"Medication {medication_id} not found."
                }

            drug_name = decrypt(med.drug_name_encrypted)
            dosage = decrypt(med.dosage_encrypted)

            # Determine target time slot and scheduled datetime
            if not time_slot:
                time_slot = now.strftime("%H:%M")

            try:
                scheduled_dt = datetime.strptime(f"{date} {time_slot}", "%Y-%m-%d %H:%M")
                scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                scheduled_dt = now

            # Check if there is already a log for this scheduled time
            existing_log = session.query(DoseLog).filter(
                DoseLog.patient_id == patient_id,
                DoseLog.medication_id == medication_id,
                DoseLog.scheduled_time == scheduled_dt
            ).first()

            if existing_log:
                existing_log.status = "taken"
                existing_log.taken_time = now
                existing_log.notes = notes
                log_entry_db = existing_log
            else:
                log_entry_db = DoseLog(
                    patient_id=patient_id,
                    medication_id=medication_id,
                    scheduled_time=scheduled_dt,
                    taken_time=now,
                    status="taken",
                    notes=notes
                )
                session.add(log_entry_db)

            session.commit()

            log_entry = {
                "patient_id": patient_id,
                "medication_id": medication_id,
                "drug_name": drug_name,
                "date": date,
                "scheduled_time": time_slot,
                "taken_at": now.isoformat(),
                "status": "taken",
                "notes": notes,
            }

            return {
                "success": True,
                "message": f"Recorded: {drug_name} {dosage} taken at {now.strftime('%I:%M %p')}.",
                "log_entry": log_entry,
            }

    def get_adherence_report(self, patient_id: str, days: int = 7) -> dict:
        """
        Calculate medication adherence statistics.
        """
        with get_session() as session:
            medications = session.query(Medication).filter(
                Medication.patient_id == patient_id,
                Medication.is_active == True
            ).all()

            if not medications:
                return {
                    "patient_id": patient_id,
                    "period_days": days,
                    "overall_adherence": 0,
                    "message": "No medications found for this patient.",
                    "per_medication": [],
                }

            per_med = []
            total_expected = 0
            total_taken = 0

            now = datetime.now(timezone.utc)
            start_date = now - timedelta(days=days)

            for med in medications:
                drug_name = decrypt(med.drug_name_encrypted)
                dosage = decrypt(med.dosage_encrypted)

                daily_doses = len(med.time_slots or [])
                expected = daily_doses * days
                total_expected += expected

                # Count taken doses in the period
                taken = session.query(DoseLog).filter(
                    DoseLog.patient_id == patient_id,
                    DoseLog.medication_id == med.id,
                    DoseLog.status == "taken",
                    DoseLog.scheduled_time >= start_date
                ).count()

                total_taken += taken

                adherence = round((taken / expected * 100) if expected > 0 else 0, 1)
                per_med.append({
                    "medication_id": med.id,
                    "drug_name": drug_name,
                    "dosage": dosage,
                    "expected_doses": expected,
                    "taken_doses": taken,
                    "missed_doses": max(0, expected - taken),
                    "adherence_percentage": adherence,
                    "status": "excellent" if adherence >= 90 else "good" if adherence >= 75 else "needs_improvement" if adherence >= 50 else "poor",
                })

            overall = round((total_taken / total_expected * 100) if total_expected > 0 else 0, 1)

            return {
                "patient_id": patient_id,
                "period_days": days,
                "overall_adherence": overall,
                "total_expected_doses": total_expected,
                "total_taken_doses": total_taken,
                "total_missed_doses": max(0, total_expected - total_taken),
                "per_medication": per_med,
                "status": "excellent" if overall >= 90 else "good" if overall >= 75 else "needs_improvement" if overall >= 50 else "poor",
                "message": f"Overall adherence: {overall}% over {days} days. "
                           f"{total_taken}/{total_expected} doses taken.",
            }

    def get_missed_doses(self, patient_id: str, days: int = 3) -> dict:
        """
        Get a list of recently missed medication doses.
        """
        with get_session() as session:
            medications = session.query(Medication).filter(
                Medication.patient_id == patient_id,
                Medication.is_active == True
            ).all()

            missed = []
            now = datetime.now(timezone.utc)

            for med in medications:
                drug_name = decrypt(med.drug_name_encrypted)
                dosage = decrypt(med.dosage_encrypted)

                for time_slot in (med.time_slots or []):
                    for day_offset in range(days):
                        check_date = (now - timedelta(days=day_offset)).strftime("%Y-%m-%d")
                        
                        try:
                            scheduled_dt = datetime.strptime(f"{check_date} {time_slot}", "%Y-%m-%d %H:%M")
                            scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
                        except ValueError:
                            continue

                        # If scheduled time is in the future relative to now, skip
                        if scheduled_dt >= now:
                            continue

                        # Check if taken
                        taken = self._check_dose_taken(session, patient_id, med.id, check_date, time_slot)
                        if not taken:
                            missed.append({
                                "drug_name": drug_name,
                                "dosage": dosage,
                                "date": check_date,
                                "time": time_slot,
                                "medication_id": med.id,
                            })

            missed.sort(key=lambda x: (x["date"], x["time"]), reverse=True)

            return {
                "patient_id": patient_id,
                "period_days": days,
                "missed_count": len(missed),
                "missed_doses": missed[:20],  # Limit to 20
                "message": f"Found {len(missed)} missed dose(s) in the last {days} days."
                           if missed else f"No missed doses in the last {days} days. Great job!",
            }

    def remove_medication(self, patient_id: str, medication_id: str) -> dict:
        """
        Deactivate a medication from the schedule.
        """
        with get_session() as session:
            med = session.query(Medication).filter(
                Medication.id == medication_id,
                Medication.patient_id == patient_id
            ).first()

            if not med:
                return {"success": False, "message": "Medication not found."}

            med.is_active = False
            session.commit()

            drug_name = decrypt(med.drug_name_encrypted)

            return {
                "success": True,
                "message": f"Removed {drug_name} from active schedule.",
            }

    def get_all_medications(self, patient_id: str) -> dict:
        """
        Get all active medications for a patient.
        """
        with get_session() as session:
            medications = session.query(Medication).filter(
                Medication.patient_id == patient_id,
                Medication.is_active == True
            ).all()

            med_list = []
            for med in medications:
                drug_name = decrypt(med.drug_name_encrypted)
                dosage = decrypt(med.dosage_encrypted)
                med_list.append({
                    "id": med.id,
                    "patient_id": med.patient_id,
                    "drug_name": drug_name,
                    "dosage": dosage,
                    "frequency": med.frequency,
                    "time_slots": med.time_slots,
                    "instructions": med.instructions or "",
                    "is_active": med.is_active,
                    "added_at": med.start_date.isoformat() if med.start_date else None,
                })

            return {
                "patient_id": patient_id,
                "count": len(med_list),
                "medications": med_list,
                "message": f"Patient has {len(med_list)} active medication(s).",
            }

    def _check_dose_taken(self, session, patient_id: str, med_id: str, date: str, time_slot: str) -> Optional[str]:
        """Check if a specific dose was taken. Returns taken_at timestamp or None."""
        try:
            scheduled_dt = datetime.strptime(f"{date} {time_slot}", "%Y-%m-%d %H:%M")
            scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None

        log = session.query(DoseLog).filter(
            DoseLog.patient_id == patient_id,
            DoseLog.medication_id == med_id,
            DoseLog.scheduled_time == scheduled_dt,
            DoseLog.status == "taken"
        ).first()

        if log and log.taken_time:
            return log.taken_time.isoformat()
        return None

    def _get_dose_status(self, date: str, time_slot: str) -> str:
        """Determine if a dose time has passed (missed) or is upcoming (pending)."""
        now = datetime.now(timezone.utc)
        try:
            dt = datetime.strptime(f"{date} {time_slot}", "%Y-%m-%d %H:%M")
            dt = dt.replace(tzinfo=timezone.utc)
            if dt < now:
                return "missed"
        except ValueError:
            pass
        return "pending"


# Module-level singleton
_service: ScheduleService = None


def _get_service() -> ScheduleService:
    global _service
    if _service is None:
        _service = ScheduleService()
    return _service


# ============================================================
# Tool functions for ADK agents
# ============================================================

def add_medication_to_schedule(
    patient_id: str,
    drug_name: str,
    dosage: str,
    frequency: str,
    time_slots: list[str],
    instructions: str = ""
) -> dict:
    """
    Add a new medication to the patient's daily schedule.
    
    Use this tool after parsing a prescription or when a patient
    tells you about a new medication they need to take.
    
    Args:
        patient_id: The patient's unique ID.
        drug_name: Name of the medication (e.g., "Metformin").
        dosage: Dosage amount (e.g., "500mg").
        frequency: How often (e.g., "twice daily", "once daily").
        time_slots: List of times to take the medication in 24h format.
                    Examples: ["08:00", "20:00"] for twice daily,
                              ["09:00"] for once daily.
        instructions: Special instructions like "Take with food" or 
                      "Take 30 minutes before breakfast".
                      
    Returns:
        Confirmation with medication ID and schedule details.
    """
    return _get_service().add_medication(
        patient_id, drug_name, dosage, frequency, time_slots, instructions
    )


def get_daily_schedule(patient_id: str, date: str = None) -> dict:
    """
    Get the patient's medication schedule for today (or a specific date).
    
    Use this tool when the patient asks "What do I take today?",
    "What's my schedule?", or wants to see upcoming doses.
    
    Args:
        patient_id: The patient's unique ID.
        date: Optional date in YYYY-MM-DD format. Defaults to today.
        
    Returns:
        Complete daily schedule grouped by time period (morning/afternoon/evening/night),
        with taken/pending/missed status for each dose.
    """
    return _get_service().get_daily_schedule(patient_id, date)


def mark_dose_taken(
    patient_id: str,
    medication_id: str,
    time_slot: str = None,
    notes: str = ""
) -> dict:
    """
    Record that the patient has taken a medication dose.
    
    Use this tool when the patient says they've taken their medication,
    or confirms a dose.
    
    Args:
        patient_id: The patient's unique ID.
        medication_id: The ID of the medication taken.
        time_slot: The scheduled time slot (e.g., "08:00"). Optional.
        notes: Any notes about the dose (e.g., "Taken 30 min late").
        
    Returns:
        Confirmation of the recorded dose.
    """
    return _get_service().mark_dose_taken(patient_id, medication_id, time_slot, notes)


def get_adherence_report(patient_id: str, days: int = 7) -> dict:
    """
    Generate a medication adherence report for the patient.
    
    Use this tool when a patient or caregiver asks about medication
    compliance, adherence, or wants to see how well they've been
    taking their medications.
    
    Args:
        patient_id: The patient's unique ID.
        days: Number of days to analyze (default: 7 days).
        
    Returns:
        Adherence statistics per medication and overall, with status ratings.
    """
    return _get_service().get_adherence_report(patient_id, days)


def get_all_patient_medications(patient_id: str) -> dict:
    """
    List all active medications for a patient.
    
    Use this when you need to know what medications a patient is currently taking.
    
    Args:
        patient_id: The patient's unique ID.
        
    Returns:
        List of all active medications with dosages, frequencies, and timing.
    """
    return _get_service().get_all_medications(patient_id)


def remove_medication_from_schedule(patient_id: str, medication_id: str) -> dict:
    """
    Remove a medication from the patient's active schedule.
    
    Use this when a patient stops taking a medication or it's been discontinued.
    
    Args:
        patient_id: The patient's unique ID.
        medication_id: The medication ID to remove.
        
    Returns:
        Confirmation of removal.
    """
    return _get_service().remove_medication(patient_id, medication_id)
