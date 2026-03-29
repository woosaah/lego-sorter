import React, { useState, useEffect } from 'react';

function PartsList({ teamName, onPartUpdate }) {
  const [parts, setParts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchParts();
  }, [teamName]);

  const fetchParts = async () => {
    setLoading(true);
    try {
      const response = await fetch(`/api/missing/${teamName}`);
      const data = await response.json();
      setParts(data);
    } catch (error) {
      console.error('Error fetching parts:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleFound = async (part) => {
    try {
      await fetch('/api/found', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          set_num: part.set_num,
          part_num: part.part_num,
          color_id: part.color_id,
          quantity: 1,
          found_by: 'Stuart'
        })
      });
      await fetchParts();
      onPartUpdate();
    } catch (error) {
      console.error('Error marking part as found:', error);
    }
  };

  const handleUndo = async (part) => {
    try {
      await fetch('/api/unfound', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          set_num: part.set_num,
          part_num: part.part_num,
          color_id: part.color_id,
          quantity: 1
        })
      });
      await fetchParts();
      onPartUpdate();
    } catch (error) {
      console.error('Error undoing part:', error);
    }
  };

  if (loading) {
    return <div className="loading">Loading parts...</div>;
  }

  if (parts.length === 0) {
    return <div className="no-parts">All parts found! 🎉</div>;
  }

  return (
    <div className="parts-list">
      {parts.map((part, index) => (
        <div key={index} className="part-item">
          <div className="part-info">
            <div className="part-details">
              <div className="part-name">{part.part_name}</div>
              <div className="part-color">
                <span
                  className="color-swatch"
                  style={{ backgroundColor: `#${part.color_rgb}` }}
                ></span>
                {part.color_name}
              </div>
            </div>
            <div className="part-quantity">
              {part.quantity_found}/{part.quantity_needed}
            </div>
          </div>
          <div className="part-actions">
            <button
              className="btn-found"
              onClick={() => handleFound(part)}
            >
              Found
            </button>
            {part.quantity_found > 0 && (
              <button
                className="btn-undo"
                onClick={() => handleUndo(part)}
              >
                Undo
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export default PartsList;
