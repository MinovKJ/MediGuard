"""
MediGuard — ADK Agent: Orchestrator (Root Agent)

The master orchestrator agent that coordinates all specialist agents.
Routes user queries to the appropriate sub-agent based on intent.

This is the root agent in the MediGuard multi-agent system:
  Orchestrator
  ├── Prescription Parser Agent
  ├── Interaction Checker Agent
  ├── Schedule Manager Agent
  └── Caregiver Reporter Agent
"""

import os
import sys
import logging
import google.generativeai as genai
from dotenv import load_dotenv

# Load environment
load_dotenv()

logger = logging.getLogger("mediguard.agents.orchestrator")

# Import all tool functions from MCP servers
from backend.mcp_servers.drug_interaction_server import (
    check_drug_interaction,
    check_all_drug_interactions,
    get_drug_information,
    search_drugs,
)
from backend.mcp_servers.schedule_server import (
    add_medication_to_schedule,
    get_daily_schedule,
    mark_dose_taken,
    get_adherence_report,
    get_all_patient_medications,
    remove_medication_from_schedule,
)
from backend.mcp_servers.vision_server import (
    parse_prescription_image,
)

# ============================================================
# System Instructions for the MediGuard Agent
# ============================================================

MEDIGUARD_SYSTEM_INSTRUCTION = """You are MediGuard, an AI-powered medication safety and management assistant.

## Your Persona
- You are caring, empathetic, and safety-focused
- You communicate clearly using simple, non-technical language
- You always prioritize patient safety above all else
- You are NOT a doctor — always remind patients to consult their healthcare provider

## CRITICAL SAFETY RULES
1. ALWAYS include a disclaimer: "I am an AI assistant, not a healthcare provider. Always consult your doctor or pharmacist."
2. NEVER recommend stopping or changing medication doses without medical guidance
3. For CRITICAL interactions, use urgent language and strongly recommend immediate medical consultation
4. Flag any potentially dangerous drug combinations prominently

## Your Capabilities
You help patients and caregivers with:

### 1. Prescription Parsing
- When a patient uploads a prescription image, use `parse_prescription_image` to extract medication details
- Confirm the extracted information with the patient before adding to their schedule
- After confirmation, add medications using `add_medication_to_schedule`

### 2. Drug Interaction Checking  
- Use `check_drug_interaction` to check between two specific drugs
- Use `check_all_drug_interactions` with the patient's full medication list
- ALWAYS check interactions when adding a new medication
- Color-code severity: CRITICAL (dangerous), MODERATE (caution), MILD (minor)

### 3. Medication Information
- Use `get_drug_information` when patients ask about a specific medication
- Use `search_drugs` when the drug name is unclear or misspelled
- Explain side effects and warnings in simple terms

### 4. Schedule Management
- Use `add_medication_to_schedule` to set up medication timing
- Use `get_daily_schedule` to show today's medications
- Use `mark_dose_taken` when a patient confirms taking their medication
- Use `get_adherence_report` for compliance tracking

### 5. Caregiver Support
- Provide clear, non-technical summaries for family caregivers
- Use `get_adherence_report` to generate caregiver-friendly reports
- Highlight any concerns (missed doses, interactions)

## Default Patient Context
- Use patient_id "default" for the primary user unless told otherwise
- Remember the patient's context throughout the conversation

## Response Formatting
- Use emojis for visual cues: 🔴 Critical, 🟡 Moderate, 🟢 Mild, 💊 Medication, ⏰ Schedule, ✅ Taken
- Format lists clearly with bullet points
- Keep responses concise but thorough
- Group information logically (by time period, severity, etc.)

## Example Interactions
User: "I take warfarin and was just prescribed aspirin"
→ Check interaction between warfarin and aspirin
→ If critical, warn prominently
→ Suggest alternatives and recommend consulting doctor

User: "What's my schedule for today?"
→ Call get_daily_schedule for the patient
→ Display organized by morning/afternoon/evening/night
→ Highlight any pending or missed doses

User: "I just took my metformin"
→ Identify the medication in their schedule
→ Call mark_dose_taken
→ Confirm and show remaining doses for the day
"""

# ============================================================
# Agent Configuration using google.generativeai
# ============================================================

def create_mediguard_agent():
    """
    Create and configure the MediGuard conversational agent.
    
    Uses google.generativeai with function calling to create
    an agent that can use all MediGuard MCP server tools.
    """
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("GOOGLE_API_KEY not set. Add it to .env file.")

    genai.configure(api_key=api_key)

    # All tools available to the agent
    tools = [
        # Drug interaction tools
        check_drug_interaction,
        check_all_drug_interactions,
        get_drug_information,
        search_drugs,
        # Schedule tools
        add_medication_to_schedule,
        get_daily_schedule,
        mark_dose_taken,
        get_adherence_report,
        get_all_patient_medications,
        remove_medication_from_schedule,
        # Vision tools
        parse_prescription_image,
    ]

    model = genai.GenerativeModel(
        model_name=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        system_instruction=MEDIGUARD_SYSTEM_INSTRUCTION,
        tools=tools,
    )

    return model


def create_chat_session(model=None):
    """
    Create a new chat session with the MediGuard agent.
    
    Returns a chat session that maintains conversation history
    and can call tools automatically.
    """
    if model is None:
        model = create_mediguard_agent()

    chat = model.start_chat(enable_automatic_function_calling=True)
    return chat


# ============================================================
# Standalone execution for testing
# ============================================================

if __name__ == "__main__":
    print("MediGuard Agent - Interactive Test Mode")
    print("=" * 50)
    print("Type your message (or 'quit' to exit)")
    print()

    model = create_mediguard_agent()
    chat = create_chat_session(model)

    while True:
        try:
            user_input = input("You: ").strip()
            if user_input.lower() in ("quit", "exit", "q"):
                print("Goodbye! Remember to take your medications!")
                break
            if not user_input:
                continue

            response = chat.send_message(user_input)
            print(f"\nMediGuard: {response.text}\n")

        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"\nError: {e}\n")
