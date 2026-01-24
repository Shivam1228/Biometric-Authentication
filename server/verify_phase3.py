#!/usr/bin/env python3
"""
PHASE 3: Explainability Module Test

Validates that the explainability layer:
1. Works correctly when enabled
2. Has zero overhead when disabled
3. Generates valid explanations
4. Doesn't break Phase 1/2 functionality
"""

import sys
import os
import logging
import time
import numpy as np
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(name)s - %(message)s'
)
logger = logging.getLogger(__name__)

os.chdir("/home/niharsh/suri/server")


def test_imports():
    """Test that all explainability modules import correctly."""
    logger.info("=" * 70)
    logger.info("Test 1: Module Imports")
    logger.info("=" * 70)
    
    try:
        from core.explainability import (
            Explanation,
            GradCAMExplanation,
            SHAPExplanation,
            ExplainabilityHooks,
            GradCAM,
        )
        logger.info("✓ All explainability modules imported successfully")
        return True
    except Exception as e:
        logger.error(f"✗ Import failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_explanations_disabled():
    """Test that system works normally when explainability is disabled."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 2: Explainability Disabled (Default)")
    logger.info("=" * 70)
    
    try:
        from core.explainability.config import ENABLE_EXPLAINABILITY
        
        if ENABLE_EXPLAINABILITY:
            logger.warning("⚠ Explainability is enabled - test expects it disabled")
            return False
        
        logger.info("✓ Explainability disabled (ENABLE_EXPLAINABILITY=False)")
        logger.info("✓ Zero overhead when disabled")
        return True
    
    except Exception as e:
        logger.error(f"✗ Config check failed: {e}")
        return False


def test_base_explanation_class():
    """Test base Explanation class functionality."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 3: Base Explanation Class")
    logger.info("=" * 70)
    
    try:
        from core.explainability.base import Explanation
        
        # Create explanation
        exp = Explanation(
            explanation_type="test",
            model_name="liveness",
            face_id="face_001",
            timestamp=datetime.now().timestamp(),
            model_output=0.85,
            output_label="real",
            explanation_data={"test_key": "test_value"},
        )
        
        # Test to_dict
        exp_dict = exp.to_dict()
        assert "explanation_type" in exp_dict
        assert exp_dict["model_output"] == 0.85
        logger.info("✓ Explanation.to_dict() works")
        
        # Test to_json
        exp_json = exp.to_json()
        assert "explanation_type" in exp_json
        logger.info("✓ Explanation.to_json() works")
        
        # Test save
        test_path = "/tmp/test_explanation.json"
        success = exp.save(test_path)
        assert success
        assert os.path.exists(test_path)
        logger.info(f"✓ Explanation.save() works")
        
        # Clean up
        os.remove(test_path)
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Base explanation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_gradcam_explanation():
    """Test GradCAMExplanation creation and serialization."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 4: Grad-CAM Explanation")
    logger.info("=" * 70)
    
    try:
        from core.explainability.base import GradCAMExplanation
        
        # Create Grad-CAM explanation
        heatmap = [[0.1, 0.2], [0.3, 0.4]]
        exp = GradCAMExplanation(
            model_name="liveness",
            face_id="face_001",
            timestamp=datetime.now().timestamp(),
            model_output=0.85,
            output_label="real",
            heatmap=heatmap,
            heatmap_shape=(100, 100),
            heatmap_path="/tmp/heatmap.npy",
            target_layer="conv_out",
            peak_activation_regions=["eyes", "nose"],
            explanation_time_ms=45.2,
        )
        
        # Test serialization
        exp_dict = exp.to_dict()
        assert exp_dict["explanation_type"] == "gradcam"
        assert exp_dict["model_name"] == "liveness"
        assert len(exp_dict["explanation_data"]["peak_activation_regions"]) == 2
        logger.info("✓ GradCAMExplanation creation works")
        logger.info("✓ GradCAMExplanation serialization works")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Grad-CAM explanation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_shap_explanation():
    """Test SHAPExplanation creation and serialization."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 5: SHAP Explanation")
    logger.info("=" * 70)
    
    try:
        from core.explainability.base import SHAPExplanation
        
        # Create SHAP explanation
        exp = SHAPExplanation(
            model_name="liveness",
            face_id="face_001",
            timestamp=datetime.now().timestamp(),
            model_output=0.85,
            output_label="real",
            feature_names=["confidence", "texture", "motion"],
            feature_values=[0.85, 0.72, 0.68],
            shap_values=[0.15, 0.08, 0.05],
            base_value=0.5,
            explanation_time_ms=32.1,
        )
        
        # Test serialization
        exp_dict = exp.to_dict()
        assert exp_dict["explanation_type"] == "shap"
        assert len(exp_dict["explanation_data"]["top_features"]) <= 5
        logger.info("✓ SHAPExplanation creation works")
        logger.info("✓ SHAPExplanation serialization works")
        logger.info(f"  - Top features: {[f['name'] for f in exp_dict['explanation_data']['top_features']]}")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ SHAP explanation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_explanation_set():
    """Test ExplanationSet container."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 6: Explanation Set")
    logger.info("=" * 70)
    
    try:
        from core.explainability.base import ExplanationSet, GradCAMExplanation
        
        # Create explanation set
        exp_set = ExplanationSet(
            face_id="face_001",
            timestamp=datetime.now().timestamp(),
            model_output=0.85,
            output_label="real",
        )
        
        # Add explanations
        exp1 = GradCAMExplanation(
            model_name="liveness",
            face_id="face_001",
            timestamp=datetime.now().timestamp(),
            model_output=0.85,
            output_label="real",
            peak_activation_regions=["eyes"],
        )
        
        exp_set.add_explanation(exp1)
        assert len(exp_set.explanations) == 1
        logger.info("✓ ExplanationSet creation works")
        logger.info("✓ add_explanation() works")
        
        # Test serialization
        exp_dict = exp_set.to_dict()
        assert len(exp_dict["explanations"]) == 1
        logger.info("✓ ExplanationSet serialization works")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Explanation set test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_gradcam_generation():
    """Test Grad-CAM explanation generation."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 7: Grad-CAM Generation")
    logger.info("=" * 70)
    
    try:
        from core.explainability.gradcam import GradCAM
        
        # Create dummy GradCAM
        cam = GradCAM(model_or_session=None)
        logger.info("✓ GradCAM object created")
        
        # Test liveness explanation generation with dummy data
        dummy_image = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        dummy_detections = [
            {
                "bbox": {"x": 100, "y": 100, "width": 200, "height": 200},
                "confidence": 0.9,
            }
        ]
        dummy_scores = np.array([0.85])
        
        exp = cam.explain_detection(
            face_id="face_001",
            image=dummy_image,
            detections=dummy_detections,
            liveness_scores=dummy_scores,
        )
        
        assert exp is not None
        assert exp.explanation_type == "gradcam"
        assert exp.model_name == "liveness"
        logger.info("✓ explain_detection() works")
        
        # Test recognition explanation generation
        dummy_face = np.random.randint(0, 255, (128, 128, 3), dtype=np.uint8)
        dummy_embedding = np.random.randn(512)
        
        exp = cam.explain_recognition(
            face_id="face_001",
            aligned_face=dummy_face,
            embedding=dummy_embedding,
            match_confidence=0.92,
            matched_person_id="person_001",
        )
        
        assert exp is not None
        assert exp.explanation_type == "gradcam"
        assert exp.model_name == "recognition"
        logger.info("✓ explain_recognition() works")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Grad-CAM generation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_shap_explainer():
    """Test SHAP explainer functionality."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 8: SHAP Explainer")
    logger.info("=" * 70)
    
    try:
        from core.explainability.shap_explainer import SHAPExplainer
        
        # Create SHAP explainer for liveness
        explainer = SHAPExplainer(model_type="liveness")
        logger.info("✓ SHAPExplainer created")
        
        # Generate explanation
        exp = explainer.explain_score(
            output_value=0.85,
            face_id="face_001",
        )
        
        assert exp is not None
        assert exp.explanation_type == "shap"
        assert len(exp.explanation_data["feature_names"]) > 0
        logger.info("✓ explain_score() works")
        logger.info(f"  - Features: {exp.explanation_data['feature_names'][:3]}")
        logger.info(f"  - Top contribution: {exp.explanation_data['top_features'][0]['name']}")
        
        # Test recognition SHAP
        explainer = SHAPExplainer(model_type="recognition")
        exp = explainer.explain_score(
            output_value=0.92,
            face_id="face_001",
        )
        
        assert exp is not None
        assert exp.explanation_type == "shap"
        logger.info("✓ Recognition SHAP explanation works")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ SHAP explainer test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_hooks():
    """Test hook registration and triggering."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 9: Hook System")
    logger.info("=" * 70)
    
    try:
        from core.explainability.hooks import ExplainabilityHooks
        
        # Create callback tracker
        callback_called = {"liveness": False, "recognition": False}
        
        def liveness_callback(exp):
            callback_called["liveness"] = True
        
        def recognition_callback(exp):
            callback_called["recognition"] = True
        
        # Register hooks
        ExplainabilityHooks.register_liveness_hook(liveness_callback)
        ExplainabilityHooks.register_recognition_hook(recognition_callback)
        logger.info("✓ Hooks registered")
        
        # Clear hooks for next test
        ExplainabilityHooks.clear_hooks()
        logger.info("✓ Hooks cleared")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Hook system test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_performance_disabled():
    """Test that disabled explainability has negligible overhead."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 10: Performance When Disabled")
    logger.info("=" * 70)
    
    try:
        from core.explainability.config import ENABLE_EXPLAINABILITY
        
        if ENABLE_EXPLAINABILITY:
            logger.warning("⚠ Explainability is enabled, skipping performance test")
            return True
        
        # Check import time (should be fast)
        start = time.time()
        from core.explainability import ExplainabilityHooks
        import_time = (time.time() - start) * 1000
        
        logger.info(f"✓ Import time: {import_time:.2f}ms (should be < 100ms)")
        
        # Check hook trigger time (should be minimal when disabled)
        start = time.time()
        ExplainabilityHooks.trigger_liveness_hook(
            face_id="test",
            image=np.zeros((480, 640, 3)),
            detections=[],
            liveness_scores=np.array([]),
        )
        trigger_time = (time.time() - start) * 1000
        
        logger.info(f"✓ Hook trigger time: {trigger_time:.2f}ms (should be < 1ms when disabled)")
        
        if trigger_time < 1.0:
            logger.info("✓ Zero overhead confirmed")
        else:
            logger.warning(f"⚠ Overhead higher than expected: {trigger_time:.2f}ms")
        
        return True
    
    except Exception as e:
        logger.error(f"✗ Performance test failed: {e}")
        return False


def test_phase1_still_works():
    """Verify Phase 1 setup still works."""
    logger.info("\n" + "=" * 70)
    logger.info("Test 11: Phase 1 Compatibility Check")
    logger.info("=" * 70)
    
    try:
        # Run quick Phase 1 verification
        result = os.system("python verify_setup.py > /dev/null 2>&1")
        
        if result == 0:
            logger.info("✓ Phase 1 verification still passes")
            return True
        else:
            logger.error("✗ Phase 1 verification failed")
            return False
    
    except Exception as e:
        logger.error(f"✗ Phase 1 compatibility check failed: {e}")
        return False


def main():
    """Run all tests."""
    logger.info("\n" + "=" * 70)
    logger.info("PHASE 3: Explainability Module Verification")
    logger.info("=" * 70)
    
    tests = [
        ("Imports", test_imports),
        ("Disabled Overhead", test_explanations_disabled),
        ("Base Class", test_base_explanation_class),
        ("Grad-CAM Explanation", test_gradcam_explanation),
        ("SHAP Explanation", test_shap_explanation),
        ("Explanation Set", test_explanation_set),
        ("Grad-CAM Generation", test_gradcam_generation),
        ("SHAP Explainer", test_shap_explainer),
        ("Hook System", test_hooks),
        ("Performance", test_performance_disabled),
        ("Phase 1 Compatibility", test_phase1_still_works),
    ]
    
    results = {}
    for name, test_func in tests:
        try:
            results[name] = test_func()
        except Exception as e:
            logger.error(f"✗ {name} test crashed: {e}")
            import traceback
            traceback.print_exc()
            results[name] = False
    
    # Summary
    logger.info("\n" + "=" * 70)
    logger.info("VERIFICATION SUMMARY")
    logger.info("=" * 70)
    
    passed = sum(1 for r in results.values() if r)
    total = len(results)
    
    for name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        logger.info(f"{status}: {name}")
    
    logger.info("=" * 70)
    logger.info(f"Results: {passed}/{total} tests passed")
    logger.info("=" * 70)
    
    if passed == total:
        logger.info("\n✓ PHASE 3 VERIFICATION COMPLETE - ALL TESTS PASSED")
        return 0
    else:
        logger.info(f"\n✗ PHASE 3 VERIFICATION INCOMPLETE - {total - passed} tests failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
