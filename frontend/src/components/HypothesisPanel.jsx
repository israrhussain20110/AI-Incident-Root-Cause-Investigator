import { useState, useEffect } from 'react';
import { api } from '../api';

export default function HypothesisPanel({ incidentId }) {
    const [hypotheses, setHypotheses] = useState([]);
    const [loading, setLoading] = useState(true);
    const [expanded, setExpanded] = useState(null);

    useEffect(() => {
        (async () => {
            setLoading(true);
            try {
                const data = await api.getHypotheses(incidentId);
                setHypotheses(data);
            } catch (e) {
                console.error(e);
            } finally {
                setLoading(false);
            }
        })();
    }, [incidentId]);

    if (loading) return <div className="empty-state"><div className="spinner" style={{ margin: '0 auto' }} /></div>;

    if (hypotheses.length === 0) {
        return (
            <div className="empty-state">
                <div className="icon">🎯</div>
                <h3>No hypotheses yet</h3>
                <p>Ingest data and run the analysis to generate root cause hypotheses.</p>
            </div>
        );
    }

    return (
        <div className="hypothesis-list">
            {hypotheses.map((h) => {
                const conf = h.confidence_score;
                const confLevel = conf >= 0.7 ? 'high' : conf >= 0.4 ? 'medium' : 'low';
                const isExpanded = expanded === h.id;

                let evidence = [];
                try { evidence = JSON.parse(h.supporting_evidence || '[]'); } catch { /* ignore invalid JSON */ }

                let breakdown = {};
                try { breakdown = JSON.parse(h.evidence_breakdown || '{}'); } catch { /* ignore invalid JSON */ }

                const maxBreakdownVal = Math.max(...Object.values(breakdown).map(v => typeof v === 'number' ? v : 0), 1);

                return (
                    <div key={h.id} className={`card hypothesis-card rank-${h.rank}`}>
                        <div className="hypothesis-header">
                            <div style={{ display: 'flex', alignItems: 'center', gap: 12, flex: 1 }}>
                                <div className="hypothesis-rank">{h.rank}</div>
                                <div style={{ flex: 1 }}>
                                    <h3 style={{ marginBottom: 4 }}>{h.title}</h3>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                        <span className={`source-badge ${h.confidence_source}`}>
                                            {h.confidence_source === 'ai-enhanced' ? '🤖 AI Enhanced' : '📐 Rule-Based'}
                                        </span>
                                        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                                            {(conf * 100).toFixed(0)}% confidence
                                        </span>
                                    </div>
                                </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                                <div className="confidence-bar">
                                    <div className={`confidence-fill ${confLevel}`} style={{ width: `${conf * 100}%` }} />
                                </div>
                                <button
                                    className="btn btn-secondary btn-sm"
                                    onClick={() => setExpanded(isExpanded ? null : h.id)}
                                >
                                    {isExpanded ? '▲' : '▼'}
                                </button>
                            </div>
                        </div>

                        <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
                            {h.description}
                        </p>

                        {isExpanded && (
                            <>
                                {/* Evidence Breakdown (Explainability Bars) */}
                                {Object.keys(breakdown).length > 0 && (
                                    <div className="evidence-section">
                                        <div className="section-label">📊 Evidence Breakdown</div>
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
                                                        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', width: 40, textAlign: 'right' }}>
                                                            {typeof val === 'number' ? val.toFixed(0) : val}
                                                        </span>
                                                    </div>
                                                );
                                            })}
                                        </div>
                                    </div>
                                )}

                                {/* Supporting Evidence */}
                                {evidence.length > 0 && (
                                    <div className="evidence-section">
                                        <div className="section-label">📌 Supporting Evidence</div>
                                        <ul className="evidence-list">
                                            {evidence.map((e, i) => <li key={i}>{typeof e === 'string' ? e : JSON.stringify(e)}</li>)}
                                        </ul>
                                    </div>
                                )}

                                {/* Suggested Fix */}
                                {h.suggested_fix && (
                                    <div className="fix-section" style={{ marginTop: 16 }}>
                                        <div className="section-label">🔧 Suggested Fix</div>
                                        <p style={{ fontSize: '0.85rem', color: 'var(--success)', lineHeight: 1.6 }}>
                                            {h.suggested_fix}
                                        </p>
                                    </div>
                                )}

                                {/* Auto-Fix Snippet */}
                                {h.auto_fix_snippet && (
                                    <div className="fix-section" style={{ marginTop: 16 }}>
                                        <div className="section-label" style={{ color: '#60A5FA' }}>⚡ Auto-Fix Snippet</div>
                                        <pre style={{
                                            background: '#111827',
                                            color: '#D1D5DB',
                                            padding: 12,
                                            borderRadius: 6,
                                            fontSize: '0.8rem',
                                            overflowX: 'auto',
                                            marginTop: 8,
                                            border: '1px solid #374151'
                                        }}>
                                            <code>{h.auto_fix_snippet}</code>
                                        </pre>
                                    </div>
                                )}

                                {/* Why Not (for non-rank-1) */}
                                {h.why_not_reason && (
                                    <div className="why-not-section">
                                        <div className="section-label">❓ Why Not Higher?</div>
                                        <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>
                                            {h.why_not_reason}
                                        </p>
                                    </div>
                                )}

                                {/* Score Details */}
                                <div style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid var(--border)', display: 'flex', gap: 16, fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                                    <span>Deterministic Score: {h.deterministic_score?.toFixed(1)}</span>
                                    <span>LLM Enhanced: {h.llm_enhanced ? 'Yes' : 'No'}</span>
                                </div>
                            </>
                        )}
                    </div>
                );
            })}
        </div>
    );
}
