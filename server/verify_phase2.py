#!/usr/bin/env python3
"""
PHASE 2: Detector Output Parsing Validation

Simple test to verify ONNX detector parsing works correctly.
"""

import sys
import os
import logging

# Setup logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

def test_imports():
    """Test that all modules import correctly."""
    logger.info("=" * 70)
    logger.info("Testing Imports")
    logger.info("=" * 70)
    
    try:
        from core.models.face_detector.detector import ONNXDetectorWrapper
        logger.info("✓ ONNXDetectorWrapper imported")
    except Exception as e:
        logger.error(f"✗ Failed to import ONNXDetectorWrapper: {e}")
        return False
    
    try:
        from core.models.face_detector.onnx_parse import (
            decode_predictions,
            apply_nms,
            clip_detections_to_image,
            filter_by_min_size,
            format_detections_for_tracker,
        )
        logger.info("✓ All onnx_parse functions imported")
    except Exception as e:
        logger.error(f"✗ Failed to import onnx_parse functions: {e}")
        return False
    
    return True


def test_detector_init():
    """Test detector initialization."""
    logger.info("\n" + "=" * 70)
    logger.info("Testing Detector Initialization")
    logger.info("=" * 70)
    
    try:
        from core.models.face_detector.session_utils import init_face_detector_session
        from core.models.face_detector.detector import ONNXDetectorWrapper
        from config.models import FACE_DETECTOR_CONFIG, FACE_DETECTOR_MODEL_PATH
        
        # Initialize detector session
        session = init_face_detector_session(
            model_path=str(FACE_DETECTOR_MODEL_PATH),
            input_size=FACE_DETECTOR_CONFIG["input_size"],
            conf_threshold=FACE_DETECTOR_CONFIG["score_threshold"],
            nms_threshold=FACE_DETECTOR_CONFIG["nms_threshold"],
            top_k=FACE_DETECTOR_CONFIG["top_k"],
        )
        logger.info("✓ Detector session initialized")
        
        # Create wrapper if using ONNX Runtime (not OpenCV wrapper)
        import onnxruntime as ort
        if isinstance(session, ort.InferenceSession):
            wrapper = ONNXDetectorWrapper(session, input_size=FACE_DETECTOR_CONFIG["input_size"])
            logger.info("✓ ONNXDetectorWrapper created (ONNX Runtime mode)")
        else:
            wrapper = session
            logger.info("✓ OpenCV FaceDetectorYN created")
        
        return True, session, wrapper
    except Exception as e:
        logger.error(f"✗ Detector initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False, None, None


def test_inference(session, wrapper):
    """Test inference on dummy image."""
    logger.info("\n" + "=" * 70)
    logger.info("Testing Inference Pipeline")
    logger.info("=" * 70)
    
    try:
        import numpy as np
        
        # Test 1: Black image (no faces)
        logger.info("\nTest 1: Black Image (no faces)")
        black_image = np.zeros((480, 640, 3), dtype=np.uint8)
        
        detections = wrapper.detect(black_image)
        logger.info(f"  Result: {type(detections)} with {len(detections)} detections")
        
        if detections is not None and (isinstance(detections, tuple) or isinstance(detections, list)):
            if isinstance(detections, tuple):
                logger.info(f"  Returned tuple: ({type(detections[0])}, {type(detections[1])})")
                if isinstance(detections[1], np.ndarray):
                    logger.info(f"  Detection array shape: {detections[1].shape}")
                    if len(detections[1]) == 0:
                        logger.info("  ✓ Correctly returns empty detection array for black image")
                    else:
                        logger.warning(f"  ⚠ Got {len(detections[1])} detections in black image")
            else:
                logger.info(f"  Returned list: {len(detections)} items")
        else:
            logger.error(f"  ✗ Invalid return type: {type(detections)}")
            return False
        
        # Test 2: Random image
        logger.info("\nTest 2: Random Image")
        random_image = np.random.randint(50, 200, (480, 640, 3), dtype=np.uint8)
        
        detections = wrapper.detect(random_image)
        logger.info(f"  Result: Got {len(detections)} detections (or {len(detections[1]) if isinstance(detections, tuple) else len(detections)} if tuple)")
        logger.info("  ✓ Inference completed without error")
        
        # Test 3: Different image size
        logger.info("\nTest 3: Different Image Size (1080x1920)")
        large_image = np.random.randint(50, 200, (1080, 1920, 3), dtype=np.uint8)
        
        detections = wrapper.detect(large_image)
        logger.info(f"  Result: Inference completed successfully")
        logger.info("  ✓ Handles different image sizes")
        
        return True
        
    except Exception as e:
        logger.error(f"✗ Inference failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    logger.info("\n" + "=" * 70)
    logger.info("PHASE 2: Detector Output Parsing Validation")
    logger.info("=" * 70)
    
    # Test 1: Imports
    if not test_imports():
        return False
    
    # Test 2: Initialization
    result = test_detector_init()
    if not result[0]:
        return False
    
    session, wrapper = result[1], result[2]
    
    # Test 3: Inference
    if not test_inference(session, wrapper):
        return False
    
    logger.info("\n" + "=" * 70)
    logger.info("✓ PHASE 2 VALIDATION COMPLETE - ALL TESTS PASSED")
    logger.info("=" * 70)
    logger.info("\nNext Steps:")
    logger.info("  1. Integration testing with downstream tracker")
    logger.info("  2. Test with real face images")
    logger.info("  3. Verify landmark accuracy")
    logger.info("=" * 70)
    
    return True


if __name__ == "__main__":
    os.chdir("/home/niharsh/suri/server")
    success = main()
    sys.exit(0 if success else 1)
