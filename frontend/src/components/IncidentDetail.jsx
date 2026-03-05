import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';
import TimelineView from './TimelineView';
import HypothesisPanel from './HypothesisPanel';
import IngestionPanel from './IngestionPanel';

export default function IncidentDetail({ incidentId }) {
    const [incident, setIncident] = useState(null);
    const [tab, setTab] = useState('timeline');
    const [loading, setLoading] = useState(true);
    const [analyzing, setAnalyzing] = useState(false);
    const [analysisMsg, setAnalysisMsg] = useState('');
    const [streamLogs, setStreamLogs] = useState([]);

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
        setStreamLogs([]);

        let ws = null;
        try {
            // Initiate WS Connection
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            // Assuming Vite proxy handles /api routing to backend on 8000
            ws = new WebSocket(`${protocol}//${window.location.host}/api/v1/incidents/${incidentId}/stream`);
            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    setStreamLogs(prev => [...prev, data]);
                } catch (e) { }
            };

            const res = await api.triggerAnalysis(incidentId);
            setAnalysisMsg('Analysis running...');

            // Poll for completion
            const poll = async () => {
                const status = await api.getTaskStatus(res.task_id);
                if (status.status === 'completed') {
                    if (ws) ws.close();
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
            };
            setTimeout(poll, 2000);
        } catch (e) {
            if (ws) ws.close();
            setAnalysisMsg(`Error: ${e.message}`);
            setAnalyzing(false);
        }
    };

    if (loading) {
        return <div className="empty-state"><div className="spinner" style={{ margin: '0 auto' }} /></div>;
    }

    if (!incident) {
        return <div className="empty-state"><h3>Incident not found</h3></div>;
    }

    const hasData = incident.log_count > 0 || incident.commit_count > 0 || incident.alert_count > 0;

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
                        <span>🕐 {new Date(incident.created_at).toLocaleString()}</span>
                    </div>
                </div>
                <div style={{ display: 'flex', gap: 10 }}>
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
                }}>
                    {analysisMsg}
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
                                {log.type === 'observation' && `✓ Observation Received`}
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
        </div>
    );
}
