import { useState, useEffect, useCallback, useMemo } from 'react';
import { api } from '../api';
import {
    IconAlert,
    IconCommit,
    IconLog,
    IconPlus,
    IconRefresh,
    IconSearch,
    IconX,
} from './Icons';

const PAGE_SIZE = 20;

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

function formatRelative(iso) {
    const date = new Date(iso);
    const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
    if (Number.isNaN(diffSec) || diffSec < 0) {
        return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    }
    if (diffSec < 60) return 'just now';
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export default function IncidentList({ onSelect }) {
    const [incidents, setIncidents] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [showCreate, setShowCreate] = useState(false);
    const [filter, setFilter] = useState('');
    const [severityFilter, setSeverityFilter] = useState('');
    const [search, setSearch] = useState('');
    const [offset, setOffset] = useState(0);
    const [autoRefresh, setAutoRefresh] = useState(false);
    const [kbIndex, setKbIndex] = useState(-1);

    const load = useCallback(async (silent = false) => {
        if (!silent) {
            setLoading(true);
            setError('');
        }
        try {
            const data = await api.listIncidents({
                status: filter || undefined,
                severity: severityFilter || undefined,
                search: search.trim() || undefined,
                limit: PAGE_SIZE,
                offset,
            });
            setIncidents(data);
            setError('');
        } catch (e) {
            if (!silent) setError(e.message || 'Failed to load incidents.');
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

    // Keyboard triage navigation: j/k select row, Enter open, / search, c create
    useEffect(() => {
        if (showCreate) return undefined;
        const onKey = (e) => {
            const tag = e.target?.tagName?.toLowerCase();
            if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.metaKey || e.ctrlKey) return;
            if (e.key === '/') {
                e.preventDefault();
                document.getElementById('incident-search')?.focus();
            } else if (e.key === 'c') {
                e.preventDefault();
                setShowCreate(true);
            } else if (e.key === 'j' && incidents.length > 0) {
                e.preventDefault();
                setKbIndex((i) => Math.min(i + 1, incidents.length - 1));
            } else if (e.key === 'k' && incidents.length > 0) {
                e.preventDefault();
                setKbIndex((i) => Math.max(i - 1, 0));
            } else if (e.key === 'Enter' && kbIndex >= 0 && incidents[kbIndex]) {
                e.preventDefault();
                const target = incidents[kbIndex];
                onSelect(target.id, target.title);
            }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [incidents, kbIndex, showCreate, onSelect]);

    // Computed strictly from real returned incident rows (R-17 / R-38)
    const stats = useMemo(() => {
        const openOrInv = incidents.filter((i) => i.status === 'open' || i.status === 'investigating').length;
        const p1Count = incidents.filter((i) => i.severity === 'P1').length;
        const resolvedCount = incidents.filter((i) => i.status === 'resolved').length;
        return { total: incidents.length, openOrInv, p1Count, resolvedCount };
    }, [incidents]);

    const hasFilters = Boolean(filter || severityFilter || search.trim());

    return (
        <div>
            <div className="page-header">
                <div>
                    <h1>Incidents</h1>
                    <p className="page-subtitle">
                        Review active investigations, inspect event timelines, and rank root cause hypotheses.
                    </p>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                        type="button"
                        className={`btn btn-sm ${autoRefresh ? 'btn-active' : 'btn-secondary'}`}
                        aria-pressed={autoRefresh}
                        onClick={() => setAutoRefresh((v) => !v)}
                    >
                        <IconRefresh />
                        <span>{autoRefresh ? 'Auto-refresh: 15s' : 'Auto-refresh: Off'}</span>
                    </button>
                    <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => setShowCreate(true)}
                    >
                        <IconPlus />
                        <span>Create incident</span>
                    </button>
                </div>
            </div>

            {!loading && !error && incidents.length > 0 && (
                <section className="summary-strip" aria-label="Current page incident counts">
                    <div className="metric-tile">
                        <div className="metric-label"><span>Shown on page</span></div>
                        <div className="metric-value">{stats.total}</div>
                    </div>
                    <div className="metric-tile accent">
                        <div className="metric-label"><span>Active (open / investigating)</span></div>
                        <div className="metric-value">{stats.openOrInv}</div>
                    </div>
                    <div className="metric-tile critical">
                        <div className="metric-label"><span>P1 Critical</span></div>
                        <div className="metric-value">{stats.p1Count}</div>
                    </div>
                    <div className="metric-tile ok">
                        <div className="metric-label"><span>Resolved</span></div>
                        <div className="metric-value">{stats.resolvedCount}</div>
                    </div>
                </section>
            )}

            <div className="toolbar" role="search" aria-label="Filter incidents">
                <div className="search-wrap">
                    <IconSearch className="search-icon" />
                    <label htmlFor="incident-search" className="sr-only">Search incidents</label>
                    <input
                        id="incident-search"
                        className="input"
                        placeholder="Search title or description"
                        value={search}
                        onChange={(e) => { setOffset(0); setSearch(e.target.value); }}
                    />
                </div>

                <label htmlFor="incident-severity-filter" className="sr-only">Filter by severity</label>
                <select
                    id="incident-severity-filter"
                    className="select"
                    style={{ width: 156 }}
                    value={severityFilter}
                    onChange={(e) => { setOffset(0); setSeverityFilter(e.target.value); }}
                >
                    <option value="">All severities</option>
                    <option value="P1">P1 (Critical)</option>
                    <option value="P2">P2 (High)</option>
                    <option value="P3">P3 (Medium)</option>
                    <option value="P4">P4 (Low)</option>
                </select>

                <label htmlFor="incident-status-filter" className="sr-only">Filter by status</label>
                <select
                    id="incident-status-filter"
                    className="select"
                    style={{ width: 168 }}
                    value={filter}
                    onChange={(e) => { setOffset(0); setFilter(e.target.value); }}
                >
                    <option value="">All statuses</option>
                    <option value="open">Open</option>
                    <option value="investigating">Investigating</option>
                    <option value="analyzed">Analyzed</option>
                    <option value="resolved">Resolved</option>
                </select>

                {hasFilters && (
                    <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => {
                            setFilter('');
                            setSeverityFilter('');
                            setSearch('');
                            setOffset(0);
                        }}
                    >
                        Reset filters
                    </button>
                )}
            </div>

            {loading ? (
                <div className="state-panel" role="status" aria-live="polite">
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                        <span className="spinner" aria-hidden="true" />
                        <span>Loading incidents from API...</span>
                    </div>
                </div>
            ) : error ? (
                <div className="state-panel" role="alert">
                    <h3>Could not load incidents</h3>
                    <p>{error}</p>
                    <button type="button" className="btn btn-secondary" onClick={() => load()}>
                        Retry
                    </button>
                </div>
            ) : incidents.length === 0 ? (
                <div className="state-panel">
                    <h3>{hasFilters ? 'No incidents match these filters' : 'No incidents recorded yet'}</h3>
                    <p>
                        {hasFilters
                            ? 'Clear your search query or status filter to inspect all incidents.'
                            : 'Create an incident manually or configure AlertManager webhooks to ingest alerts automatically.'}
                    </p>
                    <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => (hasFilters
                            ? (setFilter(''), setSeverityFilter(''), setSearch(''), setOffset(0))
                            : setShowCreate(true))}
                    >
                        {hasFilters ? 'Clear filters' : 'Create incident'}
                    </button>
                </div>
            ) : (
                <>
                    <div className="incident-table">
                        <div className="incident-table-head" aria-hidden="true">
                            <span>Severity</span>
                            <span>Incident</span>
                            <span>Evidence</span>
                            <span>Status</span>
                        </div>
                        {incidents.map((inc, idx) => {
                            const st = statusMeta(inc.status);
                            return (
                                <button
                                    key={inc.id}
                                    type="button"
                                    className={`incident-row ${idx === kbIndex ? 'kb-selected' : ''}`}
                                    onMouseEnter={() => setKbIndex(idx)}
                                    onClick={() => onSelect(inc.id, inc.title)}
                                >
                                    <span className={severityChipClass(inc.severity)}>{inc.severity}</span>
                                    <div>
                                        <div className="incident-title">{inc.title}</div>
                                        <div className="incident-meta tabular">
                                            <span>{inc.id.slice(0, 8)}</span>
                                            <span aria-hidden="true">/</span>
                                            <span>{formatRelative(inc.created_at)}</span>
                                        </div>
                                    </div>
                                    <div className="incident-counts tabular">
                                        <span className="count-pill" title="Logs">
                                            <IconLog width={14} height={14} />
                                            <span>{inc.log_count}</span>
                                        </span>
                                        <span className="count-pill" title="Commits">
                                            <IconCommit width={14} height={14} />
                                            <span>{inc.commit_count}</span>
                                        </span>
                                        <span className="count-pill" title="Alerts">
                                            <IconAlert width={14} height={14} />
                                            <span>{inc.alert_count}</span>
                                        </span>
                                    </div>
                                    <span className={st.cls}>
                                        <span className={st.dot} aria-hidden="true" />
                                        <span>{inc.status}</span>
                                    </span>
                                </button>
                            );
                        })}
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 14, gap: 12, flexWrap: 'wrap' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                            <span className="mono tabular" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                                Page {Math.floor(offset / PAGE_SIZE) + 1}
                            </span>
                            <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)', display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                                <span className="kbd">j</span>/<span className="kbd">k</span> move
                                <span className="kbd">Enter</span> open
                                <span className="kbd">/</span> search
                                <span className="kbd">c</span> create
                            </span>
                        </div>
                        <div style={{ display: 'flex', gap: 8 }}>
                            <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={offset === 0}
                                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                            >
                                Previous page
                            </button>
                            <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={incidents.length < PAGE_SIZE}
                                onClick={() => setOffset((o) => o + PAGE_SIZE)}
                            >
                                Next page
                            </button>
                        </div>
                    </div>
                </>
            )}

            {showCreate && (
                <CreateModal
                    onClose={() => setShowCreate(false)}
                    onCreate={(id, title) => { setShowCreate(false); onSelect(id, title); }}
                />
            )}
        </div>
    );
}

function CreateModal({ onClose, onCreate }) {
    const [title, setTitle] = useState('');
    const [description, setDescription] = useState('');
    const [severity, setSeverity] = useState('P3');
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
            const inc = await api.createIncident({ title, description, severity });
            onCreate(inc.id, inc.title);
        } catch (err) {
            setFormError(err.message || 'Could not create incident.');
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
                aria-labelledby="create-incident-title"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="modal-header">
                    <h2 id="create-incident-title">Create incident</h2>
                    <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        aria-label="Close create incident dialog"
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
                            <label htmlFor="create-title">Title</label>
                            <input
                                id="create-title"
                                className="input"
                                required
                                value={title}
                                onChange={(e) => setTitle(e.target.value)}
                                placeholder="Short summary, e.g. API gateway returning 502"
                            />
                        </div>
                        <div className="form-group">
                            <label htmlFor="create-description">Description</label>
                            <textarea
                                id="create-description"
                                className="textarea"
                                value={description}
                                onChange={(e) => setDescription(e.target.value)}
                                placeholder="Observed impact, affected service, and approximate start time"
                            />
                        </div>
                        <div className="form-group">
                            <label htmlFor="create-severity">Severity</label>
                            <select
                                id="create-severity"
                                className="select"
                                value={severity}
                                onChange={(e) => setSeverity(e.target.value)}
                            >
                                <option value="P1">P1 (Critical)</option>
                                <option value="P2">P2 (High)</option>
                                <option value="P3">P3 (Medium)</option>
                                <option value="P4">P4 (Low)</option>
                            </select>
                        </div>
                    </div>
                    <div className="modal-footer">
                        <button type="button" className="btn btn-secondary" onClick={onClose}>
                            Cancel
                        </button>
                        <button type="submit" className="btn btn-primary" disabled={!title.trim() || submitting}>
                            {submitting ? 'Creating...' : 'Create incident'}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}
