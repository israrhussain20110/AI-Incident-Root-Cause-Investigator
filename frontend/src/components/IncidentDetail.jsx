import { useState, useEffect, useCallback } from 'react';
import { api, getApiKey } from '../api';
import TimelineView from './TimelineView';
import TimelineScrubber from './TimelineScrubber';
import HypothesisPanel from './HypothesisPanel';
import IngestionPanel from './IngestionPanel';
import EvidenceDrawer from './EvidenceDrawer';
import {
    IconBack,
    IconCheck,
    IconCopy,
    IconDownload,
    IconPlay,
    IconPlus,
    IconTarget,
    IconTimeline,
    IconTrash,
    IconUpload,
    IconX,
} from './Icons';

function severityChipClass(severity) {
    const s = (severity || '').toUpperCase();
    if (s === 'P1') return 'chip chip-critical';
    if (s === 'P2' || s === 'P3') return 'chip chip-warn';
    return 'chip';
}

function statusMeta(status) {
    const s = (status || '').toLowerCase();
    if (s === 'resolved') return { cls: 'chip chip-ok', dot: 'dot dot-ok' };
    if (s === 'open') return { cls: 'chip chip-critical', dot: 'dot dot-critical' };
    if (s === 'investigating') return { cls: 'chip chip-warn', dot: 'dot dot-warn' };
    if (s === 'analyzed') return { cls: 'chip chip-commit', dot: 'dot dot-muted' };
    return { cls: 'chip', dot: 'dot dot-muted' };
}

export default function IncidentDetail({ incidentId, onBack, onLoaded }) {
    const [incident, setIncident] = useState(null);
    const [timeline, setTimeline] = useState([]);
    const [commits, setCommits] = useState([]);
    const [alerts, setAlerts] = useState([]);
    const [tab, setTab] = useState('hypotheses');
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [analyzing, setAnalyzing] = useState(false);
    const [analysisMsg, setAnalysisMsg] = useState('');
    const [analysisOk, setAnalysisOk] = useState(true);
    const [analysisMeta, setAnalysisMeta] = useState(null);
    const [streamLogs, setStreamLogs] = useState([]);
    const [showResolve, setShowResolve] = useState(false);
    const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
    const [showIngestDrawer, setShowIngestDrawer] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const [actionError, setActionError] = useState('');
    const [idCopied, setIdCopied] = useState(false);

    // Synchronized forensic workbench state
    const [timeRange, setTimeRange] = useState(null);
    const [hoveredEventId, setHoveredEventId] = useState(null);
    const [inspectedItem, setInspectedItem] = useState(null);

    const load = useCallback(async () => {
        setLoading(true);
        setError('');
        try {
            const [incData, tlData, commitData, alertData] = await Promise.all([
                api.getIncident(incidentId),
                api.getTimeline(incidentId).catch(() => []),
                api.listCommits(incidentId).catch(() => []),
                api.listAlerts(incidentId).catch(() => []),
            ]);
            setIncident(incData);
            setTimeline(tlData);
            setCommits(commitData);
            setAlerts(alertData);
            if (onLoaded) onLoaded(incData);
            if ((incData.hypothesis_count || 0) === 0 && tlData.length > 0) {
                setTab((cur) => (cur === 'hypotheses' ? 'timeline' : cur));
            }
        } catch (e) {
            setError(e.message || 'Failed to load incident details.');
        } finally {
            setLoading(false);
        }
    }, [incidentId, onLoaded]);

    useEffect(() => { load(); }, [load]);

    useEffect(() => {
        if (!showDeleteConfirm && !showIngestDrawer) return undefined;
        const onKey = (e) => {
            if (e.key === 'Escape') {
                setShowDeleteConfirm(false);
                setShowIngestDrawer(false);
            }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [showDeleteConfirm, showIngestDrawer]);

    const inspectTimelineEvent = async (evt) => {
        if (evt.event_type === 'commit') {
            const full = commits.find((c) => c.id === evt.id) || {
                sha: evt.metadata?.sha || evt.id,
                author: evt.source,
                message: evt.description,
                timestamp: evt.timestamp,
                files_changed: evt.metadata?.files_changed,
                diff_summary: evt.metadata?.diff_summary,
            };
            setInspectedItem({ kind: 'commit', ...full });
        } else if (evt.event_type === 'alert') {
            const full = alerts.find((a) => a.id === evt.id) || {
                alert_name: evt.title,
                severity: evt.severity,
                source: evt.source,
                timestamp: evt.timestamp,
                description: evt.description,
                metric_name: evt.metadata?.metric_name,
                metric_value: evt.metadata?.metric_value,
            };
            setInspectedItem({ kind: 'alert', ...full });
        } else if (evt.event_type === 'log_cluster') {
            const logs = await api.listLogs(incidentId, { cluster_id: evt.id, limit: 80 }).catch(() => []);
            setInspectedItem({ kind: 'log_cluster', title: evt.title, severity: evt.severity, source: evt.source, logs });
        } else {
            setInspectedItem({ kind: 'log_entry', title: evt.title, severity: evt.severity, source: evt.source, raw_text: evt.description });
        }
    };

    const handleScrubberSelect = (eventId) => {
        const evt = timeline.find((e) => e.id === eventId);
        if (evt) inspectTimelineEvent(evt);
    };

    const copyId = () => {
        navigator.clipboard?.writeText(incidentId).then(() => {
            setIdCopied(true);
            setTimeout(() => setIdCopied(false), 1500);
        }).catch(() => { /* clipboard unavailable */ });
    };

    const triggerAnalysis = async () => {
        setAnalyzing(true);
        setActionError('');
        setAnalysisOk(true);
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
                    setStreamLogs((prev) => [...prev, data]);
                } catch { /* ignore malformed frame */ }
            };

            const res = await api.triggerAnalysis(incidentId);
            setAnalysisMsg('Running analysis...');

            const poll = async () => {
                try {
                    const status = await api.getTaskStatus(res.task_id);
                    if (status.status === 'completed') {
                        if (ws) ws.close();
                        setAnalysisMeta(status.result || null);
                        setAnalysisOk(true);
                        setAnalysisMsg('Analysis complete.');
                        setAnalyzing(false);
                        setTab('hypotheses');
                        load();
                    } else if (status.status === 'failed') {
                        if (ws) ws.close();
                        setAnalysisOk(false);
                        setAnalysisMsg(`Analysis failed: ${status.error || 'Unknown error'}`);
                        setAnalyzing(false);
                    } else {
                        setTimeout(poll, 2000);
                    }
                } catch (err) {
                    if (ws) ws.close();
                    setAnalysisOk(false);
                    setAnalysisMsg(`Status check failed: ${err.message}`);
                    setAnalyzing(false);
                }
            };
            setTimeout(poll, 2000);
        } catch (e) {
            if (ws) ws.close();
            setAnalysisOk(false);
            setAnalysisMsg(`Error: ${e.message}`);
            setAnalyzing(false);
        }
    };

    const handleExport = async (format) => {
        setActionError('');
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
            setActionError(`Export failed: ${err.message}`);
        }
    };

    const confirmDelete = async () => {
        setDeleting(true);
        setActionError('');
        try {
            await api.deleteIncident(incidentId);
            setShowDeleteConfirm(false);
            if (onBack) onBack();
        } catch (e) {
            setActionError(`Delete failed: ${e.message}`);
            setDeleting(false);
            setShowDeleteConfirm(false);
        }
    };

    if (loading) {
        return (
            <div className="state-panel" role="status" aria-live="polite">
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                    <span className="spinner" aria-hidden="true" />
                    <span>Loading forensic workbench...</span>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="state-panel" role="alert">
                <h3>Could not load incident</h3>
                <p>{error}</p>
                <div style={{ display: 'inline-flex', gap: 8 }}>
                    <button type="button" className="btn btn-secondary" onClick={load}>Retry</button>
                    {onBack && <button type="button" className="btn btn-ghost" onClick={onBack}>Back to incidents</button>}
                </div>
            </div>
        );
    }

    if (!incident) {
        return (
            <div className="state-panel">
                <h3>Incident not found</h3>
                <p>This incident may have been deleted.</p>
                {onBack && <button type="button" className="btn btn-secondary" onClick={onBack}>Back to incidents</button>}
            </div>
        );
    }

    const totalEvidence = (incident.log_count || 0) + (incident.commit_count || 0) + (incident.alert_count || 0);
    const hasData = totalEvidence > 0;
    const logPct = totalEvidence ? (incident.log_count / totalEvidence) * 100 : 0;
    const commitPct = totalEvidence ? (incident.commit_count / totalEvidence) * 100 : 0;
    const alertPct = totalEvidence ? (incident.alert_count / totalEvidence) * 100 : 0;
    const st = statusMeta(incident.status);

    let postmortem = null;
    if (incident.postmortem_summary) {
        try { postmortem = JSON.parse(incident.postmortem_summary); } catch { /* ignore invalid JSON */ }
    }

    return (
        <div>
            <div style={{ marginBottom: 10 }}>
                {onBack && (
                    <button type="button" className="btn btn-ghost btn-sm" style={{ minHeight: 36 }} onClick={onBack}>
                        <IconBack />
                        <span>Back to incidents</span>
                    </button>
                )}
            </div>

            <div className="page-header" style={{ alignItems: 'flex-start' }}>
                <div style={{ flex: '1 1 320px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
                        <span className={severityChipClass(incident.severity)}>{incident.severity}</span>
                        <span className={st.cls}>
                            <span className={st.dot} aria-hidden="true" />
                            <span>{incident.status}</span>
                        </span>
                    </div>
                    <h1>{incident.title}</h1>
                    {incident.description && (
                        <p style={{ color: 'var(--text-secondary)', marginTop: 6, maxWidth: 720, fontSize: '0.92rem' }}>
                            {incident.description}
                        </p>
                    )}
                </div>

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => setShowIngestDrawer(true)}
                    >
                        <IconPlus />
                        <span>Add evidence</span>
                    </button>
                    <button
                        type="button"
                        className="btn btn-primary"
                        disabled={!hasData || analyzing}
                        onClick={triggerAnalysis}
                    >
                        {analyzing ? <span className="spinner" aria-hidden="true" /> : <IconPlay />}
                        <span>{analyzing ? analysisMsg : 'Run root cause analysis'}</span>
                    </button>
                    {incident.status !== 'resolved' && (
                        <button type="button" className="btn btn-secondary" onClick={() => setShowResolve(true)}>
                            <IconCheck />
                            <span>Resolve and learn</span>
                        </button>
                    )}
                </div>
            </div>

            {/* Signature Synchronized Incident Scrubber */}
            {timeline.length > 0 && (
                <TimelineScrubber
                    events={timeline}
                    timeRange={timeRange}
                    onTimeRangeChange={setTimeRange}
                    hoveredEventId={hoveredEventId}
                    onHoverEvent={setHoveredEventId}
                    onSelectEvent={handleScrubberSelect}
                />
            )}

            <div className="workbench">
                {/* Main Investigation Column */}
                <div>
                    {actionError && (
                        <div className="banner banner-error" role="alert" style={{ marginBottom: 16 }}>
                            <span>{actionError}</span>
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setActionError('')}>Dismiss</button>
                        </div>
                    )}

                    {analysisMsg && !analyzing && (
                        <div
                            className={`banner ${analysisOk ? 'banner-ok' : 'banner-error'}`}
                            role={analysisOk ? 'status' : 'alert'}
                            style={{ marginBottom: 16 }}
                        >
                            <span>{analysisMsg}</span>
                            {analysisMeta && (
                                <span className="mono tabular" style={{ color: 'var(--text-secondary)', fontSize: '0.78rem' }}>
                                    {analysisMeta.degraded ? 'Rule-based fallback' : 'Model-assisted'}
                                    {analysisMeta.tokens_used > 0 ? ` | ${analysisMeta.tokens_used} tokens (~$${analysisMeta.cost_estimate})` : ''}
                                </span>
                            )}
                        </div>
                    )}

                    {postmortem && (
                        <section className="panel" style={{ marginBottom: 18, borderColor: 'var(--sev-ok-border)' }} aria-labelledby="postmortem-heading">
                            <div className="panel-header">
                                <h2 id="postmortem-heading" style={{ fontSize: '0.96rem' }}>Stored postmortem</h2>
                                <span className="chip chip-ok">Knowledge base</span>
                            </div>
                            <div className="panel-body" style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', display: 'grid', gap: 6 }}>
                                {postmortem.summary && <div><strong style={{ color: 'var(--text-primary)' }}>Summary:</strong> {postmortem.summary}</div>}
                                {postmortem.root_cause && <div><strong style={{ color: 'var(--text-primary)' }}>Root cause:</strong> {postmortem.root_cause}</div>}
                                {postmortem.resolution && <div><strong style={{ color: 'var(--text-primary)' }}>Resolution:</strong> {postmortem.resolution}</div>}
                            </div>
                        </section>
                    )}

                    {/* Structured Live ReAct Step Rail */}
                    {(analyzing || streamLogs.length > 0) && (
                        <section className="agent-rail" aria-live="polite" aria-label="Agent investigation steps">
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                                <strong style={{ fontSize: '0.86rem', display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                                    {analyzing && <span className="spinner" aria-hidden="true" />}
                                    <span>Agent investigation trace</span>
                                </strong>
                                <span className="mono tabular" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                                    {streamLogs.length} steps
                                </span>
                            </div>
                            {streamLogs.length > 0 && (
                                <div className="agent-steps">
                                    {streamLogs.map((step, i) => (
                                        <div
                                            key={i}
                                            className={`agent-step ${step.type === 'tool_call' ? 'tool' : step.type === 'observation' ? 'obs' : ''}`}
                                        >
                                            <span className="agent-step-idx tabular">{i + 1}</span>
                                            <div style={{ color: 'var(--text-secondary)' }}>
                                                {step.type === 'tool_call' && (
                                                    <span>
                                                        Invoked <code style={{ color: 'var(--accent-text)' }}>{step.tool}</code>
                                                        {step.kwargs && Object.keys(step.kwargs).length > 0 && (
                                                            <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}> {JSON.stringify(step.kwargs)}</span>
                                                        )}
                                                    </span>
                                                )}
                                                {step.type === 'observation' && (
                                                    <span className="mono" style={{ fontSize: '0.78rem' }}>{step.result || 'Observation received'}</span>
                                                )}
                                                {step.type === 'status' && <span>{step.message}</span>}
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </section>
                    )}

                    <div className="tabs" role="tablist" aria-label="Incident workspace">
                        {[
                            { id: 'hypotheses', label: `Hypotheses (${incident.hypothesis_count || 0})`, icon: IconTarget },
                            { id: 'timeline', label: `Timeline (${timeline.length})`, icon: IconTimeline },
                            { id: 'ingest', label: 'Ingest data', icon: IconUpload },
                        ].map((t) => {
                            const Icon = t.icon;
                            return (
                                <button
                                    key={t.id}
                                    type="button"
                                    role="tab"
                                    id={`tab-${t.id}`}
                                    aria-selected={tab === t.id}
                                    aria-controls={`panel-${t.id}`}
                                    className={`tab ${tab === t.id ? 'active' : ''}`}
                                    onClick={() => setTab(t.id)}
                                >
                                    <Icon width={15} height={15} />
                                    <span>{t.label}</span>
                                </button>
                            );
                        })}
                    </div>

                    <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
                        {tab === 'hypotheses' && (
                            <HypothesisPanel
                                incidentId={incidentId}
                                commits={commits}
                                alerts={alerts}
                                onHoverEvent={setHoveredEventId}
                                onInspectEvidence={setInspectedItem}
                            />
                        )}
                        {tab === 'timeline' && (
                            <TimelineView
                                incidentId={incidentId}
                                events={timeline}
                                timeRange={timeRange}
                                hoveredEventId={hoveredEventId}
                                onHoverEvent={setHoveredEventId}
                                onInspectEvent={inspectTimelineEvent}
                            />
                        )}
                        {tab === 'ingest' && <IngestionPanel incidentId={incidentId} onIngested={load} />}
                    </div>
                </div>

                {/* Sticky Right Context Rail */}
                <aside className="workbench-rail" aria-label="Incident metadata and actions">
                    <section className="panel">
                        <div className="panel-header">
                            <h2 style={{ fontSize: '0.88rem' }}>Incident context</h2>
                        </div>
                        <div className="panel-body">
                            <div className="meta-list">
                                <div className="meta-row">
                                    <span className="meta-key">ID</span>
                                    <button
                                        type="button"
                                        className="btn btn-ghost btn-sm mono"
                                        style={{ minHeight: 32, padding: '0 8px', fontSize: '0.75rem' }}
                                        onClick={copyId}
                                        aria-label="Copy full incident ID"
                                    >
                                        <span>{idCopied ? 'Copied' : incident.id.slice(0, 8)}</span>
                                        <IconCopy width={13} height={13} />
                                    </button>
                                </div>
                                <div className="meta-row">
                                    <span className="meta-key">Created</span>
                                    <span className="meta-val tabular">{new Date(incident.created_at).toLocaleString()}</span>
                                </div>
                                {incident.resolved_at && (
                                    <div className="meta-row">
                                        <span className="meta-key">Resolved</span>
                                        <span className="meta-val tabular">{new Date(incident.resolved_at).toLocaleString()}</span>
                                    </div>
                                )}
                                <div className="meta-row">
                                    <span className="meta-key">Hypotheses</span>
                                    <span className="meta-val tabular">{incident.hypothesis_count || 0}</span>
                                </div>
                                {incident.fix_applied && (
                                    <div style={{ paddingTop: 4 }}>
                                        <div className="meta-key" style={{ marginBottom: 4 }}>Fix recorded</div>
                                        <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>{incident.fix_applied}</div>
                                    </div>
                                )}
                            </div>
                        </div>
                    </section>

                    <section className="panel">
                        <div className="panel-header">
                            <h2 style={{ fontSize: '0.88rem' }}>Evidence mix</h2>
                            <span className="mono tabular" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                                {totalEvidence} total
                            </span>
                        </div>
                        <div className="panel-body">
                            <div className="meta-list">
                                <div className="meta-row">
                                    <span className="meta-key" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                                        <span className="dot dot-critical" aria-hidden="true" /> Logs
                                    </span>
                                    <span className="meta-val tabular">{incident.log_count}</span>
                                </div>
                                <div className="meta-row">
                                    <span className="meta-key" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                                        <span className="dot" style={{ background: 'var(--sev-commit)' }} aria-hidden="true" /> Commits
                                    </span>
                                    <span className="meta-val tabular">{incident.commit_count}</span>
                                </div>
                                <div className="meta-row">
                                    <span className="meta-key" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                                        <span className="dot dot-warn" aria-hidden="true" /> Alerts
                                    </span>
                                    <span className="meta-val tabular">{incident.alert_count}</span>
                                </div>
                            </div>
                            {hasData && (
                                <div className="evidence-bar" role="img" aria-label={`Logs ${incident.log_count}, Commits ${incident.commit_count}, Alerts ${incident.alert_count}`}>
                                    <span className="seg-logs" style={{ width: `${logPct}%` }} />
                                    <span className="seg-commits" style={{ width: `${commitPct}%` }} />
                                    <span className="seg-alerts" style={{ width: `${alertPct}%` }} />
                                </div>
                            )}
                        </div>
                    </section>

                    <section className="panel">
                        <div className="panel-header">
                            <h2 style={{ fontSize: '0.88rem' }}>Actions</h2>
                        </div>
                        <div className="panel-body" style={{ display: 'grid', gap: 8 }}>
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleExport('markdown')}>
                                <IconDownload />
                                <span>Export Markdown</span>
                            </button>
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleExport('json')}>
                                <IconDownload />
                                <span>Export JSON</span>
                            </button>
                            <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                disabled={deleting}
                                onClick={() => setShowDeleteConfirm(true)}
                            >
                                <IconTrash />
                                <span>{deleting ? 'Deleting...' : 'Delete incident'}</span>
                            </button>
                        </div>
                    </section>
                </aside>
            </div>

            {/* Slide-over Evidence Inspector Drawer */}
            <EvidenceDrawer
                item={inspectedItem}
                onClose={() => setInspectedItem(null)}
                title={
                    inspectedItem?.kind === 'commit'
                        ? `Commit ${(inspectedItem.sha || '').slice(0, 8)}`
                        : inspectedItem?.kind === 'alert'
                            ? inspectedItem.alert_name
                            : inspectedItem?.title || 'Evidence inspector'
                }
            />

            {/* Slide-over Quick Add Evidence Drawer */}
            {showIngestDrawer && (
                <div className="slide-drawer-overlay" onClick={() => setShowIngestDrawer(false)} role="presentation">
                    <aside
                        className="slide-drawer"
                        style={{ width: 'min(720px, 100vw)' }}
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="quick-ingest-title"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <div className="modal-header">
                            <h2 id="quick-ingest-title">Add evidence</h2>
                            <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                aria-label="Close add evidence drawer"
                                onClick={() => setShowIngestDrawer(false)}
                            >
                                <IconX />
                                <span>Close</span>
                            </button>
                        </div>
                        <div className="slide-drawer-body">
                            <IngestionPanel incidentId={incidentId} onIngested={load} />
                        </div>
                    </aside>
                </div>
            )}

            {showResolve && (
                <ResolveModal
                    incidentId={incidentId}
                    onClose={() => setShowResolve(false)}
                    onResolved={() => { setShowResolve(false); load(); }}
                />
            )}

            {showDeleteConfirm && (
                <div className="modal-overlay" onClick={() => setShowDeleteConfirm(false)} role="presentation">
                    <div
                        className="modal"
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="delete-incident-title"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <div className="modal-header">
                            <h2 id="delete-incident-title">Delete incident</h2>
                            <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                aria-label="Close delete confirmation dialog"
                                onClick={() => setShowDeleteConfirm(false)}
                            >
                                <IconX />
                                <span>Close</span>
                            </button>
                        </div>
                        <div className="modal-body">
                            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
                                Permanently delete <strong>{incident.title}</strong> along with all ingested logs, commits, alerts, and hypotheses? This cannot be undone.
                            </p>
                        </div>
                        <div className="modal-footer">
                            <button type="button" className="btn btn-secondary" onClick={() => setShowDeleteConfirm(false)}>Cancel</button>
                            <button type="button" className="btn btn-danger" disabled={deleting} onClick={confirmDelete}>
                                {deleting ? 'Deleting...' : 'Delete incident'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

function ResolveModal({ incidentId, onClose, onResolved }) {
    const [fixApplied, setFixApplied] = useState('');
    const [services, setServices] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const [formError, setFormError] = useState('');

    useEffect(() => {
        const onKey = (e) => { if (e.key === 'Escape') onClose(); };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [onClose]);

    const submit = async (e) => {
        e.preventDefault();
        setFormError('');
        setSubmitting(true);
        try {
            const affected_services = services.split(',').map((s) => s.trim()).filter(Boolean);
            await api.resolveAndLearn(incidentId, { fix_applied: fixApplied, affected_services });
            onResolved();
        } catch (err) {
            setFormError(err.message || 'Could not resolve incident.');
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="modal-overlay" onClick={onClose} role="presentation">
            <div
                className="modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="resolve-incident-title"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="modal-header">
                    <h2 id="resolve-incident-title">Resolve and store postmortem</h2>
                    <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        aria-label="Close resolve dialog"
                        onClick={onClose}
                    >
                        <IconX />
                        <span>Close</span>
                    </button>
                </div>
                <form onSubmit={submit}>
                    <div className="modal-body">
                        {formError && (
                            <div className="banner banner-error" role="alert" style={{ marginBottom: 16 }}>
                                {formError}
                            </div>
                        )}
                        <div className="form-group">
                            <label htmlFor="resolve-fix">Fix applied</label>
                            <textarea
                                id="resolve-fix"
                                className="textarea"
                                required
                                value={fixApplied}
                                onChange={(e) => setFixApplied(e.target.value)}
                                placeholder="Describe the remediation, e.g. Reverted commit abc1234 and raised pool size to 50"
                            />
                        </div>
                        <div className="form-group">
                            <label htmlFor="resolve-services">Affected services (comma-separated)</label>
                            <input
                                id="resolve-services"
                                className="input"
                                value={services}
                                onChange={(e) => setServices(e.target.value)}
                                placeholder="auth-service, api-gateway"
                            />
                        </div>
                    </div>
                    <div className="modal-footer">
                        <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
                        <button type="submit" className="btn btn-primary" disabled={!fixApplied.trim() || submitting}>
                            {submitting ? 'Saving...' : 'Resolve and save'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}
