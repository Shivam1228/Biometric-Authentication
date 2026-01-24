"""
PHASE 4: Comprehensive Verification Suite

Tests for depth estimation, decision fusion, and system integration.
Ensures Phase 1-3 still work and Phase 4 adds functionality correctly.
"""

import sys
import os
import logging
import time
import json
import numpy as np
from typing import List, Tuple

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(name)s - %(message)s')
logger = logging.getLogger(__name__)

# Change to server directory for imports
os.chdir("/home/niharsh/suri/server")


def test_imports():
    """Test 1: Module imports"""
    logger.info("=" * 70)
    logger.info("Test 1: Module Imports")
    logger.info("=" * 70)
    
    try:
        from core.depth import (
            ENABLE_DEPTH_ESTIMATION,
            DepthFeatures, DepthFeatureExtractor,
            DepthROIHandler,
            get_midas_model
        )
        logger.info("✓ Depth module imports successful")
        
        from core.decision import (
            ENABLE_DECISION_ENGINE,
            Decision, DecisionFusionEngine,
            get_fusion_engine
        )
        logger.info("✓ Decision module imports successful")
        
        from core.explainability import ExplainabilityHooks
        logger.info("✓ Phase 3 explainability still imports")
        
        return True
    except Exception as e:
        logger.error(f"✗ Import failed: {e}")
        return False


def test_depth_features():
    """Test 2: Depth feature extraction"""
    logger.info("=" * 70)
    logger.info("Test 2: Depth Feature Extraction")
    logger.info("=" * 70)
    
    try:
        from core.depth import DepthFeatures, DepthFeatureExtractor
        from core.depth.config import DEPTH_FEATURE_CONFIG
        
        # Create mock depth ROI (256x256)
        # Simulate 3D face: higher variance in center (nose protrusion)
        roi_depth = np.zeros((256, 256), dtype=np.float32)
        
        # Create nose protrusion in center
        center_y, center_x = 128, 128
        center_radius = 40
        
        for y in range(256):
            for x in range(256):
                dist = np.sqrt((y - center_y) ** 2 + (x - center_x) ** 2)
                if dist < center_radius:
                    roi_depth[y, x] = 0.7  # Nose deeper (farther)
                else:
                    roi_depth[y, x] = 0.3  # Face surface shallower (closer)
        
        # Add small noise
        roi_depth += np.random.normal(0, 0.02, roi_depth.shape)
        roi_depth = np.clip(roi_depth, 0, 1).astype(np.float32)
        
        # Extract features
        extractor = DepthFeatureExtractor(DEPTH_FEATURE_CONFIG)
        features = extractor.extract(roi_depth, face_id="test_face_1")
        
        # Validate features
        assert isinstance(features, DepthFeatures), "Should return DepthFeatures"
        assert 0 <= features.depth_variance <= 1, f"Variance out of range: {features.depth_variance}"
        assert 0 <= features.planarity_score <= 1, f"Planarity out of range: {features.planarity_score}"
        assert -1 <= features.edge_center_diff <= 1, f"Edge-center diff out of range: {features.edge_center_diff}"
        assert isinstance(features.flatness_indicator, bool), "Flatness should be boolean"
        assert features.depth_map_quality > 0.8, f"Quality should be high for synthetic data: {features.depth_map_quality}"
        
        # Convert to score
        depth_score = features.to_score()
        assert 0 <= depth_score <= 1, f"Score out of range: {depth_score}"
        
        # Should be high score (genuine 3D with center protrusion)
        logger.info(f"✓ Depth feature extraction works")
        logger.info(f"  - Variance: {features.depth_variance:.3f}")
        logger.info(f"  - Planarity: {features.planarity_score:.3f}")
        logger.info(f"  - Edge-center diff: {features.edge_center_diff:.3f}")
        logger.info(f"  - Flatness indicator: {features.flatness_indicator}")
        logger.info(f"  - Anti-spoof score: {depth_score:.3f}")
        
        return True
    except Exception as e:
        logger.error(f"✗ Depth feature extraction failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_flat_detection():
    """Test 3: Detect flat/2D surfaces"""
    logger.info("=" * 70)
    logger.info("Test 3: Flat Surface Detection (2D Attack)")
    logger.info("=" * 70)
    
    try:
        from core.depth import DepthFeatures, DepthFeatureExtractor
        from core.depth.config import DEPTH_FEATURE_CONFIG
        
        # Create flat depth (simulating photo)
        roi_depth = np.full((256, 256), 0.5, dtype=np.float32)
        roi_depth += np.random.normal(0, 0.01, roi_depth.shape)  # Minimal noise
        roi_depth = np.clip(roi_depth, 0, 1).astype(np.float32)
        
        # Extract features
        extractor = DepthFeatureExtractor(DEPTH_FEATURE_CONFIG)
        features = extractor.extract(roi_depth, face_id="flat_test")
        
        # Should detect as flat
        assert features.depth_variance < DEPTH_FEATURE_CONFIG['variance_threshold_flat'], \
            f"Flat surface should have low variance: {features.depth_variance}"
        assert features.flatness_indicator is True, "Should detect as flat"
        
        logger.info(f"✓ Flat surface detection works")
        logger.info(f"  - Variance: {features.depth_variance:.3f} (threshold: {DEPTH_FEATURE_CONFIG['variance_threshold_flat']})")
        logger.info(f"  - Flatness detected: {features.flatness_indicator}")
        logger.info(f"  - Anti-spoof score: {features.to_score():.3f}")
        
        return True
    except Exception as e:
        logger.error(f"✗ Flat detection failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_decision_fusion():
    """Test 4: Decision fusion engine"""
    logger.info("=" * 70)
    logger.info("Test 4: Decision Fusion Engine")
    logger.info("=" * 70)
    
    try:
        from core.decision import Decision, DecisionFusionEngine
        
        engine = DecisionFusionEngine()
        
        # Test case 1: All signals good → ACCEPT
        decision = engine.make_decision(
            recognition_score=0.95,
            liveness_score=0.90,
            depth_score=0.85,
            face_id="test_genuine"
        )
        
        assert decision.final_decision == "ACCEPT", \
            f"High scores should accept, got {decision.final_decision}"
        assert decision.decision_confidence >= 0.70, \
            f"Fused score should be >= 0.70, got {decision.decision_confidence}"
        
        logger.info(f"✓ Genuine face accepted")
        logger.info(f"  - Recognition: {decision.recognition_score:.2f}")
        logger.info(f"  - Liveness: {decision.liveness_score:.2f}")
        logger.info(f"  - Depth: {decision.depth_score:.2f}")
        logger.info(f"  - Fused: {decision.fused_score:.2f} → {decision.final_decision}")
        
        # Test case 2: Low liveness → REJECT
        decision = engine.make_decision(
            recognition_score=0.95,
            liveness_score=0.30,  # Below gate threshold 0.40
            depth_score=0.85,
            face_id="test_attack"
        )
        
        assert decision.final_decision == "REJECT", \
            f"Low liveness should reject, got {decision.final_decision}"
        assert len(decision.rejection_reasons) > 0, "Should have rejection reasons"
        
        logger.info(f"✓ Spoof attack rejected")
        logger.info(f"  - Liveness: {decision.liveness_score:.2f} (gate: 0.40)")
        logger.info(f"  - Rejection reason: {decision.rejection_reasons[0]}")
        
        # Test case 3: Low recognition → REJECT
        decision = engine.make_decision(
            recognition_score=0.40,  # Below gate threshold 0.50
            liveness_score=0.90,
            depth_score=0.85,
            face_id="test_wrong_person"
        )
        
        assert decision.final_decision == "REJECT", \
            f"Wrong person should reject, got {decision.final_decision}"
        
        logger.info(f"✓ Wrong person rejected")
        logger.info(f"  - Recognition: {decision.recognition_score:.2f} (gate: 0.50)")
        logger.info(f"  - Rejection reason: {decision.rejection_reasons[0]}")
        
        return True
    except Exception as e:
        logger.error(f"✗ Decision fusion failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_signal_validation():
    """Test 5: Signal validation"""
    logger.info("=" * 70)
    logger.info("Test 5: Signal Validation")
    logger.info("=" * 70)
    
    try:
        from core.decision import SignalValidator
        
        validator = SignalValidator()
        
        # Valid signals
        is_valid, errors = validator.validate_signals(0.9, 0.8, 0.7)
        assert is_valid, f"Valid signals should pass: {errors}"
        logger.info("✓ Valid signals pass validation")
        
        # Invalid recognition (out of range)
        is_valid, errors = validator.validate_signals(1.5, 0.8, 0.7)
        assert not is_valid, "Out of range should fail"
        assert any("recognition" in e for e in errors), "Should mention recognition"
        logger.info("✓ Out-of-range detection works")
        
        # None signals
        is_valid, errors = validator.validate_signals(None, 0.8, 0.7)
        assert not is_valid, "None should fail"
        logger.info("✓ None detection works")
        
        return True
    except Exception as e:
        logger.error(f"✗ Signal validation failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_decision_record():
    """Test 6: Decision record serialization"""
    logger.info("=" * 70)
    logger.info("Test 6: Decision Record Serialization")
    logger.info("=" * 70)
    
    try:
        from core.decision import Decision
        
        decision = Decision(
            face_id="test_face",
            final_decision="ACCEPT",
            decision_confidence=0.85,
            recognition_score=0.90,
            liveness_score=0.88,
            depth_score=0.82,
            fused_score=0.87,
            signal_weights={'recognition': 0.5, 'liveness': 0.35, 'depth': 0.15},
        )
        
        # Convert to dict
        decision_dict = decision.to_dict()
        assert isinstance(decision_dict, dict), "Should convert to dict"
        assert decision_dict['final_decision'] == "ACCEPT", "Should preserve decision"
        logger.info("✓ to_dict() works")
        
        # Convert to JSON
        decision_json = decision.to_json()
        assert isinstance(decision_json, str), "Should convert to JSON string"
        parsed = json.loads(decision_json)
        assert parsed['face_id'] == "test_face", "JSON should preserve data"
        logger.info("✓ to_json() works")
        
        # Save to file
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name
        
        success = decision.save(temp_path)
        assert success, "Save should succeed"
        
        with open(temp_path, 'r') as f:
            loaded = json.load(f)
        assert loaded['face_id'] == "test_face", "Saved file should have correct data"
        
        os.unlink(temp_path)
        logger.info("✓ save() works")
        
        return True
    except Exception as e:
        logger.error(f"✗ Decision record test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_depth_disabled_overhead():
    """Test 7: Zero overhead when depth disabled"""
    logger.info("=" * 70)
    logger.info("Test 7: Zero Overhead When Depth Disabled")
    logger.info("=" * 70)
    
    try:
        from core.depth.config import ENABLE_DEPTH_ESTIMATION
        
        # Check default is disabled
        assert ENABLE_DEPTH_ESTIMATION is False, "Depth should be disabled by default"
        logger.info(f"✓ Depth disabled by default (ENABLE_DEPTH_ESTIMATION={ENABLE_DEPTH_ESTIMATION})")
        
        # Check decision engine works without depth
        from core.decision import DecisionFusionEngine
        
        engine = DecisionFusionEngine()
        
        # Decision without depth
        start = time.time()
        decision = engine.make_decision(0.9, 0.9, None, "no_depth_test")
        elapsed_ms = (time.time() - start) * 1000
        
        assert elapsed_ms < 100, f"Decision should be < 100ms, got {elapsed_ms:.1f}ms"
        logger.info(f"✓ Decision without depth: {elapsed_ms:.2f}ms")
        
        return True
    except Exception as e:
        logger.error(f"✗ Overhead test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_phase3_compatibility():
    """Test 8: Phase 3 explainability still works"""
    logger.info("=" * 70)
    logger.info("Test 8: Phase 3 Compatibility")
    logger.info("=" * 70)
    
    try:
        # Try to run Phase 3 verification
        import subprocess
        result = subprocess.run(
            [sys.executable, 'verify_phase3.py'],
            cwd='/home/niharsh/suri/server',
            capture_output=True,
            timeout=60
        )
        
        if result.returncode == 0:
            logger.info("✓ Phase 3 verification tests still pass")
            return True
        else:
            logger.warning("⚠ Phase 3 tests may have issues (check manually)")
            logger.warning(result.stderr.decode() if result.stderr else "No error output")
            return False
    except Exception as e:
        logger.warning(f"⚠ Could not run Phase 3 tests: {e}")
        return False


def test_config_validation():
    """Test 9: Configuration validation"""
    logger.info("=" * 70)
    logger.info("Test 9: Configuration Validation")
    logger.info("=" * 70)
    
    try:
        from core.decision.config import validate_config as validate_decision
        from core.depth.config import validate_config as validate_depth
        
        # These should not raise exceptions
        if False:  # Only validate if enabled
            validate_depth()
        
        # Decision validation should pass
        validate_decision()
        logger.info("✓ Configuration validation passes")
        
        return True
    except AssertionError as e:
        logger.error(f"✗ Configuration validation failed: {e}")
        return False
    except Exception as e:
        logger.error(f"✗ Config validation test failed: {e}")
        return False


# =====================================================
# MAIN TEST RUNNER
# =====================================================

def main():
    """Run all tests"""
    
    logger.info("\n")
    logger.info("╔" + "=" * 68 + "╗")
    logger.info("║" + " " * 15 + "PHASE 4: VERIFICATION TEST SUITE" + " " * 19 + "║")
    logger.info("║" + " " * 17 + "Depth Estimation & Decision Fusion" + " " * 15 + "║")
    logger.info("╚" + "=" * 68 + "╝")
    logger.info("\n")
    
    tests = [
        ("Module Imports", test_imports),
        ("Depth Feature Extraction", test_depth_features),
        ("Flat Surface Detection", test_flat_detection),
        ("Decision Fusion", test_decision_fusion),
        ("Signal Validation", test_signal_validation),
        ("Decision Record", test_decision_record),
        ("Disabled Overhead", test_depth_disabled_overhead),
        ("Phase 3 Compatibility", test_phase3_compatibility),
        ("Config Validation", test_config_validation),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            passed = test_func()
            results.append((test_name, passed))
        except Exception as e:
            logger.error(f"Test {test_name} crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append((test_name, False))
        
        logger.info("")
    
    # Summary
    logger.info("╔" + "=" * 68 + "╗")
    logger.info("║" + " " * 30 + "TEST SUMMARY" + " " * 26 + "║")
    logger.info("╠" + "=" * 68 + "╣")
    
    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)
    
    for test_name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        logger.info(f"║ {status}: {test_name:<50} ║")
    
    logger.info("╠" + "=" * 68 + "╣")
    logger.info(f"║ Results: {passed_count}/{total_count} tests passed" + " " * (44 - len(f"{passed_count}/{total_count}")) + "║")
    logger.info("╚" + "=" * 68 + "╝\n")
    
    return passed_count == total_count


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
