import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';
import { IconCheck, IconChevron, IconCopy, IconX } from './Icons';

const RISK_META = {
    'read-only': { cls: 'chip chip-ok', label: 'SAFE / READ-ONLY' },
    rollback: { cls: 'chip chip-warn', label: 'REVIEW / ROLLBACK' },
    modify: { cls: 'chip chip-warn', label: 'REVIEW / MODIFY' },
    destructive: { cls: 'chip chip-critical', label: 'CAUTION / DESTRUCTIVE' },
};

function ConfidenceGauge({ score }) {
    const pct = Math.round(Math.min(Math.max(score * 100, 0), 100));
    const r = 17;
    const circ = 2 * Math.PI * r;
    const offset = circ * (1 - pct / 100);
    const stroke = pct >= 70 ? '#34d399' : pct >= 40 ? '#fbbf24' : '#f87171';

    return (
        <div className="gauge-wrap" role="img" aria-label={`${pct} percent confidence`}>
            <svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">
                <circle cx="22" cy="22" r={r} fill="none" stroke="#222938" strokeWidth="3.5" />
                <circle
                    cx="22"
                    cy="22"
                    r={r}
                    fill="none"
                    stroke={stroke}
                    strokeWidth="3.5"
                    strokeLinecap="round"
                    strokeDasharray={circ}
                    strokeDashoffset={offset}
                    transform="rotate(-90 22 22)"
                />
                <text
                    x="22"
                    y="26"
                    textAnchor="middle"
                    fill="#f1f5f9"
                    fontSize="11"
                    fontWeight="600"
                    fontFamily="IBM Plex Mono, ui-monospace, monospace"
                >
                    {pct}%
                </text>
            </svg>
        </div>
    );
}

export default function HypothesisPanel({ incidentId }) {
    const [hypotheses, setHypotheses] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [expanded, setExpanded] = useState(null);
    const [copiedId, setCopiedId] = useState(null);
    const [feedbackBusy, setFeedbackBusy] = useState({});
    const [feedbackError, setFeedbackError] = useState('');

    const load = useCallback(async () => {
        setLoading(true);
        setError('');
        try {
            const data = await api.getHypotheses(incidentId);
            setHypotheses(data);
            if (data.length > 0) setExpanded((cur) => cur ?? data[0].id);
        } catch (e) {
            setError(e.message || 'Failed to load hypotheses.');
        } finally {
            setLoading(false);
        }
    }, [incidentId]);

    useEffect(() => { load(); }, [load]);

    const copySnippet = (id, snippet) => {
        navigator.clipboard?.writeText(snippet).then(() => {
            setCopiedId(id);
            setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1500);
        }).catch(() => { /* clipboard unavailable */ });
    };

    const submitFeedback = async (hypothesisId, status) => {
        setFeedbackBusy((prev) => ({ ...prev, [hypothesisId]: true }));
        setFeedbackError('');
        try {
            const updated = await api.submitHypothesisFeedback(incidentId, hypothesisId, { status });
            setHypotheses((prev) => prev.map((h) => (h.id === hypothesisId ? updated : h)));
        } catch (err) {
            setFeedbackError(`Feedback update failed: ${err.message}`);
        } finally {
            setFeedbackBusy((prev) => ({ ...prev, [hypothesisId]: false }));
        }
    };

    if (loading) {
        return (
            <div className="state-panel" role="status" aria-live="polite">
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                    <span className="spinner" aria-hidden="true" />
                    <span>Loading root cause hypotheses...</span>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="state-panel" role="alert">
                <h3>Could not load hypotheses</h3>
                <p>{error}</p>
                <button type="button" className="btn btn-secondary" onClick={load}>Retry</button>
            </div>
        );
    }

    if (hypotheses.length === 0) {
        return (
            <div className="state-panel">
                <h3>No hypotheses generated yet</h3>
                <p>Ingest operational data, then select Run root cause analysis to score and rank probable causes.</p>
            </div>
        );
    }

    return (
        <div className="hypothesis-list">
            {feedbackError && (
                <div className="banner banner-error" role="alert">
                    <span>{feedbackError}</span>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFeedbackError('')}>
                        Dismiss
                    </button>
                </div>
            )}

            {hypotheses.map((h) => {
                const isExpanded = expanded === h.id;
                const risk = RISK_META[h.risk_level] || null;

                let evidence = [];
                try { evidence = JSON.parse(h.supporting_evidence || '[]'); } catch { /* ignore invalid JSON */ }

                let breakdown = {};
                try { breakdown = JSON.parse(h.evidence_breakdown || '{}'); } catch { /* ignore invalid JSON */ }

                const maxBreakdownVal = Math.max(
                    ...Object.values(breakdown).map((v) => (typeof v === 'number' ? v : 0)),
                    1
                );

                return (
                    <article key={h.id} className={`hypothesis-card rank-${h.rank}`}>
                        <div className="hypothesis-top">
                            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, flex: '1 1 260px' }}>
                                <span className="rank-badge tabular">#{h.rank}</span>
                                <div style={{ flex: 1 }}>
                                    <h3 style={{ marginBottom: 6 }}>{h.title}</h3>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                        <span className={h.confidence_source === 'ai-enhanced' ? 'chip chip-commit' : 'chip'}>
                                            {h.confidence_source === 'ai-enhanced' ? 'Model-assisted' : 'Rule-based'}
                                        </span>
                                        <span className="mono tabular" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                            Det. score: {h.deterministic_score?.toFixed(1)}
                                        </span>
                                        {h.feedback_status && (
                                            <span className={h.feedback_status === 'confirmed' ? 'chip chip-ok' : 'chip chip-critical'}>
                                                {h.feedback_status.replace('_', ' ')}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>

                            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                                <ConfidenceGauge score={h.confidence_score} />
                                <button
                                    type="button"
                                    className="btn btn-secondary btn-sm"
                                    aria-expanded={isExpanded}
                                    aria-label={isExpanded ? `Collapse details for ${h.title}` : `Expand details for ${h.title}`}
                                    onClick={() => setExpanded(isExpanded ? null : h.id)}
                                >
                                    <span>{isExpanded ? 'Collapse' : 'Details'}</span>
                                    <IconChevron
                                        width={14}
                                        height={14}
                                        style={{ transform: isExpanded ? 'rotate(180deg)' : 'none', transition: 'transform 0.15s ease' }}
                                    />
                                </button>
                            </div>
                        </div>

                        <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                            {h.description}
                        </p>

                        <div style={{ display: 'flex', gap: 8, marginTop: 14, flexWrap: 'wrap' }}>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'confirmed' ? 'btn-active' : 'btn-ghost'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'confirmed'}
                                onClick={() => submitFeedback(h.id, 'confirmed')}
                            >
                                <IconCheck width={14} height={14} />
                                <span>Confirm root cause</span>
                            </button>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'incorrect' ? 'btn-danger' : 'btn-ghost'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'incorrect'}
                                onClick={() => submitFeedback(h.id, 'incorrect')}
                            >
                                <IconX width={14} height={14} />
                                <span>Incorrect</span>
                            </button>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'false_positive' ? 'btn-danger' : 'btn-ghost'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'false_positive'}
                                onClick={() => submitFeedback(h.id, 'false_positive')}
                            >
                                <span>False positive</span>
                            </button>
                        </div>

                        {isExpanded && (
                            <>
                                {Object.keys(breakdown).length > 0 && (
                                    <div className="detail-section">
                                        <div className="section-label">SIGNAL BREAKDOWN</div>
                                        <div className="explainability-bars">
                                            {Object.entries(breakdown).map(([key, val]) => {
                                                const numVal = typeof val === 'number' ? val : 0;
                                                const pct = numVal > 0 ? (numVal / maxBreakdownVal) * 100 : 0;
                                                return (
                                                    <div key={key} className="explain-bar">
                                                        <span className="bar-label">{key.replace(/_/g, ' ')}</span>
                                                        <div className="bar-track">
                                                            <div className="bar-fill" style={{ width: `${pct}%` }} />
                                                        </div>
                                                        <span className="mono tabular" style={{ fontSize: '0.78rem', color: 'var(--text-primary)', textAlign: 'right' }}>
                                                            {typeof val === 'number' ? val.toFixed(1) : String(val)}
                                                        </span>
                                                    </div>
                                                );
                                            })}
                                        </div>
                                    </div>
                                )}

                                {evidence.length > 0 && (
                                    <div className="detail-section">
                                        <div className="section-label">SUPPORTING EVIDENCE</div>
                                        <ul className="evidence-list">
                                            {[...new Set(evidence.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))))].map((item, i) => (
                                                <li key={i} className="mono" style={{ fontSize: '0.8rem' }}>{item}</li>
                                            ))}
                                        </ul>
                                    </div>
                                )}

                                {h.suggested_fix && (
                                    <div className="detail-section">
                                        <div className="section-label">SUGGESTED REMEDIATION</div>
                                        <p style={{ fontSize: '0.9rem', color: 'var(--text-primary)', lineHeight: 1.55 }}>
                                            {h.suggested_fix}
                                        </p>
                                    </div>
                                )}

                                {h.auto_fix_snippet && (
                                    <div className="detail-section">
                                        <div className="code-panel">
                                            <div className="code-panel-head">
                                                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                                    <span>REMEDIATION SNIPPET</span>
                                                    {risk && <span className={risk.cls}>{risk.label}</span>}
                                                </div>
                                                <button
                                                    type="button"
                                                    className="btn btn-ghost btn-sm"
                                                    style={{ minHeight: 32, padding: '0 10px', fontSize: '0.75rem' }}
                                                    onClick={() => copySnippet(h.id, h.auto_fix_snippet)}
                                                >
                                                    <IconCopy width={13} height={13} />
                                                    <span>{copiedId === h.id ? 'Copied' : 'Copy'}</span>
                                                </button>
                                            </div>
                                            <pre className="code-block">
                                                <code>{h.auto_fix_snippet}</code>
                                            </pre>
                                        </div>
                                    </div>
                                )}

                                {h.why_not_reason && (
                                    <div className="detail-section">
                                        <div className="section-label">WHY RANKED LOWER</div>
                                        <p style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>
                                            {h.why_not_reason}
                                        </p>
                                    </div>
                                )}
                            </>
                        )}
                    </article>
                );
            })}
        </div>
    );
}
