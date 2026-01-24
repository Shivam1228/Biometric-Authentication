"""
PHASE 4: Decision Utilities

Utility functions for decision processing.
"""

import logging

logger = logging.getLogger(__name__)


def format_decision_summary(decision) -> str:
    """
    Format decision as human-readable summary.
    
    Args:
        decision: Decision object
    
    Returns:
        Formatted string
    """
    
    summary = f"\n{'='*60}\n"
    summary += f"DECISION: {decision.final_decision}\n"
    summary += f"{'='*60}\n"
    summary += f"Face ID: {decision.face_id}\n"
    summary += f"Confidence: {decision.decision_confidence:.1%}\n"
    summary += f"Time: {decision.computation_time_ms:.1f}ms\n"
    summary += f"\n{'Signal Scores:'}\n"
    summary += f"  Recognition: {decision.recognition_score:.2f}\n"
    summary += f"  Liveness: {decision.liveness_score:.2f}\n"
    
    if decision.depth_score is not None:
        summary += f"  Depth: {decision.depth_score:.2f}\n"
    
    summary += f"\n{'Fusion:'}\n"
    summary += f"  Fused Score: {decision.fused_score:.2f}\n"
    summary += f"  Threshold: {0.70:.2f}\n"  # MIN_ACCEPT_SCORE
    summary += f"  Weights: R={decision.signal_weights.get('recognition', 0):.2f}, "
    summary += f"L={decision.signal_weights.get('liveness', 0):.2f}, "
    summary += f"D={decision.signal_weights.get('depth', 0):.2f}\n"
    
    if decision.rejection_reasons:
        summary += f"\n{'Rejection Reasons:'}\n"
        for reason in decision.rejection_reasons:
            summary += f"  - {reason}\n"
    
    summary += f"\nReason: {decision.decision_reason}\n"
    summary += f"{'='*60}\n"
    
    return summary


def log_decision(decision, level: str = 'info'):
    """
    Log decision with appropriate logging level.
    
    Args:
        decision: Decision object
        level: 'info', 'warning', or 'error'
    """
    
    log_func = getattr(logger, level)
    log_func(f"Decision {decision.final_decision}: {decision.face_id} "
            f"(conf={decision.decision_confidence:.2%})")
    
    if decision.rejection_reasons:
        for reason in decision.rejection_reasons:
            log_func(f"  - {reason}")
