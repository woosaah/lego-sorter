"""
LEGO Brick CLIP Identification Server

Uses CLIP embeddings to identify LEGO parts via similarity matching.
Learns from user corrections - gets smarter with every brick you sort.

Run on GPU machine (192.168.1.227):
    python clip_server.py
"""

import argparse
import base64
import io
import json
import os
import shutil
import time
from pathlib import Path

import clip
import colorsys
import numpy as np
import torch
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image

# ============================================================
# CONFIG
# ============================================================
DATA_DIR = r"C:\lego-yolo\clip_data"
EMBEDDINGS_FILE = os.path.join(DATA_DIR, "embeddings.npz")
LABELS_FILE = os.path.join(DATA_DIR, "labels.json")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
DEFAULT_PORT = 8000
TOP_K = 5  # Number of top matches to return
MIN_CONFIDENCE = 0.5  # Below this, say "I don't know"
LEGO_COLORS_FILE = os.path.join(DATA_DIR, "lego_colors.json")

app = FastAPI(title="LEGO CLIP Identification Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state
model = None
preprocess = None
device = None
embeddings_db = None  # numpy array of shape (N, 512)
labels_db = None  # list of dicts: {part_num, part_name, color_name, image_path}
lego_colors = None  # list of dicts: {id, name, rgb}
lego_colors_lab = None  # numpy array of LAB values for fast matching


def rgb_to_lab(r, g, b):
    """Convert RGB (0-255) to CIE LAB color space for perceptual matching"""
    # RGB to linear
    def linearize(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rl, gl, bl = linearize(r), linearize(g), linearize(b)

    # Linear RGB to XYZ (D65 illuminant)
    x = rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375
    y = rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750
    z = rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041

    # XYZ to LAB
    xn, yn, zn = 0.95047, 1.0, 1.08883
    def f(t):
        return t ** (1/3) if t > 0.008856 else 7.787 * t + 16/116

    fx, fy, fz = f(x/xn), f(y/yn), f(z/zn)
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    b_val = 200 * (fy - fz)
    return L, a, b_val


def find_brick_region(img: Image.Image) -> tuple:
    """Find the LEGO brick in a white-background scanning station image and crop to it.
    Uses connected component analysis to find the actual brick, ignoring shadows.
    Returns (cropped_image, crop_box) where crop_box is (x1, y1, x2, y2) in original image coords."""
    from scipy import ndimage

    pixels = np.array(img).astype(np.float32)
    h, w = pixels.shape[:2]

    brightness = pixels.mean(axis=2)
    max_channel = pixels.max(axis=2)
    min_channel = pixels.min(axis=2)
    saturation = max_channel - min_channel

    def _crop_from_mask(mask, img, h, w):
        labeled, num_features = ndimage.label(mask)
        if num_features == 0:
            return None
        sizes = ndimage.sum(mask, labeled, range(1, num_features + 1))
        biggest = int(np.argmax(sizes)) + 1
        if sizes[biggest - 1] < 50:
            return None
        component = labeled == biggest
        rows = np.any(component, axis=1)
        cols = np.any(component, axis=0)
        rmin, rmax = np.where(rows)[0][[0, -1]]
        cmin, cmax = np.where(cols)[0][[0, -1]]
        bh, bw = rmax - rmin, cmax - cmin
        pad = max(int(max(bh, bw) * 0.5), 20)
        x1 = max(0, cmin - pad)
        y1 = max(0, rmin - pad)
        x2 = min(w, cmax + pad)
        y2 = min(h, rmax + pad)
        return img.crop((x1, y1, x2, y2)), (x1, y1, x2, y2)

    # Phase 1: Find colored pixels (saturation > 50, not white/near-white)
    brick_mask = (saturation > 50) & (brightness > 40) & (brightness < 230)
    result = _crop_from_mask(brick_mask, img, h, w)
    if result:
        return result

    # Phase 2: Try for dark bricks (black, dark gray, dark blue etc.)
    dark_mask = (brightness < 100) & (brightness > 10)
    result = _crop_from_mask(dark_mask, img, h, w)
    if result:
        return result

    # Phase 3: Try for white/light gray bricks (subtle against white background)
    soft_mask = (saturation > 15) & (brightness < 210) & (brightness > 40)
    labeled3, num3 = ndimage.label(soft_mask)
    if num3 > 0:
        sizes3 = ndimage.sum(soft_mask, labeled3, range(1, num3 + 1))
        biggest3 = int(np.argmax(sizes3)) + 1
        if sizes3[biggest3 - 1] > 50:
            component = labeled3 == biggest3
            rows = np.any(component, axis=1)
            cols = np.any(component, axis=0)
            rmin, rmax = np.where(rows)[0][[0, -1]]
            cmin, cmax = np.where(cols)[0][[0, -1]]
            bh, bw = rmax - rmin, cmax - cmin
            if bh < h * 0.5 and bw < w * 0.5:
                pad = max(int(max(bh, bw) * 0.5), 20)
                x1, y1 = max(0, cmin - pad), max(0, rmin - pad)
                x2, y2 = min(w, cmax + pad), min(h, rmax + pad)
                return img.crop((x1, y1, x2, y2)), (x1, y1, x2, y2)

    # Fallback: center crop
    margin_x, margin_y = w // 4, h // 4
    box = (margin_x, margin_y, w - margin_x, h - margin_y)
    return img.crop(box), box


def extract_dominant_color(img: Image.Image) -> tuple:
    """Extract the dominant color of the LEGO brick using only the masked brick pixels,
    not the padded crop which includes white background."""
    from scipy import ndimage

    pixels = np.array(img).astype(np.float32)
    h, w = pixels.shape[:2]

    brightness = pixels.mean(axis=2)
    max_channel = pixels.max(axis=2)
    min_channel = pixels.min(axis=2)
    saturation = max_channel - min_channel

    # Try each phase to find brick pixels (same as find_brick_region)
    brick_pixels = None

    # Phase 1: Colored pixels
    mask1 = (saturation > 50) & (brightness > 40) & (brightness < 230)
    labeled1, num1 = ndimage.label(mask1)
    if num1 > 0:
        sizes1 = ndimage.sum(mask1, labeled1, range(1, num1 + 1))
        biggest1 = int(np.argmax(sizes1)) + 1
        if sizes1[biggest1 - 1] > 50:
            brick_pixels = pixels[labeled1 == biggest1]

    # Phase 2: Dark pixels (black, dark blue, dark gray etc.)
    if brick_pixels is None:
        mask2 = (brightness < 100) & (brightness > 10)
        labeled2, num2 = ndimage.label(mask2)
        if num2 > 0:
            sizes2 = ndimage.sum(mask2, labeled2, range(1, num2 + 1))
            biggest2 = int(np.argmax(sizes2)) + 1
            if sizes2[biggest2 - 1] > 50:
                brick_pixels = pixels[labeled2 == biggest2]

    # Phase 3: Subtle differences
    if brick_pixels is None:
        mask3 = (saturation > 15) & (brightness < 210) & (brightness > 40)
        labeled3, num3 = ndimage.label(mask3)
        if num3 > 0:
            sizes3 = ndimage.sum(mask3, labeled3, range(1, num3 + 1))
            biggest3 = int(np.argmax(sizes3)) + 1
            if sizes3[biggest3 - 1] > 50:
                component = labeled3 == biggest3
                rows = np.any(component, axis=1)
                cols = np.any(component, axis=0)
                rmin, rmax = np.where(rows)[0][[0, -1]]
                cmin, cmax = np.where(cols)[0][[0, -1]]
                bh, bw = rmax - rmin, cmax - cmin
                if bh < h * 0.5 and bw < w * 0.5:
                    brick_pixels = pixels[component]

    if brick_pixels is None or len(brick_pixels) < 5:
        # Fallback: center pixels
        cy, cx = h // 2, w // 2
        r = min(h, w) // 8
        center = pixels[cy-r:cy+r, cx-r:cx+r].reshape(-1, 3)
        r, g, b = int(np.median(center[:, 0])), int(np.median(center[:, 1])), int(np.median(center[:, 2]))
        return r, g, b

    # Use median of the actual brick pixels
    r = int(np.median(brick_pixels[:, 0]))
    g = int(np.median(brick_pixels[:, 1]))
    b = int(np.median(brick_pixels[:, 2]))
    return r, g, b


def load_lego_colors():
    """Load LEGO color palette for matching"""
    global lego_colors, lego_colors_lab

    if os.path.exists(LEGO_COLORS_FILE):
        with open(LEGO_COLORS_FILE, "r") as f:
            lego_colors = json.load(f)

        # Pre-compute LAB values for all colors
        lab_values = []
        for c in lego_colors:
            rgb = c["rgb"]
            r, g, b = int(rgb[:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)
            lab_values.append(rgb_to_lab(r, g, b))
        lego_colors_lab = np.array(lab_values)
        print(f"Loaded {len(lego_colors)} LEGO colors for matching.")
    else:
        lego_colors = []
        lego_colors_lab = np.empty((0, 3))
        print(f"No LEGO colors file found at {LEGO_COLORS_FILE}")


def match_lego_color(r, g, b):
    """Find the closest LEGO colors to an RGB value using LAB distance.
    Returns best match plus top 3 alternatives."""
    if not lego_colors or len(lego_colors_lab) == 0:
        return {"id": -1, "name": "Unknown", "rgb": f"{r:02X}{g:02X}{b:02X}"}

    target_lab = np.array(rgb_to_lab(r, g, b))
    distances = np.sqrt(np.sum((lego_colors_lab - target_lab) ** 2, axis=1))
    best_idx = int(np.argmin(distances))

    # Top closest colors for user to pick from
    top_indices = np.argsort(distances)[:15]
    # Filter out variants the user won't have (HO, Duplo, Opal, Trans, Pearl*, No Color)
    seen_names = set()
    alternatives = []
    skip_prefixes = ("HO ", "Duplo ", "Opal ", "Trans-", "[No Color")
    for idx in top_indices:
        name = lego_colors[int(idx)]["name"]
        if any(name.startswith(p) for p in skip_prefixes):
            continue
        base_name = name
        if base_name not in seen_names:
            seen_names.add(base_name)
            alternatives.append({
                "id": int(lego_colors[int(idx)]["id"]),
                "name": name,
                "rgb": lego_colors[int(idx)]["rgb"],
                "distance": float(distances[int(idx)]),
            })
        if len(alternatives) >= 5:
            break

    return {
        "id": int(lego_colors[best_idx]["id"]),
        "name": lego_colors[best_idx]["name"],
        "rgb": lego_colors[best_idx]["rgb"],
        "distance": float(distances[best_idx]),
        "alternatives": alternatives,
    }


def detect_color(img: Image.Image) -> dict:
    """Detect the LEGO color of a brick in an image, also returns crop box for debugging"""
    _, crop_box = find_brick_region(img)
    r, g, b = extract_dominant_color(img)
    match = match_lego_color(r, g, b)
    match["detected_rgb"] = f"{r:02X}{g:02X}{b:02X}"
    w, h = img.size
    match["crop_box"] = {
        "x1": int(crop_box[0]), "y1": int(crop_box[1]),
        "x2": int(crop_box[2]), "y2": int(crop_box[3]),
        "img_width": int(w), "img_height": int(h),
    }
    return match


def init_dirs():
    """Create data directories"""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(IMAGES_DIR, exist_ok=True)


def load_clip_model():
    """Load CLIP model"""
    global model, preprocess, device

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading CLIP model on {device}...")
    model, preprocess = clip.load("ViT-B/32", device=device)
    print("CLIP model loaded.")


def load_database():
    """Load saved embeddings and labels"""
    global embeddings_db, labels_db

    if os.path.exists(EMBEDDINGS_FILE) and os.path.exists(LABELS_FILE):
        data = np.load(EMBEDDINGS_FILE)
        embeddings_db = data["embeddings"]
        with open(LABELS_FILE, "r") as f:
            labels_db = json.load(f)
        print(f"Loaded {len(labels_db)} known parts from database.")
    else:
        embeddings_db = np.empty((0, 512), dtype=np.float32)
        labels_db = []
        print("Starting with empty database. Teach me some parts!")


def save_database():
    """Save embeddings and labels to disk"""
    np.savez(EMBEDDINGS_FILE, embeddings=embeddings_db)
    with open(LABELS_FILE, "w") as f:
        json.dump(labels_db, f, indent=2)


def get_embedding(image: Image.Image, crop_to_brick: bool = True) -> np.ndarray:
    """Get CLIP embedding for an image, optionally cropping to the brick first"""
    if crop_to_brick:
        image, _ = find_brick_region(image)
    image_input = preprocess(image).unsqueeze(0).to(device)
    with torch.no_grad():
        embedding = model.encode_image(image_input)
        embedding = embedding / embedding.norm(dim=-1, keepdim=True)
    return embedding.cpu().numpy().flatten()


def find_matches(embedding: np.ndarray, top_k: int = TOP_K):
    """Find closest matches in the database"""
    if len(labels_db) == 0:
        return []

    # Cosine similarity (embeddings are already normalized)
    similarities = embeddings_db @ embedding

    # Get top K indices
    top_indices = np.argsort(similarities)[::-1][:top_k]

    matches = []
    for idx in top_indices:
        matches.append({
            "part_num": labels_db[idx]["part_num"],
            "part_name": labels_db[idx].get("part_name", ""),
            "color_name": labels_db[idx].get("color_name", ""),
            "similarity": float(similarities[idx]),
            "image_path": labels_db[idx].get("image_path", ""),
        })

    return matches


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model": "CLIP ViT-B/32",
        "device": str(device),
        "known_parts": len(labels_db),
        "unique_parts": len(set(l["part_num"] for l in labels_db)) if labels_db else 0,
    }


@app.post("/analyze_lego")
async def analyze_lego(
    image: UploadFile = File(...),
    piece_type: str = Form(default="lego"),
):
    """
    Identify a LEGO piece from an image.
    Returns best match from known parts database.
    Compatible with lego-sorter backend.
    """
    contents = await image.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    # Get embedding
    embedding = get_embedding(img)

    # Find matches
    matches = find_matches(embedding)

    # Detect color from image
    detected_color = detect_color(img)

    if not matches or matches[0]["similarity"] < MIN_CONFIDENCE:
        return {
            "color": detected_color["name"],
            "detected_color": detected_color,
            "part_number": "",
            "part_name": "Unknown - teach me!",
            "confidence": matches[0]["similarity"] if matches else 0.0,
            "matches": matches,
            "known_parts_count": len(labels_db),
        }

    best = matches[0]

    # Average confidence across all matches for same part (if multiple examples)
    same_part_scores = [m["similarity"] for m in matches if m["part_num"] == best["part_num"]]

    return {
        "color": best["color_name"] if best["color_name"] else detected_color["name"],
        "detected_color": detected_color,
        "part_number": best["part_num"],
        "part_name": best["part_name"],
        "confidence": float(np.mean(same_part_scores)),
        "matches": matches,
        "known_parts_count": len(labels_db),
    }


@app.post("/analyze_base64")
async def analyze_base64(data: dict):
    """Accept base64-encoded image"""
    image_b64 = data.get("image", "")
    img_bytes = base64.b64decode(image_b64)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")

    embedding = get_embedding(img)
    matches = find_matches(embedding)
    detected_color = detect_color(img)

    if not matches or matches[0]["similarity"] < MIN_CONFIDENCE:
        return {
            "color": detected_color["name"],
            "detected_color": detected_color,
            "part_number": "",
            "part_name": "Unknown - teach me!",
            "confidence": matches[0]["similarity"] if matches else 0.0,
            "matches": matches,
            "known_parts_count": len(labels_db),
        }

    best = matches[0]
    return {
        "color": best["color_name"] if best["color_name"] else detected_color["name"],
        "detected_color": detected_color,
        "part_number": best["part_num"],
        "part_name": best["part_name"],
        "confidence": best["similarity"],
        "matches": matches,
        "known_parts_count": len(labels_db),
    }


@app.post("/teach")
async def teach_part(
    image: UploadFile = File(...),
    part_num: str = Form(...),
    part_name: str = Form(default=""),
    color_name: str = Form(default=""),
):
    """
    Teach the model a new part.
    Save the image and its embedding to the database.
    """
    global embeddings_db, labels_db

    contents = await image.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")

    # Save image
    timestamp = int(time.time() * 1000)
    img_filename = f"{part_num}_{color_name}_{timestamp}.jpg"
    img_path = os.path.join(IMAGES_DIR, img_filename)
    img.save(img_path, "JPEG", quality=95)

    # Get embedding
    embedding = get_embedding(img)

    # Add to database
    embeddings_db = np.vstack([embeddings_db, embedding.reshape(1, -1)])
    labels_db.append({
        "part_num": part_num,
        "part_name": part_name,
        "color_name": color_name,
        "image_path": img_filename,
        "timestamp": timestamp,
    })

    # Save to disk
    save_database()

    unique_parts = len(set(l["part_num"] for l in labels_db))

    return {
        "status": "learned",
        "part_num": part_num,
        "part_name": part_name,
        "color_name": color_name,
        "total_images": len(labels_db),
        "unique_parts": unique_parts,
    }


@app.post("/teach_base64")
async def teach_base64(data: dict):
    """Teach from base64 image - for frontend compatibility"""
    global embeddings_db, labels_db

    image_b64 = data.get("image", "")
    part_num = data.get("part_num", "")
    part_name = data.get("part_name", "")
    color_name = data.get("color_name", "")

    if not part_num:
        return {"status": "error", "message": "part_num is required"}

    img_bytes = base64.b64decode(image_b64)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")

    # Save image
    timestamp = int(time.time() * 1000)
    img_filename = f"{part_num}_{color_name}_{timestamp}.jpg"
    img_path = os.path.join(IMAGES_DIR, img_filename)
    img.save(img_path, "JPEG", quality=95)

    # Get embedding
    embedding = get_embedding(img)

    # Add to database
    embeddings_db = np.vstack([embeddings_db, embedding.reshape(1, -1)])
    labels_db.append({
        "part_num": part_num,
        "part_name": part_name,
        "color_name": color_name,
        "image_path": img_filename,
        "timestamp": timestamp,
    })

    save_database()

    unique_parts = len(set(l["part_num"] for l in labels_db))

    return {
        "status": "learned",
        "part_num": part_num,
        "part_name": part_name,
        "color_name": color_name,
        "total_images": len(labels_db),
        "unique_parts": unique_parts,
    }


@app.get("/stats")
def get_stats():
    """Get database statistics"""
    if not labels_db:
        return {"total_images": 0, "unique_parts": 0, "parts": []}

    part_counts = {}
    for label in labels_db:
        pn = label["part_num"]
        if pn not in part_counts:
            part_counts[pn] = {
                "part_num": pn,
                "part_name": label.get("part_name", ""),
                "count": 0,
                "colors": set(),
            }
        part_counts[pn]["count"] += 1
        if label.get("color_name"):
            part_counts[pn]["colors"].add(label["color_name"])

    parts_list = []
    for pn, info in sorted(part_counts.items(), key=lambda x: x[1]["count"], reverse=True):
        parts_list.append({
            "part_num": info["part_num"],
            "part_name": info["part_name"],
            "image_count": info["count"],
            "colors": list(info["colors"]),
        })

    return {
        "total_images": len(labels_db),
        "unique_parts": len(part_counts),
        "parts": parts_list,
    }


@app.delete("/forget/{part_num}")
def forget_part(part_num: str):
    """Remove all data for a specific part number"""
    global embeddings_db, labels_db

    indices_to_keep = [i for i, l in enumerate(labels_db) if l["part_num"] != part_num]
    removed = len(labels_db) - len(indices_to_keep)

    if removed == 0:
        return {"status": "not_found", "part_num": part_num}

    # Remove images
    for i, label in enumerate(labels_db):
        if label["part_num"] == part_num:
            img_path = os.path.join(IMAGES_DIR, label.get("image_path", ""))
            if os.path.exists(img_path):
                os.remove(img_path)

    # Update database
    embeddings_db = embeddings_db[indices_to_keep]
    labels_db = [labels_db[i] for i in indices_to_keep]
    save_database()

    return {"status": "forgotten", "part_num": part_num, "removed_images": removed}


@app.post("/reembed")
def reembed_all():
    """Re-process all saved images through the current pipeline (brick crop + CLIP).
    Use this after changing the preprocessing (e.g. adding brick detection)."""
    global embeddings_db, labels_db

    if not labels_db:
        return {"status": "empty", "message": "No images to re-embed"}

    reprocessed = 0
    failed = 0
    new_embeddings = []
    new_labels = []

    for i, label in enumerate(labels_db):
        img_path = os.path.join(IMAGES_DIR, label.get("image_path", ""))
        if not os.path.exists(img_path):
            failed += 1
            continue

        try:
            img = Image.open(img_path).convert("RGB")
            # Re-embed with brick cropping enabled
            embedding = get_embedding(img, crop_to_brick=True)
            new_embeddings.append(embedding)
            new_labels.append(label)
            reprocessed += 1
        except Exception as e:
            print(f"Failed to re-embed {img_path}: {e}")
            failed += 1

    if new_embeddings:
        embeddings_db = np.vstack([e.reshape(1, -1) for e in new_embeddings])
        labels_db = new_labels
        save_database()

    return {
        "status": "done",
        "reprocessed": reprocessed,
        "failed": failed,
        "total": len(labels_db),
    }


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="LEGO CLIP Identification Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Server port")
    parser.add_argument("--host", default="0.0.0.0", help="Server host")
    args = parser.parse_args()

    init_dirs()
    load_clip_model()
    load_database()
    load_lego_colors()

    print(f"\nStarting CLIP identification server on {args.host}:{args.port}")
    print(f"Endpoints:")
    print(f"  POST /analyze_lego   - Identify a part (multipart)")
    print(f"  POST /analyze_base64 - Identify a part (base64)")
    print(f"  POST /teach          - Teach a new part (multipart)")
    print(f"  POST /teach_base64   - Teach a new part (base64)")
    print(f"  GET  /stats          - Database statistics")
    print(f"  DELETE /forget/{{pn}} - Remove a part")
    print(f"  GET  /health         - Health check")
    print()

    uvicorn.run(app, host=args.host, port=args.port)
