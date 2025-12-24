"""Chat Service for Conversational AI over NG12 Guidelines.

This module implements multi-turn conversation support with:
1. Conversation memory management
2. RAG-based answer generation with citations
3. Grounding and guardrails for clinical accuracy
"""

import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from collections import defaultdict

import vertexai
from vertexai.generative_models import GenerativeModel
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings
from models import ChatMessage, ChatResponse, Citation
from pdf_ingestion import get_vector_store

logger = logging.getLogger(__name__)


# System prompt for the conversational agent
CHAT_SYSTEM_PROMPT = """You are a Clinical Guidelines Assistant specialized in the NICE NG12 guidelines (Suspected cancer: recognition and referral).

Your role is to answer questions about cancer referral criteria, symptoms, investigation thresholds, and clinical pathways based STRICTLY on the NG12 guidelines.

CRITICAL RULES:
1. ONLY answer based on the provided guideline excerpts - never invent or assume criteria
2. If the retrieved context doesn't contain enough information, clearly state: "I couldn't find sufficient information in the NG12 guidelines to answer this question."
3. ALWAYS cite the specific page and section when making clinical statements
4. Be precise about age thresholds, symptom durations, and referral urgency levels
5. If a question is ambiguous, ask for clarification
6. Never provide medical advice - only explain what the guidelines state

RESPONSE FORMAT:
- Start with a direct answer to the question
- Provide supporting details from the guidelines
- Include specific citations in format [NG12 p.X]
- If relevant, mention any caveats or exceptions from the guidelines

Remember: Patient safety depends on accuracy. When in doubt, acknowledge uncertainty."""


class ConversationMemory:
    """In-memory storage for conversation history."""
    
    def __init__(self):
        self._conversations: Dict[str, List[ChatMessage]] = defaultdict(list)
        
    def add_message(self, session_id: str, role: str, content: str, citations: List[Citation] = None):
        """Add a message to the conversation history."""
        message = ChatMessage(
            role=role,
            content=content,
            timestamp=datetime.now(),
            citations=citations
        )
        self._conversations[session_id].append(message)
        
        # Trim old messages if needed
        if len(self._conversations[session_id]) > settings.MAX_CONVERSATION_HISTORY:
            self._conversations[session_id] = self._conversations[session_id][-settings.MAX_CONVERSATION_HISTORY:]
    
    def get_history(self, session_id: str) -> List[ChatMessage]:
        """Get conversation history for a session."""
        return self._conversations.get(session_id, [])
    
    def clear_session(self, session_id: str) -> bool:
        """Clear conversation history for a session."""
        if session_id in self._conversations:
            del self._conversations[session_id]
            return True
        return False
    
    def format_history_for_context(self, session_id: str, max_messages: int = 10) -> str:
        """Format recent conversation history for LLM context."""
        history = self.get_history(session_id)[-max_messages:]
        
        if not history:
            return ""
        
        formatted = "\nPREVIOUS CONVERSATION:\n"
        for msg in history:
            role_label = "User" if msg.role == "user" else "Assistant"
            formatted += f"{role_label}: {msg.content}\n"
        
        return formatted


class ChatAgent:
    """Conversational agent for NG12 guideline queries."""
    
    def __init__(self):
        self._configure_genai()
        self.vector_store = get_vector_store()
        self.memory = ConversationMemory()
        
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
        logger.info(f"Chat agent configured with Vertex AI model: {settings.GEMINI_MODEL}")
    
    def _search_guidelines(self, query: str, conversation_context: str, top_k: int) -> List[Dict[str, Any]]:
        """Search guidelines with query expansion based on conversation context."""
        all_results = []
        
        # Primary search with user query
        primary_results = self.vector_store.search(query, top_k=top_k)
        all_results.extend(primary_results)
        
        # If conversation context exists, extract key terms for additional search
        if conversation_context:
            # Simple keyword extraction from recent context
            context_terms = self._extract_key_terms(conversation_context)
            if context_terms:
                expanded_query = f"{query} {context_terms}"
                expanded_results = self.vector_store.search(expanded_query, top_k=3)
                all_results.extend(expanded_results)
        
        # Deduplicate
        seen_ids = set()
        unique_results = []
        for r in all_results:
            if r["chunk_id"] not in seen_ids:
                seen_ids.add(r["chunk_id"])
                unique_results.append(r)
        
        # Sort by relevance
        unique_results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
        
        return unique_results[:top_k]
    
    def _extract_key_terms(self, text: str) -> str:
        """Extract key clinical terms from conversation context."""
        clinical_terms = [
            "lung", "breast", "colorectal", "oesophageal", "gastric", "bladder",
            "laryngeal", "prostate", "pancreatic", "thyroid", "skin", "melanoma",
            "haematuria", "hemoptysis", "dysphagia", "hoarseness", "cough", "lump",
            "bleeding", "anaemia", "fatigue", "weight loss", "night sweats",
            "urgent", "referral", "investigation", "age", "duration", "persistent"
        ]
        
        text_lower = text.lower()
        found_terms = [term for term in clinical_terms if term in text_lower]
        return " ".join(found_terms[:5])  # Limit to 5 key terms
    
    def _assess_evidence_quality(self, results: List[Dict[str, Any]], query: str) -> str:
        """Assess if retrieved evidence is sufficient to answer the query."""
        if not results:
            return "insufficient"
        
        # Check relevance scores
        avg_relevance = sum(r.get("relevance_score", 0) for r in results) / len(results)
        
        if avg_relevance > 0.5:
            return "strong"
        elif avg_relevance > 0.3:
            return "moderate"
        else:
            return "weak"
    
    def _format_context(self, chunks: List[Dict[str, Any]], conversation_history: str) -> str:
        """Format the retrieved chunks and conversation history for the prompt."""
        context = conversation_history
        
        context += "\n\nRELEVANT NG12 GUIDELINE EXCERPTS:\n"
        for i, chunk in enumerate(chunks, 1):
            context += f"""
[{i}. Source: NG12 Page {chunk['page']}, ID: {chunk['chunk_id']}]
{chunk['text']}
---
"""
        return context
    
    def _create_citations(self, chunks: List[Dict[str, Any]]) -> List[Citation]:
        """Create citation objects from retrieved chunks."""
        return [
            Citation(
                source="NG12 PDF",
                page=chunk["page"],
                chunk_id=chunk["chunk_id"],
                excerpt=chunk["text"][:250] + "..." if len(chunk["text"]) > 250 else chunk["text"],
                relevance_score=chunk.get("relevance_score")
            )
            for chunk in chunks
        ]
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def chat(self, session_id: str, message: str, top_k: int = 5) -> ChatResponse:
        """
        Process a chat message and return a response.
        
        Args:
            session_id: Unique session identifier
            message: User's message
            top_k: Number of chunks to retrieve
            
        Returns:
            ChatResponse with answer and citations
        """
        try:
            # Store user message
            self.memory.add_message(session_id, "user", message)
            
            # Get conversation history for context
            conversation_context = self.memory.format_history_for_context(session_id)
            
            # Search guidelines
            chunks = self._search_guidelines(message, conversation_context, top_k)
            
            # Assess evidence quality
            evidence_quality = self._assess_evidence_quality(chunks, message)
            
            # Format context
            context = self._format_context(chunks, conversation_context)
            
            # Build prompt with grounding instructions
            grounding_instruction = ""
            if evidence_quality == "insufficient":
                grounding_instruction = """
IMPORTANT: The retrieved evidence appears insufficient to fully answer this question.
You MUST clearly state that you couldn't find adequate support in the NG12 guidelines.
Do not make up or assume any clinical criteria."""
            elif evidence_quality == "weak":
                grounding_instruction = """
IMPORTANT: The retrieved evidence has weak relevance to this question.
Be cautious and explicitly note any limitations in the available information.
Only state what is directly supported by the excerpts."""
            
            prompt = f"""
{CHAT_SYSTEM_PROMPT}

{grounding_instruction}

{context}

USER QUESTION: {message}

Provide a helpful, accurate response based strictly on the NG12 guideline excerpts above.
Include specific citations in format [NG12 p.X] when referencing guideline content.
If the information isn't in the provided excerpts, say so clearly.
"""
            
            # Generate response
            response = self.model.generate_content(prompt)
            answer = response.text
            
            # Create citations
            citations = self._create_citations(chunks)
            
            # Store assistant response
            self.memory.add_message(session_id, "assistant", answer, citations)
            
            logger.info(f"Chat response generated for session {session_id}")
            
            return ChatResponse(
                session_id=session_id,
                answer=answer,
                citations=citations,
                confidence=evidence_quality
            )
            
        except Exception as e:
            logger.error(f"Error in chat for session {session_id}: {e}")
            
            # Return error response
            return ChatResponse(
                session_id=session_id,
                answer=f"I apologize, but I encountered an error processing your question: {str(e)}. Please try again.",
                citations=[],
                confidence="error"
            )
    
    def get_history(self, session_id: str) -> List[ChatMessage]:
        """Get conversation history for a session."""
        return self.memory.get_history(session_id)
    
    def clear_session(self, session_id: str) -> bool:
        """Clear conversation history for a session."""
        return self.memory.clear_session(session_id)


# Singleton instance
_chat_agent: Optional[ChatAgent] = None


def get_chat_agent() -> ChatAgent:
    """Get the chat agent instance."""
    global _chat_agent
    if _chat_agent is None:
        _chat_agent = ChatAgent()
    return _chat_agent

