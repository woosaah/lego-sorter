import React from 'react';

function StatsOverview({ stats }) {
  if (!stats) return null;

  const totalParts = stats.total_parts || 0;
  const totalFound = stats.total_found || 0;
  const avgCompletion = stats.avg_completion || 0;

  return (
    <div className="stats-overview">
      <div className="stat-card">
        <div className="stat-value">{totalParts}</div>
        <div className="stat-label">Total Parts</div>
      </div>
      <div className="stat-card">
        <div className="stat-value">{totalFound}</div>
        <div className="stat-label">Parts Found</div>
      </div>
      <div className="stat-card">
        <div className="stat-value">{avgCompletion.toFixed(1)}%</div>
        <div className="stat-label">Average Completion</div>
      </div>
    </div>
  );
}

export default StatsOverview;
