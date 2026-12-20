import { useState, useEffect, useCallback, useMemo } from 'react';
import { api } from '../api';
import { IconSearch } from './Icons';

/**
 * Postmortem Knowledge Base showing resolved incidents, stored learnings,
 * and real hypothesis feedback accuracy metrics from the backend DB.
 */
export default function PostmortemsPage({ onSelectIncident }) {
    const [resolved, setResolved] = useState([]);
    const [metrics, setMetrics] = useState(null);
    const [search, setSearch] = useState('');
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');

    const load = useCallback(async () => {
        setLoading(true);
        setError('');
        try {
            const [items, acc] = await Promise.all([
                api.listIncidents({ status: 'resolved', limit: 100 }),
                api.getAccuracyMetrics().catch(() => null),
            ]);
            const details = await Promise.all(
                items.map((it) => api.getIncident(it.id).catch(() => it))
            );
            setResolved(details);
            setMetrics(acc);
        } catch (e) {
            setError(e.message || 'Failed to load postmortems.');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { load(); }, [load]);

    const filtered = useMemo(() => {
        const q = search.trim().toLowerCase();
        if (!q) return resolved;
        return resolved.filter((inc) => {
            const blob = `${inc.title} ${inc.fix_applied || ''} ${inc.postmortem_summary || ''} ${inc.affected_services || ''}`.toLowerCase();
            return blob.includes(q);
        });
    }, [resolved, search]);

    return (
        <div>
            <div className="page-header">
                <div>
                    <h1>Postmortem Library</h1>
                    <p className="page-subtitle">
                        Search resolved incidents, recorded fixes, and real hypothesis verification accuracy.
                    </p>
                </div>
            </div>

            {metrics && (
                <section className="summary-strip" aria-label="Real resolution and feedback metrics">
                    <div className="metric-tile ok">
                        <div className="metric-label"><span>Resolved incidents</span></div>
                        <div className="metric-value">{metrics.resolved_incidents}</div>
                    </div>
                    <div className="metric-tile">
                        <div className="metric-label"><span>Total feedback entries</span></div>
                        <div className="metric-value">{metrics.feedback_total}</div>
                    </div>
                    <div className="metric-tile accent">
                        <div className="metric-label"><span>Confirmed root causes</span></div>
                        <div className="metric-value">{metrics.feedback_confirmed}</div>
                    </div>
                    <div className="metric-tile">
                        <div className="metric-label"><span>Confirmation rate</span></div>
                        <div className="metric-value">
                            {metrics.confirmation_rate !== null
                                ? `${Math.round(metrics.confirmation_rate * 100)}%`
                                : 'No data'}
                        </div>
                    </div>
                </section>
            )}

            <div className="toolbar" role="search">
                <div className="search-wrap" style={{ maxWidth: 'none' }}>
                    <IconSearch className="search-icon" />
                    <label htmlFor="pm-search" className="sr-only">Search postmortems</label>
                    <input
                        id="pm-search"
                        className="input"
                        placeholder="Search by incident title, fix applied, service, or tag"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                </div>
            </div>

            {loading ? (
                <div className="state-panel" role="status" aria-live="polite">
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                        <span className="spinner" aria-hidden="true" />
                        <span>Loading resolved postmortems...</span>
                    </div>
                </div>
            ) : error ? (
                <div className="state-panel" role="alert">
                    <h3>Could not load postmortems</h3>
                    <p>{error}</p>
                    <button type="button" className="btn btn-secondary" onClick={load}>Retry</button>
                </div>
            ) : filtered.length === 0 ? (
                <div className="state-panel">
                    <h3>{search.trim() ? 'No matching postmortems' : 'No resolved postmortems yet'}</h3>
                    <p>
                        {search.trim()
                            ? 'Clear the search field to browse all resolved incidents.'
                            : 'Open any incident and select Resolve and learn to save a structured postmortem into the RAG knowledge base.'}
                    </p>
                </div>
            ) : (
                <div className="postmortem-grid">
                    {filtered.map((inc) => {
                        let pm = null;
                        if (inc.postmortem_summary) {
                            try { pm = JSON.parse(inc.postmortem_summary); } catch { /* ignore */ }
                        }
                        let tags = pm?.tags || [];
                        return (
                            <button
                                key={inc.id}
                                type="button"
                                className="postmortem-card"
                                onClick={() => onSelectIncident(inc.id, inc.title)}
                            >
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                                    <span className="chip chip-ok">{inc.severity} / resolved</span>
                                    <span className="mono tabular" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                                        {inc.resolved_at ? new Date(inc.resolved_at).toLocaleDateString() : ''}
                                    </span>
                                </div>
                                <h3>{inc.title}</h3>
                                <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                                    {pm?.summary || inc.fix_applied || 'No postmortem summary recorded.'}
                                </p>
                                {pm?.root_cause && (
                                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                                        <strong style={{ color: 'var(--text-primary)' }}>Root cause:</strong> {pm.root_cause}
                                    </div>
                                )}
                                {tags.length > 0 && (
                                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
                                        {tags.slice(0, 4).map((t, i) => (
                                            <span key={i} className="chip">{t}</span>
                                        ))}
                                    </div>
                                )}
                            </button>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
