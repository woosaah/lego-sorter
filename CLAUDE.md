# LEGO F1 Multi-Set Sorter - Web Application

Build a web application for tracking LEGO parts across 4 F1 car builds (McLaren, Alpine, Haas, Mercedes).

## Tech Stack
- **Backend**: FastAPI (Python)
- **Frontend**: React + Vite
- **Database**: PostgreSQL (already set up with schema and data loaded)

## Database Connection
- Host: `localhost` (running on same server)
- Database: `lego_sorter`
- User: `stuart`
- Password: Set via `DB_PASSWORD` environment variable
## Existing Database Schema

The database is already created with these key tables and views:

**Tables:**
- `f1_sets` - The 4 F1 car sets
- `lego_parts` - Master parts list
- `lego_colors` - All LEGO colors with RGB values
- `set_parts_required` - Parts needed per set with `quantity_needed` and `quantity_found` tracking
- `parts_found_log` - Audit trail

**Views (already created, use these):**
- `parts_progress` - Overall completion % per set
  ```sql
  SELECT * FROM parts_progress;
  -- Returns: set_num, team_name, set_name, total_parts_unique, total_parts_count, parts_found_count, completion_percent
  ```

- `missing_parts` - Parts still needed
  ```sql
  SELECT * FROM missing_parts WHERE team_name = 'McLaren';
  -- Returns: set_num, team_name, part_num, part_name, color_name, color_rgb, quantity_needed, quantity_found, still_needed, img_url
  ```

## Backend Requirements (FastAPI)

**File**: `backend/app.py`

### API Endpoints:

1. **GET `/api/progress`**
   - Returns all sets with completion percentages
   - Query: `SELECT * FROM parts_progress ORDER BY team_name`

2. **GET `/api/missing/{team_name}`**
   - Returns missing parts for a specific team
   - Query: `SELECT * FROM missing_parts WHERE team_name = %s ORDER BY still_needed DESC`

3. **GET `/api/missing`**
   - Returns all missing parts across all sets
   - Query: `SELECT * FROM missing_parts ORDER BY team_name, still_needed DESC`

4. **POST `/api/found`**
   - Mark a part as found
   - Body: `{set_num, part_num, color_id, quantity, found_by}`
   - Update: `UPDATE set_parts_required SET quantity_found = quantity_found + %s WHERE set_num=%s AND part_num=%s AND color_id=%s`
   - Log: `INSERT INTO parts_found_log (set_num, part_num, color_id, found_by) VALUES (...)`

5. **POST `/api/unfound`**
   - Undo marking a part as found
   - Body: `{set_num, part_num, color_id, quantity}`
   - Update: `UPDATE set_parts_required SET quantity_found = GREATEST(0, quantity_found - %s) WHERE ...`

6. **GET `/api/stats`**
   - Overall statistics
   - Query: `SELECT SUM(total_parts_count) as total_parts, SUM(parts_found_count) as total_found, ... FROM parts_progress`

### Server Configuration:
- Run on: `0.0.0.0:5000`
- Enable CORS for frontend development
- Use `psycopg2` for PostgreSQL connection
- Use `uvicorn` for serving

### Dependencies (`requirements.txt`):
```
fastapi
uvicorn
psycopg2-binary
pydantic
```

## Frontend Requirements (React + Vite)

**Directory**: `frontend/`

### F1 Team Theme Colors:
- **McLaren**: `#FF8700` (papaya orange)
- **Alpine**: `#0090FF` (blue)
- **Haas**: `#B6BABD` (silver/gray)
- **Mercedes**: `#00D2BE` (teal)

### Components:

1. **StatsOverview.jsx**
   - Display overall progress
   - Total parts, parts found, completion %
   - Grid layout with stat cards

2. **TeamCard.jsx**
   - Card for each F1 team with team color accent
   - Show: team name, progress bar, completion %
   - Click to expand and show parts list
   - Props: `{team_name, set_num, progress_data}`

3. **PartsList.jsx**
   - List of missing parts for a team
   - Each part shows:
     - Part name
     - Color name + color swatch (circle with `background: #${color_rgb}`)
     - Quantity: `found/needed` format
     - "Found" button (green, increments quantity_found)
     - "Undo" button (red, decrements quantity_found, only if quantity_found > 0)
   - Props: `{team_name, onPartUpdate}`

4. **App.jsx**
   - Main component
   - Fetch data from API endpoints
   - Grid layout of team cards
   - Auto-refresh progress after marking parts found
   - Racing/F1 themed header: "🏎️ LEGO F1 Multi-Set Sorter 🏎️"
   - Subtitle: "Cole's Racing Command Center"

### Styling:
- Modern, clean design
- F1 racing theme (checkered flag patterns, racing vibes)
- Gradient background
- Card-based layout
- Mobile responsive (grid collapses to single column)
- Smooth animations (progress bars, card hover effects)
- Color swatches for LEGO colors using RGB hex values

### State Management:
- Use React hooks (useState, useEffect)
- Fetch progress on mount
- Refresh after marking parts found/unfound
- Loading states

## Project Structure:
```
lego-sorter/
├── backend/
│   ├── app.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   ├── components/
│   │   │   ├── StatsOverview.jsx
│   │   │   ├── TeamCard.jsx
│   │   │   └── PartsList.jsx
│   │   └── App.css
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## Running the Application:

### Backend:
```bash
cd backend
pip install -r requirements.txt --break-system-packages
python3 app.py
# Runs on http://0.0.0.0:5000
```

### Frontend (development):
```bash
cd frontend
npm install
npm run dev
# Runs on http://localhost:5173
# Configure Vite to proxy API requests to backend:5000
```

### Frontend (production):
```bash
cd frontend
npm run build
# Serve dist/ folder from FastAPI static files
```

## Important Notes:

1. **Database password**: Need to update `DB_CONFIG` in `app.py` with actual password
2. **CORS**: Backend must allow frontend origin during development
3. **Color swatches**: Use `color_rgb` field from database (6-digit hex without #)
4. **Part images**: `img_url` field available but optional (can add later)
5. **Error handling**: Add try/catch for API calls, show user-friendly errors
6. **Loading states**: Show spinners while fetching data

## User Experience:

1. User opens web app on any device (laptop, phone, tablet)
2. Sees 4 team cards with progress bars
3. Clicks McLaren card → expands to show missing parts
4. Finds a black plate (part 3024) in LEGO pile
5. Clicks "Found" button next to that part
6. Progress bar updates, part moves down list or disappears when complete
7. Can click "Undo" if marked wrong part

## Future Enhancements (not required now):
- Camera integration for part identification
- Search/filter parts
- Export missing parts list
- Print checklist
- Multi-user support (Cole vs Stuart tracking)

---

## Example API Response Formats:

**GET `/api/progress`:**
```json
[
  {
    "set_num": "76919-1",
    "team_name": "McLaren",
    "set_name": "2023 McLaren Formula 1 Car",
    "total_parts_unique": 87,
    "total_parts_count": 240,
    "parts_found_count": 0,
    "completion_percent": 0.0
  },
  ...
]
```

**GET `/api/missing/McLaren`:**
```json
[
  {
    "set_num": "76919-1",
    "team_name": "McLaren",
    "part_num": "99780",
    "part_name": "Bracket 1 x 2 - 1 x 2 Inverted",
    "color_name": "Black",
    "color_rgb": "05131D",
    "quantity_needed": 8,
    "quantity_found": 0,
    "still_needed": 8,
    "img_url": "https://..."
  },
  ...
]
```

---

Build this application with clean, maintainable code. Focus on user experience - make it fun and easy for Stuart and Cole to track their LEGO sorting progress! 🏎️
