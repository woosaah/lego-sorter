import React, { useState } from 'react';
import PartsList from './PartsList';

const TEAM_COLORS = {
  'McLaren': '#FF8700',
  'Alpine': '#0090FF',
  'Haas': '#B6BABD',
  'Mercedes': '#00D2BE'
};

function TeamCard({ teamData, onPartUpdate }) {
  const [expanded, setExpanded] = useState(false);

  const teamColor = TEAM_COLORS[teamData.team_name] || '#888';
  const completionPercent = teamData.completion_percent || 0;

  return (
    <div className="team-card" style={{ borderColor: teamColor }}>
      <div
        className="team-card-header"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="team-info">
          <h2 className="team-name" style={{ color: teamColor }}>
            {teamData.team_name}
          </h2>
          <div className="team-set-name">{teamData.set_name}</div>
        </div>
        <div className="team-stats">
          <div className="completion-percent">
            {completionPercent.toFixed(1)}%
          </div>
          <div className="parts-count">
            {teamData.parts_found_count}/{teamData.total_parts_count} parts
          </div>
        </div>
      </div>

      <div className="progress-bar">
        <div
          className="progress-fill"
          style={{
            width: `${completionPercent}%`,
            backgroundColor: teamColor
          }}
        ></div>
      </div>

      {expanded && (
        <div className="team-card-body">
          <PartsList
            teamName={teamData.team_name}
            onPartUpdate={onPartUpdate}
          />
        </div>
      )}

      <div className="expand-indicator">
        {expanded ? '▲' : '▼'}
      </div>
    </div>
  );
}

export default TeamCard;
