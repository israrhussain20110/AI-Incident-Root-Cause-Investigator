import { useState, useRef } from 'react';
import { api } from '../api';
import { IconAlert, IconCommit, IconLog, IconUpload } from './Icons';

export default function IngestionPanel({ incidentId, onIngested }) {
    return (
        <div className="ingest-grid">
            <div className="ingest-full">
                <LogIngestion incidentId={incidentId} onDone={onIngested} />
            </div>
            <CommitIngestion incidentId={incidentId} onDone={onIngested} />
            <AlertIngestion incidentId={incidentId} onDone={onIngested} />
        </div>
    );
}

function LogIngestion({ incidentId, onDone }) {
    const [text, setText] = useState('');
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);
    const fileRef = useRef(null);

    const submitText = async () => {
        if (!text.trim()) return;
        setLoading(true);
        setStatus(null);
        try {
            const res = await api.ingestLogs(incidentId, { raw_text: text });
            setStatus({ ok: true, message: res.message });
            setText('');
            onDone();
        } catch (e) {
            setStatus({ ok: false, message: e.message });
        } finally {
            setLoading(false);
        }
    };

    const submitFile = async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        setLoading(true);
        setStatus(null);
        try {
            const res = await api.ingestLogsFile(incidentId, file);
            setStatus({ ok: true, message: res.message });
            onDone();
        } catch (err) {
            setStatus({ ok: false, message: err.message });
        } finally {
            setLoading(false);
            e.target.value = '';
        }
    };

    return (
        <section className="panel" aria-labelledby="ingest-logs-heading">
            <div className="panel-header">
                <h2 id="ingest-logs-heading" style={{ fontSize: '0.96rem', display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                    <IconLog />
                    <span>Application logs</span>
                </h2>
                <span className="mono" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                    JSON / ISO / Syslog / Nginx / Multiline stack traces
                </span>
            </div>
            <div className="panel-body">
                <div className="form-group">
                    <label htmlFor="log-text-input">Paste raw log lines</label>
                    <textarea
                        id="log-text-input"
                        className="textarea mono-input"
                        placeholder="2026-01-15T10:30:45Z ERROR [auth-service] Connection to database timed out after 3000ms"
                        value={text}
                        onChange={(e) => setText(e.target.value)}
                        style={{ minHeight: 140 }}
                    />
                </div>
                <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 14 }}>
                    <button
                        type="button"
                        className="btn btn-primary"
                        onClick={submitText}
                        disabled={loading || !text.trim()}
                    >
                        {loading ? 'Ingesting...' : 'Ingest logs'}
                    </button>
                    <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                        Duplicate lines are skipped automatically by SHA-256 hash.
                    </span>
                </div>

                <input
                    ref={fileRef}
                    id="log-file-input"
                    type="file"
                    accept=".log,.txt,.json"
                    onChange={submitFile}
                    className="sr-only"
                />
                <button
                    type="button"
                    className="file-upload-btn"
                    disabled={loading}
                    onClick={() => fileRef.current?.click()}
                >
                    <IconUpload />
                    <span>Upload log file (.log, .txt, .json)</span>
                </button>

                {status && (
                    <div
                        className={`banner ${status.ok ? 'banner-ok' : 'banner-error'}`}
                        role={status.ok ? 'status' : 'alert'}
                        style={{ marginTop: 12 }}
                    >
                        {status.message}
                    </div>
                )}
            </div>
        </section>
    );
}

function CommitIngestion({ incidentId, onDone }) {
    const [jsonText, setJsonText] = useState('');
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);

    const submit = async () => {
        setLoading(true);
        setStatus(null);
        try {
            const parsed = JSON.parse(jsonText);
            const arr = Array.isArray(parsed) ? parsed : [parsed];
            const res = await api.ingestCommits(incidentId, arr);
            setStatus({ ok: true, message: res.message });
            setJsonText('');
            onDone();
        } catch (e) {
            setStatus({ ok: false, message: e.message });
        } finally {
            setLoading(false);
        }
    };

    const sample = JSON.stringify([{
        sha: 'commit_sha_hex',
        author: 'email@example.com',
        message: 'Commit message summary',
        timestamp: '2026-01-15T10:25:00Z',
        files_changed: ['config/database.yaml'],
        diff_summary: 'Short diff summary',
    }], null, 2);

    return (
        <section className="panel" aria-labelledby="ingest-commits-heading">
            <div className="panel-header">
                <h2 id="ingest-commits-heading" style={{ fontSize: '0.96rem', display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                    <IconCommit />
                    <span>Git commits</span>
                </h2>
                <span className="mono" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>JSON</span>
            </div>
            <div className="panel-body">
                <div className="form-group">
                    <label htmlFor="commit-json-input">Array of commit objects</label>
                    <textarea
                        id="commit-json-input"
                        className="textarea mono-input"
                        placeholder={sample}
                        value={jsonText}
                        onChange={(e) => setJsonText(e.target.value)}
                        style={{ minHeight: 196 }}
                    />
                </div>
                <button
                    type="button"
                    className="btn btn-primary"
                    onClick={submit}
                    disabled={loading || !jsonText.trim()}
                >
                    {loading ? 'Ingesting...' : 'Ingest commits'}
                </button>
                {status && (
                    <div
                        className={`banner ${status.ok ? 'banner-ok' : 'banner-error'}`}
                        role={status.ok ? 'status' : 'alert'}
                        style={{ marginTop: 12 }}
                    >
                        {status.message}
                    </div>
                )}
            </div>
        </section>
    );
}

function AlertIngestion({ incidentId, onDone }) {
    const [jsonText, setJsonText] = useState('');
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);

    const submit = async () => {
        setLoading(true);
        setStatus(null);
        try {
            const parsed = JSON.parse(jsonText);
            const arr = Array.isArray(parsed) ? parsed : [parsed];
            const res = await api.ingestAlerts(incidentId, arr);
            setStatus({ ok: true, message: res.message });
            setJsonText('');
            onDone();
        } catch (e) {
            setStatus({ ok: false, message: e.message });
        } finally {
            setLoading(false);
        }
    };

    const sample = JSON.stringify([{
        alert_name: 'AlertName',
        severity: 'critical',
        source: 'prometheus',
        timestamp: '2026-01-15T10:30:00Z',
        description: 'Threshold exceeded description',
        metric_value: 0,
        metric_name: 'metric_name',
    }], null, 2);

    return (
        <section className="panel" aria-labelledby="ingest-alerts-heading">
            <div className="panel-header">
                <h2 id="ingest-alerts-heading" style={{ fontSize: '0.96rem', display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                    <IconAlert />
                    <span>Monitoring alerts</span>
                </h2>
                <span className="mono" style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>JSON</span>
            </div>
            <div className="panel-body">
                <div className="form-group">
                    <label htmlFor="alert-json-input">Array of alert objects</label>
                    <textarea
                        id="alert-json-input"
                        className="textarea mono-input"
                        placeholder={sample}
                        value={jsonText}
                        onChange={(e) => setJsonText(e.target.value)}
                        style={{ minHeight: 196 }}
                    />
                </div>
                <button
                    type="button"
                    className="btn btn-primary"
                    onClick={submit}
                    disabled={loading || !jsonText.trim()}
                >
                    {loading ? 'Ingesting...' : 'Ingest alerts'}
                </button>
                {status && (
                    <div
                        className={`banner ${status.ok ? 'banner-ok' : 'banner-error'}`}
                        role={status.ok ? 'status' : 'alert'}
                        style={{ marginTop: 12 }}
                    >
                        {status.message}
                    </div>
                )}
            </div>
        </section>
    );
}
