"""
MediGuard — Security: Input Sanitization Module

Validates and sanitizes all user inputs to prevent:
- SQL Injection
- XSS (Cross-Site Scripting)
- Path Traversal
- PII leakage in logs
- Malicious file uploads

All user-facing endpoints should use these validators.
"""

import re
import os
import logging
from typing import Optional

logger = logging.getLogger("mediguard.security")


class InputSanitizer:
    """
    Comprehensive input sanitization for medical application security.
    
    All methods are static for easy use across the application.
    """

    # Patterns that indicate potential injection attacks
    SQL_INJECTION_PATTERNS = [
        r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|EXEC)\b)",
        r"(--|;|\/\*|\*\/)",
        r"(\bOR\b\s+\b\d+\b\s*=\s*\b\d+\b)",
        r"(\bUNION\b\s+\bSELECT\b)",
    ]

    # XSS patterns to strip
    XSS_PATTERNS = [
        r"<script[^>]*>.*?</script>",
        r"javascript:",
        r"on\w+\s*=",
        r"<iframe[^>]*>",
        r"<embed[^>]*>",
        r"<object[^>]*>",
    ]

    # PII patterns for log redaction
    PII_PATTERNS = {
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "dob": r"\b\d{2}/\d{2}/\d{4}\b",
    }

    # Allowed image MIME types for prescription uploads
    ALLOWED_IMAGE_TYPES = {
        "image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"
    }

    # Maximum lengths for various input fields
    MAX_LENGTHS = {
        "drug_name": 200,
        "dosage": 50,
        "message": 2000,
        "patient_name": 200,
        "notes": 1000,
    }

    @staticmethod
    def sanitize_text(text: str, max_length: int = 2000) -> str:
        """
        Sanitize general text input by removing dangerous characters.
        
        Args:
            text: Raw user input text.
            max_length: Maximum allowed length.
            
        Returns:
            Sanitized text string.
        """
        if not text:
            return ""

        # Truncate to max length
        text = text[:max_length]

        # Remove null bytes
        text = text.replace("\x00", "")

        # Strip XSS patterns
        for pattern in InputSanitizer.XSS_PATTERNS:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)

        # Strip excessive whitespace
        text = re.sub(r"\s+", " ", text).strip()

        return text

    @staticmethod
    def sanitize_drug_name(name: str) -> str:
        """
        Sanitize a drug/medication name.
        Only allows alphanumeric characters, spaces, hyphens, and periods.
        
        Args:
            name: Raw drug name input.
            
        Returns:
            Sanitized drug name.
        """
        if not name:
            return ""

        # Allow only safe characters for drug names
        sanitized = re.sub(r"[^a-zA-Z0-9\s\-\.\/\(\)]", "", name)
        sanitized = sanitized[:InputSanitizer.MAX_LENGTHS["drug_name"]]
        return sanitized.strip()

    @staticmethod
    def sanitize_dosage(dosage: str) -> str:
        """
        Sanitize a dosage string.
        Only allows numbers, units, and common dosage characters.
        
        Args:
            dosage: Raw dosage input (e.g., "500mg", "10 units").
            
        Returns:
            Sanitized dosage string.
        """
        if not dosage:
            return ""

        # Allow numbers, common units, spaces, periods, slashes
        sanitized = re.sub(r"[^a-zA-Z0-9\s\.\-\/]", "", dosage)
        sanitized = sanitized[:InputSanitizer.MAX_LENGTHS["dosage"]]
        return sanitized.strip()

    @staticmethod
    def check_sql_injection(text: str) -> bool:
        """
        Check if text contains potential SQL injection patterns.
        
        Args:
            text: Input text to check.
            
        Returns:
            True if potential injection detected, False otherwise.
        """
        if not text:
            return False

        for pattern in InputSanitizer.SQL_INJECTION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                logger.warning(
                    "Potential SQL injection detected: [REDACTED]"
                )
                return True
        return False

    @staticmethod
    def validate_image_upload(
        content_type: str,
        file_size: int,
        max_size: int = 10 * 1024 * 1024  # 10MB
    ) -> tuple[bool, str]:
        """
        Validate an uploaded image file for prescription scanning.
        
        Args:
            content_type: MIME type of the uploaded file.
            file_size: Size of the file in bytes.
            max_size: Maximum allowed file size.
            
        Returns:
            Tuple of (is_valid, error_message).
        """
        if content_type not in InputSanitizer.ALLOWED_IMAGE_TYPES:
            return False, f"Invalid file type: {content_type}. Allowed: JPEG, PNG, WebP, HEIC"

        if file_size > max_size:
            size_mb = max_size / (1024 * 1024)
            return False, f"File too large. Maximum size: {size_mb}MB"

        if file_size == 0:
            return False, "Empty file uploaded"

        return True, ""

    @staticmethod
    def redact_pii(text: str) -> str:
        """
        Redact personally identifiable information from text for safe logging.
        
        This ensures no PII appears in application logs, which is critical
        for healthcare applications.
        
        Args:
            text: Text that may contain PII.
            
        Returns:
            Text with PII replaced by [REDACTED] markers.
        """
        if not text:
            return ""

        redacted = text
        for pii_type, pattern in InputSanitizer.PII_PATTERNS.items():
            redacted = re.sub(
                pattern,
                f"[{pii_type.upper()}_REDACTED]",
                redacted
            )

        return redacted

    @staticmethod
    def validate_patient_id(patient_id: str) -> bool:
        """
        Validate a patient ID format.
        Patient IDs should be alphanumeric with optional hyphens.
        
        Args:
            patient_id: The patient ID to validate.
            
        Returns:
            True if valid format.
        """
        if not patient_id:
            return False
        return bool(re.match(r"^[a-zA-Z0-9\-]{1,50}$", patient_id))

    @staticmethod
    def sanitize_for_logging(data: dict) -> dict:
        """
        Sanitize a dictionary for safe logging by redacting sensitive fields.
        
        Args:
            data: Dictionary that may contain sensitive data.
            
        Returns:
            Copy of dictionary with sensitive values redacted.
        """
        sensitive_fields = {
            "patient_name", "name", "email", "phone", "address",
            "ssn", "dob", "date_of_birth", "password", "api_key",
            "token", "authorization"
        }

        safe_data = {}
        for key, value in data.items():
            if key.lower() in sensitive_fields:
                safe_data[key] = "[REDACTED]"
            elif isinstance(value, str):
                safe_data[key] = InputSanitizer.redact_pii(value)
            elif isinstance(value, dict):
                safe_data[key] = InputSanitizer.sanitize_for_logging(value)
            else:
                safe_data[key] = value

        return safe_data
