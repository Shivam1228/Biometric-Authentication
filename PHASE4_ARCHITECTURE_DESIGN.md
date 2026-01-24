# Phase 4: Depth Estimation & Decision Fusion - Architecture Design

## Executive Summary

Phase 4 adds **perception-to-decision reasoning** to the biometric system:
1. **Depth Estimation** (MiDaS): Extract 3D anti-spoof signals
2. **Decision Fusion**: Combine liveness + recognition + depth into explainable final decision

The system transitions from "multi-model inference" to "intelligent decision-making."

---

## Part A: Depth Estimation Module

### Design Rationale

**Why Depth?**
- Attacks: Photos/videos are 2D, real faces are 3D
- Signal: Depth variance indicates genuine 3D structure
- Complementary: Orthogonal to liveness (motion) and recognition (identity)

**Why MiDaS?**
- Monocular depth (single-image, no stereo required)
- Pre-trained models available
- Runs on CPU
- Deterministic output
- Lightweight

### Module Architecture

```
server/core/depth/
├── __init__.py                    # Module exports
├── config.py                      # Depth configuration
├── midas_model.py                 # MiDaS wrapper (lazy loading)
├── depth_features.py              # Feature extraction (statistical)
├── depth_roi_handler.py           # ROI extraction and normalization
└── depth_utils.py                 # Utility functions
```

### Data Flow

```
Input Face ROI (from Phase 2)
    ↓
[Normalize to MiDaS input (256x256)]
    ↓
[MiDaS inference → depth map (256x256)]
    ↓
[Map depth back to face ROI space]
    ↓
[Extract statistical features]
    ↓
Output: Depth Features (dict)
    - mean_depth
    - depth_variance
    - edge_center_diff
    - planarity_score
    - flatness_indicator
    - temporal_stability (if multiple frames)
```

### Feature Extraction (Core)

#### 1. **Depth Variance** (`depth_variance`)
```
Formula: std(depth_in_face_roi)
Interpretation:
  - Low variance (< 0.05): Likely 2D (photo/video)
  - High variance (> 0.15): Likely genuine 3D face
Rationale: Photos have uniform depth; real faces have nose/cheeks protruding
```

#### 2. **Mean Depth** (`mean_depth`)
```
Formula: mean(depth_in_face_roi)
Interpretation:
  - Absolute depth value (normalized 0-1)
  - Used as baseline for other metrics
Rationale: Identifies depth range; helps detect extreme camera distances
```

#### 3. **Edge-Center Difference** (`edge_center_diff`)
```
Formula: mean(center_region_depth) - mean(edge_region_depth)
Interpretation:
  - Positive: Center deeper (real face contour)
  - Negative: Edges deeper (possible photo artifact)
Rationale: Real faces have nose/cheeks protruding; photos show flat edges
Range: -1 to +1 (normalized)
```

#### 4. **Planarity Score** (`planarity_score`)
```
Formula: 1 - min(variance/max_variance, 1.0)
Interpretation:
  - 0.0: Highly planar (flat, 2D-like)
  - 1.0: Highly non-planar (3D, genuine)
Rationale: Direct inverse of variance; easier to interpret as "3D-ness"
```

#### 5. **Flatness Indicator** (`flatness_indicator`)
```
Formula: Binary decision based on variance and edge-center diff
Interpretation:
  - True: Likely flat (2D attack)
  - False: Likely 3D (genuine)
Logic: flatness = (variance < 0.08) AND (edge_center_diff < 0.02)
Rationale: Combines two signals for robust 2D detection
```

#### 6. **Temporal Stability** (`temporal_stability`) [Optional]
```
Formula: 1 - mean_absolute_change(frame_variance, temporal_window)
Interpretation:
  - 0.0: Rapidly changing depth (hand-held video, moving)
  - 1.0: Stable depth (still photo or fixed position)
Rationale: Videos show motion patterns; real faces may be less stable
Computation: Only if multiple frames available
```

### Depth Feature Container

```python
@dataclass
class DepthFeatures:
    """Extracted depth-based anti-spoof features"""
    
    mean_depth: float                    # 0-1, normalized
    depth_variance: float                # 0-1, variance in face ROI
    edge_center_diff: float              # -1 to +1, center-edge difference
    planarity_score: float               # 0-1, inverse of variance (3D-ness)
    flatness_indicator: bool             # True = likely flat (attack)
    temporal_stability: Optional[float]  # 0-1 if multiple frames
    
    # Metadata
    depth_map_quality: float             # 0-1, confidence in depth map
    roi_coverage: float                  # % of ROI with valid depth
    computation_time_ms: float           # Inference + feature extraction time
    timestamp: float                     # Unix timestamp
    
    def to_dict(self) -> Dict:
        """Convert to JSON-serializable dict"""
        ...
    
    def to_score(self) -> float:
        """Convert to single 0-1 anti-spoof score"""
        # Weighted combination of features
        return (
            0.5 * self.planarity_score +
            0.3 * (1.0 if not self.flatness_indicator else 0.1) +
            0.2 * (self.edge_center_diff + 1.0) / 2.0
        )
```

### Error Handling Strategy

```
MiDaS Inference Failure:
  ├─ Log warning (depth model unavailable)
  ├─ Return neutral DepthFeatures (all scores = 0.5)
  └─ Allow inference to continue (non-blocking)

Invalid ROI:
  ├─ Log warning (face ROI out of bounds)
  ├─ Return neutral DepthFeatures
  └─ Continue

Low-Quality Depth:
  ├─ Log info (roi_coverage < 0.8)
  ├─ Return DepthFeatures with reduced confidence
  └─ System can use with caution
```

### Configuration

```python
# In server/core/depth/config.py
ENABLE_DEPTH_ESTIMATION = False  # Default: disabled (zero overhead)

DEPTH_CONFIG = {
    'model_type': 'midas_small',  # Lightweight model
    'device': 'cpu',               # CPU by default
    'input_resolution': 256,       # MiDaS input
    'normalize_input': True,       # Normalize to [0,1]
    'roi_padding_percent': 10,     # Padding around face box
}

FEATURE_CONFIG = {
    'variance_threshold_flat': 0.08,    # Below = likely flat
    'variance_threshold_3d': 0.15,      # Above = likely 3D
    'edge_center_threshold': 0.02,      # Threshold for edge-center diff
    'min_roi_coverage': 0.8,            # Minimum % valid depth
}

PERFORMANCE_CONFIG = {
    'depth_timeout_ms': 500,     # Max time for depth inference
    'cache_depth_map': True,     # Cache result for frame
    'fail_gracefully': True,     # Non-blocking failures
}
```

---

## Part B: Decision Fusion Engine

### Design Rationale

**Why Fusion?**
- No single signal is perfect (all have false positives/negatives)
- Combined signals are more robust
- Explainability requires understanding per-signal contributions
- Configurable for different security/convenience tradeoffs

**Why Hybrid Fusion?**
- Hard gates: Reject if critical signal fails (liveness, recognition)
- Soft fusion: Combine remaining signals with weights
- Interpretable: Clear decision rules, not black-box

### Module Architecture

```
server/core/decision/
├── __init__.py                    # Module exports
├── config.py                      # Decision configuration
├── fusion_engine.py               # Main decision logic
├── decision_record.py             # Decision data model
├── signal_validator.py            # Signal quality checks
└── decision_utils.py              # Utility functions
```

### Data Flow

```
Signal Inputs:
  - recognition_score (0-1) from embedding similarity
  - liveness_score (0-1) from CNN detector
  - depth_score (0-1) derived from depth features
  
    ↓
[Validate signal ranges and quality]
    ↓
[Apply hard gates (critical thresholds)]
    ↓
[Compute weighted soft score]
    ↓
[Apply final acceptance threshold]
    ↓
Output Decision:
  - final_decision: ACCEPT | REJECT
  - decision_confidence: 0-1
  - decision_trace: per-signal contributions
  - rejection_reason (if rejected)
```

### Fusion Strategy (Detailed)

#### Stage 1: Signal Validation

```python
def validate_signals(recognition, liveness, depth):
    """Validate signal ranges and quality"""
    
    # Check ranges (all should be 0-1)
    assert 0 <= recognition <= 1
    assert 0 <= liveness <= 1
    assert 0 <= depth <= 1
    
    # Mark signals as available
    signals_available = {
        'recognition': True,
        'liveness': True,
        'depth': ENABLE_DEPTH_ESTIMATION and depth is not None
    }
    
    return signals_available
```

#### Stage 2: Hard Gating (Critical Rules)

```python
def apply_hard_gates(recognition, liveness, depth):
    """
    Apply hard thresholds that immediately reject.
    Rationale: Some failures are critical and override other signals.
    """
    
    rejection_reasons = []
    
    # Gate 1: Liveness (if detector says FAKE, reject immediately)
    if liveness < LIVENESS_HARD_GATE:
        rejection_reasons.append(
            f"Liveness too low ({liveness:.2f} < {LIVENESS_HARD_GATE})"
        )
    
    # Gate 2: Recognition (if similarity too low, not the same person)
    if recognition < RECOGNITION_HARD_GATE:
        rejection_reasons.append(
            f"Recognition too low ({recognition:.2f} < {RECOGNITION_HARD_GATE})"
        )
    
    # Gate 3: Depth (if enabled and suspicious)
    if ENABLE_DEPTH_ESTIMATION and depth < DEPTH_HARD_GATE:
        rejection_reasons.append(
            f"Depth too low ({depth:.2f} < {DEPTH_HARD_GATE})"
        )
    
    if rejection_reasons:
        return False, rejection_reasons
    
    return True, []
```

#### Stage 3: Soft Fusion (Weighted Combination)

```python
def compute_fused_score(recognition, liveness, depth, 
                       weights, signals_available):
    """
    Compute weighted score from all available signals.
    
    Rationale:
    - Each signal contributes based on configurable weight
    - If depth unavailable, redistribute its weight to liveness+recognition
    - Final score is 0-1, directly comparable to acceptance threshold
    """
    
    # Normalize weights if signals missing
    if signals_available['depth']:
        total_weight = (
            weights['recognition'] + 
            weights['liveness'] + 
            weights['depth']
        )
    else:
        # Depth unavailable, redistribute
        total_weight = weights['recognition'] + weights['liveness']
    
    # Compute weighted sum
    fused_score = (
        weights['recognition'] * recognition +
        weights['liveness'] * liveness
    )
    
    if signals_available['depth']:
        fused_score += weights['depth'] * depth
    
    # Normalize to 0-1
    fused_score = fused_score / total_weight if total_weight > 0 else 0.5
    
    return fused_score
```

#### Stage 4: Final Decision

```python
def make_decision(fused_score, min_accept_score=0.70):
    """
    Make final accept/reject decision based on fused score.
    
    Rationale:
    - Explicit threshold (configurable)
    - Clear cutoff (no ambiguity)
    - Interpretable (can explain why score is below threshold)
    """
    
    if fused_score >= min_accept_score:
        return "ACCEPT", fused_score, "Score above acceptance threshold"
    else:
        return "REJECT", fused_score, "Score below acceptance threshold"
```

### Default Configuration

```python
# Recommended defaults (can be adjusted for security/convenience)

# Hard gates (immediate rejection thresholds)
LIVENESS_HARD_GATE = 0.40          # If detector < 40% confident, reject
RECOGNITION_HARD_GATE = 0.50       # If similarity < 50%, reject
DEPTH_HARD_GATE = 0.30             # If depth score < 30%, reject

# Soft fusion weights (sum = 1.0)
FUSION_WEIGHTS = {
    'recognition': 0.50,             # Identity is primary signal
    'liveness': 0.35,                # Liveness is critical
    'depth': 0.15                     # Depth is supporting signal
}

# Final acceptance threshold
MIN_ACCEPT_SCORE = 0.70             # Fused score must be >= 70%

# Configuration flags
ENABLE_DEPTH_ESTIMATION = False      # Default: disabled
ENABLE_DECISION_ENGINE = True        # Decision fusion always enabled
```

**Rationale for Defaults**:
- **Recognition 50%**: Identity confidence weighted highest (it's biometric)
- **Liveness 35%**: Anti-spoofing is critical (CNN has high accuracy)
- **Depth 15%**: Supporting signal (new, may be less reliable)
- **MIN_ACCEPT = 70%**: Conservative for high security
  - Can lower to 60% for more convenience
  - Can raise to 80% for maximum security

### Decision Output Format

```python
@dataclass
class Decision:
    """Final accept/reject decision with full traceability"""
    
    # Decision
    final_decision: str               # "ACCEPT" or "REJECT"
    decision_confidence: float        # 0-1 score
    
    # Per-signal scores
    recognition_score: float          # 0-1
    liveness_score: float             # 0-1
    depth_score: Optional[float]      # 0-1 (if enabled)
    
    # Fusion details
    fused_score: float                # 0-1 (weighted combination)
    signal_weights: Dict[str, float]  # Weights used
    gate_results: Dict[str, bool]     # Which gates passed/failed
    
    # Traceability
    decision_reason: str              # Why accepted/rejected
    rejection_reasons: List[str]      # Specific gate failures (if rejected)
    per_signal_contribution: Dict[str, float]  # Each signal's impact
    
    # Metadata
    timestamp: float                  # Unix timestamp
    computation_time_ms: float        # Decision computation time
    
    def to_dict(self) -> Dict:
        """Convert to JSON-serializable dict"""
        ...
    
    def to_json(self) -> str:
        """Convert to JSON string"""
        ...
```

---

## Part C: Explainability Integration

### SHAP Extension for Decisions

```python
# Extend Phase 3 SHAPExplanation to include decision context

def explain_decision(decision: Decision) -> SHAPExplanation:
    """
    Generate SHAP explanation for decision fusion.
    
    Features:
    - 'recognition_signal': similarity score
    - 'liveness_signal': CNN confidence
    - 'depth_signal': 3D anti-spoof score
    - 'fusion_weight_recognition': 0.50
    - 'fusion_weight_liveness': 0.35
    - 'fusion_weight_depth': 0.15
    
    SHAP values represent each signal's contribution to final score.
    """
    
    features = [
        'recognition_signal',
        'liveness_signal',
        'depth_signal' if decision.depth_score else None,
        'fusion_strategy'
    ]
    
    values = [
        decision.recognition_score,
        decision.liveness_score,
        decision.depth_score if decision.depth_score else 0.5,
        'weighted_average'
    ]
    
    # SHAP values = per-signal contribution to fused score
    shap_values = [
        decision.signal_weights['recognition'] * decision.recognition_score,
        decision.signal_weights['liveness'] * decision.liveness_score,
        decision.signal_weights.get('depth', 0) * (decision.depth_score or 0.5),
        0.0  # Fusion strategy itself doesn't contribute
    ]
    
    return SHAPExplanation(
        explanation_type='decision_fusion',
        model_name='decision_engine',
        face_id=decision.face_id,
        model_output=decision.fused_score,
        output_label=decision.final_decision,
        explanation_data={
            'features': features,
            'values': values,
            'shap_values': shap_values,
            'rejection_reason': decision.rejection_reasons[0] if decision.rejection_reasons else None
        }
    )
```

### Decision-Level Hooks

```python
# Extend Phase 3 hooks for decision traceability

ExplainabilityHooks.register_decision_hook(callback)

# Callback receives:
def generate_decision_explanations(decision: Decision):
    """
    Called after decision engine produces final decision.
    Can generate SHAP, custom visualizations, etc.
    """
    exp = explain_decision(decision)
    return exp
```

---

## Part D: Configuration & Safety

### Master Config File

```python
# server/core/decision/config.py

# =====================================================
# PART A: DEPTH ESTIMATION
# =====================================================
ENABLE_DEPTH_ESTIMATION = False  # Default: disabled

DEPTH_CONFIG = {
    'model_type': 'midas_small',
    'device': 'cpu',
    'input_resolution': 256,
    'normalize_input': True,
    'roi_padding_percent': 10,
}

DEPTH_FEATURE_CONFIG = {
    'variance_threshold_flat': 0.08,
    'variance_threshold_3d': 0.15,
    'edge_center_threshold': 0.02,
    'min_roi_coverage': 0.8,
}

DEPTH_PERFORMANCE_CONFIG = {
    'depth_timeout_ms': 500,
    'cache_depth_map': True,
    'fail_gracefully': True,
}

# =====================================================
# PART B: DECISION ENGINE
# =====================================================
ENABLE_DECISION_ENGINE = True

# Hard gates (immediate rejection thresholds)
LIVENESS_HARD_GATE = 0.40
RECOGNITION_HARD_GATE = 0.50
DEPTH_HARD_GATE = 0.30

# Soft fusion weights
FUSION_WEIGHTS = {
    'recognition': 0.50,
    'liveness': 0.35,
    'depth': 0.15,
}

# Final acceptance threshold
MIN_ACCEPT_SCORE = 0.70

# =====================================================
# PART C: EXPLAINABILITY
# =====================================================
ENABLE_DECISION_EXPLANATIONS = True

# =====================================================
# PART D: SAFETY
# =====================================================
DECISION_TIMEOUT_MS = 100          # Decision computation should be fast
FAIL_ON_DECISION_ERROR = False     # Never block on decision errors
```

### Validation Function

```python
def validate_config():
    """
    Validate configuration consistency and safety.
    Run at startup.
    """
    
    # Check weights sum to 1.0
    total_weight = sum(FUSION_WEIGHTS.values())
    assert 0.99 <= total_weight <= 1.01, "Fusion weights must sum to ~1.0"
    
    # Check thresholds are in valid range
    for threshold in [LIVENESS_HARD_GATE, RECOGNITION_HARD_GATE, 
                      DEPTH_HARD_GATE, MIN_ACCEPT_SCORE]:
        assert 0 <= threshold <= 1, f"Threshold out of range: {threshold}"
    
    # Check hard gates are below soft acceptance threshold
    # (otherwise no one would pass)
    # This is flexible, so only log warning if extreme
    
    logger.info("✓ Decision engine configuration valid")
```

---

## Implementation Plan

### Phase 4A: Depth Estimation (Week 1)
1. Implement MiDaS wrapper (lazy loading)
2. Implement ROI depth extraction
3. Implement feature computation
4. Unit tests for depth features
5. Integration with Phase 2 face detection

### Phase 4B: Decision Engine (Week 2)
1. Implement signal validation
2. Implement hard gating
3. Implement soft fusion
4. Implement decision output
5. Unit tests for decision logic

### Phase 4C: Explainability (Week 2)
1. Extend SHAP for decisions
2. Integrate decision hooks
3. Test with Phase 3 explanations
4. Document decision traces

### Phase 4D: Verification (Week 3)
1. End-to-end integration tests
2. Verify Phase 1-3 still work
3. Test edge cases
4. Performance benchmarking
5. Create Phase 4 verification suite

---

## Quality Metrics

### Code Quality
- [ ] All code has inline comments explaining WHY
- [ ] All functions have docstrings with examples
- [ ] All magic constants are defined as named constants
- [ ] Error handling is explicit (no silent failures)

### Correctness
- [ ] Decision logic is mathematically sound
- [ ] Feature extraction is deterministic
- [ ] All outputs are JSON-serializable
- [ ] Decision traces are complete

### Safety
- [ ] Zero overhead when features disabled
- [ ] Graceful fallback on any failure
- [ ] No silent errors (all logged)
- [ ] Configuration validated at startup

### Performance
- [ ] Depth inference: < 500ms
- [ ] Feature extraction: < 100ms
- [ ] Decision fusion: < 100ms
- [ ] Total: < 700ms per frame

---

## File Structure (Final)

```
server/core/
├── depth/                         # NEW - Part A
│   ├── __init__.py
│   ├── config.py
│   ├── midas_model.py
│   ├── depth_features.py
│   ├── depth_roi_handler.py
│   └── depth_utils.py
│
├── decision/                      # NEW - Part B
│   ├── __init__.py
│   ├── config.py
│   ├── fusion_engine.py
│   ├── decision_record.py
│   ├── signal_validator.py
│   └── decision_utils.py
│
├── explainability/                # EXISTING - Phase 3 (extended)
│   └── [existing files + decision integration]
│
├── [existing modules from Phases 1-3]
│
tests/
├── test_depth_features.py         # NEW
├── test_decision_engine.py         # NEW
├── test_phase4_integration.py      # NEW
└── verify_phase4.py               # NEW - Verification suite
```

---

## Success Criteria

Phase 4 is complete when:

1. ✅ Depth estimation runs without blocking inference
2. ✅ Depth features are extracted and stored correctly
3. ✅ Decision engine produces consistent decisions
4. ✅ Decisions are fully explainable
5. ✅ Phase 1-3 verification tests still pass
6. ✅ Zero overhead when depth/decision disabled
7. ✅ All new code has tests
8. ✅ Failure modes are handled gracefully

---

**Next Step**: Implement Part A (Depth Estimation) starting with MiDaS wrapper and feature extraction.
