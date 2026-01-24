"""
PHASE 4: Decision Engine Configuration

Configuration for decision fusion engine.
Controls thresholds, weights, and safety settings.
"""

import logging

logger = logging.getLogger(__name__)

# =====================================================
# MASTER CONTROL: Enable/Disable Decision Engine
# =====================================================
ENABLE_DECISION_ENGINE = True  # Always enabled


# =====================================================
# PART B: DECISION ENGINE CONFIGURATION
# =====================================================

# Hard gate thresholds (immediate rejection criteria)
LIVENESS_HARD_GATE = 0.40         # If < 40%, reject (liveness says FAKE)
RECOGNITION_HARD_GATE = 0.50      # If < 50%, reject (not same person)
DEPTH_HARD_GATE = 0.30            # If < 30%, reject (likely 2D attack)

# Soft fusion weights (must sum to ~1.0)
FUSION_WEIGHTS = {
    'recognition': 0.50,            # Identity confidence (primary signal)
    'liveness': 0.35,               # Anti-spoofing (critical signal)
    'depth': 0.15,                  # 3D depth (supporting signal)
}

# Final acceptance threshold
MIN_ACCEPT_SCORE = 0.70            # Fused score >= 70% → ACCEPT

# Configuration flags
ENABLE_DEPTH_ESTIMATION = False    # Default: depth disabled
ENABLE_DECISION_EXPLANATIONS = True


# =====================================================
# DECISION ENGINE TUNING PROFILE
# =====================================================

"""
PRESET CONFIGURATIONS:

1. High Security (strict acceptance):
   - LIVENESS_HARD_GATE = 0.60       # High liveness required
   - RECOGNITION_HARD_GATE = 0.60    # High recognition required
   - DEPTH_HARD_GATE = 0.40          # Strict depth check
   - MIN_ACCEPT_SCORE = 0.80         # High final score
   
2. Balanced (recommended):
   - LIVENESS_HARD_GATE = 0.40       # Current
   - RECOGNITION_HARD_GATE = 0.50    # Current
   - DEPTH_HARD_GATE = 0.30          # Current
   - MIN_ACCEPT_SCORE = 0.70         # Current
   
3. High Convenience (lenient acceptance):
   - LIVENESS_HARD_GATE = 0.30       # Low liveness required
   - RECOGNITION_HARD_GATE = 0.40    # Lower recognition required
   - DEPTH_HARD_GATE = 0.20          # Lenient depth check
   - MIN_ACCEPT_SCORE = 0.60         # Lower final score

Use balanced profile by default.
Adjust based on false accept/reject rates.
"""


# =====================================================
# DECISION PERFORMANCE CONFIG
# =====================================================

DECISION_TIMEOUT_MS = 100          # Decision computation should be fast
FAIL_ON_DECISION_ERROR = False     # Never block on decision errors


# =====================================================
# VALIDATION FUNCTION
# =====================================================

def validate_config():
    """
    Validate decision configuration at startup.
    Raises AssertionError if invalid.
    """
    
    # Check thresholds are in valid range
    for name, value in [
        ('LIVENESS_HARD_GATE', LIVENESS_HARD_GATE),
        ('RECOGNITION_HARD_GATE', RECOGNITION_HARD_GATE),
        ('DEPTH_HARD_GATE', DEPTH_HARD_GATE),
        ('MIN_ACCEPT_SCORE', MIN_ACCEPT_SCORE),
    ]:
        assert 0 <= value <= 1, f"{name} must be in [0, 1], got {value}"
    
    # Check fusion weights sum to ~1.0
    total_weight = sum(FUSION_WEIGHTS.values())
    assert 0.99 <= total_weight <= 1.01, \
        f"Fusion weights must sum to ~1.0, got {total_weight}"
    
    # Check weights are valid probabilities
    for signal, weight in FUSION_WEIGHTS.items():
        assert 0 <= weight <= 1, f"Weight for {signal} must be in [0, 1], got {weight}"
    
    # Consistency checks (optional, just log warnings)
    if LIVENESS_HARD_GATE >= MIN_ACCEPT_SCORE:
        logger.warning("LIVENESS_HARD_GATE >= MIN_ACCEPT_SCORE; may reject all")
    
    if RECOGNITION_HARD_GATE >= MIN_ACCEPT_SCORE:
        logger.warning("RECOGNITION_HARD_GATE >= MIN_ACCEPT_SCORE; may reject all")
    
    logger.info("✓ Decision engine configuration valid")


# =====================================================
# RUN VALIDATION ON IMPORT (if enabled)
# =====================================================

if ENABLE_DECISION_ENGINE:
    validate_config()
