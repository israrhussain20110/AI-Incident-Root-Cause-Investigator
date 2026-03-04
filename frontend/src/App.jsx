import { useState, useCallback } from 'react';
import IncidentList from './components/IncidentList';
import IncidentDetail from './components/IncidentDetail';

export default function App() {
  const [view, setView] = useState('list'); // 'list' | 'detail'
  const [selectedId, setSelectedId] = useState(null);

  const openIncident = useCallback((id) => {
    setSelectedId(id);
    setView('detail');
  }, []);

  const goBack = useCallback(() => {
    setView('list');
    setSelectedId(null);
  }, []);

  return (
    <>
      <header className="app-header">
        <div className="logo" onClick={goBack}>
          <div className="logo-icon">🔍</div>
          <span>Incident RCA</span>
        </div>
        {view === 'detail' && (
          <button className="btn btn-secondary btn-sm" onClick={goBack}>
            ← Back to Incidents
          </button>
        )}
      </header>

      <main className="main-content">
        {view === 'list' ? (
          <IncidentList onSelect={openIncident} />
        ) : (
          <IncidentDetail incidentId={selectedId} onBack={goBack} />
        )}
      </main>
    </>
  );
}
