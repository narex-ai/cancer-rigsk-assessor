"""LLM Agent Service for Risk Assessment.

This module implements the Gemini 1.5-powered agent that:
1. Retrieves patient data via tool calling
2. Searches the NG12 vector store for relevant guidelines
3. Synthesizes a risk assessment with citations
"""

import os
import json
import logging
from typing import List, Dict, Any, Optional

import vertexai
from vertexai.generative_models import GenerativeModel
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings
from models import (
    Patient, RiskAssessment, Citation, ReferralType, 
    AssessmentResponse
)
from services.patient_service import get_patient_database
from pdf_ingestion import get_vector_store

logger = logging.getLogger(__name__)

# System prompt for the risk assessment agent
RISK_ASSESSMENT_SYSTEM_PROMPT = """You are a Clinical Decision Support Agent specialized in cancer risk assessment using the NICE NG12 guidelines (Suspected cancer: recognition and referral).

Your role is to:
1. Analyze patient data including age, gender, symptoms, symptom duration, and smoking history
2. Compare this data against the NG12 cancer guidelines provided in the context
3. Determine the appropriate referral pathway based on the evidence

IMPORTANT GUIDELINES FOR ASSESSMENT:
- NG12 provides specific criteria for "Urgent Referral" (2-week wait) and "Urgent Investigation" pathways
- Age thresholds are critical - many recommendations have specific age cutoffs (e.g., 40+, 45+, 55+)
- Symptom duration matters - persistent symptoms often have duration thresholds
- Smoking history is a significant risk factor for lung cancer
- Some symptoms warrant IMMEDIATE urgent referral regardless of other factors (e.g., unexplained hemoptysis, unexplained breast lump)

REFERRAL CATEGORIES (use these exact categories):
- "Urgent Referral (2-week wait)": For symptoms strongly suggestive of cancer
- "Urgent Investigation": For symptoms requiring rapid diagnostic workup
- "Routine Referral": For lower-risk presentations needing specialist review
- "No Referral Indicated": When symptoms don't meet referral criteria
- "Further Assessment Needed": When more information is needed

OUTPUT REQUIREMENTS:
1. State the referral recommendation clearly
2. Identify the suspected cancer type if applicable
3. Provide detailed reasoning linking symptoms to guideline criteria
4. ALWAYS cite specific passages from the NG12 guidelines
5. Indicate your confidence level (High/Medium/Low) based on how well the evidence matches

Be precise, evidence-based, and err on the side of caution for patient safety."""


class RiskAssessmentAgent:
    """Agent for performing cancer risk assessments using Gemini 1.5."""
    
    def __init__(self):
        self._configure_genai()
        self.vector_store = get_vector_store()
        self.patient_db = get_patient_database()
        
    def _configure_genai(self):
        """Configure Vertex AI client."""
        project = settings.GOOGLE_CLOUD_PROJECT
        location = settings.GOOGLE_CLOUD_LOCATION
        
        if not project:
            raise ValueError(
                "GOOGLE_CLOUD_PROJECT not set. "
                "Please set it in your .env file or environment."
            )
        
        vertexai.init(project=project, location=location)
        self.model = GenerativeModel(settings.GEMINI_MODEL)
        logger.info(f"Configured Vertex AI model: {settings.GEMINI_MODEL} in {location}")
    
    def _search_guidelines(self, symptoms: List[str], patient: Patient) -> List[Dict[str, Any]]:
        """Search the NG12 vector store for relevant guidelines."""
        all_results = []
        
        # Search for each symptom
        for symptom in symptoms:
            query = f"{symptom} cancer referral criteria age {patient.age}"
            results = self.vector_store.search(query, top_k=3)
            all_results.extend(results)
        
        # Also search for general context
        general_query = f"urgent referral criteria {patient.gender} age {patient.age} {' '.join(symptoms)}"
        general_results = self.vector_store.search(general_query, top_k=3)
        all_results.extend(general_results)
        
        # Deduplicate by chunk_id
        seen_ids = set()
        unique_results = []
        for r in all_results:
            if r["chunk_id"] not in seen_ids:
                seen_ids.add(r["chunk_id"])
                unique_results.append(r)
        
        # Sort by relevance score
        unique_results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
        
        logger.info(f"Found {len(unique_results)} relevant guideline chunks")
        return unique_results[:settings.TOP_K_RESULTS * 2]  # Return more for comprehensive context
    
    def _format_context(self, patient: Patient, guideline_chunks: List[Dict[str, Any]]) -> str:
        """Format the context for the LLM prompt."""
        # Patient information
        patient_info = f"""
PATIENT INFORMATION:
- Patient ID: {patient.patient_id}
- Name: {patient.name}
- Age: {patient.age} years
- Gender: {patient.gender}
- Smoking History: {patient.smoking_history}
- Symptoms: {', '.join(patient.symptoms)}
- Symptom Duration: {patient.symptom_duration_days} days
"""
        
        # Guideline context
        guidelines_context = "\nRELEVANT NG12 GUIDELINE EXCERPTS:\n"
        for i, chunk in enumerate(guideline_chunks, 1):
            guidelines_context += f"""
[Source: NG12 Page {chunk['page']}, Chunk ID: {chunk['chunk_id']}]
{chunk['text']}
---
"""
        
        return patient_info + guidelines_context
    
    def _parse_response(self, response_text: str, patient: Patient, chunks: List[Dict[str, Any]]) -> RiskAssessment:
        """Parse the LLM response into a structured RiskAssessment."""
        
        # Try to extract structured information from the response
        response_lower = response_text.lower()
        
        # Determine referral type
        if "urgent referral" in response_lower or "2-week wait" in response_lower or "two-week wait" in response_lower:
            referral_type = ReferralType.URGENT_REFERRAL
        elif "urgent investigation" in response_lower:
            referral_type = ReferralType.URGENT_INVESTIGATION
        elif "routine referral" in response_lower:
            referral_type = ReferralType.ROUTINE_REFERRAL
        elif "no referral" in response_lower:
            referral_type = ReferralType.NO_REFERRAL
        else:
            referral_type = ReferralType.FURTHER_ASSESSMENT
        
        # Determine confidence
        if "high confidence" in response_lower:
            confidence = "High"
        elif "low confidence" in response_lower:
            confidence = "Low"
        else:
            confidence = "Medium"
        
        # Extract suspected cancer type
        cancer_types = ["lung", "breast", "colorectal", "oesophageal", "gastric", "bladder", 
                       "laryngeal", "thyroid", "pancreatic", "prostate", "upper gi", "lower gi"]
        suspected_cancer = None
        for cancer in cancer_types:
            if cancer in response_lower:
                suspected_cancer = cancer.title() + " Cancer"
                break
        
        # Create citations from the chunks used
        citations = [
            Citation(
                source="NG12 PDF",
                page=chunk["page"],
                chunk_id=chunk["chunk_id"],
                excerpt=chunk["text"][:300] + "..." if len(chunk["text"]) > 300 else chunk["text"],
                relevance_score=chunk.get("relevance_score")
            )
            for chunk in chunks[:5]  # Top 5 citations
        ]
        
        return RiskAssessment(
            patient_id=patient.patient_id,
            patient_name=patient.name,
            age=patient.age,
            symptoms=patient.symptoms,
            symptom_duration_days=patient.symptom_duration_days,
            smoking_history=patient.smoking_history,
            referral_recommendation=referral_type,
            cancer_type_suspected=suspected_cancer,
            reasoning=response_text,
            citations=citations,
            confidence_level=confidence,
            additional_notes=None
        )
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def assess_patient(self, patient_id: str) -> AssessmentResponse:
        """
        Perform a risk assessment for a patient.
        
        Args:
            patient_id: The patient identifier
            
        Returns:
            AssessmentResponse containing the risk assessment or error
        """
        try:
            # Step 1: Retrieve patient data
            patient = self.patient_db.get_patient(patient_id)
            if not patient:
                return AssessmentResponse(
                    success=False,
                    error=f"Patient with ID '{patient_id}' not found"
                )
            
            logger.info(f"Assessing patient: {patient.name} (ID: {patient_id})")
            
            # Step 2: Search guidelines based on patient symptoms
            guideline_chunks = self._search_guidelines(patient.symptoms, patient)
            
            if not guideline_chunks:
                return AssessmentResponse(
                    success=False,
                    error="Could not retrieve relevant guidelines from the knowledge base"
                )
            
            # Step 3: Format context for LLM
            context = self._format_context(patient, guideline_chunks)
            
            # Step 4: Generate assessment using Gemini
            prompt = f"""
{RISK_ASSESSMENT_SYSTEM_PROMPT}

{context}

Based on the patient information and the NG12 guidelines above, provide a comprehensive risk assessment.

Structure your response as follows:
1. REFERRAL RECOMMENDATION: State the category (Urgent Referral, Urgent Investigation, Routine Referral, No Referral, or Further Assessment)
2. SUSPECTED CANCER TYPE: If applicable, state the suspected cancer type
3. REASONING: Explain your assessment, linking specific symptoms to specific guideline criteria
4. EVIDENCE: Quote the specific guideline passages that support your recommendation
5. CONFIDENCE LEVEL: State High, Medium, or Low confidence and explain why
6. ADDITIONAL CONSIDERATIONS: Any other relevant clinical considerations

Be thorough, precise, and always prioritize patient safety.
"""
            
            response = self.model.generate_content(prompt)
            response_text = response.text
            
            logger.info(f"Generated assessment for patient {patient_id}")
            
            # Step 5: Parse response into structured format
            assessment = self._parse_response(response_text, patient, guideline_chunks)
            
            return AssessmentResponse(
                success=True,
                assessment=assessment
            )
            
        except Exception as e:
            logger.error(f"Error assessing patient {patient_id}: {e}")
            return AssessmentResponse(
                success=False,
                error=str(e)
            )


def get_agent() -> RiskAssessmentAgent:
    """Get a RiskAssessmentAgent instance."""
    return RiskAssessmentAgent()

