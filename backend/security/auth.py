"""
MediGuard — Security: Authentication & Authorization Module

Implements role-based access control (RBAC) with JWT tokens.
Roles: Patient, Caregiver, Admin

Security Features:
- JWT tokens with configurable expiry
- Role-based endpoint access
- Caregiver authorization codes
- Audit logging for all access events
"""

import jwt
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger("mediguard.auth")


class Role:
    """User roles for RBAC."""
    PATIENT = "patient"
    CAREGIVER = "caregiver"
    ADMIN = "admin"

    # Role hierarchy: higher roles include lower role permissions
    HIERARCHY = {
        ADMIN: [PATIENT, CAREGIVER, ADMIN],
        CAREGIVER: [CAREGIVER],
        PATIENT: [PATIENT],
    }


@dataclass
class User:
    """Represents an authenticated user."""
    user_id: str
    name: str
    role: str
    patient_id: Optional[str] = None  # For caregivers, which patient they can access
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AuthManager:
    """
    JWT-based authentication and role-based access control.
    
    Usage:
        auth = AuthManager("your-jwt-secret")
        token = auth.create_token(user_id="p1", name="John", role="patient")
        user = auth.verify_token(token)
    """

    def __init__(self, secret: str, algorithm: str = "HS256", expiry_hours: int = 24):
        """
        Initialize auth manager.
        
        Args:
            secret: JWT signing secret. Must be kept secure.
            algorithm: JWT algorithm (default: HS256).
            expiry_hours: Token validity duration in hours.
        """
        self._secret = secret
        self._algorithm = algorithm
        self._expiry_hours = expiry_hours

        # In-memory store of caregiver authorization codes
        # In production, use database-backed storage
        self._caregiver_codes: dict[str, str] = {}  # code -> patient_id

        # Audit log (in production, write to secure log file or service)
        self._audit_log: list[dict] = []

    def create_token(
        self,
        user_id: str,
        name: str,
        role: str,
        patient_id: Optional[str] = None
    ) -> str:
        """
        Create a JWT token for an authenticated user.
        
        Args:
            user_id: Unique user identifier.
            name: Display name.
            role: User role (patient/caregiver/admin).
            patient_id: For caregivers, the patient they can access.
            
        Returns:
            Signed JWT token string.
        """
        now = datetime.now(timezone.utc)
        payload = {
            "sub": user_id,
            "name": name,
            "role": role,
            "iat": now,
            "exp": now + timedelta(hours=self._expiry_hours),
            "jti": str(uuid.uuid4()),  # Unique token ID for revocation
        }

        if patient_id:
            payload["patient_id"] = patient_id

        token = jwt.encode(payload, self._secret, algorithm=self._algorithm)

        # Audit log the token creation
        self._log_audit("token_created", user_id, role, "Token issued")

        return token

    def verify_token(self, token: str) -> Optional[User]:
        """
        Verify and decode a JWT token.
        
        Args:
            token: JWT token string.
            
        Returns:
            User object if valid, None if invalid/expired.
        """
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm]
            )

            user = User(
                user_id=payload["sub"],
                name=payload["name"],
                role=payload["role"],
                patient_id=payload.get("patient_id"),
            )

            self._log_audit("token_verified", user.user_id, user.role, "Access granted")
            return user

        except jwt.ExpiredSignatureError:
            logger.warning("Expired token used for access attempt")
            self._log_audit("token_expired", "unknown", "unknown", "Expired token rejected")
            return None

        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {type(e).__name__}")
            self._log_audit("token_invalid", "unknown", "unknown", "Invalid token rejected")
            return None

    def check_permission(self, user: User, required_role: str) -> bool:
        """
        Check if a user has the required role permission.
        
        Args:
            user: Authenticated user object.
            required_role: Minimum required role.
            
        Returns:
            True if user has sufficient permissions.
        """
        allowed_roles = Role.HIERARCHY.get(user.role, [])
        has_permission = required_role in allowed_roles

        if not has_permission:
            self._log_audit(
                "permission_denied",
                user.user_id,
                user.role,
                f"Required: {required_role}"
            )

        return has_permission

    def check_patient_access(self, user: User, target_patient_id: str) -> bool:
        """
        Check if a user can access a specific patient's data.
        
        Patients can only access their own data.
        Caregivers can only access their authorized patient's data.
        Admins can access all patient data.
        
        Args:
            user: The user requesting access.
            target_patient_id: The patient whose data is being accessed.
            
        Returns:
            True if access is allowed.
        """
        if user.role == Role.ADMIN:
            return True

        if user.role == Role.PATIENT:
            return user.user_id == target_patient_id

        if user.role == Role.CAREGIVER:
            return user.patient_id == target_patient_id

        return False

    def generate_caregiver_code(self, patient_id: str) -> str:
        """
        Generate a one-time caregiver authorization code.
        
        Patients generate this code and share it with their caregiver,
        who uses it to gain access to the patient's data.
        
        Args:
            patient_id: The patient granting access.
            
        Returns:
            6-character authorization code.
        """
        code = str(uuid.uuid4())[:8].upper()
        self._caregiver_codes[code] = patient_id

        self._log_audit(
            "caregiver_code_generated",
            patient_id,
            Role.PATIENT,
            "Caregiver authorization code created"
        )

        return code

    def redeem_caregiver_code(self, code: str, caregiver_id: str, caregiver_name: str) -> Optional[str]:
        """
        Redeem a caregiver authorization code and get a caregiver token.
        
        Args:
            code: The authorization code from the patient.
            caregiver_id: The caregiver's user ID.
            caregiver_name: The caregiver's name.
            
        Returns:
            JWT token with caregiver role, or None if code is invalid.
        """
        patient_id = self._caregiver_codes.pop(code, None)

        if patient_id is None:
            self._log_audit(
                "caregiver_code_invalid",
                caregiver_id,
                Role.CAREGIVER,
                "Invalid authorization code used"
            )
            return None

        token = self.create_token(
            user_id=caregiver_id,
            name=caregiver_name,
            role=Role.CAREGIVER,
            patient_id=patient_id
        )

        self._log_audit(
            "caregiver_authorized",
            caregiver_id,
            Role.CAREGIVER,
            f"Authorized for patient: {patient_id}"
        )

        return token

    def _log_audit(self, event: str, user_id: str, role: str, details: str):
        """
        Record an audit log entry for security tracking.
        
        All authentication and authorization events are logged
        for compliance and security monitoring.
        """
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "user_id": user_id,
            "role": role,
            "details": details,
        }
        self._audit_log.append(entry)

        # Keep audit log bounded in memory (in production, write to persistent store)
        if len(self._audit_log) > 10000:
            self._audit_log = self._audit_log[-5000:]

        logger.info(f"AUDIT: {event} | user={user_id} | role={role}")

    def get_audit_log(self, limit: int = 100) -> list[dict]:
        """Get the most recent audit log entries."""
        return self._audit_log[-limit:]
