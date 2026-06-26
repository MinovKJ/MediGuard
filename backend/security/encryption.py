"""
MediGuard — Security: AES-256-GCM Encryption Module

Provides encryption and decryption for sensitive health data (PHI/PII).
All patient data is encrypted at rest using AES-256-GCM.

Security Design:
- AES-256-GCM for authenticated encryption
- PBKDF2 for key derivation from passphrase
- Unique IV/nonce per encryption operation
- No plaintext health data stored in database
"""

import os
import base64
import hashlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes


class MediGuardEncryption:
    """
    AES-256-GCM encryption for patient health data.
    
    Usage:
        enc = MediGuardEncryption("your-secret-key")
        encrypted = enc.encrypt("Patient: John Doe, Medication: Warfarin 5mg")
        decrypted = enc.decrypt(encrypted)
    """

    # Fixed salt for key derivation (in production, use per-user salt stored separately)
    _SALT = b"MediGuard_v1_salt_2026"
    _KEY_LENGTH = 32  # 256 bits
    _NONCE_LENGTH = 12  # 96 bits, recommended for AES-GCM

    def __init__(self, passphrase: str):
        """
        Initialize encryption with a passphrase.
        
        Args:
            passphrase: Secret key from environment variables.
                        Never hardcode this value.
        """
        self._key = self._derive_key(passphrase)
        self._aesgcm = AESGCM(self._key)

    def _derive_key(self, passphrase: str) -> bytes:
        """
        Derive a 256-bit encryption key from a passphrase using PBKDF2.
        
        PBKDF2 with 100,000 iterations makes brute-force attacks
        computationally expensive.
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=self._KEY_LENGTH,
            salt=self._SALT,
            iterations=100_000,
        )
        return kdf.derive(passphrase.encode("utf-8"))

    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt a plaintext string using AES-256-GCM.
        
        Returns a base64-encoded string containing nonce + ciphertext + tag.
        Each encryption uses a unique random nonce for security.
        
        Args:
            plaintext: The sensitive data to encrypt.
            
        Returns:
            Base64-encoded encrypted string (safe for database storage).
        """
        if not plaintext:
            return ""

        # Generate a unique random nonce for each encryption
        nonce = os.urandom(self._NONCE_LENGTH)

        # Encrypt with AES-256-GCM (provides both confidentiality and integrity)
        ciphertext = self._aesgcm.encrypt(
            nonce,
            plaintext.encode("utf-8"),
            None  # No additional authenticated data
        )

        # Combine nonce + ciphertext for storage
        # Format: [12-byte nonce][ciphertext + 16-byte GCM tag]
        encrypted_blob = nonce + ciphertext

        # Base64 encode for safe storage in database text fields
        return base64.b64encode(encrypted_blob).decode("utf-8")

    def decrypt(self, encrypted_text: str) -> str:
        """
        Decrypt a base64-encoded AES-256-GCM encrypted string.
        
        Args:
            encrypted_text: Base64 string from encrypt().
            
        Returns:
            Original plaintext string.
            
        Raises:
            ValueError: If decryption fails (wrong key or tampered data).
        """
        if not encrypted_text:
            return ""

        try:
            # Decode from base64
            encrypted_blob = base64.b64decode(encrypted_text)

            # Extract nonce and ciphertext
            nonce = encrypted_blob[:self._NONCE_LENGTH]
            ciphertext = encrypted_blob[self._NONCE_LENGTH:]

            # Decrypt and verify integrity
            plaintext = self._aesgcm.decrypt(nonce, ciphertext, None)
            return plaintext.decode("utf-8")

        except Exception as e:
            raise ValueError(
                "Decryption failed. Data may be corrupted or wrong key used."
            ) from e

    @staticmethod
    def hash_identifier(value: str) -> str:
        """
        Create a one-way hash of an identifier for secure lookups.
        
        Used for searching encrypted records without decrypting all data.
        Example: Hash patient name for lookup, store encrypted full record.
        
        Args:
            value: The identifier to hash.
            
        Returns:
            SHA-256 hex digest string.
        """
        return hashlib.sha256(value.lower().strip().encode("utf-8")).hexdigest()


# Module-level convenience functions
_default_encryption = None


def get_encryption(passphrase: str = None) -> MediGuardEncryption:
    """Get or create the default encryption instance."""
    global _default_encryption
    if _default_encryption is None:
        if passphrase is None:
            from backend.config import config
            passphrase = config.ENCRYPTION_KEY
        _default_encryption = MediGuardEncryption(passphrase)
    return _default_encryption


def encrypt(plaintext: str) -> str:
    """Encrypt using the default encryption instance."""
    return get_encryption().encrypt(plaintext)


def decrypt(encrypted_text: str) -> str:
    """Decrypt using the default encryption instance."""
    return get_encryption().decrypt(encrypted_text)


def hash_identifier(value: str) -> str:
    """Create a one-way hash of an identifier for secure lookups."""
    return MediGuardEncryption.hash_identifier(value)
