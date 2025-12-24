/**
 * NG12 Cancer Risk Assessor - Frontend Application
 */

// API Base URL
const API_BASE = '';

// State
let patients = [];
let selectedPatientId = null;
let sessionId = generateSessionId();
let isLoading = false;

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    loadPatients();
    checkStatus();
    document.getElementById('sessionId').textContent = sessionId.slice(0, 8);
    
    // Auto-resize chat input
    const chatInput = document.getElementById('chatInput');
    chatInput.addEventListener('input', autoResize);
});

// Generate unique session ID
function generateSessionId() {
    return 'session_' + Math.random().toString(36).substr(2, 9) + '_' + Date.now().toString(36);
}

// Auto-resize textarea
function autoResize() {
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 120) + 'px';
}

// Tab Navigation
function initTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.dataset.tab;
            switchTab(tabId);
        });
    });
}

function switchTab(tabId) {
    // Update buttons
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tabId);
    });
    
    // Update content
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.toggle('active', content.id === tabId + 'Tab');
    });
}

// Status Check
async function checkStatus() {
    const indicator = document.getElementById('statusIndicator');
    const dot = indicator.querySelector('.status-dot');
    const text = indicator.querySelector('.status-text');
    
    try {
        const response = await fetch(`${API_BASE}/status`);
        const data = await response.json();
        
        dot.classList.add('online');
        dot.classList.remove('error');
        text.textContent = `${data.vector_store.chunks} chunks indexed`;
    } catch (error) {
        dot.classList.add('error');
        dot.classList.remove('online');
        text.textContent = 'Offline';
    }
}

// Load Patients
async function loadPatients() {
    const patientList = document.getElementById('patientList');
    patientList.innerHTML = '<div class="loading-spinner"><div class="spinner"></div></div>';
    
    try {
        const response = await fetch(`${API_BASE}/patients`);
        const data = await response.json();
        patients = data.patients;
        renderPatients();
    } catch (error) {
        patientList.innerHTML = `<div class="loading-spinner">Error loading patients</div>`;
        console.error('Error loading patients:', error);
    }
}

function renderPatients() {
    const patientList = document.getElementById('patientList');
    
    if (patients.length === 0) {
        patientList.innerHTML = '<div class="loading-spinner">No patients found</div>';
        return;
    }
    
    patientList.innerHTML = patients.map(patient => `
        <div class="patient-card ${patient.patient_id === selectedPatientId ? 'selected' : ''}" 
             onclick="selectPatient('${patient.patient_id}')">
            <div class="patient-id">${patient.patient_id}</div>
            <div class="patient-name">${patient.name}</div>
            <div class="patient-meta">
                <span>${patient.age} years</span>
                <span>•</span>
                <span>${patient.gender}</span>
                <span>•</span>
                <span>${patient.smoking_history}</span>
            </div>
            <div class="patient-symptoms">
                ${patient.symptoms.map(s => `<span class="symptom-tag">${s}</span>`).join('')}
            </div>
        </div>
    `).join('');
}

// Select Patient and Run Assessment
async function selectPatient(patientId) {
    if (isLoading) return;
    
    selectedPatientId = patientId;
    renderPatients();
    await runAssessment(patientId);
}

async function runAssessment(patientId) {
    const resultsContent = document.getElementById('resultsContent');
    isLoading = true;
    
    resultsContent.innerHTML = `
        <div class="empty-state">
            <div class="spinner"></div>
            <h3>Analyzing Patient...</h3>
            <p>Consulting NG12 guidelines and generating risk assessment...</p>
        </div>
    `;
    
    try {
        const response = await fetch(`${API_BASE}/assess`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ patient_id: patientId })
        });
        
        const data = await response.json();
        
        if (data.success && data.assessment) {
            renderAssessment(data.assessment);
        } else {
            resultsContent.innerHTML = `
                <div class="empty-state">
                    <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                        <circle cx="12" cy="12" r="10"/>
                        <path d="M12 8v4M12 16h.01"/>
                    </svg>
                    <h3>Assessment Failed</h3>
                    <p>${data.error || 'An error occurred during assessment'}</p>
                </div>
            `;
        }
    } catch (error) {
        resultsContent.innerHTML = `
            <div class="empty-state">
                <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <circle cx="12" cy="12" r="10"/>
                    <path d="M12 8v4M12 16h.01"/>
                </svg>
                <h3>Connection Error</h3>
                <p>Could not connect to the assessment service. Please try again.</p>
            </div>
        `;
        console.error('Assessment error:', error);
    } finally {
        isLoading = false;
    }
}

function renderAssessment(assessment) {
    const resultsContent = document.getElementById('resultsContent');
    
    // Determine badge class based on referral type
    let badgeClass = 'none';
    if (assessment.referral_recommendation.includes('Urgent Referral')) {
        badgeClass = 'urgent';
    } else if (assessment.referral_recommendation.includes('Urgent Investigation')) {
        badgeClass = 'investigation';
    } else if (assessment.referral_recommendation.includes('Routine')) {
        badgeClass = 'routine';
    }
    
    resultsContent.innerHTML = `
        <div class="assessment-result">
            <div class="assessment-header">
                <div class="patient-info">
                    <h3>${assessment.patient_name}</h3>
                    <p>${assessment.age} years • ${assessment.symptoms.join(', ')} • ${assessment.symptom_duration_days} days</p>
                </div>
                <div class="referral-badge ${badgeClass}">
                    ${assessment.referral_recommendation}
                </div>
            </div>
            
            ${assessment.cancer_type_suspected ? `
                <div class="assessment-section">
                    <h4>
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
                            <path d="M12 9v4M12 17h.01"/>
                        </svg>
                        Suspected Cancer Type
                    </h4>
                    <div class="reasoning-text">${assessment.cancer_type_suspected}</div>
                </div>
            ` : ''}
            
            <div class="assessment-section">
                <h4>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
                        <path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/>
                    </svg>
                    Clinical Reasoning
                </h4>
                <div class="reasoning-text">${formatReasoning(assessment.reasoning)}</div>
            </div>
            
            <div class="assessment-section">
                <h4>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M4 19.5A2.5 2.5 0 016.5 17H20"/>
                        <path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z"/>
                    </svg>
                    Guideline Citations (${assessment.citations.length})
                </h4>
                <div class="citations-list">
                    ${assessment.citations.map(c => `
                        <div class="citation-card">
                            <div class="citation-header">
                                <span class="citation-source">${c.chunk_id}</span>
                                <span class="citation-page">Page ${c.page}</span>
                            </div>
                            <p class="citation-excerpt">${c.excerpt}</p>
                        </div>
                    `).join('')}
                </div>
            </div>
            
            <div class="assessment-section">
                <h4>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/>
                        <path d="M22 4L12 14.01l-3-3"/>
                    </svg>
                    Confidence Level: ${assessment.confidence_level}
                </h4>
            </div>
        </div>
    `;
}

function formatReasoning(text) {
    // Convert markdown-style formatting to HTML
    return text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>');
}

// Chat Functions
function handleChatKeydown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendChatMessage();
    }
}

async function sendChatMessage() {
    const input = document.getElementById('chatInput');
    const message = input.value.trim();
    
    if (!message || isLoading) return;
    
    isLoading = true;
    input.value = '';
    input.style.height = 'auto';
    
    const chatMessages = document.getElementById('chatMessages');
    
    // Remove welcome message if present
    const welcome = chatMessages.querySelector('.chat-welcome');
    if (welcome) {
        welcome.remove();
    }
    
    // Add user message
    addChatMessage('user', message);
    
    // Add loading indicator
    const loadingId = 'loading_' + Date.now();
    chatMessages.innerHTML += `
        <div class="chat-message assistant" id="${loadingId}">
            <div class="message-avatar">AI</div>
            <div class="message-content">
                <div class="message-bubble">
                    <div class="spinner" style="width: 20px; height: 20px; border-width: 2px;"></div>
                </div>
            </div>
        </div>
    `;
    scrollToBottom();
    
    try {
        const response = await fetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: sessionId,
                message: message,
                top_k: 5
            })
        });
        
        const data = await response.json();
        
        // Remove loading indicator
        document.getElementById(loadingId)?.remove();
        
        // Add assistant response
        addChatMessage('assistant', data.answer, data.citations);
        
    } catch (error) {
        document.getElementById(loadingId)?.remove();
        addChatMessage('assistant', 'Sorry, I encountered an error processing your request. Please try again.');
        console.error('Chat error:', error);
    } finally {
        isLoading = false;
    }
}

function addChatMessage(role, content, citations = []) {
    const chatMessages = document.getElementById('chatMessages');
    
    const avatar = role === 'user' ? 'U' : 'AI';
    
    let citationsHtml = '';
    if (citations && citations.length > 0) {
        citationsHtml = `
            <div class="message-citations">
                <h5>Sources</h5>
                ${citations.slice(0, 3).map(c => `
                    <div class="mini-citation">
                        <div class="mini-citation-source">[NG12 p.${c.page}] ${c.chunk_id}</div>
                        <div class="mini-citation-text">${truncate(c.excerpt, 150)}</div>
                    </div>
                `).join('')}
            </div>
        `;
    }
    
    chatMessages.innerHTML += `
        <div class="chat-message ${role}">
            <div class="message-avatar">${avatar}</div>
            <div class="message-content">
                <div class="message-bubble">${formatMessage(content)}</div>
                ${citationsHtml}
            </div>
        </div>
    `;
    
    scrollToBottom();
}

function formatMessage(text) {
    return text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\[NG12 p\.(\d+)\]/g, '<code>[NG12 p.$1]</code>')
        .replace(/\n/g, '<br>');
}

function truncate(text, maxLength) {
    if (text.length <= maxLength) return text;
    return text.substr(0, maxLength) + '...';
}

function scrollToBottom() {
    const chatMessages = document.getElementById('chatMessages');
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function askQuestion(question) {
    document.getElementById('chatInput').value = question;
    sendChatMessage();
}

async function clearChat() {
    try {
        await fetch(`${API_BASE}/chat/${sessionId}`, { method: 'DELETE' });
    } catch (error) {
        console.error('Error clearing session:', error);
    }
    
    // Generate new session
    sessionId = generateSessionId();
    document.getElementById('sessionId').textContent = sessionId.slice(0, 8);
    
    // Reset chat UI
    document.getElementById('chatMessages').innerHTML = `
        <div class="chat-welcome">
            <div class="welcome-icon">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <circle cx="12" cy="12" r="10"/>
                    <path d="M12 16v-4M12 8h.01"/>
                </svg>
            </div>
            <h3>NG12 Guidelines Assistant</h3>
            <p>Ask questions about cancer referral criteria, symptoms, and clinical pathways based on the NICE NG12 guidelines.</p>
            <div class="suggested-questions">
                <button class="suggested-btn" onclick="askQuestion('What symptoms trigger an urgent referral for lung cancer?')">
                    Lung cancer referral symptoms
                </button>
                <button class="suggested-btn" onclick="askQuestion('What does NG12 say about visible haematuria?')">
                    Visible haematuria criteria
                </button>
                <button class="suggested-btn" onclick="askQuestion('Does persistent hoarseness require urgent referral?')">
                    Persistent hoarseness guidelines
                </button>
            </div>
        </div>
    `;
}

