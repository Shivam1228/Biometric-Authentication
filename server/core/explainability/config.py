"""
PHASE 3: Explainability Configuration

Controls whether explainability features are enabled and how they behave.
Zero overhead when disabled (ENABLE_EXPLAINABILITY=False).
"""

# ============================================================================
# MASTER CONTROL
# ============================================================================
# Set to False for production (zero overhead)
# Set to True for research/debugging (adds ~50-500ms per inference)
ENABLE_EXPLAINABILITY = False

# ============================================================================
# LIVENESS DETECTOR EXPLAINABILITY
# ============================================================================
LIVENESS_CONFIG = {
    # Enable Grad-CAM heatmaps showing which face regions triggered "live" decision
    "enable_gradcam": True,
    
    # Enable SHAP feature importance (optional, can be expensive)
    "enable_shap": False,
    
    # Auto-detect target layer or specify explicitly
    # "auto" = automatically find last Conv2d layer
    # "layer_name" = specific layer (e.g., "conv4_3")
    "target_layer": "auto",
    
    # Save heatmaps to disk (metadata only, no raw images)
    "save_heatmaps": False,
    
    # Colormap for visualization
    "colormap": "jet",
    
    # Transparency when overlaying heatmap (0.0-1.0)
    "overlay_alpha": 0.4,
    
    # Only compute explanations for low-confidence cases (e.g., < 0.6 or > 0.4)
    # Set to None to compute for all
    "confidence_threshold_for_explanation": None,
}

# ============================================================================
# RECOGNITION DETECTOR EXPLAINABILITY
# ============================================================================
RECOGNITION_CONFIG = {
    # Enable Grad-CAM for embedding backbone
    "enable_gradcam": True,
    
    # Enable SHAP for similarity scores
    "enable_shap": False,
    
    # Target layer for Grad-CAM
    "target_layer": "auto",
    
    # Save heatmaps
    "save_heatmaps": False,
    
    # Visualization settings
    "colormap": "jet",
    "overlay_alpha": 0.4,
    
    # Only explain borderline cases (e.g., 0.5-0.9 similarity range)
    "confidence_threshold_for_explanation": None,
}

# ============================================================================
# STORAGE CONFIGURATION
# ============================================================================
STORAGE_CONFIG = {
    # Enable persistent storage of explanations
    "enable_storage": False,
    
    # Directory for explanation metadata (NOT images)
    "storage_path": "/tmp/suri_explanations/",
    
    # Store as JSON or other format
    "format": "json",
    
    # Clean up old explanations after N days
    "retention_days": 7,
}

# ============================================================================
# PERFORMANCE & SAFETY
# ============================================================================
PERFORMANCE_CONFIG = {
    # Maximum time allowed for Grad-CAM generation (seconds)
    # If exceeded, skip explanation gracefully
    "gradcam_timeout": 5.0,
    
    # Maximum time allowed for SHAP (seconds)
    "shap_timeout": 10.0,
    
    # If explanation generation fails, continue inference anyway
    "fail_gracefully": True,
    
    # Enable verbose logging for explainability
    "verbose_logging": False,
}

# ============================================================================
# VALIDATION
# ============================================================================
def validate_config():
    """Validate configuration at startup."""
    if not ENABLE_EXPLAINABILITY:
        return True  # No validation needed when disabled
    
    assert isinstance(LIVENESS_CONFIG, dict), "LIVENESS_CONFIG must be dict"
    assert isinstance(RECOGNITION_CONFIG, dict), "RECOGNITION_CONFIG must be dict"
    assert STORAGE_CONFIG["retention_days"] > 0, "retention_days must be positive"
    
    return True
