import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';

const RISK_META = {
    'read-only': { cls: 'chip chip-ok', label: 'Risk: read-only' },
    rollback: { cls: 'chip chip-warn', label: 'Risk: rollback' },
    modify: { cls: 'chip chip-warn', label: 'Risk: modify' },
    destructive: { cls: 'chip chip-critical', label: 'Risk: destructive' },
};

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
                <p>Ingest operational data, then select Run root cause analysis above to rank likely causes.</p>
            </div>
        );
    }

    return (
        <div className="hypothesis-list">
            {feedbackError && (
                <div className="banner banner-error" role="alert">
                    <span>{feedbackError}</span>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFeedbackError('')}>
                        Dismiss
                    </button>
                </div>
            )}

            {hypotheses.map((h) => {
                const conf = h.confidence_score;
                const confLevel = conf >= 0.7 ? 'high' : conf >= 0.4 ? 'medium' : 'low';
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
                    <article key={h.id} className={`card hypothesis-card rank-${h.rank}`}>
                        <div className="hypothesis-header">
                            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, flex: '1 1 260px' }}>
                                <div className="hypothesis-rank tabular" aria-label={`Rank ${h.rank}`}>
                                    #{h.rank}
                                </div>
                                <div style={{ flex: 1 }}>
                                    <h3 style={{ marginBottom: 6 }}>{h.title}</h3>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                        <span className="chip">
                                            {h.confidence_source === 'ai-enhanced' ? 'Model-assisted' : 'Rule-based'}
                                        </span>
                                        <span className="mono tabular" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                                            {(conf * 100).toFixed(0)}% confidence
                                        </span>
                                        {h.feedback_status && (
                                            <span className="chip chip-ok">
                                                Feedback: {h.feedback_status.replace('_', ' ')}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>

                            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                                <div className="confidence-bar" role="img" aria-label={`Confidence ${(conf * 100).toFixed(0)} percent`}>
                                    <div className={`confidence-fill ${confLevel}`} style={{ width: `${Math.min(Math.max(conf * 100, 0), 100)}%` }} />
                                </div>
                                <button
                                    type="button"
                                    className="btn btn-secondary btn-sm"
                                    aria-expanded={isExpanded}
                                    aria-label={isExpanded ? `Collapse details for ${h.title}` : `Expand details for ${h.title}`}
                                    onClick={() => setExpanded(isExpanded ? null : h.id)}
                                >
                                    {isExpanded ? 'Hide details' : 'Show details'}
                                </button>
                            </div>
                        </div>

                        <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                            {h.description}
                        </p>

                        <div style={{ display: 'flex', gap: 8, marginTop: 14, flexWrap: 'wrap' }}>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'confirmed' ? 'btn-active' : 'btn-secondary'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'confirmed'}
                                onClick={() => submitFeedback(h.id, 'confirmed')}
                            >
                                Confirm root cause
                            </button>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'incorrect' ? 'btn-danger' : 'btn-secondary'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'incorrect'}
                                onClick={() => submitFeedback(h.id, 'incorrect')}
                            >
                                Mark incorrect
                            </button>
                            <button
                                type="button"
                                className={`btn btn-sm ${h.feedback_status === 'false_positive' ? 'btn-danger' : 'btn-secondary'}`}
                                disabled={feedbackBusy[h.id]}
                                aria-pressed={h.feedback_status === 'false_positive'}
                                onClick={() => submitFeedback(h.id, 'false_positive')}
                            >
                                False positive
                            </button>
                        </div>

                        {isExpanded && (
                            <>
                                {Object.keys(breakdown).length > 0 && (
                                    <div className="detail-section">
                                        <div className="section-label">Signal breakdown</div>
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
                                                        <span className="mono tabular" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', textAlign: 'right' }}>
                                                            {typeof val === 'number' ? val.toFixed(0) : String(val)}
                                                        </span>
                                                    </div>
                                                );
                                            })}
                                        </div>
                                    </div>
                                )}

                                {evidence.length > 0 && (
                                    <div className="detail-section">
                                        <div className="section-label">Supporting evidence</div>
                                        <ul className="evidence-list">
                                            {evidence.map((e, i) => (
                                                <li key={i}>{typeof e === 'string' ? e : JSON.stringify(e)}</li>
                                            ))}
                                        </ul>
                                    </div>
                                )}

                                {h.suggested_fix && (
                                    <div className="detail-section">
                                        <div className="section-label">Suggested fix</div>
                                        <p style={{ fontSize: '0.875rem', color: 'var(--text-primary)', lineHeight: 1.55 }}>
                                            {h.suggested_fix}
                                        </p>
                                    </div>
                                )}

                                {h.auto_fix_snippet && (
                                    <div className="detail-section">
                                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
                                            <div className="section-label" style={{ marginBottom: 0 }}>Remediation snippet</div>
                                            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                                                {risk && <span className={risk.cls}>{risk.label}</span>}
                                                <button
                                                    type="button"
                                                    className="btn btn-secondary btn-sm"
                                                    onClick={() => copySnippet(h.id, h.auto_fix_snippet)}
                                                >
                                                    {copiedId === h.id ? 'Copied' : 'Copy snippet'}
                                                </button>
                                            </div>
                                        </div>
                                        <pre className="code-block">
                                            <code>{h.auto_fix_snippet}</code>
                                        </pre>
                                    </div>
                                )}

                                {h.why_not_reason && (
                                    <div className="detail-section">
                                        <div className="section-label">Why ranked lower</div>
                                        <p style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>
                                            {h.why_not_reason}
                                        </p>
                                    </div>
                                )}

                                <div
                                    className="mono tabular"
                                    style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--border)', display: 'flex', gap: 18, fontSize: '0.78rem', color: 'var(--text-muted)', flexWrap: 'wrap' }}
                                >
                                    <span>Deterministic score: {h.deterministic_score?.toFixed(1)}</span>
                                    <span>Model assisted: {h.llm_enhanced ? 'Yes' : 'No'}</span>
                                </div>
                            </>
                        )}
                    </article>
                );
            })}
        </div>
    );
}
