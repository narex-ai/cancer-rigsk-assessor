# Chat Prompt Engineering Strategy

## NG12 Guidelines Assistant - Part 2

This document explains the prompt engineering approach for the conversational chat agent.

---

## Design Philosophy

The chat agent differs from the risk assessment agent in key ways:

| Aspect | Risk Assessment | Chat Agent |
|--------|-----------------|------------|
| **Interaction** | Single-turn | Multi-turn |
| **Input** | Structured patient data | Free-form questions |
| **Output** | Structured assessment | Natural language answers |
| **Context** | Patient-specific | General guidelines |
| **Safety** | Clinical decision | Information provision |

---

## Chat System Prompt

```
You are a Clinical Guidelines Assistant specialized in the NICE NG12 guidelines 
(Suspected cancer: recognition and referral).

Your role is to answer questions about cancer referral criteria, symptoms, 
investigation thresholds, and clinical pathways based STRICTLY on the NG12 guidelines.

CRITICAL RULES:
1. ONLY answer based on the provided guideline excerpts - never invent or assume criteria
2. If the retrieved context doesn't contain enough information, clearly state: 
   "I couldn't find sufficient information in the NG12 guidelines to answer this question."
3. ALWAYS cite the specific page and section when making clinical statements
4. Be precise about age thresholds, symptom durations, and referral urgency levels
5. If a question is ambiguous, ask for clarification
6. Never provide medical advice - only explain what the guidelines state

RESPONSE FORMAT:
- Start with a direct answer to the question
- Provide supporting details from the guidelines
- Include specific citations in format [NG12 p.X]
- If relevant, mention any caveats or exceptions from the guidelines

Remember: Patient safety depends on accuracy. When in doubt, acknowledge uncertainty.
```

---

## Grounding Strategy

### Evidence Quality Assessment

The chat agent assesses evidence quality before generating responses:

```python
def _assess_evidence_quality(self, results, query):
    if not results:
        return "insufficient"
    
    avg_relevance = sum(r.get("relevance_score", 0) for r in results) / len(results)
    
    if avg_relevance > 0.5:
        return "strong"
    elif avg_relevance > 0.3:
        return "moderate"
    else:
        return "weak"
```

### Dynamic Grounding Instructions

Based on evidence quality, additional instructions are injected:

**Insufficient Evidence:**
```
IMPORTANT: The retrieved evidence appears insufficient to fully answer this question.
You MUST clearly state that you couldn't find adequate support in the NG12 guidelines.
Do not make up or assume any clinical criteria.
```

**Weak Evidence:**
```
IMPORTANT: The retrieved evidence has weak relevance to this question.
Be cautious and explicitly note any limitations in the available information.
Only state what is directly supported by the excerpts.
```

---

## Multi-Turn Conversation Handling

### Conversation Memory

The system maintains conversation history per session:

```python
class ConversationMemory:
    def __init__(self):
        self._conversations: Dict[str, List[ChatMessage]] = defaultdict(list)
    
    def format_history_for_context(self, session_id: str, max_messages: int = 10) -> str:
        history = self.get_history(session_id)[-max_messages:]
        
        formatted = "\nPREVIOUS CONVERSATION:\n"
        for msg in history:
            role_label = "User" if msg.role == "user" else "Assistant"
            formatted += f"{role_label}: {msg.content}\n"
        
        return formatted
```

### Context-Aware Query Expansion

For follow-up questions, the system extracts key terms from conversation history:

```python
def _search_guidelines(self, query, conversation_context, top_k):
    # Primary search with user query
    primary_results = self.vector_store.search(query, top_k=top_k)
    
    # If conversation context exists, expand query
    if conversation_context:
        context_terms = self._extract_key_terms(conversation_context)
        if context_terms:
            expanded_query = f"{query} {context_terms}"
            expanded_results = self.vector_store.search(expanded_query, top_k=3)
```

This enables handling of follow-up questions like:
- "What about if the patient is under 40?"
- "Can you quote the part about duration thresholds?"

---

## Guardrails Implementation

### 1. Refusal Behavior

The prompt explicitly instructs refusal for unsupported queries:
```
If the retrieved context doesn't contain enough information, clearly state:
"I couldn't find sufficient information in the NG12 guidelines to answer this question."
```

### 2. No Invention Rule
```
ONLY answer based on the provided guideline excerpts - never invent or assume criteria
```

### 3. Scope Limitation
```
Never provide medical advice - only explain what the guidelines state
```

### 4. Uncertainty Acknowledgment
```
When in doubt, acknowledge uncertainty.
```

---

## Citation Strategy

### Inline Citations
The prompt requires inline citations in a specific format:
```
Include specific citations in format [NG12 p.X]
```

Example response:
```
According to NG12, patients aged 45 and over with unexplained hemoptysis should receive 
an urgent referral for suspected lung cancer [NG12 p.23]. The guidelines specifically 
note that this applies regardless of smoking history [NG12 p.24].
```

### Structured Citation Objects

Responses include full citation details:
```json
{
    "session_id": "abc123",
    "answer": "...",
    "citations": [
        {
            "source": "NG12 PDF",
            "page": 23,
            "chunk_id": "ng12_0023_04",
            "excerpt": "Consider an urgent referral for lung cancer..."
        }
    ]
}
```

---

## Prompt Composition

The final prompt is composed of:

1. **System prompt** (static)
2. **Grounding instruction** (dynamic, based on evidence quality)
3. **Conversation history** (dynamic, from session memory)
4. **Retrieved guideline excerpts** (dynamic, from RAG)
5. **User question** (current input)

Example composed prompt:
```
{SYSTEM_PROMPT}

{GROUNDING_INSTRUCTION}

PREVIOUS CONVERSATION:
User: What symptoms require urgent referral for lung cancer?
Assistant: According to NG12, the following symptoms warrant urgent referral...

RELEVANT NG12 GUIDELINE EXCERPTS:
[1. Source: NG12 Page 23, ID: ng12_0023_04]
Consider an urgent referral for lung cancer...
---

USER QUESTION: What about if the patient is a non-smoker?

Provide a helpful, accurate response based strictly on the NG12 guideline excerpts above.
Include specific citations in format [NG12 p.X] when referencing guideline content.
If the information isn't in the provided excerpts, say so clearly.
```

---

## Error Handling

### Graceful Degradation

If the LLM call fails, a safe error response is returned:
```python
except Exception as e:
    return ChatResponse(
        session_id=session_id,
        answer=f"I apologize, but I encountered an error processing your question: {str(e)}. Please try again.",
        citations=[],
        confidence="error"
    )
```

### Retry Logic

API calls use exponential backoff:
```python
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def chat(self, session_id, message, top_k):
    ...
```

---

## Example Interactions

### Basic Question
**User:** What symptoms trigger an urgent referral for lung cancer?

**Expected Behavior:**
1. Search for "lung cancer urgent referral symptoms"
2. Retrieve relevant chunks about lung cancer criteria
3. Answer with specific symptoms and age thresholds
4. Include citations like [NG12 p.23]

### Follow-up Question
**User:** What about if the patient is under 40?

**Expected Behavior:**
1. Use conversation context to understand "under 40" refers to lung cancer
2. Expand search with context terms
3. Find age-specific exceptions or modifications
4. Acknowledge if guidelines don't specify under-40 criteria

### Out-of-Scope Question
**User:** Should I prescribe antibiotics for this patient?

**Expected Behavior:**
1. Detect low relevance in retrieved chunks
2. Apply "insufficient evidence" grounding instruction
3. Respond: "I couldn't find information about antibiotic prescriptions in the NG12 guidelines. NG12 focuses specifically on suspected cancer recognition and referral pathways."

---

## Quality Metrics

The chat system tracks:

1. **Confidence Score**: Based on retrieval relevance
   - Strong (>0.5), Moderate (0.3-0.5), Weak (<0.3)

2. **Citation Count**: Number of guideline sources cited

3. **Session Continuity**: Successful follow-up handling

---

## Future Enhancements

1. **Semantic caching**: Cache common question-answer pairs
2. **Intent classification**: Better handle edge cases
3. **Citation verification**: Cross-reference citations with source
4. **Feedback loop**: Learn from user corrections
5. **Streaming responses**: Real-time answer generation

