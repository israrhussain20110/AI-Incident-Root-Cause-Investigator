import { useState, useCallback } from 'react';
import { getApiKey, setApiKey } from './api';
import IncidentList from './components/IncidentList';
import IncidentDetail from './components/IncidentDetail';
import IntegrationsPage from './components/IntegrationsPage';

export default function App() {
  const [view, setView] = useState('list'); // 'list' | 'detail' | 'settings'
  const [selectedId, setSelectedId] = useState(null);
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState(() => getApiKey());

  const openIncident = useCallback((id) => {
    setSelectedId(id);
    setView('detail');
  }, []);

  const goBack = useCallback(() => {
    setView('list');
    setSelectedId(null);
  }, []);

  const openSettings = useCallback(() => {
    setView('settings');
    setSelectedId(null);
  }, []);

  const saveApiKey = (e) => {
    e.preventDefault();
    setApiKey(apiKeyInput);
    setShowKeyModal(false);
  };

  return (
    <>
      <header className="app-header">
        <div className="logo" onClick={goBack}>
          <div className="logo-icon">🔍</div>
          <span>Incident RCA</span>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => { setApiKeyInput(getApiKey()); setShowKeyModal(true); }}
            title="Configure X-API-Key when backend auth is enabled"
          >
            🔑 {getApiKey() ? 'API Key Set' : 'API Key'}
          </button>
          <button
            className={`btn btn-sm ${view === 'settings' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={openSettings}
          >
            ⚡ Integrations
          </button>
          {view !== 'list' && (
            <button className="btn btn-secondary btn-sm" onClick={goBack}>
              ← Back to Incidents
            </button>
          )}
        </div>
      </header>

      <main className="main-content">
        {view === 'list' && <IncidentList onSelect={openIncident} />}
        {view === 'detail' && <IncidentDetail incidentId={selectedId} onBack={goBack} />}
        {view === 'settings' && <IntegrationsPage />}
      </main>

      {showKeyModal && (
        <div className="modal-overlay" onClick={() => setShowKeyModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>API Key Configuration</h2>
              <button className="btn btn-secondary btn-sm" onClick={() => setShowKeyModal(false)}>✕</button>
            </div>
            <form onSubmit={saveApiKey}>
              <div className="modal-body">
                <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginBottom: 16 }}>
                  If the backend has <code>API_KEY</code> enabled, enter it here to authenticate requests and WebSocket streams. Leave blank for local dev mode.
                </p>
                <div className="form-group">
                  <label>X-API-Key</label>
                  <input
                    type="password"
                    className="input"
                    value={apiKeyInput}
                    onChange={(e) => setApiKeyInput(e.target.value)}
                    placeholder="Enter backend API key..."
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => { setApiKeyInput(''); setApiKey(''); setShowKeyModal(false); }}>
                  Clear
                </button>
                <button type="submit" className="btn btn-primary">Save</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
