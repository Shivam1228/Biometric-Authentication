# PHASE 3: Explainability Architecture Design

## Overview

This document outlines the explainability layer for the face recognition and anti-spoofing system. The system uses Grad-CAM for visual explanations and SHAP for feature-level explanations.

---

## Architecture Design

### Current Pipeline (Phase 1-2 - LOCKED)

```
Camera Input
  ↓
Face Detector (ONNX)
  ├─ Extracts bounding boxes
  ├─ Extracts 5 landmarks
  └─ Outputs to tracker
  ↓
Face Tracker
  └─ Maintains track IDs across frames
  ↓
Liveness Detector (CNN - ONNX)
  ├─ Input: Face crop + landmarks
  ├─ Output: Confidence score (real/fake)
  └─ [HOOK POINT 1] ← Explainability hook
  ↓
Face Recognizer (CNN - ONNX)
  ├─ Input: Aligned face crop
  ├─ Output: Embedding vector
  ├─ Output: Similarity/match confidence
  └─ [HOOK POINT 2] ← Explainability hook
  ↓
Decision Engine
  ├─ Liveness confidence + Recognition confidence
  └─ Accept/Reject decision
  ↓
Attendance Database (SQLite)
```

### Explainability Hook Points

**Hook 1: Liveness Detection**
- **Location**: After `LivenessDetector.detect_faces()` returns confidence scores
- **Inputs to Grad-CAM**:
  - Input face crop (preprocessed)
  - Liveness CNN model
  - Target layer: Last conv layer before global pooling
- **Inputs to SHAP**:
  - Confidence score (single numeric)
  - Surrounding context (frame metadata)
- **Outputs**:
  - Grad-CAM heatmap (showing which face regions triggered "live" decision)
  - SHAP explanations (if applicable)

**Hook 2: Face Recognition**
- **Location**: After `FaceRecognizer._extract_embeddings()` and `find_best_match()`
- **Inputs to Grad-CAM**:
  - Aligned face crop
  - Recognition CNN backbone
  - Target layer: Last conv layer before embedding layer
- **Inputs to SHAP**:
  - Similarity score (cosine distance to matched person)
  - Embedding vector statistics
- **Outputs**:
  - Grad-CAM heatmap (showing which face regions influenced recognition)
  - SHAP feature importance (if embeddings decomposed)

---

## Module Structure

```
server/core/explainability/  ← NEW DIRECTORY
├── __init__.py
├── config.py                 # Explainability configuration
├── base.py                   # Base Explanation class
├── gradcam.py               # Grad-CAM implementation
├── shap_explainer.py        # SHAP implementations
├── hooks.py                 # Hook registry and management
├── visualizer.py            # Utilities for visualization
└── storage.py               # Lightweight explanation storage
```

---

## 1. Base Explanation Class

**Purpose**: Standardized explanation output format

```python
# base.py

class Explanation:
    """Base class for all explanations."""
    
    def __init__(
        self,
        explanation_type: str,      # "gradcam" or "shap"
        model_name: str,            # "liveness" or "recognition"
        face_id: str,               # Track ID or unique identifier
        timestamp: float,           # Unix timestamp
        explanation_data: Dict,     # Payload (arrays, metadata)
    ):
        self.explanation_type = explanation_type
        self.model_name = model_name
        self.face_id = face_id
        self.timestamp = timestamp
        self.explanation_data = explanation_data
    
    def to_dict(self) -> Dict:
        """Convert to JSON-serializable dict."""
        return {
            "type": self.explanation_type,
            "model": self.model_name,
            "face_id": self.face_id,
            "timestamp": self.timestamp,
            "data": self.explanation_data,
        }
    
    def save(self, path: str):
        """Save explanation to disk."""
        import json
        with open(path, 'w') as f:
            json.dump(self.to_dict(), f)
```

---

## 2. Grad-CAM Implementation

**Purpose**: Visual explanations for CNN decisions

```python
# gradcam.py

class GradCAM:
    """
    Grad-CAM (Gradient-weighted Class Activation Mapping)
    
    Highlights regions of input image that influence model decisions.
    Works with ONNX models by extracting intermediate layer outputs.
    """
    
    def __init__(
        self,
        model_path: str,
        target_layer_name: Optional[str] = None,
    ):
        """
        Args:
            model_path: Path to ONNX model
            target_layer_name: Specific layer for CAM (auto-detect if None)
        """
        # Load ONNX model and build layer graph
        # Automatically detect target conv layer if not specified
        
    def generate_cam(
        self,
        input_image: np.ndarray,  # Shape: (H, W, 3) or (3, H, W)
        class_idx: Optional[int] = None,
    ) -> np.ndarray:
        """
        Generate Grad-CAM heatmap.
        
        Args:
            input_image: Input image
            class_idx: Target class (None = highest probability class)
        
        Returns:
            Heatmap: Shape (H, W), values in [0, 1]
        """
        # Run forward pass
        # Extract feature maps from target layer
        # Compute gradients w.r.t. features
        # Weight features by gradients
        # Aggregate to spatial CAM
        # Normalize to [0, 1]
        
    def overlay_on_image(
        self,
        image: np.ndarray,
        heatmap: np.ndarray,
        alpha: float = 0.4,
        colormap: str = 'jet',
    ) -> np.ndarray:
        """
        Overlay heatmap on original image.
        
        Returns:
            Visualization: Shape same as input image
        """
```

---

## 3. SHAP Implementation

**Purpose**: Feature-level explanations for numeric scores

```python
# shap_explainer.py

class ShapExplainer:
    """
    SHAP (SHapley Additive exPlanations) for explaining numeric outputs.
    
    Explains feature contributions to:
    - Liveness confidence score
    - Recognition similarity score
    """
    
    def __init__(
        self,
        model_type: str,  # "liveness" or "recognition"
        feature_names: List[str],
    ):
        """
        Args:
            model_type: Which model to explain
            feature_names: Names of input features
        """
        
    def explain_score(
        self,
        feature_vector: np.ndarray,  # Shape: (n_features,)
        score: float,                 # Model output (confidence or similarity)
    ) -> Dict:
        """
        Explain a single score using SHAP.
        
        Returns:
            {
                'feature_names': [...],
                'feature_values': [...],
                'shap_values': [...],  # Contribution of each feature
                'base_value': float,   # Model's base prediction
            }
        """
        # Use KernelExplainer or similar
        # Lightweight computation
        # Return structured output (not plots)
```

---

## 4. Hook Registry

**Purpose**: Clean integration points without modifying core logic

```python
# hooks.py

class ExplainabilityHooks:
    """
    Centralized hook registry for explainability.
    
    Allows downstream modules to opt-in to explanations
    without coupling to explainability code.
    """
    
    @staticmethod
    def register_liveness_hook(callback):
        """Register callback to receive liveness explanations."""
        
    @staticmethod
    def register_recognition_hook(callback):
        """Register callback to receive recognition explanations."""
    
    @staticmethod
    def trigger_liveness_hook(
        face_id: str,
        image: np.ndarray,
        detections: List[Dict],
        liveness_scores: np.ndarray,
    ):
        """Called after liveness inference."""
        # Generate explanations
        # Call registered callbacks
        # Handle errors gracefully
        
    @staticmethod
    def trigger_recognition_hook(
        face_id: str,
        aligned_face: np.ndarray,
        embedding: np.ndarray,
        match_confidence: float,
        matched_person_id: Optional[str],
    ):
        """Called after recognition inference."""
        # Generate explanations
        # Call registered callbacks
        # Handle errors gracefully
```

---

## 5. Configuration

**Purpose**: Enable/disable explainability with zero overhead

```python
# config.py

ENABLE_EXPLAINABILITY = False  # Can be toggled

EXPLAINABILITY_CONFIG = {
    'liveness': {
        'enable_gradcam': True,
        'enable_shap': False,  # Can be expensive
        'target_layer': 'auto',  # Auto-detect conv layer
        'save_heatmaps': False,  # Don't save images
    },
    'recognition': {
        'enable_gradcam': True,
        'enable_shap': False,
        'target_layer': 'auto',
        'save_heatmaps': False,
    },
    'storage': {
        'enable_storage': False,
        'storage_path': '/tmp/explanations/',
    },
}
```

---

## 6. Integration Points

### Liveness Detector Integration

```python
# In core/models/liveness_detector/detector.py, after inference:

if ENABLE_EXPLAINABILITY:
    from core.explainability.hooks import ExplainabilityHooks
    
    ExplainabilityHooks.trigger_liveness_hook(
        face_id=track_id,
        image=original_image,
        detections=face_detections,
        liveness_scores=scores,
    )
```

### Recognition Detector Integration

```python
# In core/models/face_recognizer/recognizer.py, after inference:

if ENABLE_EXPLAINABILITY:
    from core.explainability.hooks import ExplainabilityHooks
    
    ExplainabilityHooks.trigger_recognition_hook(
        face_id=track_id,
        aligned_face=aligned_crop,
        embedding=embedding_vector,
        match_confidence=similarity_score,
        matched_person_id=person_id,
    )
```

---

## 7. Performance Considerations

### When Disabled (Default)
- ✅ Zero overhead
- ✅ No extra memory allocation
- ✅ No extra imports or checks

### When Enabled
- ⚠️ Grad-CAM: ~50-100ms per face
- ⚠️ SHAP: ~200-500ms per score (optional)
- ⚠️ Storage: Minimal (metadata only, not images)

### Optimization Strategies
1. **Lazy initialization**: Load Grad-CAM models only when first needed
2. **Batch processing**: Apply Grad-CAM to multiple faces together
3. **Caching**: Cache target layer detection per model
4. **Optional SHAP**: SHAP disabled by default (expensive)

---

## 8. Verification Criteria

Phase 3 is complete only if:

✅ System runs normally with `ENABLE_EXPLAINABILITY = False`
  - No performance overhead
  - All Phase 1/2 tests still pass

✅ Grad-CAM heatmaps are generated when enabled
  - Heatmaps correctly highlight face regions
  - Match actual inference decisions
  - Can be saved and visualized

✅ SHAP explanations work correctly
  - Feature contributions sum to output
  - Make intuitive sense
  - Can be serialized to JSON

✅ Hook system works without modifying core inference
  - Callbacks triggered at right points
  - Error handling graceful
  - No coupling between modules

✅ Integration tests pass
  - One real "accept" case with explanation
  - One real "reject" case with explanation
  - Explanations correctly match decisions

---

## 9. Next Steps (Implementation Order)

1. **base.py** - Define `Explanation` class
2. **gradcam.py** - Implement Grad-CAM for ONNX
3. **shap_explainer.py** - Implement SHAP lightweight version
4. **hooks.py** - Hook registry
5. **config.py** - Configuration and feature flags
6. **storage.py** - Optional storage (metadata only)
7. **visualizer.py** - Visualization utilities
8. **Integration** - Add hooks to liveness and recognition
9. **Testing** - End-to-end validation

---

## 10. Example Use Case

### Scenario: Face marked as "fake" in liveness

**Explanation Flow**:
```
1. Liveness detector outputs: confidence = 0.15 (fake)
2. Grad-CAM hook triggered
3. Generate heatmap highlighting eyes/pupils region
4. Analysis: Model focused on eye region → detected no pupil dilation
5. Output: Explanation heatmap saved/returned
6. API returns: {
     "decision": "reject",
     "reason": "liveness_failed",
     "explanation": {
       "type": "gradcam",
       "heatmap_path": "...",
       "regions": ["eyes", "pupils"],
       "confidence": 0.15,
     }
   }
```

### Scenario: Face recognized as Person X

**Explanation Flow**:
```
1. Recognition outputs: similarity = 0.92 to Person X
2. Grad-CAM hook triggered
3. Generate heatmap of facial features used for recognition
4. Analysis: Model focused on facial structure/texture
5. Output: Explanation heatmap + SHAP (optional)
6. API returns: {
     "decision": "accept",
     "person_id": "X",
     "similarity": 0.92,
     "explanation": {
       "type": "gradcam",
       "heatmap_path": "...",
       "regions": ["face_structure", "features"],
     }
   }
```

---

## Summary

Phase 3 introduces explainability as a **separate, optional module** that:

✅ Hooks into liveness and recognition inference
✅ Generates visual (Grad-CAM) and feature-level (SHAP) explanations
✅ Has zero overhead when disabled
✅ Doesn't modify Phase 1/2 code
✅ Provides structured, serializable output
✅ Supports lightweight storage

The system remains production-ready with explainability as an optional enhancement.

---

**Design Document**  
Date: 2025-01-23  
Status: Architecture Design Complete  
Next: Implementation
