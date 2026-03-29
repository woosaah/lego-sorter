"""
LEGO Brick YOLOv8 Inference Server

Runs a FastAPI server that accepts images and returns LEGO part detections.
Run this on the GPU machine (192.168.1.227).

Usage:
    python inference_server.py
    python inference_server.py --model C:\lego-yolo\lego_model.pt --port 8000
"""

import argparse
import base64
import io
import os
import sys

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from ultralytics import YOLO

# ============================================================
# CONFIG
# ============================================================
DEFAULT_MODEL_PATH = r"C:\lego-yolo\lego_model.pt"
DEFAULT_PORT = 8000
CONFIDENCE_THRESHOLD = 0.25

app = FastAPI(title="LEGO YOLOv8 Inference Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global model reference
model = None


def load_model(model_path):
    """Load the YOLOv8 model"""
    global model
    if not os.path.exists(model_path):
        print(f"ERROR: Model not found at {model_path}")
        print("Run download_and_train.py first to train a model.")
        sys.exit(1)

    print(f"Loading model from {model_path}...")
    model = YOLO(model_path)
    print(f"Model loaded. Classes: {model.names}")
    return model


@app.get("/health")
def health():
    """Health check"""
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "classes": model.names if model else None,
    }


@app.post("/analyze_lego")
async def analyze_lego(
    image: UploadFile = File(...),
    piece_type: str = Form(default="lego"),
    confidence: float = Form(default=CONFIDENCE_THRESHOLD),
):
    """
    Analyze a LEGO piece image.

    Accepts multipart form data with an image file.
    Returns detected LEGO parts with bounding boxes and confidence scores.

    Compatible with the existing lego-sorter backend endpoint format.
    """
    # Read image
    contents = await image.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")
    img_np = np.array(img)

    # Run inference
    results = model.predict(
        img_np,
        conf=confidence,
        device=0,
        verbose=False,
    )

    detections = []
    best_detection = None
    best_confidence = 0.0

    for result in results:
        if result.boxes is not None:
            for box in result.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = model.names[cls_id]
                bbox = box.xyxy[0].tolist()

                detection = {
                    "class_name": class_name,
                    "confidence": round(conf, 3),
                    "bbox": [round(x, 1) for x in bbox],
                }
                detections.append(detection)

                if conf > best_confidence:
                    best_confidence = conf
                    best_detection = detection

    # Parse class name to extract part info
    # Dataset class names may be like "Brick 1x2", "Plate 2x4", etc.
    part_name = best_detection["class_name"] if best_detection else "Unknown"
    confidence_score = best_detection["confidence"] if best_detection else 0.0

    # Try to extract a part number from the class name if it contains one
    part_number = ""
    if best_detection:
        # Some datasets include part numbers in class names
        import re
        nums = re.findall(r'\b\d{4,5}\b', best_detection["class_name"])
        if nums:
            part_number = nums[0]

    return {
        "color": "Unknown",  # YOLO detects shape, not color - color detection is separate
        "part_number": part_number,
        "part_name": part_name,
        "confidence": confidence_score,
        "detections": detections,
        "total_detections": len(detections),
    }


@app.post("/detect")
async def detect_raw(
    image: UploadFile = File(...),
    confidence: float = Form(default=CONFIDENCE_THRESHOLD),
):
    """
    Raw detection endpoint - returns all detections with bounding boxes.
    Useful for debugging and visualization.
    """
    contents = await image.read()
    img = Image.open(io.BytesIO(contents)).convert("RGB")
    img_np = np.array(img)

    results = model.predict(
        img_np,
        conf=confidence,
        device=0,
        verbose=False,
    )

    detections = []
    for result in results:
        if result.boxes is not None:
            for box in result.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                detections.append({
                    "class_id": cls_id,
                    "class_name": model.names[cls_id],
                    "confidence": round(conf, 3),
                    "bbox": box.xyxy[0].tolist(),
                })

    return {
        "detections": detections,
        "count": len(detections),
        "classes": model.names,
    }


@app.post("/detect_base64")
async def detect_base64(data: dict):
    """
    Accept base64-encoded image (for compatibility with existing frontend).
    """
    image_b64 = data.get("image", "")
    confidence = data.get("confidence", CONFIDENCE_THRESHOLD)

    img_bytes = base64.b64decode(image_b64)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    img_np = np.array(img)

    results = model.predict(
        img_np,
        conf=confidence,
        device=0,
        verbose=False,
    )

    detections = []
    best_detection = None
    best_confidence = 0.0

    for result in results:
        if result.boxes is not None:
            for box in result.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = model.names[cls_id]

                detection = {
                    "class_name": class_name,
                    "confidence": round(conf, 3),
                    "bbox": box.xyxy[0].tolist(),
                }
                detections.append(detection)

                if conf > best_confidence:
                    best_confidence = conf
                    best_detection = detection

    part_name = best_detection["class_name"] if best_detection else "Unknown"

    return {
        "color": "Unknown",
        "part_number": "",
        "part_name": part_name,
        "confidence": best_confidence,
        "detections": detections,
        "total_detections": len(detections),
    }


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="LEGO YOLOv8 Inference Server")
    parser.add_argument("--model", default=DEFAULT_MODEL_PATH, help="Path to trained model")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Server port")
    parser.add_argument("--host", default="0.0.0.0", help="Server host")
    args = parser.parse_args()

    load_model(args.model)

    print(f"\nStarting inference server on {args.host}:{args.port}")
    print(f"Endpoints:")
    print(f"  POST /analyze_lego  - Compatible with lego-sorter backend")
    print(f"  POST /detect        - Raw detections with bboxes")
    print(f"  POST /detect_base64 - Base64 image input")
    print(f"  GET  /health        - Health check")
    print()

    uvicorn.run(app, host=args.host, port=args.port)
