"""FastAPI Application for NG12 Cancer Risk Assessor.

This module provides the main API endpoints for:
1. Patient risk assessment (Part 1)
2. Conversational chat over NG12 guidelines (Part 2)
"""

import logging
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from config import settings
from models import (
    AssessmentRequest, AssessmentResponse, 
    ChatRequest, ChatResponse, ChatHistoryResponse,
    PatientListResponse, Patient
)
from services.patient_service import get_patient_database
from services.agent_service import get_agent
from services.chat_service import get_chat_agent
from pdf_ingestion import ingest_pdf, get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler - runs on startup and shutdown."""
    # Startup
    logger.info("Starting NG12 Cancer Risk Assessor...")
    
    # Check if vector store exists, if not, run ingestion
    vector_store_path = settings.VECTOR_DB_DIR
    if not vector_store_path.exists() or not any(vector_store_path.iterdir()):
        logger.info("Vector store not found. Running PDF ingestion...")
        try:
            if settings.PDF_PATH.exists():
                num_pages, num_chunks = ingest_pdf()
                logger.info(f"PDF ingestion complete: {num_pages} pages, {num_chunks} chunks")
            else:
                logger.warning(f"PDF not found at {settings.PDF_PATH}. Please run ingestion manually.")
        except Exception as e:
            logger.error(f"Error during PDF ingestion: {e}")
    else:
        logger.info("Vector store found. Skipping PDF ingestion.")
    
    # Initialize patient database
    get_patient_database()
    
    yield
    
    # Shutdown
    logger.info("Shutting down NG12 Cancer Risk Assessor...")


app = FastAPI(
    title="NG12 Cancer Risk Assessor",
    description="Clinical Decision Support Agent for cancer risk assessment using NICE NG12 guidelines",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for frontend
static_path = Path(__file__).parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


# =============================================================================
# Health & Status Endpoints
# =============================================================================

@app.get("/", tags=["General"])
async def root():
    """Serve the frontend application."""
    index_path = static_path / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "NG12 Cancer Risk Assessor API", "docs": "/docs"}


@app.get("/health", tags=["General"])
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "NG12 Cancer Risk Assessor"}


@app.get("/status", tags=["General"])
async def status():
    """Get application status including vector store info."""
    try:
        vector_store = get_vector_store()
        collection = vector_store.client.get_collection(settings.COLLECTION_NAME)
        chunk_count = collection.count()
    except Exception as e:
        chunk_count = 0
        logger.error(f"Error getting vector store status: {e}")
    
    return {
        "status": "operational",
        "vector_store": {
            "collection": settings.COLLECTION_NAME,
            "chunks": chunk_count
        },
        "model": settings.GEMINI_MODEL,
        "embedding_model": settings.EMBEDDING_MODEL
    }


# =============================================================================
# Part 1: Risk Assessment Endpoints
# =============================================================================

@app.get("/patients", response_model=PatientListResponse, tags=["Assessment"])
async def list_patients():
    """List all patients in the database."""
    db = get_patient_database()
    patients = db.get_all_patients()
    return PatientListResponse(patients=patients)


@app.get("/patients/{patient_id}", tags=["Assessment"])
async def get_patient(patient_id: str):
    """Get a specific patient by ID."""
    db = get_patient_database()
    patient = db.get_patient(patient_id)
    
    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
    
    return patient


@app.post("/assess", response_model=AssessmentResponse, tags=["Assessment"])
async def assess_patient(request: AssessmentRequest):
    """
    Perform cancer risk assessment for a patient.
    
    This endpoint:
    1. Retrieves patient data from the database
    2. Searches NG12 guidelines for relevant criteria
    3. Uses Gemini 1.5 to synthesize a risk assessment
    4. Returns structured assessment with citations
    """
    try:
        agent = get_agent()
        response = agent.assess_patient(request.patient_id)
        
        if not response.success:
            raise HTTPException(status_code=400, detail=response.error)
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in assessment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Part 2: Chat Endpoints
# =============================================================================

@app.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(request: ChatRequest):
    """
    Send a message and get a response from the NG12 guidelines chat agent.
    
    The agent will:
    1. Retrieve relevant guideline chunks from the vector store
    2. Consider conversation history for context
    3. Generate a grounded response with citations
    """
    try:
        agent = get_chat_agent()
        response = agent.chat(
            session_id=request.session_id,
            message=request.message,
            top_k=request.top_k
        )
        return response
        
    except Exception as e:
        logger.error(f"Error in chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/chat/{session_id}/history", response_model=ChatHistoryResponse, tags=["Chat"])
async def get_chat_history(session_id: str):
    """Get conversation history for a session."""
    try:
        agent = get_chat_agent()
        messages = agent.get_history(session_id)
        return ChatHistoryResponse(session_id=session_id, messages=messages)
        
    except Exception as e:
        logger.error(f"Error getting chat history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/chat/{session_id}", tags=["Chat"])
async def clear_chat_session(session_id: str):
    """Clear conversation history for a session."""
    try:
        agent = get_chat_agent()
        success = agent.clear_session(session_id)
        
        if not success:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        return {"message": f"Session {session_id} cleared successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error clearing session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Admin Endpoints
# =============================================================================

@app.post("/admin/ingest", tags=["Admin"])
async def trigger_ingestion(background_tasks: BackgroundTasks, recreate: bool = True):
    """
    Trigger PDF ingestion in the background.
    
    Use this if you need to re-ingest the NG12 PDF.
    """
    def run_ingestion():
        try:
            num_pages, num_chunks = ingest_pdf(recreate=recreate)
            logger.info(f"Background ingestion complete: {num_pages} pages, {num_chunks} chunks")
        except Exception as e:
            logger.error(f"Background ingestion failed: {e}")
    
    background_tasks.add_task(run_ingestion)
    return {"message": "PDF ingestion started in background"}


@app.get("/admin/search", tags=["Admin"])
async def search_guidelines(query: str, top_k: int = 5):
    """
    Direct search of the vector store for testing/debugging.
    """
    try:
        vector_store = get_vector_store()
        results = vector_store.search(query, top_k=top_k)
        return {"query": query, "results": results}
        
    except Exception as e:
        logger.error(f"Error searching guidelines: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

