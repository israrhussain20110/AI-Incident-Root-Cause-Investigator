import { useState, useEffect } from 'react';
import { api } from '../api';

export default function TimelineView({ incidentId }) {
    const [events, setEvents] = useState([]);
    const [loading, setLoading] = useState(true);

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

    const fmtTime = (iso) => new Date(iso).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const fmtDate = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

    let lastDate = '';

    return (
        <div className="timeline">
            {events.map((evt, i) => {
                const dateStr = fmtDate(evt.timestamp);
                const showDate = dateStr !== lastDate;
                lastDate = dateStr;

                return (
                    <div key={evt.id || i}>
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
                            style={{ animationDelay: `${Math.min(i * 0.05, 0.5)}s` }}
                        >
                            <div className="event-header">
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
                                {evt.correlation_id && (
                                    <span style={{ fontSize: '0.7rem', color: 'var(--warning)' }}>⚡ correlated</span>
                                )}
                            </div>
                            <div style={{ fontWeight: 500, fontSize: '0.9rem', marginBottom: 4 }}>
                                {evt.title}
                            </div>
                            <div className="event-body">{evt.description}</div>
                            {evt.source && (
                                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 6 }}>
                                    Source: {evt.source}
                                </div>
                            )}
                        </div>
                    </div>
                );
            })}
        </div>
    );
}
