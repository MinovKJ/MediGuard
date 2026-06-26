/**
 * MediGuard — API Client
 * Handles all communication with the FastAPI backend.
 */

const API_BASE = window.location.origin + '/api';

const api = {
  /**
   * Send a chat message to the MediGuard agent.
   */
  async chat(message, sessionId = 'default') {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, session_id: sessionId }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || 'Chat failed');
    return res.json();
  },

  /**
   * Upload a prescription image for parsing.
   */
  async uploadPrescription(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE}/upload`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) throw new Error((await res.json()).detail || 'Upload failed');
    return res.json();
  },

  /**
   * Add a medication to the schedule.
   */
  async addMedication(data) {
    const res = await fetch(`${API_BASE}/medications`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error((await res.json()).detail || 'Failed to add');
    return res.json();
  },

  /**
   * Get all medications for a patient.
   */
  async getMedications(patientId = 'default') {
    const res = await fetch(`${API_BASE}/medications?patient_id=${patientId}`);
    if (!res.ok) throw new Error('Failed to get medications');
    return res.json();
  },

  /**
   * Remove a medication.
   */
  async removeMedication(medicationId, patientId = 'default') {
    const res = await fetch(
      `${API_BASE}/medications/${medicationId}?patient_id=${patientId}`,
      { method: 'DELETE' }
    );
    if (!res.ok) throw new Error('Failed to remove');
    return res.json();
  },

  /**
   * Get daily schedule.
   */
  async getSchedule(patientId = 'default', date = null) {
    let url = `${API_BASE}/schedule?patient_id=${patientId}`;
    if (date) url += `&date=${date}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to get schedule');
    return res.json();
  },

  /**
   * Mark a dose as taken.
   */
  async markDoseTaken(medicationId, patientId = 'default', timeSlot = '', notes = '') {
    const res = await fetch(`${API_BASE}/dose/taken`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        medication_id: medicationId,
        patient_id: patientId,
        time_slot: timeSlot,
        notes,
      }),
    });
    if (!res.ok) throw new Error('Failed to record dose');
    return res.json();
  },

  /**
   * Check all interactions for patient's medications.
   */
  async checkInteractions(patientId = 'default') {
    const res = await fetch(`${API_BASE}/interactions?patient_id=${patientId}`);
    if (!res.ok) throw new Error('Failed to check interactions');
    return res.json();
  },

  /**
   * Check interaction between two drugs.
   */
  async checkTwoDrugs(drugA, drugB) {
    const res = await fetch(`${API_BASE}/interactions/check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ drug_a: drugA, drug_b: drugB }),
    });
    if (!res.ok) throw new Error('Failed to check');
    return res.json();
  },

  /**
   * Get adherence report.
   */
  async getAdherence(patientId = 'default', days = 7) {
    const res = await fetch(
      `${API_BASE}/adherence?patient_id=${patientId}&days=${days}`
    );
    if (!res.ok) throw new Error('Failed to get adherence');
    return res.json();
  },

  /**
   * Search drugs.
   */
  async searchDrugs(query) {
    const res = await fetch(`${API_BASE}/drugs/search?q=${encodeURIComponent(query)}`);
    if (!res.ok) throw new Error('Search failed');
    return res.json();
  },

  /**
   * Get drug info.
   */
  async getDrugInfo(drugName) {
    const res = await fetch(`${API_BASE}/drugs/${encodeURIComponent(drugName)}`);
    if (!res.ok) throw new Error('Drug not found');
    return res.json();
  },

  /**
   * Reset chat session.
   */
  async resetSession(sessionId = 'default') {
    const res = await fetch(
      `${API_BASE}/session/reset?session_id=${sessionId}`,
      { method: 'POST' }
    );
    return res.json();
  },

  /**
   * Health check.
   */
  async health() {
    const res = await fetch(`${API_BASE}/health`);
    return res.json();
  },
};
