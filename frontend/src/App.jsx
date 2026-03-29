import { useState, useEffect } from 'react';
import StatsOverview from './components/StatsOverview';
import TeamCard from './components/TeamCard';
import CameraView from './components/CameraView';
import AddSet from './components/AddSet';

function App() {
  const [progress, setProgress] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showCamera, setShowCamera] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [progressRes, statsRes] = await Promise.all([
        fetch('/api/progress'),
        fetch('/api/stats')
      ]);
      const progressData = await progressRes.json();
      const statsData = await statsRes.json();
      setProgress(progressData);
      setStats(statsData);
    } catch (error) {
      console.error('Error fetching data:', error);
    } finally {
      setLoading(false);
    }
  };

  const handlePartUpdate = () => {
    fetchData();
  };

  if (loading) {
    return (
      <div className="app">
        <div className="loading-screen">Loading...</div>
      </div>
    );
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1 className="app-title">🏎️ LEGO F1 Multi-Set Sorter 🏎️</h1>
        <p className="app-subtitle">Cole's Racing Command Center</p>
      </header>

      <StatsOverview stats={stats} />

      <div className="teams-grid">
        {progress.map((teamData) => (
          <TeamCard
            key={teamData.set_num}
            teamData={teamData}
            onPartUpdate={handlePartUpdate}
          />
        ))}
      </div>

      <AddSet onSetAdded={fetchData} />

      {/* Floating Camera Button */}
      <button
        className="floating-camera-btn"
        onClick={() => setShowCamera(true)}
        title="Open Camera"
      >
        📷
      </button>

      {/* Camera Modal */}
      {showCamera && (
        <CameraView
          onClose={() => setShowCamera(false)}
          onPartUpdate={handlePartUpdate}
        />
      )}
    </div>
  );
}

export default App;
