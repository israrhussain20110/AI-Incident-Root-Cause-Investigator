import { useState, useEffect, useCallback } from 'react';
import { api, getApiKey } from '../api';
import TimelineView from './TimelineView';
import HypothesisPanel from './HypothesisPanel';
import IngestionPanel from './IngestionPanel';

export default function IncidentDetail({ incidentId, onBack }) {
    const [incident, setIncident] = useState(null);
    const [tab, setTab] = useState('timeline');
    const [loading, setLoading] = useState(true);
    const [analyzing, setAnalyzing] = useState(false);
    const [analysisMsg, setAnalysisMsg] = useState('');
    const [analysisMeta, setAnalysisMeta] = useState(null);
    const [streamLogs, setStreamLogs] = useState([]);
    const [showResolve, setShowResolve] = useState(false);
    const [deleting, setDeleting] = useState(false);

    const load = useCallback(async () => {
        setLoading(true);
        try {
            const data = await api.getIncident(incidentId);
            setIncident(data);
        } catch (e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    }, [incidentId]);

    useEffect(() => { load(); }, [load]);

    const triggerAnalysis = async () => {
        setAnalyzing(true);
        setAnalysisMsg('Queuing analysis...');
        setAnalysisMeta(null);
        setStreamLogs([]);

        let ws = null;
        try {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const apiKey = getApiKey();
            const wsQuery = apiKey ? `?api_key=${encodeURIComponent(apiKey)}` : '';
            ws = new WebSocket(`${protocol}//${window.location.host}/api/v1/incidents/${incidentId}/stream${wsQuery}`);
            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    setStreamLogs(prev => [...prev, data]);
                } catch { /* ignore malformed ws frame */ }
            };

            const res = await api.triggerAnalysis(incidentId);
            setAnalysisMsg('Analysis running...');

            const poll = async () => {
                try {
                    const status = await api.getTaskStatus(res.task_id);
                    if (status.status === 'completed') {
                        if (ws) ws.close();
                        setAnalysisMeta(status.result || null);
                        setAnalysisMsg('Analysis complete!');
                        setAnalyzing(false);
                        setTab('hypotheses');
                        load();
                    } else if (status.status === 'failed') {
                        if (ws) ws.close();
                        setAnalysisMsg(`Analysis failed: ${status.error || 'Unknown error'}`);
                        setAnalyzing(false);
                    } else {
                        setTimeout(poll, 2000);
                    }
                } catch (err) {
                    if (ws) ws.close();
                    setAnalysisMsg(`Analysis status check failed: ${err.message}`);
                    setAnalyzing(false);
                }
            };
            setTimeout(poll, 2000);
        } catch (e) {
            if (ws) ws.close();
            setAnalysisMsg(`Error: ${e.message}`);
            setAnalyzing(false);
        }
    };

    const handleExport = async (format) => {
        try {
            const content = await api.exportPostmortem(incidentId, format);
            const blob = new Blob([content], {
                type: format === 'json' ? 'application/json' : 'text/markdown',
            });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `postmortem-${incidentId.slice(0, 8)}.${format === 'json' ? 'json' : 'md'}`;
            a.click();
            URL.revokeObjectURL(url);
        } catch (err) {
            alert(err.message);
        }
    };

    const handleDelete = async () => {
        if (!window.confirm('Delete this incident and all associated logs, commits, and hypotheses?')) {
            return;
        }
        setDeleting(true);
        try {
            await api.deleteIncident(incidentId);
            if (onBack) onBack();
        } catch (e) {
            alert(e.message);
            setDeleting(false);
        }
    };

    if (loading) {
        return <div className="empty-state"><div className="spinner" style={{ margin: '0 auto' }} /></div>;
    }

    if (!incident) {
        return <div className="empty-state"><h3>Incident not found</h3></div>;
    }

    const hasData = incident.log_count > 0 || incident.commit_count > 0 || incident.alert_count > 0;
    let postmortem = null;
    if (incident.postmortem_summary) {
        try { postmortem = JSON.parse(incident.postmortem_summary); } catch { /* ignore */ }
    }

    return (
        <div>
            {/* Header */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 24, flexWrap: 'wrap', gap: 16 }}>
                <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8 }}>
                        <span className={`badge badge-${incident.severity.toLowerCase()}`}>{incident.severity}</span>
                        <span className={`badge badge-${incident.status}`}>{incident.status}</span>
                    </div>
                    <h1>{incident.title}</h1>
                    {incident.description && (
                        <p style={{ color: 'var(--text-secondary)', marginTop: 8, maxWidth: 600 }}>{incident.description}</p>
                    )}
                    <div style={{ display: 'flex', gap: 20, marginTop: 12, fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                        <span>📄 {incident.log_count} logs</span>
                        <span>📦 {incident.commit_count} commits</span>
                        <span>🔔 {incident.alert_count} alerts</span>
                        <span>🎯 {incident.hypothesis_count || 0} hypotheses</span>
                        <span>🕐 {new Date(incident.created_at).toLocaleString()}</span>
                    </div>
                </div>
                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                    <button
                        className="btn btn-primary"
                        disabled={!hasData || analyzing}
                        onClick={triggerAnalysis}
                    >
                        {analyzing ? (
                            <><div className="spinner" /> {analysisMsg}</>
                        ) : (
                            '🧠 Analyze Root Cause'
                        )}
                    </button>
                    {incident.status !== 'resolved' && (
                        <button
                            className="btn btn-secondary"
                            onClick={() => setShowResolve(true)}
                        >
                            ✅ Resolve & Learn
                        </button>
                    )}
                    <button
                        className="btn btn-secondary"
                        onClick={() => handleExport('markdown')}
                    >
                        ⬇ MD
                    </button>
                    <button
                        className="btn btn-secondary"
                        onClick={() => handleExport('json')}
                    >
                        ⬇ JSON
                    </button>
                    <button
                        className="btn btn-danger"
                        disabled={deleting}
                        onClick={handleDelete}
                    >
                        {deleting ? 'Deleting...' : '🗑 Delete'}
                    </button>
                </div>
            </div>

            {analysisMsg && !analyzing && (
                <div style={{
                    padding: '10px 16px',
                    borderRadius: 'var(--radius-sm)',
                    marginBottom: 16,
                    background: analysisMsg.includes('complete') ? 'var(--success-bg)' : 'var(--p1-bg)',
                    color: analysisMsg.includes('complete') ? 'var(--success)' : 'var(--p1)',
                    fontSize: '0.85rem',
                    display: 'flex',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: 12,
                }}>
                    <span>{analysisMsg}</span>
                    {analysisMeta && (
                        <span style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>
                            {analysisMeta.degraded ? '📐 Rule-based fallback' : '🤖 AI-enhanced'}
                            {analysisMeta.tokens_used > 0 && ` · ${analysisMeta.tokens_used} tokens (~$${analysisMeta.cost_estimate})`}
                        </span>
                    )}
                </div>
            )}

            {postmortem && (
                <div className="card" style={{ marginBottom: 20, borderColor: 'rgba(16, 185, 129, 0.35)' }}>
                    <div className="card-header">
                        <h3>📝 Stored Postmortem (Knowledge Base)</h3>
                        <span className="badge badge-resolved">Learned</span>
                    </div>
                    <div className="card-body" style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', display: 'grid', gap: 8 }}>
                        {postmortem.summary && <div><strong>Summary:</strong> {postmortem.summary}</div>}
                        {postmortem.root_cause && <div><strong>Root Cause:</strong> {postmortem.root_cause}</div>}
                        {postmortem.resolution && <div><strong>Resolution:</strong> {postmortem.resolution}</div>}
                        {postmortem.affected_services?.length > 0 && (
                            <div><strong>Affected Services:</strong> {postmortem.affected_services.join(', ')}</div>
                        )}
                        {postmortem.lessons_learned?.length > 0 && (
                            <div><strong>Lessons Learned:</strong> {postmortem.lessons_learned.join(' · ')}</div>
                        )}
                    </div>
                </div>
            )}

            {analyzing && streamLogs.length > 0 && (
                <div style={{
                    marginBottom: 20,
                    padding: 16,
                    background: '#111827',
                    borderRadius: 8,
                    border: '1px solid #374151',
                    maxHeight: 300,
                    overflowY: 'auto',
                    fontFamily: 'monospace',
                    fontSize: '0.85rem',
                    color: '#D1D5DB'
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                        <div className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
                        <strong style={{ color: '#9CA3AF' }}>Agent is thinking...</strong>
                    </div>
                    {streamLogs.map((log, i) => (
                        <div key={i} style={{ marginBottom: 6, display: 'flex', gap: 8 }}>
                            <span style={{ color: '#6B7280' }}>[{i + 1}]</span>
                            <span style={{
                                color: log.type === 'tool_call' ? '#60A5FA' :
                                    log.type === 'observation' ? '#34D399' : '#A78BFA'
                            }}>
                                {log.type === 'tool_call' && `> Executing Tool: ${log.tool}(${JSON.stringify(log.kwargs)})`}
                                {log.type === 'observation' && `✓ Observation: ${log.result || 'Received'}`}
                                {log.type === 'status' && `💡 ${log.message}`}
                            </span>
                        </div>
                    ))}
                </div>
            )}

            {/* Tabs */}
            <div className="tabs">
                {['timeline', 'hypotheses', 'ingest'].map((t) => (
                    <button
                        key={t}
                        className={`tab ${tab === t ? 'active' : ''}`}
                        onClick={() => setTab(t)}
                    >
                        {t === 'timeline' && '📊 Timeline'}
                        {t === 'hypotheses' && '🎯 Hypotheses'}
                        {t === 'ingest' && '📥 Ingest Data'}
                    </button>
                ))}
            </div>

            {/* Tab Content */}
            {tab === 'timeline' && <TimelineView incidentId={incidentId} />}
            {tab === 'hypotheses' && <HypothesisPanel incidentId={incidentId} />}
            {tab === 'ingest' && <IngestionPanel incidentId={incidentId} onIngested={load} />}

            {showResolve && (
                <ResolveModal
                    incidentId={incidentId}
                    onClose={() => setShowResolve(false)}
                    onResolved={() => { setShowResolve(false); load(); }}
                />
            )}
        </div>
    );
}

function ResolveModal({ incidentId, onClose, onResolved }) {
    const [fixApplied, setFixApplied] = useState('');
    const [services, setServices] = useState('');
    const [submitting, setSubmitting] = useState(false);

    const submit = async (e) => {
        e.preventDefault();
        setSubmitting(true);
        try {
            const affected_services = services
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean);
            await api.resolveAndLearn(incidentId, {
                fix_applied: fixApplied,
                affected_services,
            });
            onResolved();
        } catch (err) {
            alert(err.message);
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="modal" onClick={(e) => e.stopPropagation()}>
                <div className="modal-header">
                    <h2>Resolve & Store Postmortem</h2>
                    <button className="btn btn-secondary btn-sm" onClick={onClose}>✕</button>
                </div>
                <form onSubmit={submit}>
                    <div className="modal-body">
                        <div className="form-group">
                            <label>Fix Applied</label>
                            <textarea
                                className="textarea"
                                required
                                value={fixApplied}
                                onChange={(e) => setFixApplied(e.target.value)}
                                placeholder="e.g., Reverted commit abc1234 and increased DB pool size to 50"
                            />
                        </div>
                        <div className="form-group">
                            <label>Affected Services (comma-separated)</label>
                            <input
                                className="input"
                                value={services}
                                onChange={(e) => setServices(e.target.value)}
                                placeholder="e.g., auth-service, api-gateway"
                            />
                        </div>
                    </div>
                    <div className="modal-footer">
                        <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
                        <button type="submit" className="btn btn-primary" disabled={!fixApplied.trim() || submitting}>
                            {submitting ? <><div className="spinner" /> Saving...</> : 'Resolve & Learn'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}
