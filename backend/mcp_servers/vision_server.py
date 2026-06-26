"""
MediGuard — MCP Server: Vision Parser

Uses Gemini Vision (multimodal) to parse prescription images
and extract structured medication data.

Tools:
- parse_prescription_image: Extract medication details from a photo
"""

import base64
import json
import logging
import google.generativeai as genai
from typing import Optional

logger = logging.getLogger("mediguard.mcp.vision")


class VisionParserService:
    """
    Prescription image parsing service using Gemini Vision.
    
    Extracts structured medication information from photos of:
    - Handwritten prescriptions
    - Pharmacy labels
    - Medication bottles
    - Prescription printouts
    """

    # Structured extraction prompt for Gemini Vision
    EXTRACTION_PROMPT = """You are a medical prescription parsing assistant. 
Analyze this prescription/medication image and extract ALL medication information.

Return a JSON object with the following structure:
{
    "medications": [
        {
            "drug_name": "Generic drug name (e.g., Metformin)",
            "brand_name": "Brand name if visible (e.g., Glucophage)",
            "dosage": "Dosage with units (e.g., 500mg)",
            "frequency": "How often to take (e.g., twice daily, every 8 hours)",
            "route": "How to take it (e.g., oral, topical, injection)",
            "instructions": "Special instructions (e.g., Take with food)",
            "quantity": "Number of pills/doses if visible",
            "refills": "Number of refills if visible"
        }
    ],
    "prescriber": "Doctor's name if visible",
    "date": "Prescription date if visible (YYYY-MM-DD format)",
    "patient_name": "Patient name if visible (will be encrypted)",
    "pharmacy": "Pharmacy name if visible",
    "confidence": "high/medium/low - your confidence in the extraction accuracy",
    "notes": "Any additional relevant information or uncertainties"
}

IMPORTANT RULES:
1. Be accurate. If you can't read something clearly, indicate low confidence.
2. Use generic drug names when possible.
3. If multiple medications are present, list all of them.
4. If no medication information is found, return an empty medications array.
5. Return ONLY the JSON object, no other text.
"""

    def __init__(self, api_key: str = None):
        """
        Initialize the vision parser.
        
        Args:
            api_key: Google API key. If None, reads from environment.
        """
        if api_key:
            genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel("gemini-2.5-flash")

    def parse_prescription_image(self, image_base64: str, mime_type: str = "image/jpeg") -> dict:
        """
        Parse a prescription image and extract medication details.
        
        Args:
            image_base64: Base64-encoded image data.
            mime_type: Image MIME type (default: image/jpeg).
            
        Returns:
            Structured medication data extracted from the image.
        """
        try:
            # Decode base64 image
            image_data = base64.b64decode(image_base64)

            # Create image part for Gemini
            image_part = {
                "mime_type": mime_type,
                "data": image_data,
            }

            # Call Gemini Vision for extraction
            response = self._model.generate_content(
                [self.EXTRACTION_PROMPT, image_part],
                generation_config=genai.types.GenerationConfig(
                    temperature=0.1,  # Low temperature for accurate extraction
                    max_output_tokens=2048,
                ),
            )

            # Parse the response
            response_text = response.text.strip()
            
            # Remove markdown code blocks if present
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                response_text = "\n".join(lines[1:-1])

            result = json.loads(response_text)

            # Validate and enrich the result
            medications = result.get("medications", [])
            
            return {
                "success": True,
                "medications_found": len(medications),
                "data": result,
                "message": (
                    f"Successfully extracted {len(medications)} medication(s) from the prescription."
                    if medications
                    else "No medications could be identified in the image. Please try a clearer photo."
                ),
            }

        except json.JSONDecodeError:
            logger.warning("Failed to parse Gemini response as JSON")
            return {
                "success": False,
                "medications_found": 0,
                "data": {"medications": [], "notes": "Failed to parse prescription"},
                "message": "Could not parse the prescription image. Please try a clearer photo.",
            }
        except Exception as e:
            logger.error(f"Vision parsing error: {type(e).__name__}: {e}")
            return {
                "success": False,
                "medications_found": 0,
                "data": {"medications": [], "notes": str(e)},
                "message": f"Error processing image: {type(e).__name__}. Please try again.",
            }


# Module-level singleton
_service: VisionParserService = None


def _get_service() -> VisionParserService:
    global _service
    if _service is None:
        import os
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("GOOGLE_API_KEY")
        _service = VisionParserService(api_key=api_key)
    return _service


# ============================================================
# Tool functions for ADK agents
# ============================================================

def parse_prescription_image(image_base64: str, mime_type: str = "image/jpeg") -> dict:
    """
    Parse a prescription or medication label image to extract drug information.
    
    Use this tool when a patient uploads a photo of their prescription,
    pharmacy label, or medication bottle. It uses AI vision to read and
    extract structured medication data.
    
    Args:
        image_base64: The prescription image encoded as a base64 string.
        mime_type: The image format - "image/jpeg", "image/png", or "image/webp".
        
    Returns:
        Extracted medication data including:
        - drug_name, dosage, frequency for each medication found
        - prescriber name and date if visible
        - confidence level of the extraction
    """
    return _get_service().parse_prescription_image(image_base64, mime_type)
