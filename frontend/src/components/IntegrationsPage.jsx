import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';

const PROVIDERS = [
    {
        id: 'llm',
        name: 'LLM Provider (OpenRouter / OpenAI)',
        icon: '🤖',
        description: 'Powers the ReAct root-cause agent and postmortem summarizer via OpenRouter, OpenAI, or DeepSeek.',
        docsLink: 'https://openrouter.ai/docs/quickstart',
        envVars: ['OPENROUTER_API_KEY', 'OPENROUTER_MODEL', 'LLM_API_KEY', 'LLM_BASE_URL'],
    },
    {
        id: 'elasticsearch',
        name: 'Elasticsearch',
        icon: '🔍',
        description: 'Pull error logs from your ELK stack automatically when incidents are created.',
        docsLink: 'https://www.elastic.co/guide/en/elasticsearch/reference/current/rest-apis.html',
        envVars: ['ELASTICSEARCH_URL', 'ELASTICSEARCH_TOKEN'],
    },
    {
        id: 'loki',
        name: 'Grafana Loki',
        icon: '📊',
        description: 'Stream logs from Grafana Loki using LogQL queries around incident time windows.',
        docsLink: 'https://grafana.com/docs/loki/latest/reference/api/',
        envVars: ['LOKI_URL', 'LOKI_TOKEN'],
    },
    {
        id: 'github',
        name: 'GitHub',
        icon: '🐙',
        description: 'Auto-fetch recent commits and code changes from your repositories during incidents.',
        docsLink: 'https://docs.github.com/en/rest',
        envVars: ['GITHUB_TOKEN', 'GITHUB_REPOS'],
    },
    {
        id: 'slack',
        name: 'Slack Notifications',
        icon: '💬',
        description: 'Send automated incident alerts and top root cause hypotheses to a Slack channel.',
        docsLink: 'https://api.slack.com/messaging/webhooks',
        envVars: ['SLACK_WEBHOOK_URL'],
    },
];

export default function IntegrationsPage() {
    const [integrations, setIntegrations] = useState(null);
    const [testing, setTesting] = useState({});
    const [testResults, setTestResults] = useState({});
    const [loading, setLoading] = useState(true);

    const fetchStatus = useCallback(async () => {
        try {
            const data = await api.getIntegrations();
            setIntegrations(data.integrations);
        } catch (err) {
            console.error('Failed to fetch integrations:', err);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchStatus();
    }, [fetchStatus]);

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

    const getProviderStatus = (providerId) => {
        if (!integrations) return false;
        const data = integrations[providerId];
        return data?.configured ?? false;
    };

    const getProviderDetails = (providerId) => {
        if (!integrations) return {};
        return integrations[providerId] || {};
    };

    if (loading) {
        return (
            <div className="empty-state">
                <div className="spinner" style={{ margin: '0 auto' }} />
                <p style={{ marginTop: 16 }}>Loading integrations...</p>
            </div>
        );
    }

    return (
        <div>
            <div style={{ marginBottom: 32 }}>
                <h1 style={{ marginBottom: 8 }}>⚡ Integrations</h1>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', maxWidth: 600 }}>
                    Connect your observability stack to enable fully autonomous incident analysis.
                    When an alert fires, the system auto-pulls logs and commits before analyzing.
                </p>
            </div>

            {/* Status Banner */}
            <div className="card" style={{
                marginBottom: 24, background: integrations?.log_connector_active
                    ? 'rgba(16, 185, 129, 0.08)' : 'rgba(245, 158, 11, 0.08)'
            }}>
                <div className="card-body" style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '14px 24px' }}>
                    <span style={{ fontSize: '1.2rem' }}>
                        {integrations?.log_connector_active ? '✅' : '⚠️'}
                    </span>
                    <span style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
                        {integrations?.log_connector_active
                            ? 'Log connector is active. Logs will be auto-pulled during incidents.'
                            : 'No log backend configured. Set ELASTICSEARCH_URL or LOKI_URL to enable auto-ingestion.'}
                    </span>
                    <span className="badge" style={{
                        marginLeft: 'auto',
                        background: 'rgba(99, 102, 241, 0.12)',
                        color: 'var(--accent)',
                    }}>
                        Lookback: {integrations?.lookback_window_minutes || 30} min
                    </span>
                </div>
            </div>

            {/* Provider Cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))', gap: 20 }}>
                {PROVIDERS.map((provider) => {
                    const configured = getProviderStatus(provider.id);
                    const details = getProviderDetails(provider.id);
                    const result = testResults[provider.id];
                    const isTesting = testing[provider.id];

                    return (
                        <div key={provider.id} className="card" style={{
                            borderColor: configured ? 'rgba(16, 185, 129, 0.3)' : undefined,
                        }}>
                            <div className="card-header">
                                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                                    <span style={{ fontSize: '1.5rem' }}>{provider.icon}</span>
                                    <div>
                                        <h3 style={{ marginBottom: 2 }}>{provider.name}</h3>
                                        <StatusDot configured={configured} />
                                    </div>
                                </div>
                            </div>
                            <div className="card-body">
                                <p style={{
                                    fontSize: '0.85rem', color: 'var(--text-secondary)',
                                    marginBottom: 16, lineHeight: 1.5,
                                }}>
                                    {provider.description}
                                </p>

                                {/* Provider-specific details */}
                                {configured && (
                                    <div style={{
                                        background: 'var(--bg-glass)', padding: 12,
                                        borderRadius: 'var(--radius-sm)', marginBottom: 16,
                                        fontSize: '0.8rem', fontFamily: "'SF Mono', monospace",
                                        color: 'var(--text-muted)',
                                    }}>
                                        {provider.id === 'llm' && (
                                            <>
                                                <div>Provider: {details.provider || '—'}</div>
                                                <div>Model: {details.model || '—'}</div>
                                                {details.fast_model && <div>Fast Model: {details.fast_model}</div>}
                                                {details.fallback_models?.length > 0 && (
                                                    <div>Fallbacks: {details.fallback_models.join(', ')}</div>
                                                )}
                                                <div>Endpoint: {details.base_url || '—'}</div>
                                            </>
                                        )}
                                        {provider.id === 'elasticsearch' && (
                                            <>
                                                <div>URL: {details.url || '—'}</div>
                                                <div>Index: {details.index || 'logs-*'}</div>
                                            </>
                                        )}
                                        {provider.id === 'loki' && (
                                            <div>URL: {details.url || '—'}</div>
                                        )}
                                        {provider.id === 'github' && (
                                            <>
                                                <div>Token: {details.token_set ? '••••••••' : 'Not set'}</div>
                                                <div>Repos: {details.repos?.join(', ') || 'None'}</div>
                                            </>
                                        )}
                                    </div>
                                )}

                                {/* Env vars hint */}
                                {!configured && (
                                    <div style={{
                                        background: 'var(--bg-glass)', padding: 12,
                                        borderRadius: 'var(--radius-sm)', marginBottom: 16,
                                        fontSize: '0.75rem', fontFamily: "'SF Mono', monospace",
                                        color: 'var(--text-muted)',
                                    }}>
                                        {provider.envVars.map((v) => (
                                            <div key={v}>{v}=&lt;your-value&gt;</div>
                                        ))}
                                    </div>
                                )}

                                {/* Test result */}
                                {result && (
                                    <div style={{
                                        padding: '8px 12px', borderRadius: 'var(--radius-sm)',
                                        marginBottom: 12, fontSize: '0.8rem',
                                        background: result.status === 'ok'
                                            ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.1)',
                                        color: result.status === 'ok' ? 'var(--success)' : 'var(--error)',
                                    }}>
                                        {result.status === 'ok'
                                            ? `✓ Connected${result.github_user ? ` as ${result.github_user}` : result.model ? ` (${result.provider}: ${result.model})` : ''}`
                                            : `✗ ${result.message || 'Connection failed'}`}
                                        {result.repo_checks && Object.keys(result.repo_checks).length > 0 && (
                                            <div style={{ marginTop: 4, fontSize: '0.75rem' }}>
                                                {Object.entries(result.repo_checks).map(([repo, st]) => (
                                                    <div key={repo}>{repo}: {st}</div>
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                )}

                                {/* Actions */}
                                <div style={{ display: 'flex', gap: 8 }}>
                                    <button
                                        className="btn btn-secondary btn-sm"
                                        onClick={() => handleTest(provider.id)}
                                        disabled={isTesting}
                                    >
                                        {isTesting ? (
                                            <><span className="spinner" style={{ width: 14, height: 14 }} /> Testing...</>
                                        ) : '🔌 Test Connection'}
                                    </button>
                                    <a
                                        href={provider.docsLink}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="btn btn-secondary btn-sm"
                                    >
                                        📖 Docs
                                    </a>
                                </div>
                            </div>
                        </div>
                    );
                })}
            </div>

            {/* Webhook Endpoints Section */}
            <div style={{ marginTop: 40 }}>
                <h2 style={{ marginBottom: 16 }}>🔗 Webhook Endpoints</h2>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', marginBottom: 16 }}>
                    Configure these URLs in your monitoring tools to enable push-based ingestion.
                </p>
                <div className="card">
                    <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                        <WebhookRow
                            name="GitHub Push Events"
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
            </div>
        </div>
    );
}


function StatusDot({ configured }) {
    return (
        <span style={{
            display: 'inline-flex', alignItems: 'center', gap: 6,
            fontSize: '0.75rem', color: configured ? 'var(--success)' : 'var(--text-muted)',
        }}>
            <span style={{
                width: 8, height: 8, borderRadius: '50%',
                background: configured ? 'var(--success)' : 'var(--text-muted)',
                boxShadow: configured ? '0 0 6px var(--success)' : 'none',
                animation: configured ? 'pulse 2s ease-in-out infinite' : 'none',
            }} />
            {configured ? 'Connected' : 'Not configured'}
        </span>
    );
}


function WebhookRow({ name, path, signatureHeader }) {
    const fullUrl = `${window.location.origin}${path}`;

    const handleCopy = () => {
        navigator.clipboard.writeText(fullUrl).catch(() => { });
    };

    return (
        <div style={{
            display: 'flex', alignItems: 'center', gap: 16, padding: '12px 16px',
            background: 'var(--bg-glass)', borderRadius: 'var(--radius-sm)',
        }}>
            <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 500, fontSize: '0.9rem', marginBottom: 4 }}>{name}</div>
                <code style={{
                    fontSize: '0.75rem', color: 'var(--accent)',
                    background: 'rgba(99, 102, 241, 0.08)', padding: '2px 8px',
                    borderRadius: 4,
                }}>
                    {fullUrl}
                </code>
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textAlign: 'right' }}>
                Signature: <code>{signatureHeader}</code>
            </div>
            <button className="btn btn-secondary btn-sm" onClick={handleCopy} title="Copy URL">
                📋
            </button>
        </div>
    );
}
