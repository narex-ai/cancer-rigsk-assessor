"""Patient data service - simulates database retrieval."""

import json
import logging
from typing import List, Optional, Dict, Any
from pathlib import Path

from config import settings
from models import Patient

logger = logging.getLogger(__name__)


class PatientDatabase:
    """Simulated patient database backed by JSON file."""
    
    _instance = None
    _patients: Dict[str, Patient] = {}
    
    def __new__(cls):
        """Singleton pattern for patient database."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_patients()
        return cls._instance
    
    def _load_patients(self):
        """Load patients from JSON file."""
        try:
            with open(settings.PATIENTS_PATH, 'r') as f:
                patients_data = json.load(f)
            
            self._patients = {
                p["patient_id"]: Patient(**p) 
                for p in patients_data
            }
            logger.info(f"Loaded {len(self._patients)} patients from database")
            
        except FileNotFoundError:
            logger.error(f"Patients file not found: {settings.PATIENTS_PATH}")
            self._patients = {}
        except Exception as e:
            logger.error(f"Error loading patients: {e}")
            self._patients = {}
    
    def get_patient(self, patient_id: str) -> Optional[Patient]:
        """Retrieve a patient by ID."""
        patient = self._patients.get(patient_id)
        if patient:
            logger.info(f"Retrieved patient: {patient_id}")
        else:
            logger.warning(f"Patient not found: {patient_id}")
        return patient
    
    def get_all_patients(self) -> List[Patient]:
        """Retrieve all patients."""
        return list(self._patients.values())
    
    def search_patients_by_symptom(self, symptom: str) -> List[Patient]:
        """Search patients by symptom (case-insensitive)."""
        symptom_lower = symptom.lower()
        return [
            p for p in self._patients.values()
            if any(symptom_lower in s.lower() for s in p.symptoms)
        ]


def get_patient_database() -> PatientDatabase:
    """Get the patient database instance."""
    return PatientDatabase()


# Tool function for agent
def get_patient_data(patient_id: str) -> Dict[str, Any]:
    """
    Tool function to retrieve patient data for the LLM agent.
    
    This function is designed to be called as a tool by the Gemini agent.
    
    Args:
        patient_id: The patient identifier
        
    Returns:
        Dictionary containing patient data or error message
    """
    db = get_patient_database()
    patient = db.get_patient(patient_id)
    
    if patient:
        return {
            "success": True,
            "patient": patient.model_dump()
        }
    else:
        return {
            "success": False,
            "error": f"Patient with ID '{patient_id}' not found"
        }

