import { useState, useCallback, useEffect, useMemo } from 'react';
import { api, getApiKey, setApiKey } from './api';
import IncidentList from './components/IncidentList';
import IncidentDetail from './components/IncidentDetail';
import IntegrationsPage from './components/IntegrationsPage';
import PostmortemsPage from './components/PostmortemsPage';
import CommandPalette from './components/CommandPalette';
import {
  IconBook,
  IconCommand,
  IconDensity,
  IconIncidents,
  IconIntegrations,
  IconKey,
  IconMenu,
  IconMoon,
  IconSun,
  IconX,
} from './components/Icons';

export default function App() {
  const [view, setView] = useState('list'); // 'list' | 'detail' | 'postmortems' | 'settings'
  const [selectedId, setSelectedId] = useState(null);
  const [selectedTitle, setSelectedTitle] = useState('');
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteIncidents, setPaletteIncidents] = useState([]);
  const [apiKeyInput, setApiKeyInput] = useState(() => getApiKey());
  const [hasApiKey, setHasApiKey] = useState(() => Boolean(getApiKey()));
  const [theme, setTheme] = useState(() => {
    try { return window.localStorage.getItem('irca_theme') || 'dark'; } catch { return 'dark'; }
  });
  const [density, setDensity] = useState(() => {
    try { return window.localStorage.getItem('irca_density') || 'comfortable'; } catch { return 'comfortable'; }
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try { window.localStorage.setItem('irca_theme', theme); } catch { /* ignore */ }
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute('data-density', density);
    try { window.localStorage.setItem('irca_density', density); } catch { /* ignore */ }
  }, [density]);

  const toggleTheme = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), []);
  const toggleDensity = useCallback(() => setDensity((d) => (d === 'compact' ? 'comfortable' : 'compact')), []);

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

  const openPostmortems = useCallback(() => {
    setView('postmortems');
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

  // Load incidents lazily when command palette opens
  useEffect(() => {
    if (!paletteOpen) return;
    api.listIncidents({ limit: 30 })
      .then((rows) => setPaletteIncidents(rows || []))
      .catch(() => setPaletteIncidents([]));
  }, [paletteOpen]);

  // Global Cmd+K / Ctrl+K shortcut and Escape for modal/drawer
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === 'Escape') {
        if (showKeyModal) setShowKeyModal(false);
        if (mobileNavOpen) setMobileNavOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showKeyModal, mobileNavOpen]);

  const paletteActions = useMemo(() => [
    { id: 'nav-incidents', label: 'Go to Incidents Queue', keywords: 'home active list', run: goBack },
    { id: 'nav-postmortems', label: 'Go to Postmortem Library', keywords: 'knowledge memory resolved', run: openPostmortems },
    { id: 'nav-integrations', label: 'Go to Integrations & Pipeline', keywords: 'openrouter github loki slack', run: openSettings },
    { id: 'act-theme', label: `Switch theme to ${theme === 'dark' ? 'Daylight Slate' : 'Dark War-Room'}`, keywords: 'light dark mode', run: toggleTheme },
    { id: 'act-density', label: `Switch density to ${density === 'compact' ? 'Comfortable' : 'Compact'}`, keywords: 'spacing table', run: toggleDensity },
    { id: 'act-apikey', label: 'Configure API Key', keywords: 'auth token x-api-key', run: () => { setApiKeyInput(getApiKey()); setShowKeyModal(true); } },
  ], [goBack, openPostmortems, openSettings, theme, density, toggleTheme, toggleDensity]);

  const paletteIncItems = useMemo(
    () => paletteIncidents.map((inc) => ({
      ...inc,
      onOpen: () => openIncident(inc.id, inc.title),
    })),
    [paletteIncidents, openIncident]
  );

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
              className={`nav-item ${view === 'postmortems' ? 'active' : ''}`}
              onClick={openPostmortems}
              aria-current={view === 'postmortems' ? 'page' : undefined}
            >
              <IconBook />
              <span>Postmortems</span>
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
            <div className="sidebar-label">PREFERENCES</div>
            <button type="button" className="nav-item" onClick={toggleTheme}>
              {theme === 'dark' ? <IconSun /> : <IconMoon />}
              <span>{theme === 'dark' ? 'Daylight theme' : 'Dark theme'}</span>
            </button>
            <button type="button" className="nav-item" onClick={toggleDensity}>
              <IconDensity />
              <span>Density</span>
              <span className="nav-meta">{density === 'compact' ? 'Compact' : 'Normal'}</span>
            </button>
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
              <button type="button" className="crumb-btn" onClick={goBack}>Console</button>
              <span aria-hidden="true">/</span>
              {view === 'list' && <strong>Incidents</strong>}
              {view === 'postmortems' && <strong>Postmortems</strong>}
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
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ minHeight: 36 }}
              onClick={() => setPaletteOpen(true)}
              aria-label="Open command palette"
            >
              <IconCommand width={14} height={14} />
              <span>Commands</span>
              <span className="kbd">Ctrl+K</span>
            </button>
          </div>
        </header>

        <main id="main-content" className="main-content">
          {view === 'list' && <IncidentList onSelect={openIncident} />}
          {view === 'postmortems' && <PostmortemsPage onSelectIncident={openIncident} />}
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

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        actions={paletteActions}
        incidents={paletteIncItems}
      />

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
