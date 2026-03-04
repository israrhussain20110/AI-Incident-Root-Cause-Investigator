import { useState, useRef } from 'react';
import { api } from '../api';

export default function IngestionPanel({ incidentId, onIngested }) {
    return (
        <div className="ingest-section">
            <LogIngestion incidentId={incidentId} onDone={onIngested} />
            <CommitIngestion incidentId={incidentId} onDone={onIngested} />
            <AlertIngestion incidentId={incidentId} onDone={onIngested} />
        </div>
    );
}

function LogIngestion({ incidentId, onDone }) {
    const [text, setText] = useState('');
    const [status, setStatus] = useState('');
    const [loading, setLoading] = useState(false);
    const fileRef = useRef(null);

    const submitText = async () => {
        if (!text.trim()) return;
        setLoading(true);
        try {
            const res = await api.ingestLogs(incidentId, { raw_text: text });
            setStatus(`✓ ${res.message}`);
            setText('');
            onDone();
        } catch (e) {
            setStatus(`✗ ${e.message}`);
        } finally {
            setLoading(false);
        }
    };

    const submitFile = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        setLoading(true);
        try {
            const res = await api.ingestLogsFile(incidentId, file);
            setStatus(`✓ ${res.message}`);
            onDone();
        } catch (err) {
            setStatus(`✗ ${err.message}`);
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="card ingest-card">
            <h3>📄 Logs</h3>
            <div className="form-group">
                <label>Paste raw logs</label>
                <textarea
                    className="textarea"
                    placeholder="2024-01-15 10:30:45 ERROR [nginx] 502 Bad Gateway..."
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    style={{ minHeight: 140, fontFamily: 'monospace', fontSize: '0.8rem' }}
                />
            </div>
            <button className="btn btn-primary btn-sm" onClick={submitText} disabled={loading || !text.trim()}>
                {loading ? <div className="spinner" /> : 'Ingest Logs'}
            </button>

            <div style={{ margin: '16px 0', textAlign: 'center', fontSize: '0.8rem', color: 'var(--text-muted)' }}>or</div>

            <div className="file-upload" onClick={() => fileRef.current.click()}>
                <input ref={fileRef} type="file" accept=".log,.txt,.json" onChange={submitFile} />
                <div style={{ fontSize: '1.5rem', marginBottom: 8 }}>📁</div>
                <div style={{ fontSize: '0.85rem' }}>Drop or click to upload log file</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 4 }}>.log, .txt, .json</div>
            </div>

            {status && <div style={{ marginTop: 12, fontSize: '0.8rem', color: status.startsWith('✓') ? 'var(--success)' : 'var(--error)' }}>{status}</div>}
        </div>
    );
}

function CommitIngestion({ incidentId, onDone }) {
    const [json, setJson] = useState('');
    const [status, setStatus] = useState('');
    const [loading, setLoading] = useState(false);

    const submit = async () => {
        setLoading(true);
        try {
            const commits = JSON.parse(json);
            const arr = Array.isArray(commits) ? commits : [commits];
            const res = await api.ingestCommits(incidentId, arr);
            setStatus(`✓ ${res.message}`);
            setJson('');
            onDone();
        } catch (e) {
            setStatus(`✗ ${e.message}`);
        } finally {
            setLoading(false);
        }
    };

    const sample = JSON.stringify([{
        sha: "abc1234567890",
        author: "dev@company.com",
        message: "Fix connection pool config",
        timestamp: new Date().toISOString(),
        files_changed: ["src/config.py"],
        diff_summary: "Changed max_pool from 10 to 50"
    }], null, 2);

    return (
        <div className="card ingest-card">
            <h3>📦 Git Commits</h3>
            <div className="form-group">
                <label>Paste JSON array of commits</label>
                <textarea
                    className="textarea"
                    placeholder={sample}
                    value={json}
                    onChange={(e) => setJson(e.target.value)}
                    style={{ minHeight: 200, fontFamily: 'monospace', fontSize: '0.8rem' }}
                />
            </div>
            <button className="btn btn-primary btn-sm" onClick={submit} disabled={loading || !json.trim()}>
                {loading ? <div className="spinner" /> : 'Ingest Commits'}
            </button>
            {status && <div style={{ marginTop: 12, fontSize: '0.8rem', color: status.startsWith('✓') ? 'var(--success)' : 'var(--error)' }}>{status}</div>}
        </div>
    );
}

function AlertIngestion({ incidentId, onDone }) {
    const [json, setJson] = useState('');
    const [status, setStatus] = useState('');
    const [loading, setLoading] = useState(false);

    const submit = async () => {
        setLoading(true);
        try {
            const alerts = JSON.parse(json);
            const arr = Array.isArray(alerts) ? alerts : [alerts];
            const res = await api.ingestAlerts(incidentId, arr);
            setStatus(`✓ ${res.message}`);
            setJson('');
            onDone();
        } catch (e) {
            setStatus(`✗ ${e.message}`);
        } finally {
            setLoading(false);
        }
    };

    const sample = JSON.stringify([{
        alert_name: "HighErrorRate",
        severity: "critical",
        source: "prometheus",
        timestamp: new Date().toISOString(),
        description: "Error rate > 50%",
        metric_value: 78.5,
        metric_name: "http_error_rate_percent"
    }], null, 2);

    return (
        <div className="card ingest-card">
            <h3>🔔 Alerts</h3>
            <div className="form-group">
                <label>Paste JSON array of alerts</label>
                <textarea
                    className="textarea"
                    placeholder={sample}
                    value={json}
                    onChange={(e) => setJson(e.target.value)}
                    style={{ minHeight: 200, fontFamily: 'monospace', fontSize: '0.8rem' }}
                />
            </div>
            <button className="btn btn-primary btn-sm" onClick={submit} disabled={loading || !json.trim()}>
                {loading ? <div className="spinner" /> : 'Ingest Alerts'}
            </button>
            {status && <div style={{ marginTop: 12, fontSize: '0.8rem', color: status.startsWith('✓') ? 'var(--success)' : 'var(--error)' }}>{status}</div>}
        </div>
    );
}
