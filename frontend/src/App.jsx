import { useState, useCallback, useEffect } from 'react';
import { getApiKey, setApiKey } from './api';
import IncidentList from './components/IncidentList';
import IncidentDetail from './components/IncidentDetail';
import IntegrationsPage from './components/IntegrationsPage';
import {
  IconIncidents,
  IconIntegrations,
  IconKey,
  IconMenu,
  IconX,
} from './components/Icons';

export default function App() {
  const [view, setView] = useState('list'); // 'list' | 'detail' | 'settings'
  const [selectedId, setSelectedId] = useState(null);
  const [selectedTitle, setSelectedTitle] = useState('');
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState(() => getApiKey());
  const [hasApiKey, setHasApiKey] = useState(() => Boolean(getApiKey()));

  const openIncident = useCallback((id, title = '') => {
    setSelectedId(id);
    setSelectedTitle(title);
    setView('detail');
    setMobileNavOpen(false);
  }, []);

  const goBack = useCallback(() => {
    setView('list');
    setSelectedId(null);
    setSelectedTitle('');
    setMobileNavOpen(false);
  }, []);

  const openSettings = useCallback(() => {
    setView('settings');
    setSelectedId(null);
    setSelectedTitle('');
    setMobileNavOpen(false);
  }, []);

  useEffect(() => {
    if (!showKeyModal && !mobileNavOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setShowKeyModal(false);
        setMobileNavOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showKeyModal, mobileNavOpen]);

  const saveApiKey = (e) => {
    e.preventDefault();
    setApiKey(apiKeyInput);
    setHasApiKey(Boolean(apiKeyInput.trim()));
    setShowKeyModal(false);
  };

  const clearApiKey = () => {
    setApiKeyInput('');
    setApiKey('');
    setHasApiKey(false);
    setShowKeyModal(false);
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to main content</a>

      <div
        className={`drawer-backdrop ${mobileNavOpen ? 'open' : ''}`}
        onClick={() => setMobileNavOpen(false)}
        role="presentation"
      />

      <aside className={`sidebar ${mobileNavOpen ? 'open' : ''}`} aria-label="Workspace sidebar">
        <div className="sidebar-head-row">
          <button type="button" className="sidebar-brand" onClick={goBack}>
            <span className="brand-glyph" aria-hidden="true">IR</span>
            <span>
              <span className="brand-name">Incident RCA</span>
              <span className="brand-sub">Investigation Console</span>
            </span>
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm sidebar-close-btn"
            aria-label="Close navigation menu"
            onClick={() => setMobileNavOpen(false)}
          >
            <IconX />
          </button>
        </div>

        <nav aria-label="Main navigation">
          <div className="sidebar-section">
            <div className="sidebar-label">WORKSPACE</div>
            <button
              type="button"
              className={`nav-item ${view === 'list' || view === 'detail' ? 'active' : ''}`}
              onClick={goBack}
              aria-current={view === 'list' ? 'page' : undefined}
            >
              <IconIncidents />
              <span>Incidents</span>
            </button>
            <button
              type="button"
              className={`nav-item ${view === 'settings' ? 'active' : ''}`}
              onClick={openSettings}
              aria-current={view === 'settings' ? 'page' : undefined}
            >
              <IconIntegrations />
              <span>Integrations</span>
            </button>
          </div>

          <div className="sidebar-section">
            <div className="sidebar-label">ACCESS</div>
            <button
              type="button"
              className="nav-item"
              onClick={() => {
                setApiKeyInput(getApiKey());
                setShowKeyModal(true);
                setMobileNavOpen(false);
              }}
            >
              <IconKey />
              <span>API Key</span>
              <span className="nav-meta">{hasApiKey ? 'Set' : 'Off'}</span>
            </button>
          </div>
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-status">
            <span className={`dot ${hasApiKey ? 'dot-ok' : 'dot-muted'}`} aria-hidden="true" />
            <span>{hasApiKey ? 'Client key configured' : 'Local dev auth mode'}</span>
          </div>
        </div>
      </aside>

      <div className="shell-main">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-ghost btn-sm mobile-menu-btn"
              aria-label={mobileNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen((v) => !v)}
            >
              {mobileNavOpen ? <IconX /> : <IconMenu />}
            </button>

            <div className="breadcrumbs">
              <button type="button" className="crumb-btn" onClick={goBack}>
                Console
              </button>
              <span aria-hidden="true">/</span>
              {view === 'list' && <strong>Incidents</strong>}
              {view === 'settings' && <strong>Integrations</strong>}
              {view === 'detail' && (
                <>
                  <button type="button" className="crumb-btn" onClick={goBack}>Incidents</button>
                  <span aria-hidden="true">/</span>
                  <strong>{selectedTitle || (selectedId ? selectedId.slice(0, 8) : 'Detail')}</strong>
                </>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="chip tabular">API v1</span>
          </div>
        </header>

        <main id="main-content" className="main-content">
          {view === 'list' && <IncidentList onSelect={openIncident} />}
          {view === 'detail' && (
            <IncidentDetail
              incidentId={selectedId}
              onBack={goBack}
              onLoaded={(inc) => setSelectedTitle(inc?.title || '')}
            />
          )}
          {view === 'settings' && <IntegrationsPage />}
        </main>
      </div>

      {showKeyModal && (
        <div
          className="modal-overlay"
          onClick={() => setShowKeyModal(false)}
          role="presentation"
        >
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="api-key-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <h2 id="api-key-modal-title">API Key Configuration</h2>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-label="Close API key dialog"
                onClick={() => setShowKeyModal(false)}
              >
                <IconX />
                <span>Close</span>
              </button>
            </div>
            <form onSubmit={saveApiKey}>
              <div className="modal-body">
                <p style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', marginBottom: 16 }}>
                  If the backend runs with <code>API_KEY</code> enabled, store it in this browser session to authenticate REST requests and WebSocket streams. Leave blank for local dev mode.
                </p>
                <div className="form-group">
                  <label htmlFor="api-key-input">X-API-Key value</label>
                  <input
                    id="api-key-input"
                    type="password"
                    className="input mono-input"
                    value={apiKeyInput}
                    onChange={(e) => setApiKeyInput(e.target.value)}
                    placeholder="Enter backend API key"
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={clearApiKey}>
                  Clear key
                </button>
                <button type="submit" className="btn btn-primary">
                  Save key
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
