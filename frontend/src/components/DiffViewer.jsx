/**
 * Lightweight unified diff viewer that highlights additions, deletions,
 * hunk headers, and risky SRE config keywords (max_connections, timeout, etc.).
 */

const RISKY_RE = /\b(max_connections|pool_size|max_pool|timeout|retry|secret|jwt_secret|heap|memory|oom|eviction|upstream|rate_limit|circuit_breaker)\b/gi;

function highlightRisky(text) {
    const parts = [];
    let lastIndex = 0;
    const re = new RegExp(RISKY_RE.source, 'gi');
    let match;
    while ((match = re.exec(text)) !== null) {
        if (match.index > lastIndex) parts.push(text.slice(lastIndex, match.index));
        parts.push(
            <mark key={match.index} className="diff-risk-hit">
                {match[0]}
            </mark>
        );
        lastIndex = re.lastIndex;
    }
    if (lastIndex < text.length) parts.push(text.slice(lastIndex));
    return parts.length ? parts : text;
}

export default function DiffViewer({ diff }) {
    if (!diff || !diff.trim()) {
        return <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>No diff summary recorded for this commit.</p>;
    }

    const lines = diff.split('\n');
    return (
        <div className="diff-viewer" role="region" aria-label="Commit diff summary">
            {lines.map((line, i) => {
                let cls = 'diff-line';
                if (line.startsWith('@@')) cls += ' hunk';
                else if (line.startsWith('+') && !line.startsWith('+++')) cls += ' add';
                else if (line.startsWith('-') && !line.startsWith('---')) cls += ' del';
                else if (line.endsWith(':') && !line.includes(' ')) cls += ' file';
                return (
                    <div key={i} className={cls}>
                        {highlightRisky(line)}
                    </div>
                );
            })}
        </div>
    );
}
