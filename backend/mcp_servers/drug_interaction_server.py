"""
MediGuard — MCP Server: Drug Interaction Database

A Model Context Protocol (MCP) server that provides tools for querying
drug information and checking drug-drug interactions.

This MCP server exposes the following tools:
- check_interaction: Check interaction between two specific drugs
- check_all_interactions: Check all interactions for a list of medications
- get_drug_info: Get detailed information about a drug
- search_drugs: Fuzzy search for drugs by name

Data Sources:
- Curated local JSON database of common medications and interactions
- OpenFDA API for supplementary drug labeling data

Usage:
    Run directly: python -m backend.mcp_servers.drug_interaction_server
    Or integrate with ADK agent tools
"""

import json
import os
import logging
from typing import Optional
from difflib import SequenceMatcher

logger = logging.getLogger("mediguard.mcp.drug")


class DrugInteractionService:
    """
    Core drug interaction checking service.
    
    Loads a curated database of drug interactions and provides
    methods for checking interactions, searching drugs, and
    retrieving drug information.
    """

    def __init__(self, db_path: str = None):
        """
        Initialize the drug interaction service.
        
        Args:
            db_path: Path to the drug_interactions.json file.
        """
        if db_path is None:
            db_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "data", "drug_interactions.json"
            )

        self._db_path = db_path
        self._data = self._load_database()
        self._drugs = self._data.get("drugs", {})
        self._interactions = self._data.get("interactions", [])

        # Build an interaction lookup index for O(1) access
        self._interaction_index = self._build_interaction_index()

        logger.info(
            f"Drug DB loaded: {len(self._drugs)} drugs, "
            f"{len(self._interactions)} interactions"
        )

    def _load_database(self) -> dict:
        """Load the drug interaction database from JSON file."""
        try:
            with open(self._db_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            logger.error(f"Drug database not found: {self._db_path}")
            return {"drugs": {}, "interactions": []}
        except json.JSONDecodeError as e:
            logger.error(f"Invalid drug database JSON: {e}")
            return {"drugs": {}, "interactions": []}

    def _build_interaction_index(self) -> dict:
        """
        Build a hashmap index for fast interaction lookups.
        Key: frozenset({drug_a, drug_b}) -> interaction data
        """
        index = {}
        for interaction in self._interactions:
            key = frozenset({
                interaction["drug_a"].lower(),
                interaction["drug_b"].lower()
            })
            index[key] = interaction
        return index

    def check_interaction(self, drug_a: str, drug_b: str) -> dict:
        """
        Check for an interaction between two specific drugs.
        
        Args:
            drug_a: First drug name (generic or brand).
            drug_b: Second drug name (generic or brand).
            
        Returns:
            Dictionary with interaction details, or indication of no known interaction.
        """
        # Normalize drug names
        key_a = self._resolve_drug_key(drug_a)
        key_b = self._resolve_drug_key(drug_b)

        if not key_a or not key_b:
            unknown = []
            if not key_a:
                unknown.append(drug_a)
            if not key_b:
                unknown.append(drug_b)
            return {
                "found": False,
                "interaction": None,
                "message": f"Drug(s) not found in database: {', '.join(unknown)}. "
                           f"Try searching with search_drugs() for similar names."
            }

        if key_a == key_b:
            return {
                "found": False,
                "interaction": None,
                "message": "Cannot check interaction of a drug with itself."
            }

        # Look up in interaction index
        lookup_key = frozenset({key_a, key_b})
        interaction = self._interaction_index.get(lookup_key)

        if interaction:
            # Enrich with drug info
            drug_a_info = self._drugs.get(key_a, {})
            drug_b_info = self._drugs.get(key_b, {})

            return {
                "found": True,
                "interaction": {
                    "drug_a": {
                        "key": key_a,
                        "name": drug_a_info.get("generic_name", key_a),
                        "category": drug_a_info.get("category", "unknown"),
                    },
                    "drug_b": {
                        "key": key_b,
                        "name": drug_b_info.get("generic_name", key_b),
                        "category": drug_b_info.get("category", "unknown"),
                    },
                    "severity": interaction["severity"],
                    "effect": interaction["effect"],
                    "mechanism": interaction.get("mechanism", "Unknown mechanism"),
                    "management": interaction.get("management", "Consult healthcare provider"),
                },
                "message": f"{'CRITICAL' if interaction['severity'] == 'critical' else 'WARNING'}: "
                           f"Interaction found between {drug_a_info.get('generic_name', key_a)} "
                           f"and {drug_b_info.get('generic_name', key_b)}."
            }

        return {
            "found": False,
            "interaction": None,
            "message": f"No known interaction between {self._drugs.get(key_a, {}).get('generic_name', key_a)} "
                       f"and {self._drugs.get(key_b, {}).get('generic_name', key_b)} in our database. "
                       f"Note: This does not guarantee safety. Always consult your pharmacist."
        }

    def check_all_interactions(self, drug_list: list[str]) -> dict:
        """
        Check all pairwise interactions for a list of medications.
        
        This is the key function for a patient's complete medication review.
        
        Args:
            drug_list: List of drug names to check.
            
        Returns:
            Dictionary with all found interactions grouped by severity.
        """
        results = {
            "total_drugs": len(drug_list),
            "total_pairs_checked": 0,
            "critical_interactions": [],
            "moderate_interactions": [],
            "mild_interactions": [],
            "unknown_drugs": [],
            "summary": "",
        }

        # Resolve all drug keys
        resolved = {}
        for drug in drug_list:
            key = self._resolve_drug_key(drug)
            if key:
                resolved[drug] = key
            else:
                results["unknown_drugs"].append(drug)

        # Check all pairs
        drug_keys = list(resolved.values())
        for i in range(len(drug_keys)):
            for j in range(i + 1, len(drug_keys)):
                results["total_pairs_checked"] += 1
                check = self.check_interaction(drug_keys[i], drug_keys[j])

                if check["found"]:
                    interaction = check["interaction"]
                    severity = interaction["severity"]

                    if severity == "critical":
                        results["critical_interactions"].append(interaction)
                    elif severity == "moderate":
                        results["moderate_interactions"].append(interaction)
                    else:
                        results["mild_interactions"].append(interaction)

        # Generate summary
        total_found = (
            len(results["critical_interactions"]) +
            len(results["moderate_interactions"]) +
            len(results["mild_interactions"])
        )

        if total_found == 0:
            results["summary"] = (
                f"No interactions found among {len(drug_list)} medications "
                f"({results['total_pairs_checked']} pairs checked). "
                f"Note: Always verify with your pharmacist."
            )
        else:
            parts = []
            if results["critical_interactions"]:
                parts.append(f"{len(results['critical_interactions'])} CRITICAL")
            if results["moderate_interactions"]:
                parts.append(f"{len(results['moderate_interactions'])} moderate")
            if results["mild_interactions"]:
                parts.append(f"{len(results['mild_interactions'])} mild")

            results["summary"] = (
                f"Found {total_found} interaction(s): {', '.join(parts)}. "
                f"Please review each interaction carefully."
            )

        return results

    def get_drug_info(self, drug_name: str) -> dict:
        """
        Get detailed information about a specific drug.
        
        Args:
            drug_name: Drug name (generic or brand).
            
        Returns:
            Drug information dictionary.
        """
        key = self._resolve_drug_key(drug_name)

        if not key:
            return {
                "found": False,
                "drug": None,
                "message": f"Drug '{drug_name}' not found. Try search_drugs() for similar names."
            }

        drug = self._drugs[key]

        # Find all interactions for this drug
        interactions = []
        for interaction in self._interactions:
            if interaction["drug_a"] == key or interaction["drug_b"] == key:
                other = interaction["drug_b"] if interaction["drug_a"] == key else interaction["drug_a"]
                other_info = self._drugs.get(other, {})
                interactions.append({
                    "with_drug": other_info.get("generic_name", other),
                    "severity": interaction["severity"],
                    "effect": interaction["effect"][:100] + "..." if len(interaction["effect"]) > 100 else interaction["effect"],
                })

        return {
            "found": True,
            "drug": {
                "key": key,
                "generic_name": drug["generic_name"],
                "brand_names": drug.get("brand_names", []),
                "category": drug.get("category", "unknown"),
                "common_dosages": drug.get("common_dosages", []),
                "description": drug.get("description", ""),
                "common_side_effects": drug.get("common_side_effects", []),
                "warnings": drug.get("warnings", []),
                "known_interactions_count": len(interactions),
                "interactions": interactions,
            },
            "message": f"Found information for {drug['generic_name']}."
        }

    def search_drugs(self, query: str, limit: int = 10) -> dict:
        """
        Fuzzy search for drugs by name (generic or brand).
        
        Args:
            query: Search query string.
            limit: Maximum number of results.
            
        Returns:
            List of matching drugs with relevance scores.
        """
        query_lower = query.lower().strip()
        matches = []

        for key, drug in self._drugs.items():
            # Check generic name
            generic = drug["generic_name"].lower()
            score = SequenceMatcher(None, query_lower, generic).ratio()

            # Check brand names
            for brand in drug.get("brand_names", []):
                brand_score = SequenceMatcher(None, query_lower, brand.lower()).ratio()
                score = max(score, brand_score)

            # Boost exact prefix matches
            if generic.startswith(query_lower) or any(
                b.lower().startswith(query_lower) for b in drug.get("brand_names", [])
            ):
                score += 0.5

            if score > 0.3:  # Minimum relevance threshold
                matches.append({
                    "key": key,
                    "generic_name": drug["generic_name"],
                    "brand_names": drug.get("brand_names", []),
                    "category": drug.get("category", ""),
                    "relevance_score": round(min(score, 1.0), 2),
                })

        # Sort by relevance
        matches.sort(key=lambda x: x["relevance_score"], reverse=True)
        matches = matches[:limit]

        return {
            "query": query,
            "results_count": len(matches),
            "results": matches,
            "message": f"Found {len(matches)} drug(s) matching '{query}'."
        }

    def _resolve_drug_key(self, name: str) -> Optional[str]:
        """
        Resolve a drug name (generic or brand) to its database key.
        
        Args:
            name: Drug name to resolve.
            
        Returns:
            Database key string, or None if not found.
        """
        if not name:
            return None

        name_lower = name.lower().strip().replace(" ", "_")

        # Direct key match
        if name_lower in self._drugs:
            return name_lower

        # Search by generic name
        for key, drug in self._drugs.items():
            if drug["generic_name"].lower() == name.lower().strip():
                return key

        # Search by brand name
        for key, drug in self._drugs.items():
            for brand in drug.get("brand_names", []):
                if brand.lower() == name.lower().strip():
                    return key

        # Fuzzy match for close names
        best_match = None
        best_score = 0.0
        for key, drug in self._drugs.items():
            score = SequenceMatcher(None, name_lower, key).ratio()
            generic_score = SequenceMatcher(
                None, name.lower(), drug["generic_name"].lower()
            ).ratio()
            max_score = max(score, generic_score)
            if max_score > best_score and max_score > 0.85:
                best_score = max_score
                best_match = key

        return best_match


# Create a module-level service instance for use as tool functions
_service: DrugInteractionService = None


def _get_service() -> DrugInteractionService:
    """Get or create the drug interaction service singleton."""
    global _service
    if _service is None:
        _service = DrugInteractionService()
    return _service


# ============================================================
# Tool functions for ADK agents
# These are the functions agents will call as tools
# ============================================================

def check_drug_interaction(drug_a: str, drug_b: str) -> dict:
    """
    Check for a drug-drug interaction between two medications.
    
    Use this tool when a patient asks about interactions between
    two specific medications, or when adding a new medication to
    check against an existing one.
    
    Args:
        drug_a: First drug name (generic name like 'warfarin' or brand name like 'Coumadin').
        drug_b: Second drug name (generic name like 'aspirin' or brand name like 'Advil').
        
    Returns:
        Dictionary containing:
        - found: Whether an interaction was found
        - interaction: Details including severity, effect, mechanism, management
        - message: Human-readable summary
    """
    return _get_service().check_interaction(drug_a, drug_b)


def check_all_drug_interactions(drug_list: list[str]) -> dict:
    """
    Check all pairwise drug interactions for a patient's complete medication list.
    
    Use this tool to perform a comprehensive medication review.
    It checks every possible pair of drugs in the list for known interactions.
    
    Args:
        drug_list: List of all drug names the patient is currently taking.
                   Example: ["warfarin", "aspirin", "lisinopril", "metformin"]
        
    Returns:
        Dictionary containing:
        - critical_interactions: List of dangerous interactions requiring immediate attention
        - moderate_interactions: List of notable interactions requiring monitoring
        - mild_interactions: List of minor interactions
        - summary: Overall assessment text
    """
    return _get_service().check_all_interactions(drug_list)


def get_drug_information(drug_name: str) -> dict:
    """
    Get comprehensive information about a medication.
    
    Use this tool when a patient asks about a specific drug,
    wants to know side effects, warnings, or available dosages.
    
    Args:
        drug_name: Drug name (generic or brand name).
                   Examples: 'metformin', 'Lipitor', 'lisinopril'
        
    Returns:
        Dictionary containing drug details: name, brand names, category,
        dosages, description, side effects, warnings, and known interactions.
    """
    return _get_service().get_drug_info(drug_name)


def search_drugs(query: str) -> dict:
    """
    Search for drugs by name with fuzzy matching.
    
    Use this tool when the user provides an incomplete or misspelled
    drug name and you need to find the correct medication.
    
    Args:
        query: Search term (partial name, brand name, or misspelling).
               Examples: 'lipitor', 'metf', 'advil'
        
    Returns:
        Dictionary with matching drugs sorted by relevance.
    """
    return _get_service().search_drugs(query)
