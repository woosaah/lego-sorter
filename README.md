# LEGO Multi-Set Sorter

An AI-powered web app that helps you sort LEGO pieces across multiple sets. Place a brick in the scanning station, and it tells you which set it belongs to, what color it is, and how many more you need.

Built for the real-world problem of having thousands of LEGO pieces from multiple sets mixed together and needing to sort them back out.

![Stack](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
![Stack](https://img.shields.io/badge/React-61DAFB?style=flat&logo=react&logoColor=black)
![Stack](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white)
![Stack](https://img.shields.io/badge/CLIP-412991?style=flat&logo=openai&logoColor=white)

## How It Works

1. **Add your LEGO sets** - Search Rebrickable's database of 26,000+ sets
2. **Build a scanning station** - A white box with your phone as a camera
3. **Scan pieces** - Drop a brick in, tap scan
4. **AI identifies it** - CLIP vision model recognizes the part shape, connected component analysis detects the color
5. **Sort it** - The app tells you which set needs it and how many more
6. **It learns** - Every correction you make teaches the model, so it gets smarter over time

## Features

- **AI Part Recognition** - Uses OpenAI's CLIP (ViT-B/32) with active learning. Starts with zero knowledge, learns from your corrections
- **Color Detection** - Automatically detects brick color from the camera image using connected component analysis and CIE LAB color space matching against LEGO's 200+ color palette
- **Multi-Set Tracking** - Track progress across unlimited sets with per-set completion percentages
- **Element ID Lookup** - Enter the number from your LEGO instruction booklet to find parts (maps LEGO element IDs to Rebrickable part numbers)
- **Scanning Station Support** - Designed for a white-box scanning station with phone-as-camera (IP Webcam)
- **Smart Brick Detection** - Finds the brick in the image regardless of position using connected component analysis, ignoring shadows and background
- **Confirmation Flow** - Shows exactly what was sorted and where, with undo support
- **Any LEGO Set** - Add sets from Rebrickable's complete database of 26,000+ sets
- **Mobile Friendly** - Responsive UI works on phone, tablet, or laptop

## Architecture

```
                    +------------------+
                    |   IP Webcam      |
                    |   (Phone)        |
                    +--------+---------+
                             |
                    +--------v---------+
                    |   FastAPI        |
                    |   Backend        |
                    |   (Port 5002)    |
                    +---+---------+----+
                        |         |
              +---------v--+  +---v-----------+
              | PostgreSQL  |  | CLIP Server   |
              | (lego_sorter|  | (GPU Machine) |
              |  database)  |  | Port 8000     |
              +-------------+  +---------------+
                        |
                    +---v--------------+
                    |   React Frontend |
                    |   (Vite)         |
                    |   Port 5173      |
                    +------------------+
```

## Prerequisites

- **Python 3.10+**
- **Node.js 18+**
- **PostgreSQL 14+**
- **A GPU machine** (for CLIP inference) - Can be the same machine or a remote one. NVIDIA GPU with 4GB+ VRAM recommended
- **Phone with IP Webcam app** (or any IP camera)

## Quick Start

### 1. Database Setup

```bash
# Create the database
sudo -u postgres createdb lego_sorter
sudo -u postgres psql -c "CREATE USER your_user WITH PASSWORD 'your_password';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE lego_sorter TO your_user;"

# Load the schema
psql -U your_user -d lego_sorter -f lego_sorter_schema.sql
```

### 2. Import Rebrickable Data

Download CSV files from [Rebrickable Downloads](https://rebrickable.com/downloads/) and place them in the `downloads/` folder:

- `colors.csv`
- `parts.csv`
- `part_categories.csv`
- `sets.csv`
- `inventories.csv`
- `inventory_parts.csv`
- `elements.csv`

Then import:

```bash
psql -U your_user -d lego_sorter -f import_csvs_fixed.sql
```

### 3. Backend Setup

```bash
cd backend

# Edit app.py and update DB_CONFIG with your database credentials
# Also update CLIP_URL and CAMERA_URL for your network

pip install -r requirements.txt --break-system-packages
python3 app.py
# Runs on http://0.0.0.0:5002
```

### 4. CLIP Server Setup (GPU Machine)

```bash
# On your GPU machine
pip install torch torchvision clip-by-openai fastapi uvicorn python-multipart pillow numpy scipy

# Copy clip_server.py and lego_colors.json to the GPU machine
python clip_server.py
# Runs on http://0.0.0.0:8000
```

The CLIP server stores its learned data in `clip_data/` (embeddings + images). It starts empty and learns as you teach it parts.

### 5. Frontend Setup

```bash
cd frontend
npm install
npm run dev
# Runs on http://localhost:5173
```

### 6. Configure Your Network

Update these values in `backend/app.py`:

```python
DB_CONFIG = {
    "dbname": "lego_sorter",
    "user": "your_user",
    "password": "your_password",
    "host": "localhost"
}

CLIP_URL = "http://YOUR_GPU_MACHINE_IP:8000"
CAMERA_URL = "http://YOUR_PHONE_IP:8080/video"
```

## Scanning Station

The app is designed to work with a simple white scanning station - a box with white interior that your phone sits on top of, looking down. This gives:

- **Consistent white background** for brick detection
- **Consistent lighting** for color detection
- **Hands-free scanning** - just drop the brick in and tap scan on your laptop

### Building One

Any white box works. Some options:
- White cardboard box with the top flaps cut off
- 3D printed enclosure
- White paper-lined container

Place your phone face-down on top with the camera looking through a hole into the box. Use the [IP Webcam](https://play.google.com/store/apps/details?id=com.pas.webcam) app (Android) to stream the camera feed.

### How Brick Detection Works

The system uses connected component analysis to find the brick:

1. **Phase 1 - Colored bricks**: Finds pixels with high color saturation (>50) against the white background
2. **Phase 2 - Dark bricks**: Finds very dark pixel clusters (for black, dark blue, dark gray pieces)
3. **Phase 3 - Light bricks**: Finds subtle brightness/saturation differences (for white, light gray pieces)

Each phase uses scipy's `ndimage.label` to find connected components and picks the largest cluster as the brick. The crop is then sent to CLIP for shape identification, and the raw mask pixels are used for color detection.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/progress` | Completion % per set |
| GET | `/api/missing/{team_name}` | Missing parts for a set |
| GET | `/api/missing` | All missing parts |
| POST | `/api/found` | Mark a part as found |
| POST | `/api/unfound` | Undo marking a part |
| GET | `/api/stats` | Overall statistics |
| POST | `/api/identify` | AI identify a scanned brick |
| POST | `/api/teach` | Teach the AI a new part |
| GET | `/api/search_parts?q=` | Search by part number, name, or element ID |
| GET | `/api/search_sets?q=` | Search Rebrickable sets |
| POST | `/api/add_set` | Add a new set to track |
| POST | `/api/remove_set` | Remove a set |
| GET | `/api/camera/capture` | Capture image from IP camera |
| GET | `/api/ai/health` | CLIP server health check |

## CLIP Server Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/analyze_lego` | Identify a part (multipart upload) |
| POST | `/analyze_base64` | Identify a part (base64) |
| POST | `/teach` | Teach a new part (multipart) |
| POST | `/teach_base64` | Teach a new part (base64) |
| POST | `/reembed` | Re-process all saved images (after pipeline changes) |
| GET | `/stats` | Database statistics |
| GET | `/health` | Health check |
| DELETE | `/forget/{part_num}` | Remove a part from the model |

## How the AI Learning Works

The system uses **CLIP (Contrastive Language-Image Pre-training)** for visual embeddings:

1. When you scan a brick, the image is cropped to the brick and passed through CLIP's vision encoder to get a 512-dimensional embedding
2. This embedding is compared against all stored embeddings using cosine similarity
3. The top matches are returned with confidence scores
4. When you correct a misidentification or teach a new part, the image + label is stored and its embedding added to the database
5. Over time, with multiple examples per part, identification accuracy improves significantly

The model starts with **zero knowledge** - it learns entirely from your corrections. After ~50-100 taught parts, it becomes quite accurate at identifying common brick shapes.

Color detection is separate from CLIP - it uses the raw pixel data from the masked brick region, converted to CIE LAB color space and matched against LEGO's official color palette.

## Tech Stack

- **Backend**: FastAPI (Python) with psycopg2 for PostgreSQL
- **Frontend**: React 18 + Vite
- **Database**: PostgreSQL with Rebrickable data
- **AI**: OpenAI CLIP (ViT-B/32) via PyTorch on CUDA
- **Image Processing**: Pillow, NumPy, SciPy (connected component analysis)
- **Color Science**: CIE LAB color space for perceptual color matching
- **Camera**: IP Webcam (phone as network camera)

## Contributing

This project grew from a weekend of sorting LEGO with my son Cole. Contributions welcome!

Some areas that could use help:
- **Better color detection** - Lighting in the scanning station washes out colors, especially dark blues vs blacks
- **Alternative camera setups** - USB webcams, Raspberry Pi cameras, etc.
- **Shared embeddings** - A way to share trained part recognition data between users
- **Mobile app** - Native scanning experience
- **Improved scanning station designs** - Better lighting, easier to build
- **Part image matching** - Use Rebrickable's part images as a baseline before any user teaching
- **Docker Compose setup** - One-command deployment
- **Batch scanning** - Scan multiple small parts at once

## License

MIT

## Acknowledgments

- [Rebrickable](https://rebrickable.com/) for the incredible LEGO parts database
- [OpenAI CLIP](https://github.com/openai/CLIP) for the vision model
- Cole, for being patient while we figured out which pieces go where
