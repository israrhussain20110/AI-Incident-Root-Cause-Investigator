import { useMemo, useRef, useState } from 'react';

const BUCKETS = 36;
const VIEW_W = 800;
const VIEW_H = 72;

/**
 * Synchronized SVG incident time-axis scrubber.
 * Plots error log density bars, commit vertical ticks, and alert diamond markers.
 * Supports click-and-drag window selection and cross-hover highlighting.
 */
export default function TimelineScrubber({
    events = [],
    timeRange = null,
    onTimeRangeChange,
    hoveredEventId = null,
    onHoverEvent,
    onSelectEvent,
}) {
    const svgRef = useRef(null);
    const [dragStartX, setDragStartX] = useState(null);
    const [dragCurrentX, setDragCurrentX] = useState(null);

    const model = useMemo(() => {
        if (!events.length) return null;
        const times = events.map((e) => new Date(e.timestamp).getTime()).filter((t) => !Number.isNaN(t));
        if (!times.length) return null;
        let minT = Math.min(...times);
        let maxT = Math.max(...times);
        if (maxT <= minT) {
            minT -= 60_000;
            maxT += 60_000;
        }
        const span = maxT - minT;
        const pad = span * 0.04;
        minT -= pad;
        maxT += pad;
        const total = maxT - minT;

        const bins = new Array(BUCKETS).fill(0);
        const commits = [];
        const alerts = [];

        events.forEach((evt) => {
            const t = new Date(evt.timestamp).getTime();
            if (Number.isNaN(t)) return;
            const ratio = Math.min(Math.max((t - minT) / total, 0), 1);
            const x = ratio * VIEW_W;
            if (evt.event_type === 'commit') {
                commits.push({ id: evt.id, x, title: evt.title, t });
            } else if (evt.event_type === 'alert') {
                alerts.push({ id: evt.id, x, title: evt.title, t });
            } else {
                const idx = Math.min(Math.floor(ratio * BUCKETS), BUCKETS - 1);
                const weight = evt.metadata?.entry_count || 1;
                bins[idx] += weight;
            }
        });

        const maxBin = Math.max(...bins, 1);
        return { minT, maxT, total, bins, maxBin, commits, alerts };
    }, [events]);

    if (!model) return null;

    const toSvgX = (clientX) => {
        const rect = svgRef.current?.getBoundingClientRect();
        if (!rect || rect.width === 0) return 0;
        return Math.min(Math.max(((clientX - rect.left) / rect.width) * VIEW_W, 0), VIEW_W);
    };

    const handlePointerDown = (e) => {
        if (e.target.dataset?.eventId) return;
        const x = toSvgX(e.clientX);
        setDragStartX(x);
        setDragCurrentX(x);
    };

    const handlePointerMove = (e) => {
        if (dragStartX === null) return;
        setDragCurrentX(toSvgX(e.clientX));
    };

    const handlePointerUp = () => {
        if (dragStartX === null || dragCurrentX === null) return;
        const left = Math.min(dragStartX, dragCurrentX);
        const right = Math.max(dragStartX, dragCurrentX);
        setDragStartX(null);
        setDragCurrentX(null);
        if (right - left >= 10 && onTimeRangeChange) {
            const start = model.minT + (left / VIEW_W) * model.total;
            const end = model.minT + (right / VIEW_W) * model.total;
            onTimeRangeChange([start, end]);
        }
    };

    const activeLeft =
        dragStartX !== null && dragCurrentX !== null
            ? Math.min(dragStartX, dragCurrentX)
            : timeRange
                ? ((timeRange[0] - model.minT) / model.total) * VIEW_W
                : null;
    const activeRight =
        dragStartX !== null && dragCurrentX !== null
            ? Math.max(dragStartX, dragCurrentX)
            : timeRange
                ? ((timeRange[1] - model.minT) / model.total) * VIEW_W
                : null;

    const fmtTick = (ms) => new Date(ms).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const barW = VIEW_W / BUCKETS;

    return (
        <section className="scrubber-panel" aria-label="Synchronized incident timeline scrubber">
            <div className="scrubber-head">
                <div className="scrubber-legend">
                    <strong style={{ color: 'var(--text-primary)', fontSize: '0.82rem' }}>Event density</strong>
                    <span className="scrubber-legend-item">
                        <span className="dot dot-critical" aria-hidden="true" /> Logs
                    </span>
                    <span className="scrubber-legend-item">
                        <span className="dot" style={{ background: 'var(--sev-commit)' }} aria-hidden="true" /> Commits ({model.commits.length})
                    </span>
                    <span className="scrubber-legend-item">
                        <span className="dot dot-warn" aria-hidden="true" /> Alerts ({model.alerts.length})
                    </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    {timeRange ? (
                        <>
                            <span className="mono tabular" style={{ fontSize: '0.74rem', color: 'var(--accent-text)' }}>
                                Window: {fmtTick(timeRange[0])} to {fmtTick(timeRange[1])}
                            </span>
                            <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                style={{ minHeight: 30, padding: '0 10px', fontSize: '0.74rem' }}
                                onClick={() => onTimeRangeChange?.(null)}
                            >
                                Reset window
                            </button>
                        </>
                    ) : (
                        <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                            Drag across axis to slice time window
                        </span>
                    )}
                </div>
            </div>

            <svg
                ref={svgRef}
                className="scrubber-svg"
                viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
                preserveAspectRatio="none"
                onMouseDown={handlePointerDown}
                onMouseMove={handlePointerMove}
                onMouseUp={handlePointerUp}
                onMouseLeave={handlePointerUp}
                role="img"
                aria-label="Timeline histogram plotting log spikes, commits, and alerts"
            >
                {/* Baseline */}
                <line x1="0" y1={VIEW_H - 12} x2={VIEW_W} y2={VIEW_H - 12} stroke="var(--border)" strokeWidth="1" />

                {/* Selected window overlay */}
                {activeLeft !== null && activeRight !== null && activeRight > activeLeft && (
                    <rect
                        x={activeLeft}
                        y="0"
                        width={activeRight - activeLeft}
                        height={VIEW_H - 12}
                        fill="var(--accent-bg)"
                        stroke="var(--accent)"
                        strokeWidth="1"
                    />
                )}

                {/* Log density bars */}
                {model.bins.map((count, i) => {
                    if (count <= 0) return null;
                    const h = Math.max(6, (count / model.maxBin) * (VIEW_H - 22));
                    return (
                        <rect
                            key={i}
                            x={i * barW + 2}
                            y={VIEW_H - 12 - h}
                            width={Math.max(barW - 4, 3)}
                            height={h}
                            rx="1"
                            fill="var(--sev-critical)"
                            opacity="0.72"
                        />
                    );
                })}

                {/* Commit vertical ticks */}
                {model.commits.map((c) => {
                    const isHovered = hoveredEventId === c.id;
                    return (
                        <g
                            key={c.id}
                            style={{ cursor: 'pointer' }}
                            onMouseEnter={() => onHoverEvent?.(c.id)}
                            onMouseLeave={() => onHoverEvent?.(null)}
                            onClick={() => onSelectEvent?.(c.id)}
                        >
                            <line
                                data-event-id={c.id}
                                x1={c.x}
                                y1="6"
                                x2={c.x}
                                y2={VIEW_H - 12}
                                stroke="var(--sev-commit)"
                                strokeWidth={isHovered ? 3.5 : 2}
                            />
                            <circle
                                data-event-id={c.id}
                                cx={c.x}
                                cy="8"
                                r={isHovered ? 6 : 4}
                                fill="var(--sev-commit)"
                            >
                                <title>{c.title}</title>
                            </circle>
                        </g>
                    );
                })}

                {/* Alert diamond markers */}
                {model.alerts.map((a) => {
                    const isHovered = hoveredEventId === a.id;
                    const sz = isHovered ? 7 : 5;
                    const cy = VIEW_H - 12;
                    return (
                        <polygon
                            key={a.id}
                            data-event-id={a.id}
                            points={`${a.x},${cy - sz} ${a.x + sz},${cy} ${a.x},${cy + sz} ${a.x - sz},${cy}`}
                            fill="var(--sev-warn)"
                            style={{ cursor: 'pointer' }}
                            onMouseEnter={() => onHoverEvent?.(a.id)}
                            onMouseLeave={() => onHoverEvent?.(null)}
                            onClick={() => onSelectEvent?.(a.id)}
                        >
                            <title>{a.title}</title>
                        </polygon>
                    );
                })}
            </svg>

            <div className="scrubber-axis tabular">
                <span>{fmtTick(model.minT)}</span>
                <span>{fmtTick(model.minT + model.total / 2)}</span>
                <span>{fmtTick(model.maxT)}</span>
            </div>
        </section>
    );
}
