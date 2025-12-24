"""Pydantic models for the NG12 Cancer Risk Assessor."""

from typing import List, Optional
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime


class ReferralType(str, Enum):
    """Types of referral recommendations."""
    URGENT_REFERRAL = "Urgent Referral (2-week wait)"
    URGENT_INVESTIGATION = "Urgent Investigation"
    ROUTINE_REFERRAL = "Routine Referral"
    NO_REFERRAL = "No Referral Indicated"
    FURTHER_ASSESSMENT = "Further Assessment Needed"


class Patient(BaseModel):
    """Patient data model."""
    patient_id: str
    name: str
    age: int
    gender: str
    smoking_history: str
    symptoms: List[str]
    symptom_duration_days: int


class Citation(BaseModel):
    """Citation from the NG12 guidelines."""
    source: str = "NG12 PDF"
    page: Optional[int] = None
    chunk_id: str
    excerpt: str
    relevance_score: Optional[float] = None


class RiskAssessment(BaseModel):
    """Risk assessment output model."""
    patient_id: str
    patient_name: str
    age: int
    symptoms: List[str]
    symptom_duration_days: int
    smoking_history: str
    referral_recommendation: ReferralType
    cancer_type_suspected: Optional[str] = None
    reasoning: str
    citations: List[Citation]
    confidence_level: str = Field(description="High, Medium, or Low")
    additional_notes: Optional[str] = None


class AssessmentRequest(BaseModel):
    """Request model for risk assessment."""
    patient_id: str


class AssessmentResponse(BaseModel):
    """Response model for risk assessment."""
    success: bool
    assessment: Optional[RiskAssessment] = None
    error: Optional[str] = None


# Chat Models

class ChatMessage(BaseModel):
    """A single chat message."""
    role: str  # "user" or "assistant"
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    citations: Optional[List[Citation]] = None


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    session_id: str
    message: str
    top_k: int = Field(default=5, ge=1, le=20)


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    session_id: str
    answer: str
    citations: List[Citation]
    confidence: Optional[str] = None


class ChatHistoryResponse(BaseModel):
    """Response model for chat history."""
    session_id: str
    messages: List[ChatMessage]


class PatientListResponse(BaseModel):
    """Response model for listing patients."""
    patients: List[Patient]

