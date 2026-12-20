import { useState, useEffect } from 'react';
import { api } from '../api';

export default function TimelineView({ incidentId }) {
    const [events, setEvents] = useState([]);
    const [loading, setLoading] = useState(true);
    const [typeFilter, setTypeFilter] = useState('all');
    const [severityFilter, setSeverityFilter] = useState('all');
    const [highlightId, setHighlightId] = useState(null);
    const [clusterLogs, setClusterLogs] = useState({});
    const [loadingCluster, setLoadingCluster] = useState({});

    useEffect(() => {
        (async () => {
            setLoading(true);
            try {
                const data = await api.getTimeline(incidentId);
                setEvents(data);
            } catch (e) {
                console.error(e);
            } finally {
                setLoading(false);
            }
        })();
    }, [incidentId]);

    const toggleClusterLogs = async (clusterId) => {
        if (clusterLogs[clusterId]) {
            setClusterLogs((prev) => {
                const next = { ...prev };
                delete next[clusterId];
                return next;
            });
            return;
        }
        setLoadingCluster((prev) => ({ ...prev, [clusterId]: true }));
        try {
            const logs = await api.listLogs(incidentId, { cluster_id: clusterId, limit: 50 });
            setClusterLogs((prev) => ({ ...prev, [clusterId]: logs }));
        } catch (e) {
            console.error(e);
        } finally {
            setLoadingCluster((prev) => ({ ...prev, [clusterId]: false }));
        }
    };

    const jumpToEvent = (targetId) => {
        setHighlightId(targetId);
        const el = document.getElementById(`timeline-evt-${targetId}`);
        if (el) {
            el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
        setTimeout(() => setHighlightId((cur) => (cur === targetId ? null : cur)), 2500);
    };

    if (loading) return <div className="empty-state"><div className="spinner" style={{ margin: '0 auto' }} /></div>;

    if (events.length === 0) {
        return (
            <div className="empty-state">
                <div className="icon">📊</div>
                <h3>No timeline data</h3>
                <p>Ingest logs, commits, or alerts to see the event timeline.</p>
            </div>
        );
    }

    const filtered = events.filter((evt) => {
        if (typeFilter !== 'all') {
            if (typeFilter === 'logs' && !['log_cluster', 'log_entry'].includes(evt.event_type)) return false;
            if (typeFilter !== 'logs' && evt.event_type !== typeFilter) return false;
        }
        if (severityFilter !== 'all') {
            const sev = (evt.severity || '').toUpperCase();
            if (severityFilter === 'error' && !['ERROR', 'FATAL', 'CRITICAL'].includes(sev)) return false;
            if (severityFilter === 'warn' && !['WARN', 'WARNING'].includes(sev)) return false;
        }
        return true;
    });

    const fmtTime = (iso) => new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const fmtDate = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

    let lastDate = '';

    return (
        <div>
            <div style={{ display: 'flex', gap: 8, marginBottom: 20, flexWrap: 'wrap', alignItems: 'center' }}>
                {['all', 'logs', 'commit', 'alert'].map((t) => (
                    <button
                        key={t}
                        className={`btn btn-sm ${typeFilter === t ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setTypeFilter(t)}
                    >
                        {t === 'all' ? 'All Events' : t === 'logs' ? '📄 Logs' : t === 'commit' ? '📦 Commits' : '🔔 Alerts'}
                    </button>
                ))}
                <select
                    className="select"
                    style={{ width: 150, marginLeft: 'auto' }}
                    value={severityFilter}
                    onChange={(e) => setSeverityFilter(e.target.value)}
                >
                    <option value="all">All Severity</option>
                    <option value="error">Errors / Critical</option>
                    <option value="warn">Warnings</option>
                </select>
            </div>

            <div className="timeline">
                {filtered.map((evt, i) => {
                    const dateStr = fmtDate(evt.timestamp);
                    const showDate = dateStr !== lastDate;
                    lastDate = dateStr;
                    const isHighlighted = highlightId === evt.id;

                    return (
                        <div key={evt.id || i} id={`timeline-evt-${evt.id}`}>
                            {showDate && (
                                <div style={{
                                    fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 600,
                                    marginBottom: 8, marginLeft: -32, padding: '4px 0',
                                }}>
                                    {dateStr}
                                </div>
                            )}
                            <div
                                className={`timeline-event type-${evt.event_type} ${evt.correlation_id ? 'correlated' : ''}`}
                                style={{
                                    animationDelay: `${Math.min(i * 0.05, 0.5)}s`,
                                    outline: isHighlighted ? '2px solid var(--accent)' : 'none',
                                }}
                            >
                                <div className="event-header" style={{ flexWrap: 'wrap' }}>
                                    <span className="event-time">{fmtTime(evt.timestamp)}</span>
                                    <span className={`event-type-badge ${evt.event_type}`}>
                                        {evt.event_type.replace('_', ' ')}
                                    </span>
                                    {evt.severity && (
                                        <span className={`badge badge-${evt.severity === 'critical' || evt.severity === 'FATAL' || evt.severity === 'CRITICAL' ? 'p1'
                                                : evt.severity === 'ERROR' ? 'p1'
                                                    : evt.severity === 'warning' || evt.severity === 'WARN' ? 'p2'
                                                        : 'p4'
                                            }`} style={{ fontSize: '0.65rem' }}>
                                            {evt.severity}
                                        </span>
                                    )}
                                    {evt.metadata?.burst_factor >= 2 && (
                                        <span style={{ fontSize: '0.7rem', color: 'var(--p2)' }}>
                                            🔥 {evt.metadata.burst_factor}x burst
                                        </span>
                                    )}
                                    {evt.correlation_id && (
                                        <button
                                            className="btn btn-secondary btn-sm"
                                            style={{ fontSize: '0.68rem', padding: '2px 8px', marginLeft: 'auto' }}
                                            onClick={() => jumpToEvent(evt.correlation_id)}
                                        >
                                            ⚡ Jump to correlated
                                        </button>
                                    )}
                                </div>
                                <div style={{ fontWeight: 500, fontSize: '0.9rem', marginBottom: 4 }}>
                                    {evt.title}
                                </div>
                                <div className="event-body">{evt.description}</div>
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 }}>
                                    {evt.source && (
                                        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                            Source: {evt.source}
                                        </span>
                                    )}
                                    {evt.event_type === 'log_cluster' && (
                                        <button
                                            className="btn btn-secondary btn-sm"
                                            style={{ fontSize: '0.72rem', padding: '3px 10px' }}
                                            onClick={() => toggleClusterLogs(evt.id)}
                                        >
                                            {loadingCluster[evt.id]
                                                ? 'Loading...'
                                                : clusterLogs[evt.id]
                                                    ? 'Hide raw logs'
                                                    : 'Inspect raw logs'}
                                        </button>
                                    )}
                                </div>
                                {clusterLogs[evt.id] && (
                                    <pre style={{
                                        marginTop: 10,
                                        background: '#111827',
                                        color: '#D1D5DB',
                                        padding: 10,
                                        borderRadius: 6,
                                        fontSize: '0.74rem',
                                        maxHeight: 220,
                                        overflowY: 'auto',
                                        border: '1px solid #374151',
                                        whiteSpace: 'pre-wrap',
                                    }}>
                                        {clusterLogs[evt.id].map((l) => l.raw_text).join('\n')}
                                    </pre>
                                )}
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
