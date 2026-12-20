/**
 * API service: all backend communication in one place.
 */

const BASE = '/api/v1';
const API_KEY_STORAGE = 'irca_api_key';

export function getApiKey() {
    if (typeof window === 'undefined') return '';
    return window.localStorage.getItem(API_KEY_STORAGE) || window.IRCA_API_KEY || '';
}

export function setApiKey(key) {
    if (typeof window === 'undefined') return;
    if (key) {
        window.localStorage.setItem(API_KEY_STORAGE, key.trim());
    } else {
        window.localStorage.removeItem(API_KEY_STORAGE);
    }
}

function authHeaders() {
    const key = getApiKey();
    return key ? { 'X-API-Key': key } : {};
}

async function request(method, path, body = null) {
    const opts = {
        method,
        headers: {
            'Content-Type': 'application/json',
            ...authHeaders(),
        },
    };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(`${BASE}${path}`, opts);
    if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || err.error || `HTTP ${res.status}`);
    }
    if (res.status === 204) return null;
    return res.json();
}

/* ── Incidents ─────────────────────── */
export const api = {
    listIncidents: (params = {}) => {
        const qs = new URLSearchParams();
        if (typeof params === 'string') {
            if (params) qs.set('status', params);
        } else {
            if (params.status) qs.set('status', params.status);
            if (params.severity) qs.set('severity', params.severity);
            if (params.search) qs.set('search', params.search);
            if (params.limit != null) qs.set('limit', String(params.limit));
            if (params.offset != null) qs.set('offset', String(params.offset));
        }
        const query = qs.toString();
        return request('GET', `/incidents${query ? `?${query}` : ''}`);
    },

    getIncident: (id) => request('GET', `/incidents/${id}`),

    createIncident: (data) => request('POST', '/incidents', data),

    updateIncident: (id, data) => request('PATCH', `/incidents/${id}`, data),

    deleteIncident: (id) => request('DELETE', `/incidents/${id}`),

    resolveIncident: (id, data) =>
        request('POST', `/incidents/${id}/resolve`, data),

    /* ── Ingestion ─────────────────────── */
    ingestLogs: (id, data) =>
        request('POST', `/incidents/${id}/logs`, data),

    ingestLogsFile: async (id, file) => {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch(`${BASE}/incidents/${id}/logs/upload`, {
            method: 'POST',
            headers: {
                ...authHeaders(),
            },
            body: formData,
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || err.error || `Upload failed: ${res.status}`);
        }
        return res.json();
    },

    ingestCommits: (id, commits) =>
        request('POST', `/incidents/${id}/commits`, { commits }),

    ingestAlerts: (id, alerts) =>
        request('POST', `/incidents/${id}/alerts`, { alerts }),

    listLogs: (id, params = {}) => {
        const qs = new URLSearchParams();
        if (params.cluster_id) qs.set('cluster_id', params.cluster_id);
        if (params.level) qs.set('level', params.level);
        if (params.limit != null) qs.set('limit', String(params.limit));
        const query = qs.toString();
        return request('GET', `/incidents/${id}/logs${query ? `?${query}` : ''}`);
    },

    listCommits: (id, limit = 100) =>
        request('GET', `/incidents/${id}/commits?limit=${limit}`),

    listAlerts: (id, limit = 100) =>
        request('GET', `/incidents/${id}/alerts?limit=${limit}`),

    getAccuracyMetrics: () =>
        request('GET', '/incidents/metrics/accuracy'),

    /* ── Analysis ──────────────────────── */
    triggerAnalysis: (id) =>
        request('POST', `/incidents/${id}/analyze`),

    getHypotheses: (id) =>
        request('GET', `/incidents/${id}/hypotheses`),

    submitHypothesisFeedback: (incidentId, hypothesisId, data) =>
        request('POST', `/incidents/${incidentId}/hypotheses/${hypothesisId}/feedback`, data),

    getTimeline: (id) =>
        request('GET', `/incidents/${id}/timeline`),

    exportPostmortem: async (id, format = 'markdown') => {
        const res = await fetch(`${BASE}/incidents/${id}/postmortem/export?format=${format}`, {
            method: 'GET',
            headers: { ...authHeaders() },
        });
        if (!res.ok) throw new Error(`Export failed: HTTP ${res.status}`);
        return res.text();
    },

    getTaskStatus: (taskId) =>
        request('GET', `/tasks/${taskId}`),

    /* ── Memory Loop ───────────────────── */
    resolveAndLearn: (id, data = null) =>
        request('POST', `/incidents/${id}/resolve-and-learn`, data),

    /* ── Integrations ─────────────────── */
    getIntegrations: () =>
        request('GET', '/integrations'),

    testIntegration: (provider) =>
        request('POST', `/integrations/test/${provider}`),
};
