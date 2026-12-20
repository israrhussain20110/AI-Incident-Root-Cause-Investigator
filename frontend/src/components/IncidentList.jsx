import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';

const PAGE_SIZE = 20;

export default function IncidentList({ onSelect }) {
    const [incidents, setIncidents] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showCreate, setShowCreate] = useState(false);
    const [filter, setFilter] = useState('');
    const [severityFilter, setSeverityFilter] = useState('');
    const [search, setSearch] = useState('');
    const [offset, setOffset] = useState(0);
    const [autoRefresh, setAutoRefresh] = useState(false);

    const load = useCallback(async (silent = false) => {
        if (!silent) setLoading(true);
        try {
            const data = await api.listIncidents({
                status: filter || undefined,
                severity: severityFilter || undefined,
                search: search.trim() || undefined,
                limit: PAGE_SIZE,
                offset,
            });
            setIncidents(data);
        } catch (e) {
            console.error(e);
        } finally {
            if (!silent) setLoading(false);
        }
    }, [filter, severityFilter, search, offset]);

    useEffect(() => { load(); }, [load]);

    useEffect(() => {
        if (!autoRefresh) return undefined;
        const timer = setInterval(() => load(true), 15000);
        return () => clearInterval(timer);
    }, [autoRefresh, load]);

    const fmtDate = (iso) => {
        const d = new Date(iso);
        return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    };

    return (
        <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24, flexWrap: 'wrap', gap: 12 }}>
                <div>
                    <h1>Incidents</h1>
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginTop: 4 }}>
                        Showing {incidents.length} incident{incidents.length !== 1 ? 's' : ''}{offset > 0 ? ` (from #${offset + 1})` : ''}
                    </p>
                </div>
                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
                    <input
                        className="input"
                        style={{ width: 200 }}
                        placeholder="Search incidents..."
                        value={search}
                        onChange={(e) => { setOffset(0); setSearch(e.target.value); }}
                    />
                    <select
                        className="select"
                        style={{ width: 120 }}
                        value={severityFilter}
                        onChange={(e) => { setOffset(0); setSeverityFilter(e.target.value); }}
                    >
                        <option value="">All Sev</option>
                        <option value="P1">P1</option>
                        <option value="P2">P2</option>
                        <option value="P3">P3</option>
                        <option value="P4">P4</option>
                    </select>
                    <select
                        className="select"
                        style={{ width: 150 }}
                        value={filter}
                        onChange={(e) => { setOffset(0); setFilter(e.target.value); }}
                    >
                        <option value="">All Status</option>
                        <option value="open">Open</option>
                        <option value="investigating">Investigating</option>
                        <option value="analyzed">Analyzed</option>
                        <option value="resolved">Resolved</option>
                    </select>
                    <button
                        className={`btn btn-sm ${autoRefresh ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setAutoRefresh((v) => !v)}
                        title="Auto-refresh every 15 seconds"
                    >
                        {autoRefresh ? '🔄 Live' : '🔄 Auto'}
                    </button>
                    <button className="btn btn-primary" onClick={() => setShowCreate(true)}>
                        + New Incident
                    </button>
                </div>
            </div>

            {loading ? (
                <div className="empty-state"><div className="spinner" style={{ margin: '0 auto' }} /></div>
            ) : incidents.length === 0 ? (
                <div className="empty-state">
                    <div className="icon">📋</div>
                    <h3>No incidents found</h3>
                    <p>Adjust filters or create your first incident to start analyzing root causes.</p>
                </div>
            ) : (
                <>
                    <div className="incident-list">
                        {incidents.map((inc) => (
                            <div key={inc.id} className="card incident-row" onClick={() => onSelect(inc.id)}>
                                <span className={`badge badge-${inc.severity.toLowerCase()}`}>{inc.severity}</span>
                                <div>
                                    <div className="title">{inc.title}</div>
                                    <div className="meta">{fmtDate(inc.created_at)}</div>
                                </div>
                                <div className="counts">
                                    <span>📄 {inc.log_count}</span>
                                    <span>📦 {inc.commit_count}</span>
                                    <span>🔔 {inc.alert_count}</span>
                                </div>
                                <span className={`badge badge-${inc.status}`}>{inc.status}</span>
                            </div>
                        ))}
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
                        <button
                            className="btn btn-secondary btn-sm"
                            disabled={offset === 0}
                            onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                        >
                            ← Prev
                        </button>
                        <button
                            className="btn btn-secondary btn-sm"
                            disabled={incidents.length < PAGE_SIZE}
                            onClick={() => setOffset((o) => o + PAGE_SIZE)}
                        >
                            Next →
                        </button>
                    </div>
                </>
            )}

            {showCreate && (
                <CreateModal
                    onClose={() => setShowCreate(false)}
                    onCreate={(id) => { setShowCreate(false); onSelect(id); }}
                />
            )}
        </>
    );
}

function CreateModal({ onClose, onCreate }) {
    const [title, setTitle] = useState('');
    const [description, setDescription] = useState('');
    const [severity, setSeverity] = useState('P3');
    const [submitting, setSubmitting] = useState(false);

    const submit = async (e) => {
        e.preventDefault();
        setSubmitting(true);
        try {
            const inc = await api.createIncident({ title, description, severity });
            onCreate(inc.id);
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
                    <h2>New Incident</h2>
                    <button className="btn btn-secondary btn-sm" onClick={onClose}>✕</button>
                </div>
                <form onSubmit={submit}>
                    <div className="modal-body">
                        <div className="form-group">
                            <label>Title</label>
                            <input className="input" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g., API Gateway 502 Errors" />
                        </div>
                        <div className="form-group">
                            <label>Description</label>
                            <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What happened? When did it start?" />
                        </div>
                        <div className="form-group">
                            <label>Severity</label>
                            <select className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                                <option value="P1">P1 — Critical</option>
                                <option value="P2">P2 — High</option>
                                <option value="P3">P3 — Medium</option>
                                <option value="P4">P4 — Low</option>
                            </select>
                        </div>
                    </div>
                    <div className="modal-footer">
                        <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
                        <button type="submit" className="btn btn-primary" disabled={!title || submitting}>
                            {submitting ? <><div className="spinner" /> Creating...</> : 'Create Incident'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}
