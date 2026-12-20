import { useEffect, useMemo, useRef, useState } from 'react';
import { IconSearch } from './Icons';

/**
 * Keyboard-first Cmd+K / Ctrl+K command palette across navigation,
 * theme/density toggles, and live incidents.
 */
export default function CommandPalette({ open, onClose, actions = [], incidents = [] }) {
    if (!open) return null;
    return <CommandPaletteDialog onClose={onClose} actions={actions} incidents={incidents} />;
}

function CommandPaletteDialog({ onClose, actions, incidents }) {
    const [query, setQuery] = useState('');
    const [activeIdx, setActiveIdx] = useState(0);
    const inputRef = useRef(null);

    useEffect(() => {
        inputRef.current?.focus();
    }, []);

    const items = useMemo(() => {
        const q = query.trim().toLowerCase();
        const actItems = actions
            .filter((a) => !q || a.label.toLowerCase().includes(q) || (a.keywords || '').toLowerCase().includes(q))
            .map((a) => ({ ...a, group: 'Actions' }));
        const incItems = incidents
            .filter((inc) => !q || inc.title.toLowerCase().includes(q) || inc.id.toLowerCase().includes(q))
            .slice(0, 8)
            .map((inc) => ({
                id: `inc-${inc.id}`,
                label: inc.title,
                hint: `${inc.severity} / ${inc.status}`,
                group: 'Incidents',
                run: () => inc.onOpen(),
            }));
        return [...actItems, ...incItems];
    }, [query, actions, incidents]);

    useEffect(() => {
        const onKey = (e) => {
            if (e.key === 'Escape') {
                e.preventDefault();
                onClose();
            } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActiveIdx((i) => Math.min(i + 1, Math.max(items.length - 1, 0)));
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActiveIdx((i) => Math.max(i - 1, 0));
            } else if (e.key === 'Enter' && items[activeIdx]) {
                e.preventDefault();
                items[activeIdx].run();
                onClose();
            }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [items, activeIdx, onClose]);

    let lastGroup = '';

    return (
        <div className="palette-overlay" onClick={onClose} role="presentation">
            <div
                className="palette"
                role="dialog"
                aria-modal="true"
                aria-label="Command palette"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="palette-input-wrap">
                    <IconSearch />
                    <label htmlFor="cmd-palette-input" className="sr-only">Search commands and incidents</label>
                    <input
                        ref={inputRef}
                        id="cmd-palette-input"
                        className="palette-input"
                        placeholder="Type a command or search incidents..."
                        value={query}
                        onChange={(e) => { setQuery(e.target.value); setActiveIdx(0); }}
                    />
                    <span className="kbd">ESC</span>
                </div>

                <div className="palette-list" role="listbox">
                    {items.length === 0 ? (
                        <div style={{ padding: '20px 16px', color: 'var(--text-muted)', fontSize: '0.86rem', textAlign: 'center' }}>
                            No matching commands or incidents.
                        </div>
                    ) : (
                        items.map((item, idx) => {
                            const showGroup = item.group !== lastGroup;
                            lastGroup = item.group;
                            return (
                                <div key={item.id}>
                                    {showGroup && <div className="palette-group-label">{item.group.toUpperCase()}</div>}
                                    <button
                                        type="button"
                                        role="option"
                                        aria-selected={idx === activeIdx}
                                        className={`palette-item ${idx === activeIdx ? 'active' : ''}`}
                                        onMouseEnter={() => setActiveIdx(idx)}
                                        onClick={() => { item.run(); onClose(); }}
                                    >
                                        <span>{item.label}</span>
                                        {item.hint && (
                                            <span className="mono" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                                                {item.hint}
                                            </span>
                                        )}
                                    </button>
                                </div>
                            );
                        })
                    )}
                </div>
            </div>
        </div>
    );
}
