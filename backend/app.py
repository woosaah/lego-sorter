from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Optional, List
import uvicorn
import requests
import base64
import os
from io import BytesIO
from datetime import datetime
import json

app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Camera configuration (IP Webcam app URL)
CAMERA_URL = os.environ.get('CAMERA_URL', 'http://192.168.1.225:8080/video')

# CLIP identification service (GPU machine)
CLIP_URL = os.environ.get('CLIP_URL', 'http://192.168.1.227:8000')

# Database configuration
DB_CONFIG = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'database': os.environ.get('DB_NAME', 'lego_sorter'),
    'user': os.environ.get('DB_USER', 'stuart'),
    'password': os.environ.get('DB_PASSWORD', 'changeme')
}

def get_db_connection():
    """Create database connection"""
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)


# Request models
class PartFoundRequest(BaseModel):
    set_num: str
    part_num: str
    color_id: int
    quantity: int
    found_by: str = "Stuart"

class PartUnfoundRequest(BaseModel):
    set_num: str
    part_num: str
    color_id: int
    quantity: int

class IdentifyRequest(BaseModel):
    image: str  # base64 encoded image

class TeachRequest(BaseModel):
    image: str  # base64 encoded image
    part_num: str
    part_name: str = ""
    color_name: str = ""

class SearchPartsRequest(BaseModel):
    query: str

class AddSetRequest(BaseModel):
    set_num: str
    team_name: str
    theme_color: str = "#888888"


# API Endpoints

@app.get("/api/progress")
def get_progress():
    """Get completion progress for all sets"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM parts_progress ORDER BY team_name")
        results = cur.fetchall()
        cur.close()
        conn.close()
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/missing/{team_name}")
def get_missing_parts(team_name: str):
    """Get missing parts for a specific team"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM missing_parts WHERE team_name = %s ORDER BY still_needed DESC",
            (team_name,)
        )
        results = cur.fetchall()
        cur.close()
        conn.close()
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/missing")
def get_all_missing_parts():
    """Get all missing parts across all sets"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM missing_parts ORDER BY team_name, still_needed DESC")
        results = cur.fetchall()
        cur.close()
        conn.close()
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/found")
def mark_part_found(request: PartFoundRequest):
    """Mark a part as found"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute(
            """UPDATE set_parts_required
               SET quantity_found = quantity_found + %s
               WHERE set_num = %s AND part_num = %s AND color_id = %s""",
            (request.quantity, request.set_num, request.part_num, request.color_id)
        )

        cur.execute(
            """INSERT INTO parts_found_log (set_num, part_num, color_id, found_by)
               VALUES (%s, %s, %s, %s)""",
            (request.set_num, request.part_num, request.color_id, request.found_by)
        )

        conn.commit()
        cur.close()
        conn.close()

        return {"status": "success", "message": "Part marked as found"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/unfound")
def mark_part_unfound(request: PartUnfoundRequest):
    """Undo marking a part as found"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute(
            """UPDATE set_parts_required
               SET quantity_found = GREATEST(0, quantity_found - %s)
               WHERE set_num = %s AND part_num = %s AND color_id = %s""",
            (request.quantity, request.set_num, request.part_num, request.color_id)
        )

        conn.commit()
        cur.close()
        conn.close()

        return {"status": "success", "message": "Part unmarked"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stats")
def get_stats():
    """Get overall statistics"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """SELECT
                SUM(total_parts_count) as total_parts,
                SUM(parts_found_count) as total_found,
                ROUND(AVG(completion_percent), 2) as avg_completion
               FROM parts_progress"""
        )
        result = cur.fetchone()
        cur.close()
        conn.close()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Camera endpoints

@app.get("/api/camera/feed")
def get_camera_feed():
    """Proxy the camera feed from the phone"""
    try:
        def generate():
            response = requests.get(CAMERA_URL, stream=True, timeout=5)
            for chunk in response.iter_content(chunk_size=1024):
                yield chunk

        return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Camera feed unavailable: {str(e)}")

@app.get("/api/camera/url")
def get_camera_url():
    """Return the camera feed URL for the frontend"""
    return {"url": CAMERA_URL}


@app.post("/api/camera/capture")
def capture_frame():
    """Capture a frame from the camera feed"""
    try:
        response = requests.get(CAMERA_URL.replace('/video', '/shot.jpg'), timeout=5)

        if response.status_code == 200:
            image_base64 = base64.b64encode(response.content).decode('utf-8')
            return {
                "image": image_base64,
                "timestamp": datetime.now().isoformat()
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to capture frame")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Capture failed: {str(e)}")

# CLIP identification endpoints

@app.post("/api/identify")
def identify_part(request: IdentifyRequest):
    """Identify a LEGO part from an image using CLIP"""
    try:
        img_bytes = base64.b64decode(request.image)

        # Call CLIP service
        try:
            files = {
                'image': ('lego_piece.jpg', BytesIO(img_bytes), 'image/jpeg')
            }
            ai_response = requests.post(
                f"{CLIP_URL}/analyze_lego",
                files=files,
                data={'piece_type': 'lego'},
                timeout=30
            )
            ai_response.raise_for_status()
            ai_result = ai_response.json()

            print(f"CLIP Response: {ai_result}")

            color_name = ai_result.get('color', 'Unknown')
            part_num = ai_result.get('part_number', '')
            part_name = ai_result.get('part_name', '')
            confidence = ai_result.get('confidence', 0.0)
            matches = ai_result.get('matches', [])
            known_parts = ai_result.get('known_parts_count', 0)

            identification = {
                "color_name": color_name,
                "part_num": part_num,
                "part_name": part_name,
                "confidence": confidence
            }

        except requests.exceptions.RequestException as e:
            print(f"CLIP service unavailable: {e}")
            identification = {
                "color_name": "Unknown",
                "part_num": "",
                "part_name": "Service unavailable",
                "confidence": 0.0,
            }
            matches = []
            known_parts = 0
            ai_result = None

        # Get detected color from CLIP response
        detected_color = ai_result.get("detected_color") if ai_result else None
        detected_color_name = detected_color.get("name") if detected_color else None
        detected_color_id = detected_color.get("id") if detected_color else None

        # Enrich all unique matches with image URLs, element IDs, and needed_by info
        enriched_matches = []
        seen_parts = set()
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            for m in matches:
                pn = m.get("part_num", "")
                if not pn or pn in seen_parts:
                    continue
                seen_parts.add(pn)

                # Use detected color to find the right color-specific image
                # Try detected color first, then any color
                img_url = None
                if detected_color_id is not None:
                    cur.execute(
                        """SELECT spr.img_url FROM set_parts_required spr
                           WHERE spr.part_num = %s AND spr.color_id = %s
                           AND spr.img_url IS NOT NULL AND spr.img_url != ''
                           LIMIT 1""",
                        (pn, detected_color_id)
                    )
                    row = cur.fetchone()
                    if row:
                        img_url = row["img_url"]

                if not img_url:
                    cur.execute(
                        """SELECT spr.img_url FROM set_parts_required spr
                           WHERE spr.part_num = %s AND spr.img_url IS NOT NULL AND spr.img_url != ''
                           LIMIT 1""",
                        (pn,)
                    )
                    row = cur.fetchone()
                    if row:
                        img_url = row["img_url"]

                if not img_url:
                    cur.execute(
                        """SELECT img_url FROM rebrickable_inventory_parts
                           WHERE part_num = %s AND img_url IS NOT NULL AND img_url != ''
                           LIMIT 1""",
                        (pn,)
                    )
                    row = cur.fetchone()
                    if row:
                        img_url = row["img_url"]

                # Element IDs - prefer detected color
                if detected_color_id is not None:
                    cur.execute(
                        """SELECT e.element_id FROM rebrickable_elements e
                           WHERE e.part_num = %s AND e.color_id = %s LIMIT 5""",
                        (pn, detected_color_id)
                    )
                    element_ids = [row["element_id"] for row in cur.fetchall()]
                    if not element_ids:
                        cur.execute(
                            """SELECT e.element_id FROM rebrickable_elements e WHERE e.part_num = %s LIMIT 5""",
                            (pn,)
                        )
                        element_ids = [row["element_id"] for row in cur.fetchall()]
                else:
                    cur.execute(
                        """SELECT e.element_id FROM rebrickable_elements e WHERE e.part_num = %s LIMIT 5""",
                        (pn,)
                    )
                    element_ids = [row["element_id"] for row in cur.fetchall()]

                # Which teams need this part - use detected color if available
                if detected_color_name:
                    cur.execute(
                        """SELECT DISTINCT m.team_name, m.set_num, m.still_needed, m.color_name, m.color_rgb,
                                  spr.color_id
                           FROM missing_parts m
                           JOIN set_parts_required spr ON m.set_num = spr.set_num AND m.part_num = spr.part_num
                           JOIN lego_colors c ON spr.color_id = c.id AND c.name = m.color_name
                           WHERE m.part_num = %s AND m.color_name ILIKE %s AND m.still_needed > 0
                           ORDER BY m.team_name""",
                        (pn, detected_color_name)
                    )
                    needed_by = cur.fetchall()
                    # If no match with detected color, show all colors needed
                    if not needed_by:
                        cur.execute(
                            """SELECT DISTINCT m.team_name, m.set_num, m.still_needed, m.color_name, m.color_rgb,
                                      spr.color_id
                               FROM missing_parts m
                               JOIN set_parts_required spr ON m.set_num = spr.set_num AND m.part_num = spr.part_num
                               JOIN lego_colors c ON spr.color_id = c.id AND c.name = m.color_name
                               WHERE m.part_num = %s AND m.still_needed > 0
                               ORDER BY m.team_name""",
                            (pn,)
                        )
                        needed_by = cur.fetchall()
                else:
                    cur.execute(
                        """SELECT DISTINCT m.team_name, m.set_num, m.still_needed, m.color_name, m.color_rgb,
                                  spr.color_id
                           FROM missing_parts m
                           JOIN set_parts_required spr ON m.set_num = spr.set_num AND m.part_num = spr.part_num
                           JOIN lego_colors c ON spr.color_id = c.id AND c.name = m.color_name
                           WHERE m.part_num = %s AND m.still_needed > 0
                           ORDER BY m.team_name""",
                        (pn,)
                    )
                    needed_by = cur.fetchall()

                # Use detected color name + rgb for display
                display_color = detected_color_name or m.get("color_name", "")
                display_color_rgb = detected_color.get("rgb", "") if detected_color else ""

                enriched_matches.append({
                    "part_num": pn,
                    "part_name": m.get("part_name", ""),
                    "color_name": display_color,
                    "color_rgb": display_color_rgb,
                    "similarity": m.get("similarity", 0),
                    "img_url": img_url,
                    "element_ids": element_ids,
                    "needed_by": needed_by,
                })

            cur.close()
            conn.close()
        except Exception as db_error:
            print(f"Database error enriching matches: {db_error}")

        # Best match info for backwards compat
        best = enriched_matches[0] if enriched_matches else None

        # Determine result from best match
        if not identification.get("part_num"):
            result = "UNKNOWN"
        elif best and len(best.get("needed_by", [])) == 0:
            result = "BIG PILE"
        elif best and len(best.get("needed_by", [])) == 1:
            result = best["needed_by"][0]['team_name'].upper()
        else:
            result = "MULTIPLE SETS"

        return {
            "success": True,
            "identified": {
                "part_num": identification.get("part_num", ""),
                "color_name": identification.get("color_name", "Unknown"),
                "part_name": identification.get("part_name", "Unknown"),
                "confidence": identification.get("confidence", 0.0),
                "element_ids": best["element_ids"] if best else [],
                "img_url": best["img_url"] if best else None,
            },
            "detected_color": detected_color,
            "matches": enriched_matches,
            "needed_by": best["needed_by"] if best else [],
            "result": result,
            "known_parts_count": known_parts,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Identification failed: {str(e)}")


@app.post("/api/teach")
def teach_part(request: TeachRequest):
    """Teach the model what a part is - stores image + label for future matching"""
    try:
        img_bytes = base64.b64decode(request.image)

        # If no part_name provided, look it up in the database
        part_name = request.part_name
        color_name = request.color_name
        if not part_name:
            try:
                conn = get_db_connection()
                cur = conn.cursor()
                cur.execute("SELECT name FROM lego_parts WHERE part_num = %s", (request.part_num,))
                row = cur.fetchone()
                if row:
                    part_name = row['name']
                cur.close()
                conn.close()
            except Exception:
                pass

        # Send to CLIP service
        try:
            files = {
                'image': ('lego_piece.jpg', BytesIO(img_bytes), 'image/jpeg')
            }
            data = {
                'part_num': request.part_num,
                'part_name': part_name,
                'color_name': color_name,
            }
            response = requests.post(
                f"{CLIP_URL}/teach",
                files=files,
                data=data,
                timeout=30
            )
            response.raise_for_status()
            result = response.json()

            return {
                "status": "success",
                "message": f"Learned {request.part_num} ({part_name})",
                "total_images": result.get("total_images", 0),
                "unique_parts": result.get("unique_parts", 0),
            }

        except requests.exceptions.RequestException as e:
            raise HTTPException(status_code=503, detail=f"CLIP service unavailable: {str(e)}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Teach failed: {str(e)}")


@app.get("/api/ai/stats")
def get_ai_stats():
    """Get CLIP model statistics - how many parts it knows"""
    try:
        response = requests.get(f"{CLIP_URL}/stats", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        return {"total_images": 0, "unique_parts": 0, "error": str(e)}


@app.get("/api/ai/health")
def get_ai_health():
    """Check CLIP service health"""
    try:
        response = requests.get(f"{CLIP_URL}/health", timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        return {"status": "unavailable", "error": str(e)}


@app.get("/api/search_parts")
def search_parts(q: str):
    """Search parts by name, part number, or LEGO element ID"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # First try element ID lookup (the numbers from LEGO instruction booklets)
        cur.execute(
            """SELECT DISTINCT e.part_num, p.name as part_name, c.name as color_name, c.rgb as color_rgb, e.color_id, e.element_id
               FROM rebrickable_elements e
               JOIN lego_parts p ON e.part_num = p.part_num
               JOIN lego_colors c ON e.color_id = c.id
               WHERE e.element_id = %s""",
            (q.strip(),)
        )
        element_results = cur.fetchall()

        if element_results:
            cur.close()
            conn.close()
            return element_results

        # Fall back to part number / name search across ALL parts
        # First check if any are in our sets (with color info)
        cur.execute(
            """SELECT DISTINCT p.part_num, p.name as part_name, c.name as color_name, c.rgb as color_rgb, c.id as color_id,
                      (SELECT string_agg(e.element_id, ', ') FROM rebrickable_elements e WHERE e.part_num = p.part_num AND e.color_id = c.id) as element_id
               FROM set_parts_required spr
               JOIN lego_parts p ON spr.part_num = p.part_num
               JOIN lego_colors c ON spr.color_id = c.id
               WHERE p.part_num ILIKE %s OR p.name ILIKE %s
               ORDER BY p.name
               LIMIT 20""",
            (f"%{q}%", f"%{q}%")
        )
        set_results = cur.fetchall()

        # Also search all parts (without color, for parts not in any set)
        cur.execute(
            """SELECT DISTINCT p.part_num, p.name as part_name
               FROM lego_parts p
               WHERE (p.part_num ILIKE %s OR p.name ILIKE %s)
                 AND NOT EXISTS (
                     SELECT 1 FROM set_parts_required spr
                     WHERE spr.part_num = p.part_num
                       AND EXISTS (SELECT 1 FROM lego_parts lp WHERE lp.part_num = spr.part_num AND (lp.part_num ILIKE %s OR lp.name ILIKE %s))
                 )
               ORDER BY p.name
               LIMIT 10""",
            (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%")
        )
        all_results = [dict(r, color_name="", color_rgb="", color_id=None) for r in cur.fetchall()]

        cur.close()
        conn.close()
        return set_results + all_results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/search_sets")
def search_sets(q: str):
    """Search Rebrickable sets by set number or name"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """SELECT rs.set_num, rs.name as set_name, rs.year, rs.num_parts, rs.img_url
               FROM rebrickable_sets rs
               WHERE rs.set_num ILIKE %s OR rs.name ILIKE %s
               ORDER BY rs.year DESC, rs.set_num
               LIMIT 20""",
            (f"%{q}%", f"%{q}%")
        )
        results = cur.fetchall()
        cur.close()
        conn.close()
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/add_set")
def add_set(request: AddSetRequest):
    """Add a new LEGO set from Rebrickable data"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # Check if set already exists
        cur.execute("SELECT set_num FROM f1_sets WHERE set_num = %s", (request.set_num,))
        if cur.fetchone():
            cur.close()
            conn.close()
            raise HTTPException(status_code=409, detail=f"Set {request.set_num} already exists")

        # Find the latest inventory for this set
        cur.execute(
            """SELECT id, version FROM rebrickable_inventories
               WHERE set_num = %s ORDER BY version DESC LIMIT 1""",
            (request.set_num,)
        )
        inv = cur.fetchone()
        if not inv:
            cur.close()
            conn.close()
            raise HTTPException(status_code=404, detail=f"Set {request.set_num} not found in Rebrickable data")

        inventory_id = inv['id']

        # Get the parts for this set
        cur.execute(
            """SELECT part_num, color_id, quantity, is_spare, img_url
               FROM rebrickable_inventory_parts
               WHERE inventory_id = %s""",
            (inventory_id,)
        )
        parts = cur.fetchall()

        if not parts:
            cur.close()
            conn.close()
            raise HTTPException(status_code=404, detail=f"No parts found for set {request.set_num}")

        # Get set name from rebrickable_sets
        cur.execute("SELECT name, year FROM rebrickable_sets WHERE set_num = %s", (request.set_num,))
        set_info = cur.fetchone()
        set_name = set_info['name'] if set_info else request.set_num
        set_year = set_info['year'] if set_info else 2025

        # Insert the set
        cur.execute(
            """INSERT INTO f1_sets (set_num, set_name, team_name, theme_color, year)
               VALUES (%s, %s, %s, %s, %s)""",
            (request.set_num, set_name, request.team_name, request.theme_color, set_year)
        )

        # Insert parts, skipping any with missing foreign keys
        inserted = 0
        skipped = 0
        for part in parts:
            try:
                cur.execute("SAVEPOINT part_insert")
                cur.execute(
                    """INSERT INTO set_parts_required (set_num, part_num, color_id, quantity_needed, is_spare, img_url)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (set_num, part_num, color_id, is_spare)
                       DO UPDATE SET quantity_needed = EXCLUDED.quantity_needed""",
                    (request.set_num, part['part_num'], part['color_id'],
                     part['quantity'], part['is_spare'], part['img_url'])
                )
                cur.execute("RELEASE SAVEPOINT part_insert")
                inserted += 1
            except Exception:
                cur.execute("ROLLBACK TO SAVEPOINT part_insert")
                skipped += 1

        conn.commit()

        # Get total parts count
        cur.execute(
            """SELECT SUM(quantity_needed) as total
               FROM set_parts_required
               WHERE set_num = %s AND (is_spare = false OR is_spare IS NULL)""",
            (request.set_num,)
        )
        total = cur.fetchone()

        # Update num_parts
        cur.execute(
            "UPDATE f1_sets SET num_parts = %s WHERE set_num = %s",
            (total['total'] if total and total['total'] else 0, request.set_num)
        )
        conn.commit()
        cur.close()
        conn.close()

        return {
            "status": "success",
            "set_num": request.set_num,
            "team_name": request.team_name,
            "parts_added": inserted,
            "parts_skipped": skipped,
            "total_parts": total['total'] if total and total['total'] else 0,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/remove_set/{set_num}")
def remove_set(set_num: str):
    """Remove a set and all its parts"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT set_num, team_name FROM f1_sets WHERE set_num = %s", (set_num,))
        existing = cur.fetchone()
        if not existing:
            cur.close()
            conn.close()
            raise HTTPException(status_code=404, detail=f"Set {set_num} not found")

        # CASCADE will handle set_parts_required
        cur.execute("DELETE FROM parts_found_log WHERE set_num = %s", (set_num,))
        cur.execute("DELETE FROM f1_sets WHERE set_num = %s", (set_num,))
        conn.commit()
        cur.close()
        conn.close()

        return {"status": "success", "message": f"Removed {existing['team_name']} ({set_num})"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/update_set/{set_num}")
def update_set(set_num: str, data: dict):
    """Update set name or team name"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        if 'set_name' in data:
            cur.execute("UPDATE f1_sets SET set_name = %s WHERE set_num = %s", (data['set_name'], set_num))
        if 'team_name' in data:
            cur.execute("UPDATE f1_sets SET team_name = %s WHERE set_num = %s", (data['team_name'], set_num))
        if 'theme_color' in data:
            cur.execute("UPDATE f1_sets SET theme_color = %s WHERE set_num = %s", (data['theme_color'], set_num))

        conn.commit()
        cur.close()
        conn.close()
        return {"status": "success"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=5002)
