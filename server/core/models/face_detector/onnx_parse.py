"""
Face Detector Output Parsing for ONNX Runtime.

This module handles decoding the raw ONNX Runtime outputs from the face detector
into usable bounding boxes and landmarks.

Model Output Structure:
======================
The face detector is an FCOS-style (Fully Convolutional One-Stage) detector 
that operates on three feature scales: 8x8, 16x16, 32x32 of the 640x640 input.

Outputs (12 tensors total, 4 per scale):
- cls_N:  Classification logits (1, H*W, 1) - single foreground class
- obj_N:  Objectness/confidence (1, H*W, 1) - object presence score
- bbox_N: Bounding box predictions (1, H*W, 4) - [dx, dy, dw, dh] format
- kps_N:  Facial landmarks (1, H*W, 10) - 5 points * 2 coordinates each

For scale_8 (largest receptive field):
  H*W = 80*80 = 6400 anchor points
  Each anchor point predicts: class, objectness, 4-d bbox, 10-d landmarks

Bounding Box Format:
===================
Raw ONNX output bbox format: [dx, dy, dw, dh]
- dx, dy: offsets from anchor point (in stride units)
- dw, dh: width/height residuals or log-space deltas

Conversion to pixel coordinates:
1. Sigmoid the distance outputs: normalized offsets in [-inf, inf] → [0, 1]
2. Multiply by stride: stride * sigmoid(offset) gives pixel delta
3. Denormalize landmarks: landmarks are normalized, multiply by stride + anchor

Output Contract:
================
Returned detection array format: [x1, y1, x2, y2, landmarks_5x2, confidence]
- x1, y1, x2, y2: corner coordinates in original image pixels
- landmarks_5x2: 10 values = 5 facial keypoints (left eye, right eye, nose, 
                 left mouth, right mouth) with x,y pairs
- confidence: confidence score in [0, 1]
"""

import numpy as np
from typing import List, Tuple, Dict
import logging

logger = logging.getLogger(__name__)

# Constants for the FCOS detector
STRIDE_8 = 8
STRIDE_16 = 16
STRIDE_32 = 32

# Output tensor indices (from ONNX model)
SCALE_INDICES = {
    "8": {"cls": 0, "obj": 3, "bbox": 6, "kps": 9},   # 80x80 feature map
    "16": {"cls": 1, "obj": 4, "bbox": 7, "kps": 10},  # 40x40 feature map
    "32": {"cls": 2, "obj": 5, "bbox": 8, "kps": 11},  # 20x20 feature map
}

STRIDES = {"8": STRIDE_8, "16": STRIDE_16, "32": STRIDE_32}


def sigmoid(x: np.ndarray) -> np.ndarray:
    """Numerically stable sigmoid function."""
    return 1.0 / (1.0 + np.exp(-np.clip(x, -500, 500)))


def decode_predictions(
    outputs: List[np.ndarray],
    conf_threshold: float = 0.5,
    input_size: int = 640,
) -> np.ndarray:
    """
    Decode ONNX detector outputs into face detections.
    
    Args:
        outputs: List of 12 output tensors from ONNX model
        conf_threshold: Minimum confidence to keep detection
        input_size: Input image size (default 640x640)
    
    Returns:
        Array of detections with shape (N, 15):
        [x1, y1, x2, y2, landmarks_10, confidence]
        where landmarks_10 = [x0, y0, x1, y1, x2, y2, x3, y3, x4, y4]
    """
    detections = []
    
    # Process each scale (8, 16, 32)
    for scale_name, indices in SCALE_INDICES.items():
        stride = STRIDES[scale_name]
        
        # Extract tensors for this scale
        cls_pred = outputs[indices["cls"]][0]       # (H*W, 1)
        obj_pred = outputs[indices["obj"]][0]       # (H*W, 1)
        bbox_pred = outputs[indices["bbox"]][0]     # (H*W, 4)
        kps_pred = outputs[indices["kps"]][0]       # (H*W, 10)
        
        # Compute confidence = sigmoid(cls_logit + obj_logit)
        # This combines class probability with objectness score
        conf_logits = cls_pred + obj_pred  # (H*W, 1)
        conf_scores = sigmoid(conf_logits).squeeze(-1)  # (H*W,)
        
        # Filter by confidence threshold
        conf_mask = conf_scores >= conf_threshold
        valid_indices = np.where(conf_mask)[0]
        
        if len(valid_indices) == 0:
            continue
        
        # Get valid predictions
        valid_confs = conf_scores[valid_indices]
        valid_bboxes = bbox_pred[valid_indices]  # (N_valid, 4)
        valid_kps = kps_pred[valid_indices]      # (N_valid, 10)
        
        # Calculate anchor points on the feature map
        num_anchors = cls_pred.shape[0]
        feature_size = int(np.sqrt(num_anchors))  # 80, 40, or 20
        
        # Create 2D grid of anchor points
        anchor_y = (valid_indices // feature_size) * stride + stride // 2
        anchor_x = (valid_indices % feature_size) * stride + stride // 2
        
        # Decode bounding boxes
        # Bbox format: [left, top, right, bottom] offsets (distance to edges)
        # The model predicts distances from anchor point to box edges
        left = sigmoid(valid_bboxes[:, 0]) * stride + anchor_x
        top = sigmoid(valid_bboxes[:, 1]) * stride + anchor_y
        right = sigmoid(valid_bboxes[:, 2]) * stride + anchor_x
        bottom = sigmoid(valid_bboxes[:, 3]) * stride + anchor_y
        
        # Convert to corner format: x1, y1, x2, y2
        x1 = left
        y1 = top
        x2 = right
        y2 = bottom
        
        # Decode landmarks
        # Landmarks are relative offsets from anchor point
        kps_decoded = valid_kps.copy()
        for i in range(5):  # 5 landmarks
            kps_decoded[:, i*2] = (sigmoid(valid_kps[:, i*2]) - 0.5) * stride + anchor_x
            kps_decoded[:, i*2 + 1] = (sigmoid(valid_kps[:, i*2 + 1]) - 0.5) * stride + anchor_y
        
        # Assemble detections: [x1, y1, x2, y2, landmarks_10, conf]
        scale_detections = np.column_stack([
            x1, y1, x2, y2,
            kps_decoded,  # 10 landmark values
            valid_confs
        ])
        
        detections.append(scale_detections)
    
    # Concatenate all scales
    if len(detections) == 0:
        return np.empty((0, 15), dtype=np.float32)
    
    all_detections = np.vstack(detections)
    
    # Apply NMS across all scales
    nms_detections = apply_nms(all_detections, nms_threshold=0.4)
    
    return nms_detections


def apply_nms(
    detections: np.ndarray,
    nms_threshold: float = 0.4,
) -> np.ndarray:
    """
    Apply Non-Maximum Suppression to remove overlapping detections.
    
    Args:
        detections: Array of shape (N, 15) with bboxes and confidences
        nms_threshold: IoU threshold for NMS
    
    Returns:
        Filtered detections after NMS
    """
    if len(detections) == 0:
        return detections
    
    # Extract coordinates and confidences
    x1 = detections[:, 0]
    y1 = detections[:, 1]
    x2 = detections[:, 2]
    y2 = detections[:, 3]
    scores = detections[:, -1]
    
    # Calculate areas
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    
    # Sort by confidence in descending order
    order = np.argsort(-scores)
    
    keep = []
    while len(order) > 0:
        i = order[0]
        keep.append(i)
        
        if len(order) == 1:
            break
        
        # Calculate IoU with remaining boxes
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        
        w = np.maximum(0, xx2 - xx1 + 1)
        h = np.maximum(0, yy2 - yy1 + 1)
        
        intersection = w * h
        iou = intersection / (areas[i] + areas[order[1:]] - intersection)
        
        # Keep boxes with IoU below threshold
        order = order[1:][iou <= nms_threshold]
    
    return detections[keep]


def clip_detections_to_image(
    detections: np.ndarray,
    img_width: int,
    img_height: int,
) -> np.ndarray:
    """
    Clip bounding boxes and landmarks to image boundaries.
    
    Args:
        detections: Array of shape (N, 15)
        img_width: Image width in pixels
        img_height: Image height in pixels
    
    Returns:
        Clipped detections
    """
    if len(detections) == 0:
        return detections
    
    clipped = detections.copy()
    
    # Clip bbox coordinates
    clipped[:, 0] = np.clip(clipped[:, 0], 0, img_width - 1)   # x1
    clipped[:, 1] = np.clip(clipped[:, 1], 0, img_height - 1)  # y1
    clipped[:, 2] = np.clip(clipped[:, 2], 0, img_width - 1)   # x2
    clipped[:, 3] = np.clip(clipped[:, 3], 0, img_height - 1)  # y2
    
    # Clip landmark coordinates
    for i in range(5):  # 5 landmarks
        clipped[:, 4 + i*2] = np.clip(clipped[:, 4 + i*2], 0, img_width - 1)
        clipped[:, 4 + i*2 + 1] = np.clip(clipped[:, 4 + i*2 + 1], 0, img_height - 1)
    
    return clipped


def filter_by_min_size(
    detections: np.ndarray,
    min_width: int = 20,
    min_height: int = 20,
) -> np.ndarray:
    """
    Filter out detections that are too small.
    
    Args:
        detections: Array of shape (N, 15)
        min_width: Minimum box width
        min_height: Minimum box height
    
    Returns:
        Filtered detections
    """
    if len(detections) == 0:
        return detections
    
    x1 = detections[:, 0]
    y1 = detections[:, 1]
    x2 = detections[:, 2]
    y2 = detections[:, 3]
    
    widths = x2 - x1
    heights = y2 - y1
    
    valid_mask = (widths >= min_width) & (heights >= min_height)
    
    return detections[valid_mask]


def format_detections_for_tracker(
    detections: np.ndarray,
) -> np.ndarray:
    """
    Format detections into the OpenCV-compatible format expected by the tracker.
    
    Tracker expects: [x, y, w, h, landmarks_5x2, conf]
    (This is the OpenCV FaceDetectorYN format)
    
    Args:
        detections: Array of shape (N, 15) with [x1, y1, x2, y2, kps_10, conf]
    
    Returns:
        Array in tracker format with shape (N, 15)
    """
    if len(detections) == 0:
        return detections
    
    formatted = np.zeros_like(detections)
    
    # Convert corner coordinates to center + size
    x1 = detections[:, 0]
    y1 = detections[:, 1]
    x2 = detections[:, 2]
    y2 = detections[:, 3]
    
    formatted[:, 0] = x1  # x (top-left)
    formatted[:, 1] = y1  # y (top-left)
    formatted[:, 2] = x2 - x1  # width
    formatted[:, 3] = y2 - y1  # height
    
    # Landmarks (unchanged)
    formatted[:, 4:14] = detections[:, 4:14]
    
    # Confidence (unchanged)
    formatted[:, 14] = detections[:, 14]
    
    return formatted
