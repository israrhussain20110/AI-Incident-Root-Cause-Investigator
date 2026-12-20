import { useEffect } from 'react';
import DiffViewer from './DiffViewer';
import { IconX } from './Icons';

/**
 * Right-hand slide-over inspector drawer showing exact commit diffs,
 * alert metrics, or full multiline log payloads when an engineer clicks
 * any evidence tag or timeline node.
 */
export default function EvidenceDrawer({ item, onClose, title = 'Evidence inspector' }) {
    useEffect(() => {
        if (!item) return undefined;
        const onKey = (e) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [item, onClose]);

    if (!item) return null;

    let files = [];
    if (item.files_changed) {
        try {
            files = Array.isArray(item.files_changed)
                ? item.files_changed
                : JSON.parse(item.files_changed);
        } catch {
            files = [];
        }
    }

    return (
        <div className="slide-drawer-overlay" onClick={onClose} role="presentation">
            <aside
                className="slide-drawer"
                role="dialog"
                aria-modal="true"
                aria-labelledby="evidence-drawer-title"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="modal-header">
                    <div>
                        <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                            {(item.kind || 'evidence').toUpperCase()}
                        </div>
                        <h2 id="evidence-drawer-title">{title}</h2>
                    </div>
                    <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        aria-label="Close evidence inspector"
                        onClick={onClose}
                    >
                        <IconX />
                        <span>Close</span>
                    </button>
                </div>

                <div className="slide-drawer-body">
                    {item.kind === 'commit' && (
                        <div style={{ display: 'grid', gap: 16 }}>
                            <div>
                                <div className="section-label">COMMIT</div>
                                <div className="mono" style={{ fontSize: '0.84rem', color: 'var(--sev-commit)', marginBottom: 4 }}>
                                    {item.sha}
                                </div>
                                <div style={{ fontWeight: 600, fontSize: '0.96rem', marginBottom: 6 }}>
                                    {item.message}
                                </div>
                                <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                                    {item.author} | {item.timestamp ? new Date(item.timestamp).toLocaleString() : 'No timestamp'}
                                </div>
                            </div>

                            {files.length > 0 && (
                                <div>
                                    <div className="section-label">FILES CHANGED ({files.length})</div>
                                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                                        {files.map((f, i) => (
                                            <span key={i} className="chip chip-commit">{f}</span>
                                        ))}
                                    </div>
                                </div>
                            )}

                            <div>
                                <div className="section-label">PATCH / DIFF SUMMARY</div>
                                <DiffViewer diff={item.diff_summary} />
                            </div>
                        </div>
                    )}

                    {item.kind === 'alert' && (
                        <div style={{ display: 'grid', gap: 14 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <span className={item.severity === 'critical' ? 'chip chip-critical' : 'chip chip-warn'}>
                                    {item.severity}
                                </span>
                                <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                                    {item.source}
                                </span>
                            </div>
                            <h3>{item.alert_name}</h3>
                            {item.description && (
                                <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>{item.description}</p>
                            )}
                            <div className="meta-list" style={{ border: '1px solid var(--border)', borderRadius: 'var(--radius-sm)', padding: 14 }}>
                                <div className="meta-row">
                                    <span className="meta-key">Triggered</span>
                                    <span className="meta-val tabular">{item.timestamp ? new Date(item.timestamp).toLocaleString() : 'Unknown'}</span>
                                </div>
                                {item.metric_name && (
                                    <div className="meta-row">
                                        <span className="meta-key">Metric</span>
                                        <span className="meta-val">{item.metric_name}</span>
                                    </div>
                                )}
                                {item.metric_value !== undefined && item.metric_value !== null && (
                                    <div className="meta-row">
                                        <span className="meta-key">Observed value</span>
                                        <span className="meta-val tabular">{String(item.metric_value)}</span>
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    {(item.kind === 'log' || item.kind === 'log_cluster' || item.kind === 'log_entry') && (
                        <div style={{ display: 'grid', gap: 12 }}>
                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                                {item.severity && (
                                    <span className={item.severity === 'ERROR' || item.severity === 'FATAL' ? 'chip chip-critical' : 'chip chip-warn'}>
                                        {item.severity}
                                    </span>
                                )}
                                {item.source && <span className="chip">{item.source}</span>}
                            </div>
                            {item.title && <h3>{item.title}</h3>}
                            {item.logs && item.logs.length > 0 ? (
                                <div className="code-panel">
                                    <div className="code-panel-head">
                                        <span>RAW LOG PAYLOAD</span>
                                        <span className="tabular">{item.logs.length} lines</span>
                                    </div>
                                    <pre className="code-block" style={{ maxHeight: '65vh' }}>
                                        {item.logs.map((l) => l.raw_text).join('\n')}
                                    </pre>
                                </div>
                            ) : (
                                <div className="code-panel">
                                    <div className="code-panel-head"><span>EVENT DETAIL</span></div>
                                    <pre className="code-block">{item.raw_text || item.description || 'No log payload.'}</pre>
                                </div>
                            )}
                        </div>
                    )}

                    {item.kind === 'note' && (
                        <div className="code-panel">
                            <div className="code-panel-head"><span>CITED EVIDENCE</span></div>
                            <pre className="code-block">{item.text}</pre>
                        </div>
                    )}
                </div>
            </aside>
        </div>
    );
}
