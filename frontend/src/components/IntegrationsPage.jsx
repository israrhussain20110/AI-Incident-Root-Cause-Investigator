import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';

const CONNECTOR_PROVIDERS = [
    {
        id: 'elasticsearch',
        name: 'Elasticsearch',
        description: 'Pulls error logs from an Elasticsearch index within the incident lookback window.',
        docsLink: 'https://www.elastic.co/guide/en/elasticsearch/reference/current/rest-apis.html',
        envVars: ['ELASTICSEARCH_URL', 'ELASTICSEARCH_TOKEN', 'ELASTICSEARCH_INDEX'],
        testable: true,
    },
    {
        id: 'loki',
        name: 'Grafana Loki',
        description: 'Queries LogQL streams around the alert timestamp with cursor pagination.',
        docsLink: 'https://grafana.com/docs/loki/latest/reference/api/',
        envVars: ['LOKI_URL', 'LOKI_TOKEN', 'LOKI_DEFAULT_QUERY'],
        testable: true,
    },
    {
        id: 'github',
        name: 'GitHub',
        description: 'Fetches recent commits, changed files, and bounded patch hunks from configured repositories.',
        docsLink: 'https://docs.github.com/en/rest',
        envVars: ['GITHUB_TOKEN', 'GITHUB_REPOS', 'GITHUB_REPO_SERVICES'],
        testable: true,
    },
    {
        id: 'slack',
        name: 'Slack Webhook',
        description: 'Posts P1/alert notifications and completed root cause summaries to a channel.',
        docsLink: 'https://api.slack.com/messaging/webhooks',
        envVars: ['SLACK_WEBHOOK_URL'],
        testable: false,
    },
];

export default function IntegrationsPage() {
    const [integrations, setIntegrations] = useState(null);
    const [testing, setTesting] = useState({});
    const [testResults, setTestResults] = useState({});
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');

    const fetchStatus = useCallback(async () => {
        setLoading(true);
        setError('');
        try {
            const data = await api.getIntegrations();
            setIntegrations(data.integrations);
        } catch (err) {
            setError(err.message || 'Failed to load integration status.');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { fetchStatus(); }, [fetchStatus]);

    const handleTest = async (provider) => {
        setTesting((prev) => ({ ...prev, [provider]: true }));
        setTestResults((prev) => ({ ...prev, [provider]: null }));
        try {
            const result = await api.testIntegration(provider);
            setTestResults((prev) => ({ ...prev, [provider]: result }));
        } catch (err) {
            setTestResults((prev) => ({
                ...prev,
                [provider]: { status: 'error', message: err.message },
            }));
        } finally {
            setTesting((prev) => ({ ...prev, [provider]: false }));
        }
    };

    if (loading) {
        return (
            <div className="state-panel" role="status" aria-live="polite">
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
                    <span className="spinner" aria-hidden="true" />
                    <span>Loading integration configuration...</span>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="state-panel" role="alert">
                <h3>Could not load integrations</h3>
                <p>{error}</p>
                <button type="button" className="btn btn-secondary" onClick={fetchStatus}>Retry</button>
            </div>
        );
    }

    const llm = integrations?.llm || {};
    const llmResult = testResults.llm;

    return (
        <div>
            <div className="page-header">
                <div>
                    <h1>Integrations</h1>
                    <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginTop: 4, maxWidth: 640 }}>
                        Configure the inference provider, log backends, repository access, and webhook receivers. All secrets remain server-side in environment variables.
                    </p>
                </div>
                <span className="mono" style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                    Lookback window: {integrations?.lookback_window_minutes ?? 30} min
                </span>
            </div>

            <div
                className={`banner ${integrations?.log_connector_active ? 'banner-ok' : 'banner-warn'}`}
                style={{ marginBottom: 20 }}
            >
                <span>
                    {integrations?.log_connector_active
                        ? 'Log connector active. AlertManager incidents pull logs automatically.'
                        : 'No external log backend configured. Set ELASTICSEARCH_URL or LOKI_URL to pull production logs automatically.'}
                </span>
            </div>

            {/* Primary inference engine panel (distinct hierarchy per R-14) */}
            <section className="card integrations-primary" aria-labelledby="llm-heading">
                <div className="card-header">
                    <div>
                        <h2 id="llm-heading">LLM Inference Provider (OpenRouter / OpenAI / DeepSeek)</h2>
                        <div style={{ marginTop: 6 }}>
                            <StatusIndicator configured={Boolean(llm.configured)} />
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                        <button
                            type="button"
                            className="btn btn-primary"
                            disabled={testing.llm}
                            onClick={() => handleTest('llm')}
                        >
                            {testing.llm ? 'Testing connection...' : 'Test LLM connection'}
                        </button>
                        <a
                            href="https://openrouter.ai/docs/quickstart"
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-secondary"
                        >
                            OpenRouter docs
                        </a>
                    </div>
                </div>
                <div className="card-body">
                    <div
                        className="mono"
                        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, fontSize: '0.82rem', color: 'var(--text-secondary)' }}
                    >
                        <div><span style={{ color: 'var(--text-muted)' }}>Provider:</span> {llm.provider || 'Not set'}</div>
                        <div><span style={{ color: 'var(--text-muted)' }}>Primary model:</span> {llm.model || 'Not set'}</div>
                        <div><span style={{ color: 'var(--text-muted)' }}>Fast model:</span> {llm.fast_model || 'Same as primary'}</div>
                        <div><span style={{ color: 'var(--text-muted)' }}>Endpoint:</span> {llm.base_url || 'Not set'}</div>
                        <div>
                            <span style={{ color: 'var(--text-muted)' }}>Fallback chain:</span>{' '}
                            {llm.fallback_models?.length ? llm.fallback_models.join(', ') : 'None configured'}
                        </div>
                    </div>

                    {!llm.configured && (
                        <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: 12 }}>
                            Set <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_API_KEY</code> (with optional <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_MODEL</code> and <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_FALLBACK_MODELS</code>) or <code style={{ color: 'var(--text-primary)' }}>LLM_API_KEY</code> in the backend environment. Without a key, analysis uses deterministic rules only.
                        </p>
                    )}

                    {llmResult && (
                        <div
                            className={`banner ${llmResult.status === 'ok' ? 'banner-ok' : 'banner-error'}`}
                            role={llmResult.status === 'ok' ? 'status' : 'alert'}
                            style={{ marginTop: 14 }}
                        >
                            {llmResult.status === 'ok'
                                ? `Connected to ${llmResult.provider} (${llmResult.model}).`
                                : `Connection failed: ${llmResult.message || `HTTP ${llmResult.http_status}`}`}
                        </div>
                    )}
                </div>
            </section>

            {/* Connectors list (dense horizontal rows rather than identical cards) */}
            <h2 style={{ marginBottom: 12 }}>Data connectors and notifications</h2>
            <div className="integrations-rows" style={{ marginBottom: 28 }}>
                {CONNECTOR_PROVIDERS.map((provider) => {
                    const details = integrations?.[provider.id] || {};
                    const configured = Boolean(details.configured);
                    const result = testResults[provider.id];
                    const isTesting = Boolean(testing[provider.id]);

                    return (
                        <div key={provider.id} className="connector-row">
                            <div>
                                <div style={{ fontWeight: 600, fontSize: '0.95rem', marginBottom: 4 }}>
                                    {provider.name}
                                </div>
                                <StatusIndicator configured={configured} />
                            </div>

                            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                                <p style={{ marginBottom: 6 }}>{provider.description}</p>
                                <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                                    {configured ? (
                                        <>
                                            {provider.id === 'elasticsearch' && `URL: ${details.url || 'Not set'} | Index: ${details.index || 'logs-*'}`}
                                            {provider.id === 'loki' && `URL: ${details.url || 'Not set'}`}
                                            {provider.id === 'github' && `Repos: ${details.repos?.join(', ') || 'None'}`}
                                            {provider.id === 'slack' && 'Webhook configured on server'}
                                        </>
                                    ) : (
                                        `Env vars: ${provider.envVars.join(', ')}`
                                    )}
                                </div>
                                {result && (
                                    <div
                                        className={`banner ${result.status === 'ok' ? 'banner-ok' : 'banner-error'}`}
                                        role={result.status === 'ok' ? 'status' : 'alert'}
                                        style={{ marginTop: 10, padding: '8px 12px' }}
                                    >
                                        <div>
                                            {result.status === 'ok'
                                                ? `Connected${result.github_user ? ` as ${result.github_user}` : ''}.`
                                                : `Failed: ${result.message || `HTTP ${result.http_status}`}`}
                                            {result.repo_checks && Object.keys(result.repo_checks).length > 0 && (
                                                <div className="mono" style={{ marginTop: 4, fontSize: '0.75rem' }}>
                                                    {Object.entries(result.repo_checks).map(([repo, st]) => `${repo}: ${st}`).join(' | ')}
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                )}
                            </div>

                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                                {provider.testable && (
                                    <button
                                        type="button"
                                        className="btn btn-secondary btn-sm"
                                        disabled={isTesting}
                                        onClick={() => handleTest(provider.id)}
                                    >
                                        {isTesting ? 'Testing...' : 'Test'}
                                    </button>
                                )}
                                <a
                                    href={provider.docsLink}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="btn btn-secondary btn-sm"
                                >
                                    Docs
                                </a>
                            </div>
                        </div>
                    );
                })}
            </div>

            {/* Inbound webhooks */}
            <h2 style={{ marginBottom: 12 }}>Inbound webhook endpoints</h2>
            <div className="card">
                <WebhookRow
                    name="GitHub push events"
                    path="/api/v1/webhooks/github"
                    signatureHeader="X-Hub-Signature-256"
                />
                <WebhookRow
                    name="Prometheus AlertManager"
                    path="/api/v1/webhooks/alertmanager"
                    signatureHeader="X-Webhook-Signature"
                />
            </div>
        </div>
    );
}

function StatusIndicator({ configured }) {
    return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.8rem', color: configured ? 'var(--sev-ok)' : 'var(--text-muted)' }}>
            <span className={`status-dot ${configured ? 'status-dot-ok' : 'status-dot-off'}`} aria-hidden="true" />
            {configured ? 'Configured' : 'Not configured'}
        </span>
    );
}

function WebhookRow({ name, path, signatureHeader }) {
    const [copied, setCopied] = useState(false);
    const fullUrl = `${window.location.origin}${path}`;

    const handleCopy = () => {
        navigator.clipboard?.writeText(fullUrl).then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
        }).catch(() => { /* clipboard unavailable */ });
    };

    return (
        <div className="webhook-row">
            <div style={{ flex: '1 1 260px' }}>
                <div style={{ fontWeight: 500, fontSize: '0.9rem', marginBottom: 4 }}>{name}</div>
                <code style={{ fontSize: '0.78rem', color: 'var(--accent-text)', wordBreak: 'break-all' }}>
                    {fullUrl}
                </code>
            </div>
            <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Header: {signatureHeader}
            </div>
            <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleCopy}
                aria-label={`Copy webhook URL for ${name}`}
            >
                {copied ? 'Copied' : 'Copy URL'}
            </button>
        </div>
    );
}
