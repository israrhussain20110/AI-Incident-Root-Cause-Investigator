import { useState, useCallback } from 'react';
import IncidentList from './components/IncidentList';
import IncidentDetail from './components/IncidentDetail';
import IntegrationsPage from './components/IntegrationsPage';

export default function App() {
  const [view, setView] = useState('list'); // 'list' | 'detail' | 'settings'
  const [selectedId, setSelectedId] = useState(null);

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

  return (
    <>
      <header className="app-header">
        <div className="logo" onClick={goBack}>
          <div className="logo-icon">🔍</div>
          <span>Incident RCA</span>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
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
    </>
  );
}
