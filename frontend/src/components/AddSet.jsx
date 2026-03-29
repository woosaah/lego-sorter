import React, { useState, useRef } from 'react';

function AddSet({ onSetAdded }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [teamName, setTeamName] = useState('');
  const [themeColor, setThemeColor] = useState('#888888');
  const [selectedSet, setSelectedSet] = useState(null);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState(null);
  const searchTimeout = useRef(null);

  const handleSearch = (value) => {
    setQuery(value);
    setSelectedSet(null);
    setMessage(null);

    if (searchTimeout.current) clearTimeout(searchTimeout.current);

    if (value.length < 2) {
      setResults([]);
      return;
    }

    searchTimeout.current = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetch(`/api/search_sets?q=${encodeURIComponent(value)}`);
        const data = await res.json();
        setResults(data);
      } catch (e) {
        console.error('Search error:', e);
      } finally {
        setSearching(false);
      }
    }, 300);
  };

  const handleAdd = async () => {
    if (!selectedSet || !teamName.trim()) return;

    setAdding(true);
    setMessage(null);
    try {
      const res = await fetch('/api/add_set', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          set_num: selectedSet.set_num,
          team_name: teamName.trim(),
          theme_color: themeColor,
        })
      });

      const data = await res.json();

      if (!res.ok) {
        setMessage({ type: 'error', text: data.detail || 'Failed to add set' });
        return;
      }

      setMessage({
        type: 'success',
        text: `Added ${data.set_num} with ${data.total_parts} parts (${data.parts_skipped} skipped)`
      });

      setQuery('');
      setResults([]);
      setSelectedSet(null);
      setTeamName('');

      if (onSetAdded) onSetAdded();
    } catch (e) {
      setMessage({ type: 'error', text: 'Failed to add set: ' + e.message });
    } finally {
      setAdding(false);
    }
  };

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        style={{
          display: 'block',
          margin: '20px auto',
          padding: '12px 30px',
          background: 'rgba(255,255,255,0.15)',
          color: 'white',
          border: '2px dashed rgba(255,255,255,0.4)',
          borderRadius: 12,
          fontSize: '1.1rem',
          cursor: 'pointer',
          transition: 'all 0.2s',
        }}
        onMouseEnter={(e) => {
          e.currentTarget.style.background = 'rgba(255,255,255,0.25)';
          e.currentTarget.style.borderColor = 'rgba(255,255,255,0.7)';
        }}
        onMouseLeave={(e) => {
          e.currentTarget.style.background = 'rgba(255,255,255,0.15)';
          e.currentTarget.style.borderColor = 'rgba(255,255,255,0.4)';
        }}
      >
        + Add LEGO Set
      </button>
    );
  }

  return (
    <div style={{
      background: 'white',
      borderRadius: 15,
      padding: 25,
      marginBottom: 25,
      boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
        <h3 style={{ margin: 0 }}>Add a LEGO Set</h3>
        <button
          onClick={() => { setOpen(false); setQuery(''); setResults([]); setSelectedSet(null); setMessage(null); }}
          style={{ background: 'none', border: 'none', fontSize: '1.5rem', cursor: 'pointer', color: '#666' }}
        >
          x
        </button>
      </div>

      {/* Search */}
      <input
        type="text"
        placeholder="Search by set number (e.g. 42151-1, 76919)..."
        value={query}
        onChange={(e) => handleSearch(e.target.value)}
        autoFocus
        style={{
          width: '100%',
          padding: 12,
          fontSize: '1rem',
          border: '2px solid #ddd',
          borderRadius: 8,
          marginBottom: 10,
          boxSizing: 'border-box',
        }}
      />

      {searching && <div style={{ padding: 8, color: '#666' }}>Searching...</div>}

      {/* Search Results */}
      {results.length > 0 && !selectedSet && (
        <div style={{ maxHeight: 200, overflowY: 'auto', marginBottom: 15 }}>
          {results.map((set, i) => (
            <div
              key={i}
              onClick={() => { setSelectedSet(set); if (!teamName) setTeamName(set.set_name || ''); }}
              style={{
                padding: '10px 15px',
                background: '#f9f9f9',
                borderRadius: 6,
                marginBottom: 4,
                cursor: 'pointer',
                border: '1px solid #e0e0e0',
                display: 'flex',
                alignItems: 'center',
                gap: 12,
                transition: 'all 0.15s',
              }}
              onMouseEnter={(e) => { e.currentTarget.style.background = '#e8f0fe'; }}
              onMouseLeave={(e) => { e.currentTarget.style.background = '#f9f9f9'; }}
            >
              {set.img_url && (
                <img src={set.img_url} alt="" style={{ width: 50, height: 50, objectFit: 'contain', borderRadius: 4 }} />
              )}
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600 }}>{set.set_name || set.set_num}</div>
                <div style={{ fontSize: '0.85rem', color: '#666' }}>
                  {set.set_num} &middot; {set.year} &middot; {set.num_parts} parts
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Selected set - configure */}
      {selectedSet && (
        <div style={{ marginTop: 10 }}>
          <div style={{
            padding: 15,
            background: '#e8f5e9',
            borderRadius: 8,
            marginBottom: 15,
            display: 'flex',
            alignItems: 'center',
            gap: 12,
          }}>
            {selectedSet.img_url && (
              <img src={selectedSet.img_url} alt="" style={{ width: 60, height: 60, objectFit: 'contain' }} />
            )}
            <div>
              <div style={{ fontWeight: 700 }}>{selectedSet.set_name || selectedSet.set_num}</div>
              <div style={{ fontSize: '0.9rem', color: '#666' }}>{selectedSet.set_num} &middot; {selectedSet.num_parts} parts</div>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 10, marginBottom: 15, flexWrap: 'wrap' }}>
            <input
              type="text"
              placeholder="Team/set name (e.g. Ferrari, Star Wars)"
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              style={{
                flex: 1,
                minWidth: 200,
                padding: 12,
                fontSize: '1rem',
                border: '2px solid #ddd',
                borderRadius: 8,
              }}
            />
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <label style={{ fontSize: '0.9rem', color: '#666' }}>Color:</label>
              <input
                type="color"
                value={themeColor}
                onChange={(e) => setThemeColor(e.target.value)}
                style={{ width: 50, height: 40, border: 'none', borderRadius: 6, cursor: 'pointer' }}
              />
            </div>
          </div>

          <button
            onClick={handleAdd}
            disabled={adding || !teamName.trim()}
            style={{
              width: '100%',
              padding: 15,
              background: teamName.trim() ? '#4CAF50' : '#ccc',
              color: 'white',
              border: 'none',
              borderRadius: 8,
              fontSize: '1.1rem',
              fontWeight: 600,
              cursor: teamName.trim() ? 'pointer' : 'not-allowed',
            }}
          >
            {adding ? 'Adding...' : `Add ${selectedSet.set_num} as "${teamName || '...'}"`}
          </button>
        </div>
      )}

      {/* Message */}
      {message && (
        <div style={{
          marginTop: 15,
          padding: 12,
          borderRadius: 8,
          background: message.type === 'success' ? '#e8f5e9' : '#fce4ec',
          color: message.type === 'success' ? '#2e7d32' : '#c62828',
          fontWeight: 600,
        }}>
          {message.text}
        </div>
      )}
    </div>
  );
}

export default AddSet;
