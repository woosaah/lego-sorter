import React, { useState, useEffect, useRef } from 'react';

const TEAM_COLORS = {
  'McLaren': '#FF8700',
  'Alpine': '#0090FF',
  'Haas': '#B6BABD',
  'Mercedes': '#00D2BE'
};

function CameraView({ onClose, onPartUpdate }) {
  const [capturedImage, setCapturedImage] = useState(null);
  const [identifyResult, setIdentifyResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [teachMode, setTeachMode] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [aiStats, setAiStats] = useState(null);
  const [selectedMatch, setSelectedMatch] = useState(0);
  const [selectedColor, setSelectedColor] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const [cameraUrl, setCameraUrl] = useState('');
  const searchTimeout = useRef(null);

  useEffect(() => {
    fetchAiStats();
    fetch('/api/camera/url').then(r => r.json()).then(d => setCameraUrl(d.url)).catch(() => {});

    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (teachMode) {
          setTeachMode(false);
        } else {
          onClose();
        }
      } else if (e.key === ' ' && !capturedImage && !teachMode) {
        e.preventDefault();
        handleCapture();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [capturedImage, onClose, teachMode]);

  const fetchAiStats = async () => {
    try {
      const res = await fetch('/api/ai/health');
      const data = await res.json();
      setAiStats(data);
    } catch (e) {
      console.error('Failed to fetch AI stats:', e);
    }
  };

  const handleCapture = async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch('/api/camera/capture', {
        method: 'POST'
      });

      if (!response.ok) throw new Error('Failed to capture image');

      const data = await response.json();
      setCapturedImage(data.image);
      await identifyPart(data.image);
    } catch (err) {
      setError('Failed to capture image: ' + err.message);
    } finally {
      setLoading(false);
    }
  };

  const identifyPart = async (imageBase64) => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch('/api/identify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image: imageBase64 })
      });

      if (!response.ok) throw new Error('Failed to identify part');

      const result = await response.json();
      setIdentifyResult(result);
      setSelectedMatch(0);
      setSelectedColor(null);
    } catch (err) {
      setError('Failed to identify part: ' + err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleTeach = async (partNum, partName, colorName) => {
    if (!capturedImage) return;

    setLoading(true);
    try {
      const response = await fetch('/api/teach', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image: capturedImage,
          part_num: partNum,
          part_name: partName || '',
          color_name: colorName || '',
        })
      });

      if (!response.ok) throw new Error('Failed to teach part');

      setTeachMode(false);
      setSearchQuery('');
      setSearchResults([]);

      await identifyPart(capturedImage);
      fetchAiStats();
    } catch (err) {
      setError('Failed to teach: ' + err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSearch = (query) => {
    setSearchQuery(query);

    if (searchTimeout.current) clearTimeout(searchTimeout.current);

    if (query.length < 2) {
      setSearchResults([]);
      return;
    }

    searchTimeout.current = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetch(`/api/search_parts?q=${encodeURIComponent(query)}`);
        const data = await res.json();
        setSearchResults(data);
      } catch (e) {
        console.error('Search error:', e);
      } finally {
        setSearching(false);
      }
    }, 300);
  };

  const handleMarkAsFound = async (teamData, match) => {
    const partNum = match ? match.part_num : identifyResult.identified.part_num;
    const partName = match ? match.part_name : identifyResult.identified.part_name;
    const col = selectedColor || identifyResult.detected_color;
    const colorName = teamData.color_name || (col ? col.name : '') || '';
    try {
      await fetch('/api/found', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          set_num: teamData.set_num,
          part_num: partNum,
          color_id: teamData.color_id,
          quantity: 1,
          found_by: 'Camera'
        })
      });

      // Also teach the model this image
      if (capturedImage && partNum) {
        await fetch('/api/teach', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            image: capturedImage,
            part_num: partNum,
            part_name: partName || '',
            color_name: colorName,
          })
        });
      }

      onPartUpdate();

      // Show confirmation
      setConfirmation({
        partName,
        partNum,
        colorName: teamData.color_name,
        colorRgb: teamData.color_rgb,
        colorId: teamData.color_id,
        setNum: teamData.set_num,
        teamName: teamData.team_name,
        stillNeeded: teamData.still_needed - 1,
      });
    } catch (err) {
      setError('Failed to mark part as found: ' + err.message);
    }
  };

  const handleUndoFound = async () => {
    if (!confirmation) return;
    try {
      await fetch('/api/unfound', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          set_num: confirmation.setNum,
          part_num: confirmation.partNum,
          color_id: confirmation.colorId,
          quantity: 1,
        })
      });
      onPartUpdate();
      setConfirmation(null);
    } catch (err) {
      setError('Failed to undo: ' + err.message);
    }
  };

  const handleNextPart = () => {
    setCapturedImage(null);
    setIdentifyResult(null);
    setError(null);
    setTeachMode(false);
    setSearchQuery('');
    setSearchResults([]);
    setConfirmation(null);
    setSelectedColor(null);
  };

  const confidence = identifyResult?.identified?.confidence || 0;
  const isUnknown = !identifyResult?.identified?.part_num || confidence < 0.5;

  return (
    <div className="camera-modal">
      <div className="camera-modal-content">
        <div className="camera-header">
          <h2>
            {teachMode ? 'Teach Me This Part' : 'Part Scanner'}
            {aiStats && aiStats.known_parts > 0 && (
              <span style={{ fontSize: '0.7em', opacity: 0.8, marginLeft: 10 }}>
                ({aiStats.known_parts} parts learned)
              </span>
            )}
          </h2>
          <button className="close-btn" onClick={onClose}>x</button>
        </div>

        <div className="camera-body">
          {/* Live Camera Feed or Captured Image */}
          <div className="camera-feed-container" style={{ position: 'relative' }}>
            {capturedImage ? (
              <div style={{ position: 'relative', display: 'inline-block', width: '100%' }}>
                <img
                  src={`data:image/jpeg;base64,${capturedImage}`}
                  alt="Captured"
                  className="captured-image"
                  id="captured-img"
                />
                {identifyResult?.detected_color?.crop_box && (() => {
                  const box = identifyResult.detected_color.crop_box;
                  const xPct = (box.x1 / box.img_width) * 100;
                  const yPct = (box.y1 / box.img_height) * 100;
                  const wPct = ((box.x2 - box.x1) / box.img_width) * 100;
                  const hPct = ((box.y2 - box.y1) / box.img_height) * 100;
                  return (
                    <div style={{
                      position: 'absolute',
                      left: `${xPct}%`,
                      top: `${yPct}%`,
                      width: `${wPct}%`,
                      height: `${hPct}%`,
                      border: '3px solid #00FF00',
                      borderRadius: 4,
                      pointerEvents: 'none',
                      boxShadow: '0 0 8px rgba(0,255,0,0.5)',
                    }} />
                  );
                })()}
              </div>
            ) : (
              <img
                src={cameraUrl}
                alt="Live Camera Feed"
                className="camera-feed"
                onError={(e) => {
                  e.target.src = '';
                  e.target.alt = 'Camera feed unavailable - make sure IP Webcam is running on your phone';
                }}
              />
            )}
          </div>

          {/* Capture Button */}
          {!capturedImage && (
            <div className="camera-controls">
              <button
                className="btn-capture"
                onClick={handleCapture}
                disabled={loading}
              >
                {loading ? 'SCANNING...' : 'SCAN PIECE (Spacebar)'}
              </button>
            </div>
          )}

          {error && <div className="camera-error">{error}</div>}

          {/* Confirmation Screen */}
          {confirmation && (
            <div style={{
              background: '#f0fff0', border: '2px solid #4CAF50', borderRadius: 12,
              padding: 20, textAlign: 'center', margin: '10px 0',
            }}>
              <div style={{ fontSize: '2rem', marginBottom: 8 }}>&#10003;</div>
              <h3 style={{ color: '#2E7D32', margin: '0 0 12px 0' }}>Sorted!</h3>
              <div style={{
                background: 'white', borderRadius: 10, padding: 15, marginBottom: 15,
                display: 'flex', flexDirection: 'column', gap: 8, alignItems: 'center',
              }}>
                <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>{confirmation.partName}</div>
                <div style={{ fontSize: '0.9rem', color: '#666' }}>#{confirmation.partNum}</div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{
                    width: 20, height: 20, borderRadius: '50%',
                    background: `#${confirmation.colorRgb || 'ccc'}`,
                    border: '2px solid #aaa', display: 'inline-block',
                  }} />
                  <span style={{ fontWeight: 600 }}>{confirmation.colorName}</span>
                </div>
                <div style={{
                  marginTop: 4, padding: '4px 14px', borderRadius: 20,
                  background: TEAM_COLORS[confirmation.teamName] || '#888',
                  color: 'white', fontWeight: 600, fontSize: '0.95rem',
                }}>
                  {confirmation.teamName}
                </div>
                {confirmation.stillNeeded > 0 && (
                  <div style={{ fontSize: '0.85rem', color: '#666', marginTop: 4 }}>
                    {confirmation.stillNeeded} more needed for this set
                  </div>
                )}
                {confirmation.stillNeeded === 0 && (
                  <div style={{ fontSize: '0.85rem', color: '#4CAF50', fontWeight: 600, marginTop: 4 }}>
                    That's all of them for this set!
                  </div>
                )}
              </div>
              <div style={{ display: 'flex', gap: 10, justifyContent: 'center', flexWrap: 'wrap' }}>
                <button
                  onClick={handleNextPart}
                  style={{
                    background: '#4CAF50', color: 'white', padding: '15px 40px',
                    border: 'none', borderRadius: 8, fontSize: '1.2rem', fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  Next Piece
                </button>
                <button
                  onClick={() => { setConfirmation(null); }}
                  style={{
                    background: '#FF9800', color: 'white', padding: '15px 25px',
                    border: 'none', borderRadius: 8, fontSize: '1rem', fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  Wrong - Go Back
                </button>
                <button
                  onClick={handleUndoFound}
                  style={{
                    background: '#f44336', color: 'white', padding: '15px 25px',
                    border: 'none', borderRadius: 8, fontSize: '1rem', fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  Undo
                </button>
              </div>
            </div>
          )}

          {/* Identification Result */}
          {identifyResult && !teachMode && !confirmation && (
            <div className="identify-result">
              {/* Detected color with alternatives */}
              {identifyResult.detected_color && (
                <div style={{ marginBottom: 12 }}>
                  <div style={{ fontSize: '0.9rem', color: '#666', marginBottom: 6 }}>Detected color (tap to correct):</div>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {(identifyResult.detected_color.alternatives || [identifyResult.detected_color]).map((alt, idx) => {
                      const isSelected = selectedColor ? selectedColor.name === alt.name : idx === 0;
                      return (
                        <div
                          key={idx}
                          onClick={() => setSelectedColor(alt)}
                          style={{
                            display: 'flex', alignItems: 'center', gap: 6,
                            padding: '6px 12px', borderRadius: 20, cursor: 'pointer',
                            border: isSelected ? '2px solid #4CAF50' : '2px solid #ddd',
                            background: isSelected ? '#f0fff0' : 'white',
                            transition: 'all 0.15s',
                          }}
                        >
                          <span style={{
                            width: 20, height: 20, borderRadius: '50%',
                            background: `#${alt.rgb}`,
                            border: '2px solid #aaa', display: 'inline-block', flexShrink: 0,
                          }} />
                          <span style={{ fontWeight: isSelected ? 700 : 500, fontSize: '0.9rem' }}>
                            {alt.name}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {isUnknown ? (
                <div className="result-header">
                  <h3>I don't know this part yet!</h3>
                </div>
              ) : (
                <>
                  {/* Match cards - show all candidates */}
                  <h3 style={{ margin: '0 0 10px 0' }}>
                    {identifyResult.matches.length > 1 ? 'Possible matches - tap the right one:' : 'Identified Part:'}
                  </h3>
                  <div style={{ display: 'flex', gap: 10, overflowX: 'auto', paddingBottom: 8 }}>
                    {identifyResult.matches.map((match, idx) => (
                      <div
                        key={idx}
                        onClick={() => setSelectedMatch(idx)}
                        style={{
                          minWidth: 140,
                          maxWidth: 180,
                          flex: '0 0 auto',
                          border: selectedMatch === idx ? '3px solid #4CAF50' : '2px solid #ddd',
                          borderRadius: 10,
                          padding: 10,
                          cursor: 'pointer',
                          background: selectedMatch === idx ? '#f0fff0' : 'white',
                          textAlign: 'center',
                          transition: 'all 0.15s',
                          boxShadow: selectedMatch === idx ? '0 2px 8px rgba(76,175,80,0.3)' : 'none',
                        }}
                      >
                        {match.img_url ? (
                          <img
                            src={match.img_url}
                            alt={match.part_name}
                            style={{
                              width: '100%', height: 100, objectFit: 'contain',
                              borderRadius: 6, marginBottom: 6, background: '#f5f5f5',
                            }}
                            onError={(e) => { e.target.style.display = 'none'; }}
                          />
                        ) : (
                          <div style={{
                            width: '100%', height: 100, background: '#f0f0f0',
                            borderRadius: 6, marginBottom: 6, display: 'flex',
                            alignItems: 'center', justifyContent: 'center', color: '#999',
                            fontSize: '0.8rem',
                          }}>No image</div>
                        )}
                        <div style={{ fontWeight: 600, fontSize: '0.85rem', lineHeight: 1.2 }}>
                          {match.part_name}
                        </div>
                        <div style={{ fontSize: '0.75rem', color: '#666', marginTop: 4 }}>
                          #{match.part_num}
                        </div>
                        {match.element_ids && match.element_ids.length > 0 && (
                          <div style={{ fontSize: '0.7rem', color: '#999', marginTop: 2 }}>
                            Book: {match.element_ids.slice(0, 2).join(', ')}
                          </div>
                        )}
                        {(() => {
                          const col = selectedColor || identifyResult.detected_color;
                          return col ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginTop: 4, justifyContent: 'center' }}>
                              <span style={{
                                width: 12, height: 12, borderRadius: '50%',
                                background: `#${col.rgb || 'ccc'}`,
                                border: '1px solid #ccc', display: 'inline-block',
                              }} />
                              <span style={{ fontSize: '0.75rem', color: '#666' }}>{col.name}</span>
                            </div>
                          ) : null;
                        })()}
                        <div style={{
                          fontSize: '0.75rem', marginTop: 4,
                          color: match.similarity > 0.8 ? '#4CAF50' : match.similarity > 0.6 ? '#FF9800' : '#f44336',
                          fontWeight: 600,
                        }}>
                          {(match.similarity * 100).toFixed(0)}% match
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Selected match details */}
                  {identifyResult.matches[selectedMatch] && (() => {
                    const match = identifyResult.matches[selectedMatch];
                    return (
                      <div style={{ marginTop: 12 }}>
                        {match.needed_by && match.needed_by.length > 0 ? (
                          <div className="teams-needed">
                            <h4>Needed by:</h4>
                            {match.needed_by.map((team, index) => (
                              <div
                                key={index}
                                className="team-need-item"
                                style={{ borderLeftColor: TEAM_COLORS[team.team_name] || '#888' }}
                              >
                                <div className="team-need-info">
                                  <span
                                    className="team-name-badge"
                                    style={{ backgroundColor: TEAM_COLORS[team.team_name] || '#888' }}
                                  >
                                    {team.team_name}
                                  </span>
                                  <span style={{
                                    display: 'inline-flex', alignItems: 'center', gap: 4,
                                    background: '#f5f5f5', padding: '2px 8px', borderRadius: 12, fontSize: '0.85rem',
                                  }}>
                                    <span style={{
                                      width: 14, height: 14, borderRadius: '50%',
                                      background: `#${team.color_rgb || 'ccc'}`,
                                      border: '1px solid #aaa', display: 'inline-block',
                                    }} />
                                    {team.color_name}
                                  </span>
                                  <span className="team-need-qty">
                                    x{team.still_needed}
                                  </span>
                                </div>
                                <button
                                  className="btn-mark-found"
                                  onClick={() => handleMarkAsFound(team, match)}
                                >
                                  Found
                                </button>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="no-teams-needed">
                            Not needed by any set - add to the big pile!
                          </div>
                        )}
                      </div>
                    );
                  })()}
                </>
              )}

              {/* Action buttons */}
              <div className="result-actions" style={{ gap: 10, display: 'flex', justifyContent: 'center', flexWrap: 'wrap', marginTop: 12 }}>
                <button
                  className="btn-teach"
                  onClick={() => setTeachMode(true)}
                  style={{
                    background: isUnknown ? '#FF9800' : '#2196F3',
                    color: 'white', padding: '15px 30px', border: 'none',
                    borderRadius: 8, fontSize: '1.1rem', fontWeight: 600, cursor: 'pointer',
                  }}
                >
                  {isUnknown ? "Tell me what it is!" : "None of these? Tell me!"}
                </button>
                <button
                  onClick={handleCapture}
                  disabled={loading}
                  style={{
                    background: '#9C27B0', color: 'white', padding: '15px 30px',
                    border: 'none', borderRadius: 8, fontSize: '1.1rem', fontWeight: 600, cursor: 'pointer',
                  }}
                >
                  Scan Again
                </button>
                <button className="btn-next-part" onClick={handleNextPart}>
                  Next Part
                </button>
              </div>
            </div>
          )}

          {/* Teach Mode */}
          {teachMode && (
            <div className="identify-result">
              <div className="result-header">
                <h3>What part is this?</h3>
              </div>

              <div style={{ padding: '10px 0' }}>
                <input
                  type="text"
                  placeholder="Search by part number or name (e.g. 3024 or Plate 1x1)..."
                  value={searchQuery}
                  onChange={(e) => handleSearch(e.target.value)}
                  autoFocus
                  style={{
                    width: '100%',
                    padding: '15px',
                    fontSize: '1.1rem',
                    border: '2px solid #ddd',
                    borderRadius: 8,
                    outline: 'none',
                    boxSizing: 'border-box',
                  }}
                />

                {searching && <div style={{ padding: 10, color: '#666' }}>Searching...</div>}

                {searchResults.length > 0 && (
                  <div style={{ marginTop: 10, maxHeight: 300, overflowY: 'auto' }}>
                    {searchResults.map((part, index) => (
                      <div
                        key={index}
                        onClick={() => handleTeach(part.part_num, part.part_name, part.color_name)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 12,
                          padding: '12px 15px',
                          background: 'white',
                          borderRadius: 8,
                          marginBottom: 6,
                          cursor: 'pointer',
                          border: '1px solid #e0e0e0',
                          transition: 'all 0.15s',
                        }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.background = '#f0f4ff';
                          e.currentTarget.style.borderColor = '#667eea';
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.background = 'white';
                          e.currentTarget.style.borderColor = '#e0e0e0';
                        }}
                      >
                        <span
                          style={{
                            width: 24,
                            height: 24,
                            borderRadius: '50%',
                            background: `#${part.color_rgb || 'ccc'}`,
                            border: '2px solid #ddd',
                            flexShrink: 0,
                          }}
                        />
                        <div style={{ flex: 1 }}>
                          <div style={{ fontWeight: 600 }}>{part.part_name}</div>
                          <div style={{ fontSize: '0.85rem', color: '#666' }}>
                            #{part.part_num} - {part.color_name}
                            {part.element_id && (
                              <span style={{ marginLeft: 6, color: '#999' }}>
                                (Book: {part.element_id})
                              </span>
                            )}
                          </div>
                        </div>
                        <div style={{
                          background: '#4CAF50',
                          color: 'white',
                          padding: '6px 12px',
                          borderRadius: 6,
                          fontSize: '0.85rem',
                          fontWeight: 600,
                        }}>
                          This one!
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {searchQuery.length >= 2 && !searching && searchResults.length === 0 && (
                  <div style={{ padding: 15, color: '#666', textAlign: 'center' }}>
                    No parts found matching "{searchQuery}"
                  </div>
                )}
              </div>

              <div className="result-actions" style={{ gap: 10, display: 'flex', justifyContent: 'center' }}>
                <button
                  onClick={() => { setTeachMode(false); setSearchQuery(''); setSearchResults([]); }}
                  style={{
                    background: '#666',
                    color: 'white',
                    padding: '12px 30px',
                    border: 'none',
                    borderRadius: 8,
                    fontSize: '1rem',
                    cursor: 'pointer',
                  }}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {loading && (
            <div className="camera-loading">
              <div className="spinner"></div>
              <div>Processing...</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default CameraView;
