/**
 * MediGuard — Main Application
 * SPA router, view management, toast notifications, and global state.
 */

// ============================================================
// Global State
// ============================================================
const state = {
  currentView: 'chat',
  patientId: 'default',
  interactionCount: 0,
};

// ============================================================
// Toast Notifications
// ============================================================
function showToast(title, message, type = 'info') {
  const container = document.getElementById('toast-container');
  const icons = { success: '✅', warning: '⚠️', error: '❌', info: 'ℹ️' };
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `
    <span class="toast-icon">${icons[type]}</span>
    <div class="toast-content">
      <div class="toast-title">${title}</div>
      <div class="toast-message">${message}</div>
    </div>
  `;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(100px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

// ============================================================
// Router
// ============================================================
function navigateTo(view) {
  state.currentView = view;

  // Update nav active state
  document.querySelectorAll('.nav-item').forEach(item => {
    item.classList.toggle('active', item.dataset.view === view);
  });

  // Hide all views, show target
  document.querySelectorAll('.page-view').forEach(v => v.classList.add('hidden'));
  const target = document.getElementById(`view-${view}`);
  if (target) {
    target.classList.remove('hidden');
    target.style.animation = 'none';
    target.offsetHeight; // Trigger reflow
    target.style.animation = 'pageEnter 0.4s ease forwards';
  }

  // Load view data
  switch(view) {
    case 'dashboard': loadDashboard(); break;
    case 'schedule': loadSchedule(); break;
    case 'interactions': loadInteractions(); break;
    case 'scanner': break; // Static view
  }
}

// ============================================================
// Dashboard
// ============================================================
async function loadDashboard() {
  try {
    const [medsData, scheduleData, adherenceData, interactionsData] = await Promise.all([
      api.getMedications(state.patientId),
      api.getSchedule(state.patientId),
      api.getAdherence(state.patientId, 7),
      api.checkInteractions(state.patientId),
    ]);

    // Update stat cards
    document.getElementById('stat-medications').textContent = medsData.count || 0;
    document.getElementById('stat-today-doses').textContent = scheduleData.total_doses || 0;
    document.getElementById('stat-taken').textContent = scheduleData.taken_doses || 0;

    const critCount = (interactionsData.critical_interactions || []).length;
    const modCount = (interactionsData.moderate_interactions || []).length;
    document.getElementById('stat-alerts').textContent = critCount + modCount;
    state.interactionCount = critCount + modCount;
    updateInteractionBadge();

    // Render medication list
    renderMedicationList(medsData.medications || []);

    // Render today's schedule preview
    renderSchedulePreview(scheduleData);

    // Render adherence ring
    renderAdherenceRing(adherenceData.overall_adherence || 0);

    // Render interaction alerts
    renderInteractionAlerts(interactionsData);

  } catch (err) {
    console.error('Dashboard load error:', err);
  }
}

function renderMedicationList(medications) {
  const container = document.getElementById('med-list');
  if (!container) return;

  if (medications.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="padding: var(--space-xl);">
        <div class="empty-state-icon">💊</div>
        <div class="empty-state-title">No medications yet</div>
        <div class="empty-state-text">Chat with MediGuard or use the scanner to add medications.</div>
      </div>
    `;
    return;
  }

  container.innerHTML = medications.map(med => `
    <div class="med-list-item">
      <div class="med-icon-circle">💊</div>
      <div class="med-info">
        <div class="med-name">${escapeHtml(med.drug_name)}</div>
        <div class="med-detail">${escapeHtml(med.dosage)} · ${escapeHtml(med.frequency)}</div>
      </div>
      <div class="med-actions">
        <button class="btn btn-ghost btn-icon" onclick="removeMed('${med.id}')" title="Remove">🗑️</button>
      </div>
    </div>
  `).join('');
}

function renderSchedulePreview(data) {
  const container = document.getElementById('schedule-preview');
  if (!container) return;

  const schedule = data.schedule || [];
  if (schedule.length === 0) {
    container.innerHTML = '<div class="text-sm text-muted text-center" style="padding: var(--space-xl);">No medications scheduled</div>';
    return;
  }

  container.innerHTML = schedule.slice(0, 5).map(item => `
    <div class="schedule-item">
      <span class="schedule-time">${item.time}</span>
      <div>
        <div class="schedule-drug-name">${escapeHtml(item.drug_name)}</div>
        <div class="schedule-dosage">${escapeHtml(item.dosage)}</div>
      </div>
      <div class="schedule-status">
        ${item.status === 'taken' 
          ? '<span class="status-taken">✅ Taken</span>'
          : item.status === 'missed'
          ? '<span class="status-missed">❌ Missed</span>'
          : `<button class="take-btn" onclick="takeDose('${item.medication_id}', '${item.time}')">Take Now</button>`
        }
      </div>
    </div>
  `).join('');
}

function renderAdherenceRing(percentage) {
  const canvas = document.getElementById('adherence-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const size = 160;
  canvas.width = size * 2;
  canvas.height = size * 2;
  ctx.scale(2, 2); // HiDPI

  const cx = size / 2, cy = size / 2, radius = 60, lineWidth = 10;

  // Background ring
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, Math.PI * 2);
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.1)';
  ctx.lineWidth = lineWidth;
  ctx.stroke();

  // Progress ring
  const startAngle = -Math.PI / 2;
  const endAngle = startAngle + (Math.PI * 2 * percentage / 100);
  const color = percentage >= 90 ? '#10B981' : percentage >= 75 ? '#F59E0B' : '#EF4444';

  ctx.beginPath();
  ctx.arc(cx, cy, radius, startAngle, endAngle);
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.lineCap = 'round';
  ctx.stroke();

  // Update text
  const valueEl = document.getElementById('adherence-value');
  if (valueEl) {
    valueEl.textContent = `${Math.round(percentage)}%`;
    valueEl.style.color = color;
  }
}

function renderInteractionAlerts(data) {
  const container = document.getElementById('interaction-alerts');
  if (!container) return;

  const all = [
    ...(data.critical_interactions || []).map(i => ({...i, level: 'critical'})),
    ...(data.moderate_interactions || []).map(i => ({...i, level: 'moderate'})),
  ];

  if (all.length === 0) {
    container.innerHTML = `
      <div class="text-center" style="padding: var(--space-xl); color: var(--color-safe);">
        <div style="font-size: 2rem; margin-bottom: var(--space-sm);">✅</div>
        <div class="font-semibold">No interactions detected</div>
        <div class="text-xs text-muted">Your medications appear safe together</div>
      </div>
    `;
    return;
  }

  container.innerHTML = all.slice(0, 3).map(i => `
    <div class="interaction-card ${i.level || i.severity}">
      <div class="interaction-drugs">
        <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_a?.name || i.drug_a)}</span>
        <span class="interaction-x">✕</span>
        <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_b?.name || i.drug_b)}</span>
        <span class="badge badge-${i.level || i.severity}" style="margin-left: auto;">
          ${i.level === 'critical' ? '🔴' : '🟡'} ${(i.level || i.severity).toUpperCase()}
        </span>
      </div>
      <div class="interaction-effect">${escapeHtml(i.effect)}</div>
    </div>
  `).join('');
}

// ============================================================
// Schedule View
// ============================================================
async function loadSchedule() {
  try {
    const data = await api.getSchedule(state.patientId);
    const container = document.getElementById('schedule-full');
    if (!container) return;

    const periods = data.by_period || {};
    const periodConfig = {
      morning: { icon: '🌅', label: 'Morning' },
      afternoon: { icon: '☀️', label: 'Afternoon' },
      evening: { icon: '🌆', label: 'Evening' },
      night: { icon: '🌙', label: 'Night' },
    };

    let html = '';
    for (const [period, config] of Object.entries(periodConfig)) {
      const items = periods[period] || [];
      if (items.length === 0) continue;

      html += `
        <div class="schedule-period">
          <div class="period-header">
            <span class="period-icon">${config.icon}</span>
            <span class="period-label">${config.label}</span>
          </div>
          ${items.map(item => `
            <div class="schedule-item">
              <span class="schedule-time">${item.time}</span>
              <div>
                <div class="schedule-drug-name">${escapeHtml(item.drug_name)}</div>
                <div class="schedule-dosage">${escapeHtml(item.dosage)}${item.instructions ? ' · ' + escapeHtml(item.instructions) : ''}</div>
              </div>
              <div class="schedule-status">
                ${item.status === 'taken' 
                  ? '<span class="status-taken">✅ Taken</span>'
                  : item.status === 'missed'
                  ? '<span class="status-missed">❌ Missed</span>'
                  : `<button class="take-btn" onclick="takeDose('${item.medication_id}', '${item.time}')">Mark Taken</button>`
                }
              </div>
            </div>
          `).join('')}
        </div>
      `;
    }

    container.innerHTML = html || '<div class="empty-state"><div class="empty-state-icon">📅</div><div class="empty-state-title">No schedule yet</div><div class="empty-state-text">Add medications to see your daily schedule.</div></div>';

    // Update completion
    const compEl = document.getElementById('schedule-completion');
    if (compEl) compEl.textContent = `${data.taken_doses || 0}/${data.total_doses || 0} doses taken`;

  } catch (err) {
    console.error('Schedule load error:', err);
  }
}

async function takeDose(medicationId, timeSlot) {
  try {
    await api.markDoseTaken(medicationId, state.patientId, timeSlot);
    showToast('Dose Recorded', 'Great job taking your medication!', 'success');
    // Refresh current view
    if (state.currentView === 'schedule') loadSchedule();
    if (state.currentView === 'dashboard') loadDashboard();
  } catch (err) {
    showToast('Error', 'Failed to record dose', 'error');
  }
}

async function removeMed(medicationId) {
  try {
    await api.removeMedication(medicationId, state.patientId);
    showToast('Removed', 'Medication removed from schedule', 'info');
    loadDashboard();
  } catch (err) {
    showToast('Error', 'Failed to remove medication', 'error');
  }
}

// ============================================================
// Interactions View
// ============================================================
async function loadInteractions() {
  try {
    const data = await api.checkInteractions(state.patientId);
    const container = document.getElementById('interactions-results');
    if (!container) return;

    const all = [
      ...(data.critical_interactions || []).map(i => ({...i, level: 'critical'})),
      ...(data.moderate_interactions || []).map(i => ({...i, level: 'moderate'})),
      ...(data.mild_interactions || []).map(i => ({...i, level: 'mild'})),
    ];

    if (all.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-state-icon">🛡️</div>
          <div class="empty-state-title">All Clear!</div>
          <div class="empty-state-text">${data.message || 'No interactions detected. Your medications appear safe together.'}</div>
        </div>
      `;
      return;
    }

    container.innerHTML = `
      <div class="interaction-grid stagger-enter">
        ${all.map(i => `
          <div class="interaction-card ${i.level} ${i.level === 'critical' ? 'alert-pulse' : ''}">
            <div class="interaction-drugs">
              <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_a?.name || '')}</span>
              <span class="interaction-x">✕</span>
              <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_b?.name || '')}</span>
            </div>
            <span class="badge badge-${i.level}">${i.level === 'critical' ? '🔴' : i.level === 'moderate' ? '🟡' : '🟢'} ${i.level.toUpperCase()}</span>
            <div class="interaction-effect" style="margin-top: var(--space-md);">${escapeHtml(i.effect)}</div>
            ${i.mechanism ? `<div class="interaction-management"><strong>Mechanism:</strong> ${escapeHtml(i.mechanism)}</div>` : ''}
            ${i.management ? `<div class="interaction-management" style="margin-top: var(--space-xs);"><strong>Action:</strong> ${escapeHtml(i.management)}</div>` : ''}
          </div>
        `).join('')}
      </div>
    `;
  } catch (err) {
    console.error('Interactions error:', err);
  }
}

async function checkTwoDrugs() {
  const drugA = document.getElementById('check-drug-a').value.trim();
  const drugB = document.getElementById('check-drug-b').value.trim();
  if (!drugA || !drugB) {
    showToast('Missing input', 'Enter both drug names', 'warning');
    return;
  }

  const btn = document.getElementById('check-btn');
  btn.disabled = true;
  btn.textContent = 'Checking...';

  try {
    const result = await api.checkTwoDrugs(drugA, drugB);
    const container = document.getElementById('check-result');

    if (result.found) {
      const i = result.interaction;
      container.innerHTML = `
        <div class="interaction-card ${i.severity} scale-pop">
          <div class="interaction-drugs">
            <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_a?.name || drugA)}</span>
            <span class="interaction-x">✕</span>
            <span class="drug-pill"><span class="pill-icon">💊</span>${escapeHtml(i.drug_b?.name || drugB)}</span>
          </div>
          <span class="badge badge-${i.severity}">${i.severity === 'critical' ? '🔴' : i.severity === 'moderate' ? '🟡' : '🟢'} ${i.severity.toUpperCase()}</span>
          <div class="interaction-effect" style="margin-top: var(--space-md);">${escapeHtml(i.effect)}</div>
          <div class="interaction-management"><strong>Mechanism:</strong> ${escapeHtml(i.mechanism)}</div>
          <div class="interaction-management" style="margin-top: var(--space-xs);"><strong>Action:</strong> ${escapeHtml(i.management)}</div>
        </div>
      `;
    } else {
      container.innerHTML = `
        <div class="glass-card scale-pop text-center" style="color: var(--color-safe);">
          <div style="font-size: 2.5rem; margin-bottom: var(--space-md);">✅</div>
          <div class="font-semibold" style="font-size: var(--font-size-lg);">No Interaction Found</div>
          <div class="text-sm text-muted" style="margin-top: var(--space-sm);">${escapeHtml(result.message)}</div>
        </div>
      `;
    }
  } catch (err) {
    showToast('Error', 'Failed to check interaction', 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '🔍 Check Interaction';
  }
}

// ============================================================
// Chat
// ============================================================
let chatHistory = [];

async function sendMessage() {
  const input = document.getElementById('chat-input');
  const message = input.value.trim();
  if (!message) return;

  input.value = '';
  addChatBubble(message, 'user');
  showTypingIndicator();

  try {
    const result = await api.chat(message);
    hideTypingIndicator();
    addChatBubble(result.response, 'agent');
  } catch (err) {
    hideTypingIndicator();
    addChatBubble('Sorry, I encountered an error. Please try again.', 'agent');
    showToast('Error', err.message, 'error');
  }
}

function addChatBubble(text, sender) {
  const container = document.getElementById('chat-messages');
  const bubble = document.createElement('div');
  bubble.className = `chat-bubble chat-bubble-${sender}`;
  
  // Simple markdown-like formatting
  let formatted = escapeHtml(text)
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/`(.*?)`/g, '<code style="background:rgba(59,130,246,0.1);padding:2px 6px;border-radius:4px;font-size:0.85em;">$1</code>')
    .replace(/\n/g, '<br>');
  
  // Convert bullet points
  formatted = formatted.replace(/^[-•]\s+(.+)/gm, '<div style="display:flex;gap:8px;margin:4px 0;"><span>•</span><span>$1</span></div>');

  bubble.innerHTML = formatted;
  container.appendChild(bubble);
  container.scrollTop = container.scrollHeight;
  chatHistory.push({ sender, text });
}

function showTypingIndicator() {
  const container = document.getElementById('chat-messages');
  const typing = document.createElement('div');
  typing.className = 'chat-typing';
  typing.id = 'typing-indicator';
  typing.innerHTML = '<div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div>';
  container.appendChild(typing);
  container.scrollTop = container.scrollHeight;
}

function hideTypingIndicator() {
  const el = document.getElementById('typing-indicator');
  if (el) el.remove();
}

function sendQuickAction(text) {
  document.getElementById('chat-input').value = text;
  sendMessage();
}

// ============================================================
// Prescription Scanner
// ============================================================
function setupScanner() {
  const zone = document.getElementById('upload-zone');
  const fileInput = document.getElementById('file-input');
  if (!zone || !fileInput) return;

  zone.addEventListener('click', () => fileInput.click());
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('dragover'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('dragover');
    if (e.dataTransfer.files.length) handleFile(e.dataTransfer.files[0]);
  });
  fileInput.addEventListener('change', e => {
    if (e.target.files.length) handleFile(e.target.files[0]);
  });
}

async function handleFile(file) {
  if (!file.type.startsWith('image/')) {
    showToast('Invalid File', 'Please upload an image file (JPEG, PNG, WebP)', 'error');
    return;
  }

  // Show preview
  const preview = document.getElementById('upload-preview');
  const reader = new FileReader();
  reader.onload = e => {
    preview.innerHTML = `<img src="${e.target.result}" alt="Prescription">`;
    preview.classList.remove('hidden');
  };
  reader.readAsDataURL(file);

  // Show loading state
  const results = document.getElementById('scan-results');
  results.innerHTML = '<div class="text-center" style="padding: var(--space-xl);"><div class="spin" style="font-size: 2rem;">⚡</div><div class="mt-md text-secondary">Analyzing prescription with AI...</div></div>';
  results.classList.remove('hidden');

  try {
    const data = await api.uploadPrescription(file);

    if (data.success && data.medications_found > 0) {
      const meds = data.data.medications;
      results.innerHTML = `
        <div class="glass-card scale-pop">
          <div class="card-header">
            <h3 class="card-title"><span>📋</span> Extracted Medications (${meds.length})</h3>
            <span class="badge badge-info">${data.data.confidence || 'medium'} confidence</span>
          </div>
          ${meds.map((med, i) => `
            <div class="med-list-item" style="margin-bottom: var(--space-sm);">
              <div class="med-icon-circle">💊</div>
              <div class="med-info">
                <div class="med-name">${escapeHtml(med.drug_name || 'Unknown')}</div>
                <div class="med-detail">${escapeHtml(med.dosage || '')} · ${escapeHtml(med.frequency || '')}</div>
                ${med.instructions ? `<div class="med-detail">${escapeHtml(med.instructions)}</div>` : ''}
              </div>
              <button class="btn btn-primary btn-sm" onclick="addScannedMed(${i})">
                Add to Schedule
              </button>
            </div>
          `).join('')}
          ${data.data.prescriber ? `<div class="text-xs text-muted mt-md">Prescriber: ${escapeHtml(data.data.prescriber)}</div>` : ''}
        </div>
      `;
      window._scannedMeds = meds;
      showToast('Scan Complete', `Found ${meds.length} medication(s)`, 'success');
    } else {
      results.innerHTML = `
        <div class="glass-card text-center">
          <div style="font-size: 2rem; margin-bottom: var(--space-md);">🔍</div>
          <div class="font-semibold">No Medications Found</div>
          <div class="text-sm text-muted mt-sm">Try uploading a clearer image of the prescription.</div>
        </div>
      `;
    }
  } catch (err) {
    results.innerHTML = `<div class="glass-card text-center" style="color: var(--color-danger);">
      <div style="font-size: 2rem; margin-bottom: var(--space-md);">❌</div>
      <div class="font-semibold">Scan Failed</div>
      <div class="text-sm mt-sm">${escapeHtml(err.message)}</div>
    </div>`;
    showToast('Scan Error', err.message, 'error');
  }
}

async function addScannedMed(index) {
  const med = window._scannedMeds?.[index];
  if (!med) return;

  try {
    await api.addMedication({
      drug_name: med.drug_name || 'Unknown',
      dosage: med.dosage || 'As prescribed',
      frequency: med.frequency || 'As directed',
      time_slots: ['09:00'], // Default; user can modify
      instructions: med.instructions || '',
      patient_id: state.patientId,
    });
    showToast('Added!', `${med.drug_name} added to your schedule`, 'success');
  } catch (err) {
    showToast('Error', err.message, 'error');
  }
}

// ============================================================
// Add Medication Modal
// ============================================================
function showAddMedModal() {
  document.getElementById('add-med-modal').classList.remove('hidden');
}

function hideAddMedModal() {
  document.getElementById('add-med-modal').classList.add('hidden');
}

async function submitAddMed(e) {
  e.preventDefault();
  const form = e.target;
  const data = {
    drug_name: form.drug_name.value.trim(),
    dosage: form.dosage.value.trim(),
    frequency: form.frequency.value,
    time_slots: form.time_slots.value.split(',').map(t => t.trim()).filter(Boolean),
    instructions: form.instructions.value.trim(),
    patient_id: state.patientId,
  };

  if (!data.drug_name || !data.dosage) {
    showToast('Missing Info', 'Drug name and dosage are required', 'warning');
    return;
  }

  try {
    const result = await api.addMedication(data);
    hideAddMedModal();
    form.reset();
    showToast('Added!', `${data.drug_name} added to your schedule`, 'success');

    if (result.interaction_warnings?.length > 0) {
      const critical = result.interaction_warnings.filter(w => w.severity === 'critical');
      if (critical.length > 0) {
        showToast('⚠️ Critical Interaction!', 
          `${data.drug_name} has dangerous interactions with other medications. Check the Interactions tab.`, 
          'error');
      } else {
        showToast('Interaction Found', 
          `${data.drug_name} has interactions with other medications. Review recommended.`, 
          'warning');
      }
    }

    loadDashboard();
  } catch (err) {
    showToast('Error', err.message, 'error');
  }
}

// ============================================================
// Utilities
// ============================================================
function escapeHtml(text) {
  if (!text) return '';
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

function updateInteractionBadge() {
  const badge = document.getElementById('nav-interaction-badge');
  if (badge) {
    if (state.interactionCount > 0) {
      badge.textContent = state.interactionCount;
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  }
}

// ============================================================
// Initialization
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
  // Setup navigation
  document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => navigateTo(item.dataset.view));
  });

  // Chat input
  const chatInput = document.getElementById('chat-input');
  if (chatInput) {
    chatInput.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    });
  }

  // Setup scanner
  setupScanner();

  // Add med form
  const addMedForm = document.getElementById('add-med-form');
  if (addMedForm) {
    addMedForm.addEventListener('submit', submitAddMed);
  }

  // Start on chat view
  navigateTo('chat');

  // Check backend health
  api.health().then(() => {
    console.log('MediGuard backend connected');
  }).catch(() => {
    showToast('Connection Error', 'Cannot connect to MediGuard server. Make sure the backend is running.', 'error');
  });
});
