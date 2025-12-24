# NG12 Cancer Risk Assessor

A Clinical Decision Support Agent powered by Google Gemini 1.5 that provides cancer risk assessments based on the NICE NG12 guidelines (Suspected cancer: recognition and referral).

![NG12 Cancer Risk Assessor](https://img.shields.io/badge/AI-Clinical%20Decision%20Support-teal)![Python](https://img.shields.io/badge/Python-3.11+-blue)![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green)![Docker](https://img.shields.io/badge/Docker-Ready-blue)

---

## 🎯 Features

### Part 1: Risk Assessment

-   **Patient Data Integration**: Retrieve structured patient data from a simulated database
-   **RAG-Powered Analysis**: Search NG12 guidelines using semantic similarity
-   **LLM Reasoning**: Gemini 1.5 synthesizes data to determine referral pathways
-   **Citation Support**: All assessments include specific guideline citations

### Part 2: Conversational AI

-   **Multi-Turn Chat**: Natural language Q&A about NG12 guidelines
-   **Conversation Memory**: Context-aware follow-up question handling
-   **Grounded Responses**: Answers strictly based on retrieved evidence
-   **Guardrails**: Refuses to answer when evidence is insufficient

---

## 🚀 Quick Start

### Prerequisites

-   Python 3.11+
-   Docker (optional, for containerized deployment)
-   Google API Key (for Gemini 1.5)

### Local Development

1.  **Clone the repository**
    
    ```bash
    git clone <repository-url>cd c-sign
    ```
    
2.  **Create virtual environment**
    
    ```bash
    python -m venv venvsource venv/bin/activate  # On Windows: venvScriptsactivate
    ```
    
3.  **Install dependencies**
    
    ```bash
    pip install -r requirements.txt
    ```
    
4.  **Set up environment variables**
    
    ```bash
    # Create .env fileecho "GOOGLE_API_KEY=your-google-api-key" > .env
    ```
    
5.  **Run PDF ingestion** (first time only)
    
    ```bash
    python -m pdf_ingestion --recreate
    ```
    
6.  **Start the server**
    
    ```bash
    uvicorn main:app --reload --host 0.0.0.0 --port 8000
    ```
    
7.  **Open the UI**Navigate to [http://localhost:8000](http://localhost:8000)
    

---

## 🐳 Docker Deployment

### Using Docker Compose (Recommended)

```bash
# Set your API keyexport GOOGLE_API_KEY=your-google-api-key# Build and rundocker-compose up --build
```

### Using Docker Directly

```bash
# Build imagedocker build -t ng12-assessor .# Run containerdocker run -p 8000:8000 -e GOOGLE_API_KEY=your-google-api-key -v $(pwd)/data/vector_db:/app/data/vector_db ng12-assessor
```

---

## 📖 API Documentation

### Risk Assessment Endpoints

#### `GET /patients`

List all patients in the database.

**Response:**

```json
{  "patients": [    {      "patient_id": "PT-101",      "name": "John Doe",      "age": 55,      "gender": "Male",      "smoking_history": "Current Smoker",      "symptoms": ["unexplained hemoptysis", "fatigue"],      "symptom_duration_days": 14    }  ]}
```

#### `POST /assess`

Perform a cancer risk assessment for a patient.

**Request:**

```json
{ "patient_id": "PT-101" }
```

**Response:**

```json
{  "success": true,  "assessment": {    "patient_id": "PT-101",    "patient_name": "John Doe",    "referral_recommendation": "Urgent Referral (2-week wait)",    "cancer_type_suspected": "Lung Cancer",    "reasoning": "Based on NG12 guidelines...",    "citations": [      {        "source": "NG12 PDF",        "page": 23,        "chunk_id": "ng12_0023_04",        "excerpt": "Consider an urgent referral..."      }    ],    "confidence_level": "High"  }}
```

### Chat Endpoints

#### `POST /chat`

Send a message to the NG12 guidelines assistant.

**Request:**

```json
{  "session_id": "session_abc123",  "message": "What symptoms trigger an urgent referral for lung cancer?",  "top_k": 5}
```

**Response:**

```json
{  "session_id": "session_abc123",  "answer": "According to NG12, the following symptoms warrant urgent referral for lung cancer...",  "citations": [    {      "source": "NG12 PDF",      "page": 23,      "chunk_id": "ng12_0023_04",      "excerpt": "..."    }  ],  "confidence": "strong"}
```

#### `GET /chat/{session_id}/history`

Get conversation history for a session.

#### `DELETE /chat/{session_id}`

Clear conversation history for a session.

---

## 📚 Documentation

-   [PROMPTS.md](docs/PROMPTS.md) - Risk assessment prompt engineering strategy
-   [CHAT_PROMPTS.md](docs/CHAT_PROMPTS.md) - Chat prompt engineering and grounding strategy

---