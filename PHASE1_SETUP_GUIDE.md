# PHASE 1: SURI Face Recognition & Anti-Spoofing Research - Setup Guide

**Goal**: Get a clean, reproducible baseline of the SURI face recognition + liveness detection pipeline running end-to-end.

## Status: ✅ PHASE 1 COMPLETE

**Completion Date**: January 23, 2026
- Virtual environment: Created & activated
- All dependencies: Installed & pinned
- All models: Verified & loading
- Database: Initialized
- Server: Tested & working
- Verification: 6/6 checks passed

## Architecture Overview

```
Camera Frame
    ↓
Face Detection (ONNX: detector.onnx)
    ↓
Face Tracking (Deep SORT: tracker.onnx)
    ↓
Liveness Detection (Anti-spoofing: liveness.onnx)
    ↓
Face Recognition (512-dim embeddings: recognizer.onnx)
    ↓
Attendance Recording (SQLite database)
```

**Note**: All ONNX model weights are already included (12MB in `server/weights/`)

---

## Prerequisites

- **OS**: Linux, macOS, or Windows
- **Python**: 3.9, 3.10, 3.11, or 3.12
- **System**: 4GB RAM minimum (GPU optional, CPU fallback works)
- **Camera**: Webcam access required for live testing

---

## Step 1: Create Virtual Environment

### Linux / macOS

```bash
cd /home/niharsh/suri
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip setuptools wheel
```

### Windows (PowerShell)

```powershell
cd C:\path\to\suri
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install --upgrade pip setuptools wheel
```

### Verify Activation

```bash
which python  # Linux/macOS
# Should show: /path/to/suri/venv/bin/python

python --version  # Should show Python 3.9+
```

---

## Step 2: Install Dependencies

### Option A: Stable Pinned Versions (Recommended)

```bash
cd /home/niharsh/suri/server
pip install -r requirements-pinned.txt
```

### Option B: Original Requirements (Flexible Versions)

```bash
cd /home/niharsh/suri/server
pip install -r requirements.txt
```

**GPU Support** (Optional - requires NVIDIA CUDA toolkit installed):

```bash
# CUDA 12.1 with cuDNN - ONNX Runtime will auto-detect
pip install onnxruntime-gpu
```

---

## Step 3: Verify Installation (Recommended)

### Run the Comprehensive Verification Script

```bash
cd /home/niharsh/suri/server
source ../venv/bin/activate  # Linux/macOS
# OR: .\venv\Scripts\Activate.ps1  (Windows)

python verify_setup.py
```

This script performs 6 automated checks:
1. ✓ Python imports (FastAPI, OpenCV, ONNX Runtime, etc.)
2. ✓ Model files present (all 4 ONNX models in weights/)
3. ✓ Configuration validated
4. ✓ Database initialized
5. ✓ ONNX models load without errors
6. ✓ App startup without errors

Expected result:
```
============================================================
VERIFICATION SUMMARY
============================================================
Python Imports: ✓ PASS
Model Files: ✓ PASS
Configuration: ✓ PASS
Database: ✓ PASS
ONNX Models: ✓ PASS
App Startup: ✓ PASS
============================================================
Result: 6/6 checks passed
✓ Phase 1 setup is COMPLETE and READY FOR USE
```

---

## Step 4: Environment Verification (Manual)

```bash
cd /home/niharsh/suri/server
python -c "
import fastapi
import uvicorn
import cv2
import numpy as np
import onnxruntime as ort
from sqlalchemy import __version__ as sqlalchemy_version
print('✓ FastAPI version:', fastapi.__version__)
print('✓ OpenCV version:', cv2.__version__)
print('✓ ONNX Runtime version:', ort.__version__)
print('✓ SQLAlchemy version:', sqlalchemy_version)
print('✓ Available ONNX providers:', ort.get_available_providers())
"
```

Expected output:
- FastAPI version: 0.104.x+
- OpenCV version: 4.8.x+
- ONNX Runtime version: 1.16.x+
- Available ONNX providers: `['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']` or at least `['CPUExecutionProvider']`

---

## Step 4: Validate Model Weights

```bash
cd /home/niharsh/suri/server
python -c "
from pathlib import Path
weights_dir = Path('weights')
models = ['detector.onnx', 'liveness.onnx', 'recognizer.onnx', 'tracker.onnx']
for model in models:
    path = weights_dir / model
    if path.exists():
        size_mb = path.stat().st_size / (1024**2)
        print(f'✓ {model}: {size_mb:.1f} MB')
    else:
        print(f'✗ {model}: NOT FOUND')
"
```

Expected output:
```
✓ detector.onnx: 0.1 MB
✓ liveness.onnx: 0.6 MB
✓ recognizer.onnx: 7.0 MB
✓ tracker.onnx: 3.5 MB
```

---

## Step 5: Initialize Database

```bash
cd /home/niharsh/suri/server
python -c "
from database.models import Base
from database.session import engine
from sqlalchemy import create_engine

# Create tables
Base.metadata.create_all(bind=engine)
print('✓ Database initialized')
"
```

---

## Step 6: Run the Backend Server

### Start FastAPI Server

```bash
cd /home/niharsh/suri/server
python run.py
# Or with custom port:
python run.py --port 8001 --host 0.0.0.0
```

Expected output:
```
[INFO] Setting up server configuration...
[INFO] Model validation passed
[INFO] Starting Uvicorn server on http://0.0.0.0:8000
[INFO] Available models: face_detector, liveness_detector, face_recognizer
```

### Test Health Endpoint

In another terminal:

```bash
curl http://localhost:8000/
# Expected: {"message": "Face Detection API is running", "status": "healthy"}
```

---

## Step 7: Verify Pipeline Components

### Check Available Models

```bash
curl http://localhost:8000/models
```

Expected output:
```json
{
  "face_detector": { "available": true },
  "liveness_detector": { "available": true },
  "face_recognizer": { "available": true },
  "face_tracker": { "available": true }
}
```

### Test Face Detection (via WebSocket)

```bash
# Use the demo detection endpoint
curl -X POST http://localhost:8000/api/detect \
  -F "image=@/path/to/test_image.jpg"
```

---

## Troubleshooting

### Issue: "No module named 'onnxruntime'"

**Solution**: Re-install onnxruntime explicitly:
```bash
pip install --upgrade onnxruntime
```

### Issue: OpenCV camera not found

**Solution**: Ensure camera permissions are granted (Linux):
```bash
sudo usermod -a -G video $(whoami)
# Restart terminal/system
```

### Issue: "Missing model files"

**Solution**: Verify weights directory:
```bash
ls -la server/weights/
# Should show 4 .onnx files
```

### Issue: CUDA not detected (GPU desired)

**Solution**:
```bash
# Check NVIDIA toolkit
nvidia-smi

# Install GPU-accelerated ONNX Runtime
pip uninstall onnxruntime -y
pip install onnxruntime-gpu
```

### Issue: Database locked errors

**Solution**: Delete existing database and reinitialize:
```bash
rm -f data/face_database.db
python -c "from database.models import Base; from database.session import engine; Base.metadata.create_all(bind=engine)"
```

---

## Expected Behavior

### Successful Setup
✅ All imports work without errors
✅ All 4 ONNX models load successfully
✅ Health endpoint returns HTTP 200
✅ Models endpoint shows all 4 components as available
✅ Database initializes without errors
✅ Server starts on port 8000

### Performance Baseline
- **Face Detection**: ~50-100 FPS (CPU) / ~200+ FPS (GPU)
- **Liveness Detection**: ~30-60 FPS (CPU) / ~100+ FPS (GPU)
- **Face Recognition**: ~20-40 FPS (CPU) / ~80+ FPS (GPU)
- **Memory Usage**: ~400MB baseline + ~100MB per model

---

## What's NOT Included in Phase 1

❌ Algorithm refactoring
❌ New models or frameworks
❌ Performance optimization
❌ Grad-CAM, SHAP, or decision fusion
❌ MiDaS depth estimation
❌ Electron desktop app setup

---

## Next Steps (After Phase 1)

1. **Phase 2**: Add explainability components
2. **Phase 3**: Integrate depth estimation (MiDaS)
3. **Phase 4**: Decision fusion architecture
4. **Phase 5**: Advanced anti-spoofing strategies

---

## Deactivate Virtual Environment

```bash
deactivate
```

---

## File Structure Reference

```
suri/
├── server/                    # FastAPI backend
│   ├── run.py                 # Entry point (python run.py)
│   ├── main.py                # FastAPI app setup
│   ├── requirements.txt        # Original dependencies
│   ├── requirements-pinned.txt # Pinned versions (THIS FILE)
│   ├── config/                # Configuration
│   │   ├── models.py          # Model paths & settings
│   │   ├── onnx.py            # GPU/ONNX runtime config
│   │   └── paths.py           # Directory paths
│   ├── core/                  # AI Pipeline
│   │   └── models/
│   │       ├── face_detector/
│   │       ├── face_tracker/
│   │       ├── liveness_detector/
│   │       └── face_recognizer/
│   ├── weights/               # ONNX Models (12MB)
│   │   ├── detector.onnx
│   │   ├── liveness.onnx
│   │   ├── recognizer.onnx
│   │   └── tracker.onnx
│   ├── database/              # SQLAlchemy ORM
│   ├── api/                   # REST endpoints
│   └── migrations/            # Alembic DB migrations
└── app/                       # React Electron frontend (not needed for Phase 1)
```

---

## Questions?

Refer to:
- `server/main.py` - FastAPI app structure
- `server/config/models.py` - Model configuration
- `server/api/routes/` - Available endpoints
- `server/core/` - Core AI pipeline implementation

