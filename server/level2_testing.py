#!/usr/bin/env python3
"""
LEVEL 2 TESTING - Real-World Behavior Validation

Tests the biometric system against realistic scenarios:
1. Live genuine users
2. Photo spoof attacks
3. Video replay attacks
4. Low-quality inputs
5. No face present

This harness generates synthetic test data matching each scenario's characteristics
and validates system behavior, decisions, and explanations.

IMPORTANT: This uses synthetic data because real-time camera access is not available.
The data is generated to match real-world characteristics (depth profiles, texture, etc.)
"""

import sys
import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import numpy as np

os.chdir("/home/niharsh/suri/server")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


# =====================================================
# TEST DATA GENERATORS
# =====================================================

class TestDataGenerator:
    """Generate synthetic test data matching real-world scenarios"""
    
    @staticmethod
    def generate_genuine_face_depth(seed=42):
        """
        Genuine live face depth characteristics:
        - Non-flat surface (variance high)
        - Smooth gradients (natural face shape)
        - Realistic depth range (face is 3D)
        """
        np.random.seed(seed)
        
        # Base depth map (forehead to chin gradient)
        h, w = 256, 256
        depth = np.zeros((h, w), dtype=np.float32)
        
        # Face shape: higher forehead, lower chin (natural)
        for i in range(h):
            depth[i, :] = 0.5 + 0.3 * np.cos(np.pi * i / h)
        
        # Add natural texture variations (skin texture)
        texture = np.random.normal(0, 0.05, (h, w))
        depth = depth + texture
        
        # Eye sockets (deeper)
        depth[70:110, 80:130] -= 0.15
        depth[70:110, 150:200] -= 0.15
        
        # Nose (prominent)
        depth[100:150, 110:170] += 0.10
        
        # Clamp to [0, 1]
        depth = np.clip(depth, 0, 1)
        
        return depth
    
    @staticmethod
    def generate_printed_photo_depth(seed=42):
        """
        Printed photo characteristics:
        - Completely flat (variance near zero)
        - All same depth value
        - No texture variation
        """
        np.random.seed(seed)
        h, w = 256, 256
        
        # Paper is flat - uniform depth
        depth = np.ones((h, w), dtype=np.float32) * 0.5
        
        # Minimal variation (paper texture only, <0.01)
        depth += np.random.normal(0, 0.005, (h, w))
        
        depth = np.clip(depth, 0, 1)
        return depth
    
    @staticmethod
    def generate_video_replay_depth(seed=42):
        """
        Video replay attack characteristics:
        - Appears to have depth but it's 2D video on screen
        - Phone screen surface is flat
        - No natural texture
        """
        np.random.seed(seed)
        h, w = 256, 256
        
        # Mostly flat (screen surface) but with some video content
        depth = np.ones((h, w), dtype=np.float32) * 0.5
        
        # Add slight variations from video playback (not real depth)
        variations = np.random.uniform(0.45, 0.55, (h, w))
        depth = depth + (variations - 0.5) * 0.05
        
        depth = np.clip(depth, 0, 1)
        return depth
    
    @staticmethod
    def generate_low_quality_depth(seed=42):
        """
        Low-quality input characteristics:
        - Noisy, partial face
        - Some depth information but uncertain
        """
        np.random.seed(seed)
        h, w = 256, 256
        
        # Start with genuine depth
        depth = TestDataGenerator.generate_genuine_face_depth(seed)
        
        # Add significant noise
        noise = np.random.normal(0, 0.15, (h, w))
        depth = depth + noise
        
        # Mask partial face (simulate out-of-frame)
        depth[:, 180:] = 0.5  # Right side missing
        
        depth = np.clip(depth, 0, 1)
        return depth


class Level2TestRunner:
    """Execute Level 2 test cases"""
    
    def __init__(self):
        self.results = []
        self.start_time = datetime.now()
        
        # Import system modules
        try:
            from core.depth import DepthFeatureExtractor
            from core.depth.config import DEPTH_FEATURE_CONFIG
            from core.decision import DecisionFusionEngine
            
            self.depth_extractor = DepthFeatureExtractor(DEPTH_FEATURE_CONFIG)
            self.decision_engine = DecisionFusionEngine()
            logger.info("✓ System modules loaded for Level 2 testing")
        except Exception as e:
            logger.error(f"Failed to import system modules: {e}")
            raise
    
    def run_test_case(
        self,
        test_name: str,
        recognition_score: float,
        liveness_score: float,
        depth_map: np.ndarray,
        expected_decision: str
    ) -> Dict:
        """Run a single test case and collect results"""
        
        logger.info(f"\n{'='*80}")
        logger.info(f"TEST CASE: {test_name}")
        logger.info(f"{'='*80}")
        
        # Extract depth features
        try:
            depth_features = self.depth_extractor.extract(depth_map, test_name)
            depth_score = depth_features.to_score()
            
            logger.info(f"Depth Features Extracted:")
            logger.info(f"  - Variance: {depth_features.depth_variance:.4f}")
            logger.info(f"  - Flatness: {depth_features.is_flat}")
            logger.info(f"  - Depth Score: {depth_score:.4f}")
        except Exception as e:
            logger.error(f"Failed to extract depth features: {e}")
            depth_score = None
            depth_features = None
        
        # Make decision
        try:
            decision = self.decision_engine.make_decision(
                recognition_score=recognition_score,
                liveness_score=liveness_score,
                depth_score=depth_score,
                face_id=test_name
            )
            
            logger.info(f"Decision Result:")
            logger.info(f"  - Fused Score: {decision.fused_score:.4f}")
            logger.info(f"  - Final Decision: {decision.final_decision}")
            logger.info(f"  - Confidence: {decision.decision_confidence:.1%}")
            if decision.rejection_reasons:
                logger.info(f"  - Rejection Reasons: {decision.rejection_reasons}")
        except Exception as e:
            logger.error(f"Failed to make decision: {e}")
            decision = None
        
        # Validate
        passed = self._validate_result(test_name, decision, expected_decision)
        
        # Log structured result
        result = {
            "test_case": test_name,
            "timestamp": datetime.now().isoformat(),
            "input_scores": {
                "recognition": recognition_score,
                "liveness": liveness_score,
                "depth": depth_score,
            },
            "depth_features": {
                "variance": depth_features.depth_variance if depth_features else None,
                "is_flat": depth_features.is_flat if depth_features else None,
            } if depth_features else None,
            "decision": {
                "final_decision": decision.final_decision if decision else None,
                "fused_score": decision.fused_score if decision else None,
                "confidence": float(decision.decision_confidence) if decision else None,
                "rejection_reasons": decision.rejection_reasons if decision else None,
            } if decision else None,
            "expected_decision": expected_decision,
            "status": "PASS" if passed else "FAIL",
        }
        
        self.results.append(result)
        
        logger.info(f"\nResult: {'✓ PASS' if passed else '✗ FAIL'}")
        
        return result
    
    def _validate_result(self, test_name: str, decision, expected: str) -> bool:
        """Validate that decision matches expectations"""
        
        if decision is None:
            logger.warning("Decision is None - cannot validate")
            return False
        
        actual = decision.final_decision
        
        # Exact match required
        passed = actual == expected
        
        if not passed:
            logger.warning(
                f"Decision mismatch: expected {expected}, got {actual}"
            )
        
        return passed
    
    def run_all_tests(self):
        """Execute all Level 2 test cases"""
        
        logger.info("\n" + "="*80)
        logger.info("LEVEL 2 TESTING - REAL-WORLD BEHAVIOR VALIDATION")
        logger.info("="*80)
        
        # TEST CASE 1: Live Genuine User
        logger.info("\n[TEST 1] LIVE GENUINE USER")
        logger.info("-" * 80)
        depth_genuine = TestDataGenerator.generate_genuine_face_depth()
        self.run_test_case(
            test_name="LIVE_GENUINE",
            recognition_score=0.92,  # High: recognized face
            liveness_score=0.88,     # High: alive (eyes, mouth, texture)
            depth_map=depth_genuine,
            expected_decision="ACCEPT"
        )
        
        # TEST CASE 2: Printed Photo Attack
        logger.info("\n[TEST 2] PRINTED PHOTO ATTACK")
        logger.info("-" * 80)
        depth_photo = TestDataGenerator.generate_printed_photo_depth()
        self.run_test_case(
            test_name="PRINTED_PHOTO",
            recognition_score=0.85,  # Medium: face recognized but flat
            liveness_score=0.35,     # Low: no liveness indicators
            depth_map=depth_photo,
            expected_decision="REJECT"
        )
        
        # TEST CASE 3: Video Replay Attack
        logger.info("\n[TEST 3] VIDEO REPLAY ATTACK")
        logger.info("-" * 80)
        depth_replay = TestDataGenerator.generate_video_replay_depth()
        self.run_test_case(
            test_name="VIDEO_REPLAY",
            recognition_score=0.88,  # High: video shows recognized face
            liveness_score=0.42,     # Low: video can't fake all liveness cues
            depth_map=depth_replay,
            expected_decision="REJECT"
        )
        
        # TEST CASE 4: Low-Quality Input
        logger.info("\n[TEST 4] LOW-QUALITY INPUT")
        logger.info("-" * 80)
        depth_low_quality = TestDataGenerator.generate_low_quality_depth()
        self.run_test_case(
            test_name="LOW_QUALITY",
            recognition_score=0.72,  # Medium-low: partial/noisy
            liveness_score=0.65,     # Medium: some indicators visible
            depth_map=depth_low_quality,
            expected_decision="REJECT"  # Should reject due to low recognition or liveness
        )
        
        # TEST CASE 5: No Face Present
        logger.info("\n[TEST 5] NO FACE PRESENT")
        logger.info("-" * 80)
        depth_no_face = np.ones((256, 256), dtype=np.float32) * 0.5
        self.run_test_case(
            test_name="NO_FACE",
            recognition_score=0.15,  # Very low: no face to recognize
            liveness_score=0.10,     # Very low: no liveness cues
            depth_map=depth_no_face,
            expected_decision="REJECT"
        )
    
    def print_summary(self):
        """Print test execution summary"""
        
        duration = (datetime.now() - self.start_time).total_seconds()
        passed = sum(1 for r in self.results if r["status"] == "PASS")
        total = len(self.results)
        
        print("\n")
        print("╔" + "═" * 78 + "╗")
        print("║" + " " * 15 + "LEVEL 2 TESTING - REAL-WORLD BEHAVIOR VALIDATION" + " " * 15 + "║")
        print("╠" + "═" * 78 + "╣")
        
        for result in self.results:
            status = "✓" if result["status"] == "PASS" else "✗"
            print(f"║ {status} {result['test_case']:<40} {result['status']:<10} Expected: {result['expected_decision']:<10} ║")
            if result["decision"]:
                print(f"║   → Decision: {result['decision']['final_decision']:<10} Confidence: {result['decision']['confidence']:.1%}    ║")
        
        print("╠" + "═" * 78 + "╣")
        print(f"║ SUMMARY: {passed}/{total} tests passed | Duration: {duration:.1f}s" + " " * (43 - len(f"{passed}/{total}") - len(f"{duration:.1f}s")) + "║")
        
        if passed == total:
            print("║" + " " * 15 + "✓ LEVEL 2 TESTING PASSED - SYSTEM BEHAVIOR VALIDATED" + " " * 10 + "║")
        else:
            print("║" + " " * 15 + "✗ LEVEL 2 TESTING FAILED - ISSUES DETECTED" + " " * 17 + "║")
        
        print("╚" + "═" * 78 + "╝\n")
    
    def save_results(self, output_path: str = "/home/niharsh/suri/server/test_reports/level2_test_results.json"):
        """Save results as JSON"""
        
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        summary = {
            "timestamp": self.start_time.isoformat(),
            "duration_seconds": (datetime.now() - self.start_time).total_seconds(),
            "total_tests": len(self.results),
            "passed_tests": sum(1 for r in self.results if r["status"] == "PASS"),
            "test_results": self.results,
        }
        
        with open(output_path, 'w') as f:
            json.dump(summary, f, indent=2)
        
        logger.info(f"Results saved to {output_path}")
        
        return summary


# =====================================================
# MAIN EXECUTION
# =====================================================

def main():
    """Execute Level 2 testing suite"""
    
    try:
        runner = Level2TestRunner()
        runner.run_all_tests()
        runner.print_summary()
        
        # Save results
        results = runner.save_results()
        
        # Return exit code
        if results["passed_tests"] == results["total_tests"]:
            logger.info("✓ LEVEL 2 TESTING COMPLETE - ALL TESTS PASSED")
            return 0
        else:
            logger.error(f"✗ LEVEL 2 TESTING FAILED - {results['total_tests'] - results['passed_tests']} tests failed")
            return 1
    
    except Exception as e:
        logger.error(f"Test execution failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
