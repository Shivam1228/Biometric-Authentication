import numpy as np
import logging as log
import cv2
from typing import List, Union
import onnxruntime as ort
from .session_utils import init_face_detector_session
from .postprocess import process_detection
from .onnx_parse import (
    decode_predictions,
    clip_detections_to_image,
    filter_by_min_size,
    format_detections_for_tracker,
)

logger = log.getLogger(__name__)


class ONNXDetectorWrapper:
    """
    Wrapper around ONNX Runtime detector to provide OpenCV-like interface.
    
    Handles inference and output parsing for the FCOS-style face detector model.
    Converts raw ONNX outputs to standard face detection format.
    """
    
    def __init__(self, session: ort.InferenceSession, input_size: tuple):
        self.session = session
        self.input_size = input_size
        self.conf_threshold = 0.5
        self.nms_threshold = 0.3
        self.top_k = 5000
        
    def setInputSize(self, size):
        """Set input size for inference."""
        self.input_size = size
        
    def setScoreThreshold(self, threshold):
        """Set confidence threshold."""
        self.conf_threshold = threshold
        
    def setNMSThreshold(self, threshold):
        """Set NMS threshold."""
        self.nms_threshold = threshold
        
    def setTopK(self, top_k):
        """Set top-k value."""
        self.top_k = top_k
        
    def detect(self, image: np.ndarray):
        """
        Run face detection on image and return detections.
        
        Args:
            image: Input image in BGR format (H, W, 3)
        
        Returns:
            tuple: (empty_array, detections_array) for OpenCV compatibility
                   detections_array shape: (N, 15) = [x, y, w, h, landmarks_10, conf]
                   - x, y: top-left corner in original image pixels
                   - w, h: width and height in pixels
                   - landmarks_10: 5 points * 2 coords = [x0,y0,x1,y1,x2,y2,x3,y3,x4,y4]
                   - conf: confidence score in [0, 1]
        """
        if image is None or image.size == 0:
            logger.warning("Invalid image provided to ONNX detector")
            return (np.array([]), np.array([]))
        
        orig_height, orig_width = image.shape[:2]
        
        # Step 1: Preprocess image
        # ========================
        # Resize to model input size (640x640)
        model_input_h, model_input_w = self.input_size
        blob = cv2.resize(image, (model_input_w, model_input_h))
        
        # Normalize to [0, 1]
        blob = blob.astype(np.float32) / 255.0
        
        # Convert HWC to CHW format
        blob = np.transpose(blob, (2, 0, 1))
        
        # Add batch dimension
        blob = np.expand_dims(blob, 0)  # Shape: (1, 3, 640, 640)
        
        # Step 2: Run inference
        # ====================
        try:
            input_name = self.session.get_inputs()[0].name
            outputs = self.session.run(None, {input_name: blob})
        except Exception as e:
            logger.error(f"ONNX inference failed: {e}")
            return (np.array([]), np.array([]))
        
        # Step 3: Parse ONNX outputs
        # ==========================
        # outputs is a list of 12 tensors (4 outputs per scale: cls, obj, bbox, kps)
        # decode_predictions handles the FCOS decoding, confidence filtering, and NMS
        detections = decode_predictions(
            outputs,
            conf_threshold=self.conf_threshold,
            input_size=model_input_w,
        )
        
        if len(detections) == 0:
            logger.debug(f"No faces detected (conf_threshold={self.conf_threshold})")
            return (np.array([]), np.array([]))
        
        # Step 4: Scale detections from model space back to original image space
        # =====================================================================
        scale_x = orig_width / model_input_w
        scale_y = orig_height / model_input_h
        
        detections[:, 0] *= scale_x  # x1
        detections[:, 1] *= scale_y  # y1
        detections[:, 2] *= scale_x  # x2
        detections[:, 3] *= scale_y  # y2
        
        # Scale landmarks
        for i in range(5):
            detections[:, 4 + i*2] *= scale_x  # landmark x
            detections[:, 4 + i*2 + 1] *= scale_y  # landmark y
        
        # Step 5: Clip detections to image boundaries
        # ==========================================
        detections = clip_detections_to_image(
            detections,
            img_width=orig_width,
            img_height=orig_height,
        )
        
        # Step 6: Filter out too-small detections
        # ======================================
        detections = filter_by_min_size(
            detections,
            min_width=20,
            min_height=20,
        )
        
        if len(detections) == 0:
            logger.debug("All detections filtered out (too small)")
            return (np.array([]), np.array([]))
        
        # Step 7: Convert to tracker format [x, y, w, h, kps_10, conf]
        # ============================================================
        detections_formatted = format_detections_for_tracker(detections)
        
        # Step 8: Log detection statistics
        # ===============================
        if len(detections_formatted) > 0:
            conf_scores = detections_formatted[:, -1]
            logger.debug(
                f"Detected {len(detections_formatted)} faces "
                f"(conf range: {conf_scores.min():.3f}-{conf_scores.max():.3f})"
            )
        
        # Return in OpenCV format: (confidence_matrix, detections_array)
        # The detector expects tuple format for compatibility
        return (np.array([]), detections_formatted)


class FaceDetector:
    def __init__(
        self,
        model_path: str,
        input_size: tuple,
        conf_threshold: float,
        nms_threshold: float,
        top_k: int,
        min_face_size: int,
        edge_margin: int = 0,
    ):
        self.detector = None
        self.set_score_threshold(conf_threshold)
        self.set_nms_threshold(nms_threshold)
        self.set_top_k(top_k)
        self.set_min_face_size(min_face_size)
        self.set_edge_margin(edge_margin)

        self.detector = init_face_detector_session(
            model_path,
            input_size,
            conf_threshold,
            nms_threshold,
            top_k,
        )

    def detect_faces(
        self, image: np.ndarray, enable_liveness: bool = False
    ) -> List[dict]:
        if not self.detector or image is None or image.size == 0:
            logger.warning("Invalid image provided to face detector")
            return []

        orig_height, orig_width = image.shape[:2]

        self.detector.setInputSize((orig_width, orig_height))
        result = self.detector.detect(image)
        
        # Handle both tuple and direct array returns
        faces = result[1] if isinstance(result, tuple) else result

        if faces is None or len(faces) == 0:
            return []

        margin = self.edge_margin if enable_liveness else 0
        min_size = self.min_face_size if enable_liveness else 0

        detections = []
        for face in faces:
            landmarks_5 = face[4:14].reshape(5, 2)
            detection = process_detection(
                face,
                min_size,
                landmarks_5,
                orig_width,
                orig_height,
                margin,
            )
            if detection is not None:
                detections.append(detection)

        return detections

    def set_score_threshold(self, threshold):
        self.conf_threshold = threshold
        if self.detector:
            self.detector.setScoreThreshold(threshold)

    def set_nms_threshold(self, threshold):
        self.nms_threshold = threshold
        if self.detector:
            self.detector.setNMSThreshold(threshold)

    def set_top_k(self, top_k):
        self.top_k = top_k
        if self.detector:
            self.detector.setTopK(top_k)

    def set_confidence_threshold(self, threshold):
        self.set_score_threshold(threshold)

    def set_min_face_size(self, min_size: int):
        self.min_face_size = min_size

    def set_edge_margin(self, margin: int):
        self.edge_margin = margin
