import { useState, useEffect, useCallback } from 'react';
import { api } from '../api';
import { IconArrowRight, IconCopy, IconCpu, IconExternal, IconLink } from './Icons';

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
        description: 'Posts P1 alert notifications and completed root cause summaries to a channel.',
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
                    <p className="page-subtitle">
                        Configure inference providers, log backends, repository connectors, and inbound webhooks. Secrets stay server-side in environment variables.
                    </p>
                </div>
                <span className="chip tabular">
                    Lookback: {integrations?.lookback_window_minutes ?? 30} min
                </span>
            </div>

            {/* Visual Pipeline Flow Map */}
            <section className="pipeline-flow" aria-label="Autonomous investigation pipeline readiness">
                <div className="pipeline-stage active">
                    <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>STAGE 1</span>
                    <strong style={{ fontSize: '0.88rem' }}>Inbound Webhooks</strong>
                    <span style={{ fontSize: '0.76rem', color: 'var(--sev-ok)' }}>AlertManager / GitHub</span>
                </div>
                <span className="pipeline-arrow" aria-hidden="true"><IconArrowRight /></span>
                <div className={`pipeline-stage ${integrations?.log_connector_active || integrations?.github?.configured ? 'active' : ''}`}>
                    <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>STAGE 2</span>
                    <strong style={{ fontSize: '0.88rem' }}>Auto-Enrichment</strong>
                    <span style={{ fontSize: '0.76rem', color: integrations?.log_connector_active || integrations?.github?.configured ? 'var(--sev-ok)' : 'var(--text-muted)' }}>
                        {integrations?.log_connector_active ? 'Logs active' : 'Logs idle'} / {integrations?.github?.configured ? 'GitHub active' : 'GitHub idle'}
                    </span>
                </div>
                <span className="pipeline-arrow" aria-hidden="true"><IconArrowRight /></span>
                <div className={`pipeline-stage ${llm.configured ? 'active' : ''}`}>
                    <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>STAGE 3</span>
                    <strong style={{ fontSize: '0.88rem' }}>RCA Engine</strong>
                    <span style={{ fontSize: '0.76rem', color: llm.configured ? 'var(--sev-ok)' : 'var(--sev-warn)' }}>
                        {llm.configured ? `${llm.provider} + Rules` : 'Deterministic only'}
                    </span>
                </div>
                <span className="pipeline-arrow" aria-hidden="true"><IconArrowRight /></span>
                <div className={`pipeline-stage ${integrations?.slack?.configured ? 'active' : ''}`}>
                    <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>STAGE 4</span>
                    <strong style={{ fontSize: '0.88rem' }}>Notifications</strong>
                    <span style={{ fontSize: '0.76rem', color: integrations?.slack?.configured ? 'var(--sev-ok)' : 'var(--text-muted)' }}>
                        {integrations?.slack?.configured ? 'Slack connected' : 'In-console only'}
                    </span>
                </div>
            </section>

            <div
                className={`banner ${integrations?.log_connector_active ? 'banner-ok' : 'banner-warn'}`}
                style={{ marginBottom: 20 }}
            >
                <span>
                    {integrations?.log_connector_active
                        ? 'External log connector active. Incoming AlertManager incidents pull logs automatically.'
                        : 'No external log backend configured. Set ELASTICSEARCH_URL or LOKI_URL to pull production logs automatically.'}
                </span>
            </div>

            {/* Featured primary LLM engine panel */}
            <section className="panel" style={{ marginBottom: 24, borderColor: llm.configured ? 'var(--sev-ok-border)' : 'var(--border)' }} aria-labelledby="llm-heading">
                <div className="panel-header">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                        <span className="timeline-node node-commit" style={{ marginTop: 0, width: 34, height: 34 }}>
                            <IconCpu width={16} height={16} />
                        </span>
                        <div>
                            <h2 id="llm-heading">LLM Inference Provider</h2>
                            <div style={{ marginTop: 2 }}>
                                <StatusIndicator configured={Boolean(llm.configured)} />
                            </div>
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                        <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={testing.llm}
                            onClick={() => handleTest('llm')}
                        >
                            {testing.llm ? 'Testing...' : 'Test LLM connection'}
                        </button>
                        <a
                            href="https://openrouter.ai/docs/quickstart"
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-secondary btn-sm"
                        >
                            <span>OpenRouter docs</span>
                            <IconExternal width={13} height={13} />
                        </a>
                    </div>
                </div>
                <div className="panel-body">
                    <div
                        className="mono"
                        style={{ display: 'grid', gap: 10, fontSize: '0.82rem', color: 'var(--text-primary)' }}
                    >
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
                            <DetailItem label="Provider" value={llm.provider || 'Not set'} />
                            <DetailItem label="Primary model" value={llm.model || 'Not set'} />
                            <DetailItem label="Fast model" value={llm.fast_model || 'Same as primary'} />
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
                            <DetailItem label="Endpoint" value={llm.base_url || 'Not set'} />
                            <DetailItem
                                label="Fallback chain"
                                value={llm.fallback_models?.length ? llm.fallback_models.join(', ') : 'None configured'}
                            />
                        </div>
                    </div>

                    {!llm.configured && (
                        <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: 14 }}>
                            Set <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_API_KEY</code> (with optional <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_MODEL</code> and <code style={{ color: 'var(--text-primary)' }}>OPENROUTER_FALLBACK_MODELS</code>) or <code style={{ color: 'var(--text-primary)' }}>LLM_API_KEY</code> in the backend environment. Without a key, analysis runs in deterministic rule-based mode.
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

            {/* Connectors table */}
            <h2 style={{ marginBottom: 12 }}>Data connectors and notifications</h2>
            <div className="connector-table" style={{ marginBottom: 28 }}>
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

                            <div style={{ fontSize: '0.86rem', color: 'var(--text-secondary)' }}>
                                <p style={{ marginBottom: 6 }}>{provider.description}</p>
                                <div className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                    {configured ? (
                                        <>
                                            {provider.id === 'elasticsearch' && `URL: ${details.url || 'Not set'} | Index: ${details.index || 'logs-*'}`}
                                            {provider.id === 'loki' && `URL: ${details.url || 'Not set'}`}
                                            {provider.id === 'github' && `Repos: ${details.repos?.join(', ') || 'None'}`}
                                            {provider.id === 'slack' && 'Webhook URL configured on server'}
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
                                                <div className="mono" style={{ marginTop: 4, fontSize: '0.74rem' }}>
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
                                    className="btn btn-ghost btn-sm"
                                >
                                    <span>Docs</span>
                                    <IconExternal width={13} height={13} />
                                </a>
                            </div>
                        </div>
                    );
                })}
            </div>

            {/* Inbound webhook endpoints */}
            <h2 style={{ marginBottom: 12 }}>Inbound webhook endpoints</h2>
            <div className="panel">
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

function DetailItem({ label, value }) {
    return (
        <div style={{ padding: '10px 12px', background: 'var(--bg-canvas)', border: '1px solid var(--border-subtle)', borderRadius: 'var(--radius-sm)' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginBottom: 3 }}>{label}</div>
            <div style={{ wordBreak: 'break-word' }}>{value}</div>
        </div>
    );
}

function StatusIndicator({ configured }) {
    return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.78rem', color: configured ? 'var(--sev-ok)' : 'var(--text-muted)' }}>
            <span className={`dot ${configured ? 'dot-ok' : 'dot-muted'}`} aria-hidden="true" />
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
                <div style={{ fontWeight: 600, fontSize: '0.9rem', marginBottom: 4, display: 'inline-flex', alignItems: 'center', gap: 7 }}>
                    <IconLink width={14} height={14} />
                    <span>{name}</span>
                </div>
                <div>
                    <code style={{ fontSize: '0.78rem', color: 'var(--accent-text)', wordBreak: 'break-all' }}>
                        {fullUrl}
                    </code>
                </div>
            </div>
            <div className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                {signatureHeader}
            </div>
            <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleCopy}
                aria-label={`Copy webhook URL for ${name}`}
            >
                <IconCopy width={14} height={14} />
                <span>{copied ? 'Copied' : 'Copy URL'}</span>
            </button>
        </div>
    );
}
