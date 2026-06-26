"""
MediGuard — Database Models

SQLAlchemy models for patient data, medications, schedules, and interactions.
Sensitive fields are encrypted at rest using AES-256-GCM.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


def generate_uuid() -> str:
    """Generate a unique ID for records."""
    return str(uuid.uuid4())[:8]


class Patient(Base):
    """
    Patient profile. Name is stored encrypted.
    """
    __tablename__ = "patients"

    id = Column(String(8), primary_key=True, default=generate_uuid)
    name_encrypted = Column(Text, nullable=False)  # AES-256-GCM encrypted
    name_hash = Column(String(64), index=True)  # SHA-256 for lookups
    pin_hash = Column(String(64), nullable=True)  # Optional PIN for access
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    medications = relationship("Medication", back_populates="patient", cascade="all, delete-orphan")
    dose_logs = relationship("DoseLog", back_populates="patient", cascade="all, delete-orphan")
    caregiver_links = relationship("CaregiverLink", back_populates="patient", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Patient id={self.id}>"


class Medication(Base):
    """
    A medication in a patient's regimen.
    Drug name and dosage are encrypted at rest.
    """
    __tablename__ = "medications"

    id = Column(String(8), primary_key=True, default=generate_uuid)
    patient_id = Column(String(8), ForeignKey("patients.id"), nullable=False)
    drug_name_encrypted = Column(Text, nullable=False)  # Encrypted
    drug_key = Column(String(100), nullable=False)  # Lowercase key for interaction lookups
    dosage_encrypted = Column(Text, nullable=False)  # Encrypted
    frequency = Column(String(50), nullable=False)  # e.g., "twice daily", "every 8 hours"
    time_slots = Column(JSON, nullable=True)  # e.g., ["08:00", "20:00"]
    instructions = Column(Text, nullable=True)  # e.g., "Take with food"
    prescriber = Column(String(200), nullable=True)
    start_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    end_date = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    patient = relationship("Patient", back_populates="medications")
    dose_logs = relationship("DoseLog", back_populates="medication", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Medication id={self.id} patient={self.patient_id}>"


class DoseLog(Base):
    """
    Records when a patient takes (or misses) a dose.
    Used for adherence tracking.
    """
    __tablename__ = "dose_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(8), ForeignKey("patients.id"), nullable=False)
    medication_id = Column(String(8), ForeignKey("medications.id"), nullable=False)
    scheduled_time = Column(DateTime, nullable=False)
    taken_time = Column(DateTime, nullable=True)  # Null = not taken yet
    status = Column(String(20), default="pending")  # pending, taken, missed, skipped
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    patient = relationship("Patient", back_populates="dose_logs")
    medication = relationship("Medication", back_populates="dose_logs")

    def __repr__(self):
        return f"<DoseLog id={self.id} status={self.status}>"


class InteractionAlert(Base):
    """
    Stores detected drug-drug interactions for a patient.
    """
    __tablename__ = "interaction_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(8), ForeignKey("patients.id"), nullable=False)
    drug_a = Column(String(100), nullable=False)
    drug_b = Column(String(100), nullable=False)
    severity = Column(String(20), nullable=False)  # critical, moderate, mild
    effect = Column(Text, nullable=False)
    mechanism = Column(Text, nullable=True)
    management = Column(Text, nullable=True)
    is_acknowledged = Column(Boolean, default=False)
    detected_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<InteractionAlert {self.drug_a}+{self.drug_b} severity={self.severity}>"


class CaregiverLink(Base):
    """
    Links a caregiver to a patient they're authorized to monitor.
    """
    __tablename__ = "caregiver_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(8), ForeignKey("patients.id"), nullable=False)
    caregiver_id = Column(String(8), nullable=False)
    caregiver_name = Column(String(200), nullable=False)
    authorized_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_active = Column(Boolean, default=True)

    # Relationships
    patient = relationship("Patient", back_populates="caregiver_links")

    def __repr__(self):
        return f"<CaregiverLink patient={self.patient_id} caregiver={self.caregiver_id}>"
