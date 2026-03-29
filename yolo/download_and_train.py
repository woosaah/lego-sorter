"""
LEGO Brick YOLOv8 Training Script

Downloads a LEGO dataset from Roboflow and trains a YOLOv8 detection model.
Run this on the GPU machine (192.168.1.227).

Usage:
    python download_and_train.py
"""

import os
import sys

# ============================================================
# CONFIG - Edit these as needed
# ============================================================
ROBOFLOW_API_KEY = os.environ.get("ROBOFLOW_API_KEY", "LAKi57ax4Q5RaWUSoND9")
WORK_DIR = r"C:\lego-yolo"
MODEL_SIZE = "yolov8n"  # nano model - fast training, good for starting. Options: yolov8n, yolov8s, yolov8m, yolov8l
EPOCHS = 100
IMG_SIZE = 640
BATCH_SIZE = 16  # reduce if GPU runs out of memory
DEVICE = 0  # GPU index, use 'cpu' for CPU training


def download_dataset():
    """Download LEGO dataset from Roboflow"""
    from roboflow import Roboflow

    if not ROBOFLOW_API_KEY:
        print("=" * 60)
        print("ROBOFLOW API KEY NEEDED")
        print("=" * 60)
        print()
        print("1. Go to https://app.roboflow.com/ and create a free account")
        print("2. Go to Settings > API Key")
        print("3. Set the environment variable:")
        print()
        print('   set ROBOFLOW_API_KEY=your_key_here')
        print()
        print("Then re-run this script.")
        print()
        print("Alternatively, you can download a dataset manually:")
        print("  1. Go to https://universe.roboflow.com/search?q=lego+brick")
        print("  2. Pick a dataset (recommended: 'lego-briks-detection-yolo' by Aalborg University)")
        print("  3. Download in YOLOv8 format")
        print(f"  4. Extract to {WORK_DIR}\\dataset\\")
        print()
        sys.exit(1)

    rf = Roboflow(api_key=ROBOFLOW_API_KEY)

    # Aalborg University LEGO detection dataset - well-labeled, good variety
    project = rf.workspace("aalborg-university-m8ved").project("lego-briks-detection-yolo")
    version = project.version(1)

    dataset_dir = os.path.join(WORK_DIR, "dataset")
    dataset = version.download("yolov8", location=dataset_dir)
    print(f"Dataset downloaded to: {dataset_dir}")
    return dataset_dir


def train_model(dataset_dir):
    """Train YOLOv8 on the LEGO dataset"""
    from ultralytics import YOLO

    # Find data.yaml
    data_yaml = os.path.join(dataset_dir, "data.yaml")
    if not os.path.exists(data_yaml):
        # Try looking one level deeper
        for root, dirs, files in os.walk(dataset_dir):
            if "data.yaml" in files:
                data_yaml = os.path.join(root, "data.yaml")
                break

    if not os.path.exists(data_yaml):
        print(f"ERROR: Could not find data.yaml in {dataset_dir}")
        print("Make sure the dataset is downloaded in YOLOv8 format")
        sys.exit(1)

    print(f"Using data config: {data_yaml}")
    print(f"Model: {MODEL_SIZE}")
    print(f"Epochs: {EPOCHS}")
    print(f"Image size: {IMG_SIZE}")
    print(f"Batch size: {BATCH_SIZE}")
    print(f"Device: {DEVICE}")
    print()

    # Load pretrained model
    model = YOLO(f"{MODEL_SIZE}.pt")

    # Train
    results = model.train(
        data=data_yaml,
        epochs=EPOCHS,
        imgsz=IMG_SIZE,
        batch=BATCH_SIZE,
        device=DEVICE,
        project=os.path.join(WORK_DIR, "runs"),
        name="lego-detect",
        patience=20,  # early stopping
        save=True,
        plots=True,
        verbose=True,
    )

    # Copy best model to a known location
    best_model = os.path.join(WORK_DIR, "runs", "lego-detect", "weights", "best.pt")
    final_model = os.path.join(WORK_DIR, "lego_model.pt")

    if os.path.exists(best_model):
        import shutil
        shutil.copy2(best_model, final_model)
        print(f"\nBest model saved to: {final_model}")
    else:
        print(f"\nWARNING: best.pt not found at {best_model}")
        print("Check the runs directory for results")

    return final_model


def validate_model(model_path, dataset_dir):
    """Run validation on the trained model"""
    from ultralytics import YOLO

    data_yaml = os.path.join(dataset_dir, "data.yaml")
    if not os.path.exists(data_yaml):
        for root, dirs, files in os.walk(dataset_dir):
            if "data.yaml" in files:
                data_yaml = os.path.join(root, "data.yaml")
                break

    model = YOLO(model_path)
    results = model.val(data=data_yaml, device=DEVICE)
    print(f"\nmAP50: {results.box.map50:.3f}")
    print(f"mAP50-95: {results.box.map:.3f}")


if __name__ == "__main__":
    os.makedirs(WORK_DIR, exist_ok=True)

    print("=" * 60)
    print("LEGO Brick YOLOv8 Training")
    print("=" * 60)

    # Step 1: Download dataset
    print("\n[1/3] Downloading dataset...")
    dataset_dir = download_dataset()

    # Step 2: Train
    print("\n[2/3] Training model...")
    model_path = train_model(dataset_dir)

    # Step 3: Validate
    print("\n[3/3] Validating model...")
    validate_model(model_path, dataset_dir)

    print("\n" + "=" * 60)
    print("TRAINING COMPLETE!")
    print(f"Model saved to: {os.path.join(WORK_DIR, 'lego_model.pt')}")
    print(f"\nNext step: Run the inference server:")
    print(f"  python inference_server.py")
    print("=" * 60)
