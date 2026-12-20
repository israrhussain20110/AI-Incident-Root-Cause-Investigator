import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';
import { IconAlert, IconCommit, IconLink, IconLog } from './Icons';

function severityChip(severity) {
    const s = (severity || '').toUpperCase();
    if (s === 'CRITICAL' || s === 'FATAL' || s === 'ERROR') return 'chip chip-critical';
    if (s === 'WARNING' || s === 'WARN') return 'chip chip-warn';
    return 'chip';
}

function eventVisual(eventType) {
    if (eventType === 'commit') return { node: 'timeline-node node-commit', chip: 'chip chip-commit', Icon: IconCommit };
    if (eventType === 'alert') return { node: 'timeline-node node-alert', chip: 'chip chip-warn', Icon: IconAlert };
    return { node: 'timeline-node node-log', chip: 'chip chip-critical', Icon: IconLog };
}

export default function TimelineView({
    incidentId,
    events: externalEvents = null,
    timeRange = null,
    hoveredEventId = null,
    onHoverEvent,
    onInspectEvent,
}) {
    const [localEvents, setLocalEvents] = useState([]);
    const [loading, setLoading] = useState(!externalEvents);
    const [error, setError] = useState('');
    const [typeFilter, setTypeFilter] = useState('all');
    const [severityFilter, setSeverityFilter] = useState('all');
    const [highlightId, setHighlightId] = useState(null);
    const [clusterLogs, setClusterLogs] = useState({});
    const [clusterError, setClusterError] = useState({});
    const [loadingCluster, setLoadingCluster] = useState({});

    const events = externalEvents ?? localEvents;

    const load = useCallback(async () => {
        if (externalEvents) {
            setLoading(false);
            return;
        }
        setLoading(true);
        setError('');
        try {
            const data = await api.getTimeline(incidentId);
            setLocalEvents(data);
        } catch (e) {
            setError(e.message || 'Failed to load timeline.');
        } finally {
            setLoading(false);
        }
    }, [incidentId, externalEvents]);

    useEffect(() => { load(); }, [load]);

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
        setClusterError((prev) => ({ ...prev, [clusterId]: '' }));
        try {
            const logs = await api.listLogs(incidentId, { cluster_id: clusterId, limit: 50 });
            setClusterLogs((prev) => ({ ...prev, [clusterId]: logs }));
        } catch (e) {
            setClusterError((prev) => ({ ...prev, [clusterId]: e.message || 'Failed to load raw logs.' }));
        } finally {
            setLoadingCluster((prev) => ({ ...prev, [clusterId]: false }));
        }
    };

    const jumpToEvent = (targetId) => {
        setHighlightId(targetId);
        const el = document.getElementById(`timeline-evt-${targetId}`);
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        setTimeout(() => setHighlightId((cur) => (cur === targetId ? null : cur)), 2400);
    };

    if (loading) {
        return (
            <div className="state-panel" role="status" aria-live="polite">
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                    <span className="spinner" aria-hidden="true" />
                    <span>Loading timeline events...</span>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="state-panel" role="alert">
                <h3>Could not load timeline</h3>
                <p>{error}</p>
                <button type="button" className="btn btn-secondary" onClick={load}>Retry</button>
            </div>
        );
    }

    if (events.length === 0) {
        return (
            <div className="state-panel">
                <h3>No timeline events yet</h3>
                <p>Use Add evidence or open the Ingest data tab to add logs, Git commits, or alerts.</p>
            </div>
        );
    }

    const filtered = events.filter((evt) => {
        if (timeRange) {
            const t = new Date(evt.timestamp).getTime();
            if (t < timeRange[0] || t > timeRange[1]) return false;
        }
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

    const fmtTime = (iso) => new Date(iso).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const fmtDate = (iso) => new Date(iso).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });

    let lastDate = '';

    return (
        <div>
            <div className="toolbar" role="region" aria-label="Filter timeline events">
                {[
                    { id: 'all', label: `All (${events.length})` },
                    { id: 'logs', label: 'Logs' },
                    { id: 'commit', label: 'Commits' },
                    { id: 'alert', label: 'Alerts' },
                ].map((t) => (
                    <button
                        key={t.id}
                        type="button"
                        className={`btn btn-sm ${typeFilter === t.id ? 'btn-active' : 'btn-secondary'}`}
                        aria-pressed={typeFilter === t.id}
                        onClick={() => setTypeFilter(t.id)}
                    >
                        {t.label}
                    </button>
                ))}

                <label htmlFor="timeline-severity-filter" className="sr-only">Filter timeline by severity</label>
                <select
                    id="timeline-severity-filter"
                    className="select"
                    style={{ width: 176, marginLeft: 'auto' }}
                    value={severityFilter}
                    onChange={(e) => setSeverityFilter(e.target.value)}
                >
                    <option value="all">All severities</option>
                    <option value="error">Errors and critical</option>
                    <option value="warn">Warnings</option>
                </select>
            </div>

            {filtered.length === 0 ? (
                <div className="state-panel">
                    <h3>No events match the active filters</h3>
                    <p>Reset the time window or event filter to inspect all {events.length} timeline events.</p>
                    <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => { setTypeFilter('all'); setSeverityFilter('all'); }}
                    >
                        Reset type filters
                    </button>
                </div>
            ) : (
                <div className="timeline-list">
                    {filtered.map((evt, i) => {
                        const dateStr = fmtDate(evt.timestamp);
                        const showDate = dateStr !== lastDate;
                        lastDate = dateStr;
                        const isHighlighted = highlightId === evt.id || hoveredEventId === evt.id;
                        const { node, chip, Icon } = eventVisual(evt.event_type);

                        return (
                            <div key={evt.id || i}>
                                {showDate && <div className="timeline-date-divider">{dateStr.toUpperCase()}</div>}
                                <div
                                    className="timeline-row"
                                    id={`timeline-evt-${evt.id}`}
                                    onMouseEnter={() => onHoverEvent?.(evt.id)}
                                    onMouseLeave={() => onHoverEvent?.(null)}
                                >
                                    <div className="timeline-ts">{fmtTime(evt.timestamp)}</div>
                                    <div className="timeline-spine">
                                        <span className={node} aria-hidden="true">
                                            <Icon width={12} height={12} />
                                        </span>
                                    </div>
                                    <article className={`timeline-card ${evt.correlation_id ? 'correlated' : ''} ${isHighlighted ? 'highlighted' : ''}`}>
                                        <div className="event-header">
                                            <span className={chip}>{evt.event_type.replace('_', ' ')}</span>
                                            {evt.severity && (
                                                <span className={severityChip(evt.severity)}>{evt.severity}</span>
                                            )}
                                            {evt.metadata?.burst_factor >= 2 && (
                                                <span className="chip chip-warn tabular">
                                                    Burst {evt.metadata.burst_factor}x
                                                </span>
                                            )}
                                            {evt.correlation_id && (
                                                <button
                                                    type="button"
                                                    className="btn btn-ghost btn-sm"
                                                    style={{ marginLeft: 'auto', minHeight: 32, padding: '0 10px' }}
                                                    onClick={() => jumpToEvent(evt.correlation_id)}
                                                >
                                                    <IconLink width={13} height={13} />
                                                    <span>Correlated event</span>
                                                </button>
                                            )}
                                        </div>
                                        <div style={{ fontWeight: 600, fontSize: '0.92rem', marginBottom: 4 }}>
                                            {evt.title}
                                        </div>
                                        <div className="event-body">{evt.description}</div>
                                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, gap: 10, flexWrap: 'wrap' }}>
                                            <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                                {evt.source ? `source: ${evt.source}` : ''}
                                            </span>
                                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                                                {onInspectEvent && (
                                                    <button
                                                        type="button"
                                                        className="btn btn-ghost btn-sm"
                                                        style={{ minHeight: 32, padding: '0 10px' }}
                                                        onClick={() => onInspectEvent(evt)}
                                                    >
                                                        Inspect
                                                    </button>
                                                )}
                                                {evt.event_type === 'log_cluster' && (
                                                    <button
                                                        type="button"
                                                        className="btn btn-secondary btn-sm"
                                                        style={{ minHeight: 32, padding: '0 10px' }}
                                                        aria-expanded={Boolean(clusterLogs[evt.id])}
                                                        onClick={() => toggleClusterLogs(evt.id)}
                                                    >
                                                        {loadingCluster[evt.id]
                                                            ? 'Loading...'
                                                            : clusterLogs[evt.id]
                                                                ? 'Hide raw logs'
                                                                : 'Raw logs'}
                                                    </button>
                                                )}
                                            </div>
                                        </div>
                                        {clusterError[evt.id] && (
                                            <div className="banner banner-error" role="alert" style={{ marginTop: 10 }}>
                                                {clusterError[evt.id]}
                                            </div>
                                        )}
                                        {clusterLogs[evt.id] && (
                                            <div className="code-panel" style={{ marginTop: 10 }}>
                                                <div className="code-panel-head">
                                                    <span>CLUSTER LOGS</span>
                                                    <span className="tabular">{clusterLogs[evt.id].length} lines</span>
                                                </div>
                                                <pre className="code-block" style={{ maxHeight: 220 }}>
                                                    {clusterLogs[evt.id].map((l) => l.raw_text).join('\n')}
                                                </pre>
                                            </div>
                                        )}
                                    </article>
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
