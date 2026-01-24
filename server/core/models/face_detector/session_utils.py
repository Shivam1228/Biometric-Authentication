import os
import cv2 as cv
import logging as log
import numpy as np
import onnxruntime as ort

logger = log.getLogger(__name__)


def init_face_detector_session(
    model_path: str,
    input_size: tuple,
    conf_threshold: float,
    nms_threshold: float,
    top_k: int,
):
    """Initialize face detector session with OpenCV fallback to ONNX Runtime."""
    if not model_path:
        raise ValueError("Model path is required for FaceDetector")

    if not os.path.isfile(model_path):
        raise FileNotFoundError(f"Face detector model file not found: {model_path}")

    # Try OpenCV first (preferred for speed)
    try:
        detector = cv.FaceDetectorYN.create(
            model_path,
            "",
            input_size,
            conf_threshold,
            nms_threshold,
            top_k,
        )

        if detector is None:
            raise RuntimeError("Failed to create FaceDetectorYN instance")
        logger.info("Face detector initialized with OpenCV DNN")
        return detector
    except Exception as e:
        # OpenCV failed (likely due to quantized model), fall back to ONNX Runtime
        logger.warning(f"OpenCV DNN failed ({str(e)[:100]}...), using ONNX Runtime fallback")
        try:
            session = ort.InferenceSession(model_path, providers=['CPUExecutionProvider'])
            logger.info("Face detector initialized with ONNX Runtime")
            return session
        except Exception as ort_error:
            logger.error(f"ONNX Runtime fallback also failed: {ort_error}")
            raise RuntimeError(f"Failed to load face detector with both OpenCV and ONNX Runtime: {e}")

