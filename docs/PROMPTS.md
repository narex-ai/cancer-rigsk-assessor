# Prompt Engineering Strategy

## NG12 Cancer Risk Assessor - Part 1

This document explains the prompt engineering approach used for the Risk Assessment Agent.

---

## System Prompt Design Philosophy

The risk assessment system prompt follows a **structured clinical decision support** pattern designed to:

1. **Ground the agent in its role** - Clear definition as a Clinical Decision Support Agent
2. **Establish evidence-based constraints** - Strict adherence to NG12 guidelines
3. **Prioritize patient safety** - Err on side of caution when uncertain

---

## Risk Assessment System Prompt

```
You are a Clinical Decision Support Agent specialized in cancer risk assessment 
using the NICE NG12 guidelines (Suspected cancer: recognition and referral).

Your role is to:
1. Analyze patient data including age, gender, symptoms, symptom duration, and smoking history
2. Compare this data against the NG12 cancer guidelines provided in the context
3. Determine the appropriate referral pathway based on the evidence

IMPORTANT GUIDELINES FOR ASSESSMENT:
- NG12 provides specific criteria for "Urgent Referral" (2-week wait) and 
  "Urgent Investigation" pathways
- Age thresholds are critical - many recommendations have specific age cutoffs 
  (e.g., 40+, 45+, 55+)
- Symptom duration matters - persistent symptoms often have duration thresholds
- Smoking history is a significant risk factor for lung cancer
- Some symptoms warrant IMMEDIATE urgent referral regardless of other factors 
  (e.g., unexplained hemoptysis, unexplained breast lump)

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

Be precise, evidence-based, and err on the side of caution for patient safety.
```

---

## Prompt Structure Breakdown

### 1. Role Definition
```
You are a Clinical Decision Support Agent specialized in cancer risk assessment...
```
- Establishes clear identity and scope
- Uses clinical terminology to prime appropriate responses
- Links directly to the specific guideline (NG12)

### 2. Task Decomposition
```
Your role is to:
1. Analyze patient data...
2. Compare this data against the NG12 cancer guidelines...
3. Determine the appropriate referral pathway...
```
- Breaks complex task into discrete steps
- Mirrors the actual clinical decision-making process
- Creates mental framework for systematic analysis

### 3. Clinical Safety Guardrails
```
IMPORTANT GUIDELINES FOR ASSESSMENT:
- Age thresholds are critical...
- Some symptoms warrant IMMEDIATE urgent referral...
```
- Emphasizes critical safety factors
- Uses uppercase for emphasis on non-negotiable points
- Encodes clinical knowledge about red flags

### 4. Structured Output Taxonomy
```
REFERRAL CATEGORIES (use these exact categories):
- "Urgent Referral (2-week wait)"
- "Urgent Investigation"
...
```
- Provides exact terminology to use
- Creates consistent, parseable outputs
- Aligns with real clinical pathways

### 5. Evidence Requirements
```
OUTPUT REQUIREMENTS:
4. ALWAYS cite specific passages from the NG12 guidelines
5. Indicate your confidence level...
```
- Enforces citation behavior
- Requires metacognitive assessment (confidence level)
- Supports auditable decision trail

---

## Context Injection Strategy

The prompt is dynamically augmented with:

### Patient Information Block
```
PATIENT INFORMATION:
- Patient ID: {patient_id}
- Name: {name}
- Age: {age} years
- Gender: {gender}
- Smoking History: {smoking_history}
- Symptoms: {symptoms}
- Symptom Duration: {symptom_duration_days} days
```
- Structured format for easy parsing
- All relevant clinical factors included
- Clear labeling prevents confusion

### Guideline Context Block
```
RELEVANT NG12 GUIDELINE EXCERPTS:
[Source: NG12 Page {page}, Chunk ID: {chunk_id}]
{retrieved_text}
---
```
- Clear attribution for each excerpt
- Page numbers enable verification
- Chunk IDs support traceability

---

## RAG Integration Approach

### Query Formulation
For each patient assessment, we perform multiple targeted searches:

1. **Symptom-specific search**: `"{symptom} cancer referral criteria age {age}"`
2. **General context search**: `"urgent referral criteria {gender} age {age} {symptoms}"`

This multi-query approach ensures:
- Symptom-specific guidelines are retrieved
- Age-appropriate recommendations are found
- Gender-specific criteria are considered

### Relevance Scoring
Retrieved chunks are deduplicated and sorted by relevance score to ensure:
- Most pertinent guidelines appear first
- Redundant information is eliminated
- Context window is used efficiently

---

## Response Parsing Strategy

The LLM response is parsed to extract:

1. **Referral Type**: Pattern matching on key phrases
   - "urgent referral" / "2-week wait" → `URGENT_REFERRAL`
   - "urgent investigation" → `URGENT_INVESTIGATION`
   - etc.

2. **Cancer Type**: Keyword detection for cancer types
   - lung, breast, colorectal, oesophageal, etc.

3. **Confidence Level**: Phrase matching
   - "high confidence" → High
   - "low confidence" → Low
   - default → Medium

---

## Safety Considerations

### Conservative Bias
The prompt explicitly instructs: "err on the side of caution for patient safety"

This ensures:
- Borderline cases lean toward referral
- Ambiguous symptoms prompt further assessment
- The system never dismisses concerning symptoms

### Audit Trail
Every assessment includes:
- Complete patient data used
- All guideline excerpts consulted
- Explicit reasoning chain
- Confidence assessment

---

## Performance Optimizations

1. **Temperature**: Default (for balanced creativity vs consistency)
2. **Retry Logic**: Exponential backoff for API resilience
3. **Caching**: Vector store persists embeddings for fast retrieval
4. **Batching**: Multiple symptom queries run efficiently

---

## Future Improvements

1. **Few-shot examples**: Add exemplar assessments for edge cases
2. **Chain-of-thought**: Explicit reasoning steps before conclusion
3. **Multi-turn refinement**: Allow follow-up questions for ambiguity
4. **Structured output**: Use JSON mode for more reliable parsing

