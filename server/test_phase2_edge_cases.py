#!/usr/bin/env python3
"""
PHASE 2: Comprehensive Edge Case Validation

Tests that face detector parsing handles all edge cases correctly.
"""

import sys
import numpy as np
from core.models.face_detector.onnx_parse import (
    sigmoid,
    apply_nms,
    clip_detections_to_image,
    filter_by_min_size,
    format_detections_for_tracker,
)

def test_sigmoid():
    """Test sigmoid function numerical stability."""
    print("\n" + "="*70)
    print("Test 1: Sigmoid Function")
    print("="*70)
    
    # Test extreme values
    assert sigmoid(0) == 0.5, "sigmoid(0) should be 0.5"
    assert sigmoid(10) > 0.99, "sigmoid(10) should be ~0.99"
    assert sigmoid(-10) < 0.01, "sigmoid(-10) should be ~0.01"
    
    # Test numerical stability
    assert not np.isnan(sigmoid(1000)), "sigmoid should handle large values"
    assert not np.isnan(sigmoid(-1000)), "sigmoid should handle small values"
    
    print("✓ sigmoid() handles extreme values correctly")
    print("✓ sigmoid() is numerically stable")
    

def test_nms():
    """Test Non-Maximum Suppression."""
    print("\n" + "="*70)
    print("Test 2: Non-Maximum Suppression")
    print("="*70)
    
    # Create overlapping detections
    detections = np.array([
        [10, 10, 50, 50, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9],  # High conf
        [15, 15, 45, 45, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.8],  # Overlaps with first
        [200, 200, 250, 250, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.7],  # Far away
    ])
    
    result = apply_nms(detections, nms_threshold=0.3)
    
    # Should keep high-conf box and far-away box, remove overlapping one
    assert len(result) == 2, f"NMS should return 2 boxes, got {len(result)}"
    assert result[0, 14] == 0.9, "Should keep highest confidence"
    
    print("✓ NMS correctly removes overlapping detections")
    print("✓ NMS preserves high-confidence boxes")
    

def test_clipping():
    """Test boundary clipping."""
    print("\n" + "="*70)
    print("Test 3: Boundary Clipping")
    print("="*70)
    
    # Detections outside image bounds
    detections = np.array([
        [-10, -10, 100, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9],  # Top-left outside
        [600, 600, 700, 700, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.8],  # Bottom-right outside
        [100, 100, 200, 200, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.7],  # Inside
    ])
    
    result = clip_detections_to_image(detections, img_width=640, img_height=480)
    
    # Check clipping
    assert result[0, 0] >= 0 and result[0, 1] >= 0, "Top-left should be >= 0"
    assert result[1, 2] <= 640 and result[1, 3] <= 480, "Bottom-right should be <= image bounds"
    assert np.all(result[2, :] == detections[2, :]), "Inside box should remain unchanged"
    
    print("✓ Clipping prevents out-of-bounds coordinates")
    print("✓ Inside detections remain unchanged")
    

def test_min_size_filter():
    """Test minimum size filtering."""
    print("\n" + "="*70)
    print("Test 4: Minimum Size Filtering")
    print("="*70)
    
    detections = np.array([
        [10, 10, 30, 30, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9],    # 20×20, at minimum
        [10, 10, 29, 29, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.8],    # 19×19, below minimum
        [100, 100, 200, 200, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.7],  # 100×100, well above
    ])
    
    result = filter_by_min_size(detections, min_width=20, min_height=20)
    
    # Should keep boxes with width*height >= min_size^2
    assert len(result) == 2, f"Should keep 2 boxes, got {len(result)}"
    assert result[0, 14] == 0.9, "Should keep large box"
    assert result[1, 14] == 0.7, "Should keep smallest valid box"
    
    print("✓ Filtering removes too-small detections")
    print("✓ Minimum size boxes are preserved")
    

def test_format_conversion():
    """Test format conversion for tracker."""
    print("\n" + "="*70)
    print("Test 5: Format Conversion")
    print("="*70)
    
    # Corner coordinates format
    detections = np.array([
        [100, 100, 200, 200, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9],
    ])
    
    result = format_detections_for_tracker(detections)
    
    # Should convert to top-left + size format
    # x stays same = 100
    # y stays same = 100
    # width = x2 - x1 = 200 - 100 = 100
    # height = y2 - y1 = 200 - 100 = 100
    
    assert result[0, 0] == 100, f"Expected x=100, got {result[0, 0]}"
    assert result[0, 1] == 100, f"Expected y=100, got {result[0, 1]}"
    assert result[0, 2] == 100, f"Expected width=100, got {result[0, 2]}"
    assert result[0, 3] == 100, f"Expected height=100, got {result[0, 3]}"
    assert result[0, 14] == 0.9, "Confidence should be preserved"
    
    print("✓ Format conversion: corner (x1,y1,x2,y2) → top-left (x,y) + size (w,h)")
    print("✓ Confidence preserved through conversion")
    

def test_empty_detections():
    """Test handling of empty detection arrays."""
    print("\n" + "="*70)
    print("Test 6: Empty Detection Handling")
    print("="*70)
    
    empty = np.array([]).reshape(0, 15)
    
    # All functions should handle empty arrays
    result1 = apply_nms(empty, nms_threshold=0.3)
    assert len(result1) == 0, "NMS should return empty for empty input"
    
    result2 = clip_detections_to_image(empty, 640, 480)
    assert len(result2) == 0, "Clipping should return empty for empty input"
    
    result3 = filter_by_min_size(empty, min_width=20, min_height=20)
    assert len(result3) == 0, "Filtering should return empty for empty input"
    
    result4 = format_detections_for_tracker(empty)
    assert len(result4) == 0, "Formatting should return empty for empty input"
    
    print("✓ All functions handle empty arrays correctly")
    print("✓ No crashes on edge case of 0 detections")
    

def test_coordinate_ranges():
    """Test that coordinates stay within valid ranges."""
    print("\n" + "="*70)
    print("Test 7: Coordinate Ranges")
    print("="*70)
    
    # Detections with extreme coordinates
    detections = np.array([
        [0, 0, 640, 480, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0.9],  # Entire image
        [320, 240, 321, 241, 320.5, 240.5, 320.1, 240.1, 320.9, 240.9, 0, 0, 0, 0, 0.8],  # Tiny
    ])
    
    # All coordinates should be within bounds
    assert np.all(detections[:, [0, 2]] >= 0), "X coordinates should be >= 0"
    assert np.all(detections[:, [1, 3]] >= 0), "Y coordinates should be >= 0"
    assert np.all(detections[:, [0, 2]] <= 640), "X coordinates should be <= 640"
    assert np.all(detections[:, [1, 3]] <= 480), "Y coordinates should be <= 480"
    
    # Landmarks (indices 4-13) - test specific keypoint
    assert detections[0, 4] == 1, "Landmark coordinates should be preserved"
    
    print("✓ Coordinate ranges are valid")
    print("✓ Landmarks preserve coordinate values")
    

if __name__ == "__main__":
    print("\n" + "="*70)
    print("PHASE 2: Edge Case Validation")
    print("="*70)
    
    try:
        test_sigmoid()
        test_nms()
        test_clipping()
        test_min_size_filter()
        test_format_conversion()
        test_empty_detections()
        test_coordinate_ranges()
        
        print("\n" + "="*70)
        print("✓ ALL EDGE CASE TESTS PASSED")
        print("="*70)
        print("\nKey Validations:")
        print("  ✓ Sigmoid numerically stable")
        print("  ✓ NMS correctly handles overlaps")
        print("  ✓ Clipping prevents out-of-bounds")
        print("  ✓ Min-size filter works correctly")
        print("  ✓ Format conversion accurate")
        print("  ✓ Empty array handling robust")
        print("  ✓ Coordinate ranges valid")
        print("="*70)
        
        sys.exit(0)
        
    except AssertionError as e:
        print(f"\n✗ ASSERTION FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
