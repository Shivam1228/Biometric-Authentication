"""
PHASE 5: Demo Mode Routes
Live camera enrollment and authentication demo

Completely separate from existing attendance/recognition routes.
Uses core pipeline as-is, no modifications.
"""

import logging
from urllib import response
import uuid
import time
import json
from typing import Optional, Dict, List
from pathlib import Path
from datetime import datetime, timedelta

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core.lifespan import (
    face_detector,
    liveness_detector,
    face_recognizer,
)
from core.depth import ENABLE_DEPTH_ESTIMATION
from core.depth.midas_model import get_midas_model
from core.decision import ENABLE_DECISION_ENGINE
from core.decision.fusion_engine import DecisionFusionEngine
from core.explainability import ENABLE_EXPLAINABILITY
from utils.image_utils import decode_base64_image
from database.face import FaceDatabaseManager

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/demo", tags=["demo"])

# Pydantic model for frame requests
class FrameRequest(BaseModel):
    image_base64: str

# SQLite Database Manager (SOURCE OF TRUTH)
DB_PATH = Path(__file__).parent.parent / "data" / "face_database.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
db_manager = FaceDatabaseManager(str(DB_PATH))

logger.info(f"🗄️  Initialized FaceDatabaseManager at {DB_PATH}")

# Session storage (cleared on server restart)
ENROLLMENT_SESSIONS: Dict[str, Dict] = {}
AUTH_SESSIONS: Dict[str, Dict] = {}

# Initialize optional modules
try:
    depth_estimator = get_midas_model() if ENABLE_DEPTH_ESTIMATION else None
except Exception as e:
    logger.warning(f"Depth model failed to initialize: {e}")
    depth_estimator = None

try:
    decision_engine = DecisionFusionEngine() if ENABLE_DECISION_ENGINE else None
except Exception as e:
    logger.warning(f"Decision engine failed to initialize: {e}")
    decision_engine = None


# ============================================================================
# DATABASE HELPERS - SQLITE ONLY
# ============================================================================

def add_demo_person(person_id: str, embedding: np.ndarray) -> bool:
    """Persist person to SQLite database"""
    try:
        success = db_manager.add_person(person_id, embedding)
        if success:
            logger.info(f"✓ Persisting embedding to SQLite for user={person_id}, dim={len(embedding)}")
            return True
        else:
            logger.error(f"✗ Failed to insert into SQLite for user={person_id}")
            return False
    except Exception as e:
        logger.error(f"✗ SQLite insert failed for user={person_id}: {e}")
        return False


def get_demo_person(person_id: str) -> Optional[np.ndarray]:
    """Get person embedding from SQLite database"""
    try:
        embedding = db_manager.get_person(person_id)
        if embedding is not None:
            logger.debug(f"✓ Loaded embedding from SQLite for user={person_id}, dim={len(embedding)}")
            return embedding
        else:
            logger.debug(f"- User {person_id} not found in SQLite")
            return None
    except Exception as e:
        logger.error(f"✗ Failed to query SQLite for user={person_id}: {e}")
        return None


def delete_demo_person(person_id: str) -> bool:
    """Delete person from SQLite database"""
    try:
        success = db_manager.remove_person(person_id)
        if success:
            logger.info(f"✓ Deleted user={person_id} from SQLite")
            return True
        else:
            logger.debug(f"- User {person_id} not found in SQLite")
            return False
    except Exception as e:
        logger.error(f"✗ Failed to delete user={person_id} from SQLite: {e}")
        return False


def get_all_enrolled_users() -> List[str]:
    """Get list of all enrolled users from SQLite"""
    try:
        persons = db_manager.list_persons()
        logger.info(f"✓ Loaded {len(persons)} persons from SQLite")
        return persons
    except Exception as e:
        logger.error(f"✗ Failed to list persons from SQLite: {e}")
        return []


# ============================================================================
# ENROLLMENT ENDPOINTS
# ============================================================================

@router.post("/enrollment/start")
async def enrollment_start(user_id: str = "demo_user"):
    """
    Start enrollment session
    
    SAFETY: Cleans up any existing enrollment sessions for this user before creating new one.
    
    Returns:
        session_id: Unique session identifier
        state: Current state (DETECTING)
        target_frames: Number of frames to collect
    """
    try:
        # === SESSION SAFETY: Clean up existing sessions for this user ===
        sessions_to_delete = [
            sid for sid, sess in ENROLLMENT_SESSIONS.items()
            if sess["user_id"] == user_id
        ]
        
        for sid in sessions_to_delete:
            del ENROLLMENT_SESSIONS[sid]
            logger.info(f"Cleaned up existing enrollment session: {sid} for {user_id}")
        
        # === CREATE NEW SESSION ===
        session_id = str(uuid.uuid4())
        
        # Check if person already enrolled (use 'is not None' to handle numpy arrays)
        existing = get_demo_person(user_id)
        if existing is not None:
            logger.info(f"Person {user_id} already enrolled, starting re-enrollment")
        
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "embeddings": [],
            "target_frames": 5,
            "collected_frames": 0,
            "state": "DETECTING",
            "error": None,
            "start_time": time.time(),
            "last_frame_time": time.time(),
        }
        
        ENROLLMENT_SESSIONS[session_id] = session
        
        logger.info(f"Enrollment session started: {session_id} for {user_id}")
        
        return {
            "success": True,
            "session_id": session_id,
            "user_id": user_id,
            "state": "DETECTING",
            "target_frames": 5,
        }
    
    except Exception as e:
        logger.error(f"Enrollment start failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/enrollment/frame")
async def enrollment_frame(session_id: str, request: FrameRequest):
    """
    Process single frame during enrollment (EMBEDDING-FIRST DESIGN)
    
    Enrollment accepts frames based on successful embedding extraction.
    Face detection and liveness are optional (for logging/visualization only).
    
    Returns:
        Frame metadata with detection and embedding status
    """
    # Import locally to ensure lifespan context has populated them
    from core.lifespan import face_detector as detector, face_recognizer as recognizer
    
    try:
        # Validate session
        if session_id not in ENROLLMENT_SESSIONS:
            raise HTTPException(status_code=404, detail="Session not found")
        
        session = ENROLLMENT_SESSIONS[session_id]
        user_id = session["user_id"]
        
        # Check timeout (5 minutes)
        if time.time() - session["start_time"] > 300:
            del ENROLLMENT_SESSIONS[session_id]
            raise HTTPException(status_code=408, detail="Session timeout")
        
        # Decode image
        image = decode_base64_image(request.image_base64)
        frame_id = int(time.time() * 1000) % 100000
        
        response = {
            "frame_id": frame_id,
            "timestamp": time.time(),
            "mode": "enrollment",
            "state": "EMBEDDING_EXTRACT",
            "error": None,
            "detection": {"success": False},
            "liveness": {"score": None, "status": "unknown"},
            "depth": {"score": None, "enabled": ENABLE_DEPTH_ESTIMATION},
            "recognition": {"embedding_extracted": False},
            "enrollment": {
                "target_frames": session["target_frames"],
                "collected_frames": session["collected_frames"],
            },
        }
        
        # === OPTIONAL: TRY FACE DETECTION (for logging/visualization only) ===
        landmarks = []
        if detector:
            try:
                faces = detector.detect_faces(image)
                if faces and len(faces) > 0:
                    face = faces[0]
                    bbox = face.get("bbox", [])
                    landmarks = face.get("landmarks_5", [])
                    response["detection"] = {
                        "success": True,
                        "bbox": bbox,
                        "confidence": face.get("conf", 0.0),
                    }
                    logger.debug(f"Enrollment {user_id}: Face detected")
            except Exception as e:
                logger.debug(f"Face detection failed (non-critical): {e}")
        
        # === CORE: EXTRACT EMBEDDING ===
        # This is the ONLY criterion for frame acceptance
        if not recognizer:
            response["error"] = "Face recognizer not available"
            return response
        
        embedding = None
        
        # Strategy 1: Try with detected landmarks (if available)
        if landmarks and len(landmarks) > 0:
            try:
                face_data = [{"landmarks_5": landmarks}]
                embeddings = recognizer._extract_embeddings(image, face_data)
                if embeddings and len(embeddings) > 0:
                    embedding = embeddings[0]
                    logger.info(f"Enrollment {user_id}: ✓ Embedding extracted via detected landmarks")
            except Exception as e:
                logger.debug(f"Embedding extraction with landmarks failed: {e}")
        
        # Strategy 2: If no landmarks or extraction failed, try full frame
        if embedding is None:
            try:
                # Resize full frame to model input size
                aligned_face = cv2.resize(image, (recognizer.input_size[0], recognizer.input_size[1]))
                
                # Preprocess
                from core.models.face_recognizer.preprocess import preprocess_batch
                batch_input = preprocess_batch(
                    [aligned_face],
                    recognizer.INPUT_MEAN,
                    recognizer.INPUT_STD
                )
                
                # Extract
                feeds = {recognizer.input_name: batch_input}
                outputs = recognizer.session.run(None, feeds)
                
                # Normalize
                from core.models.face_recognizer.postprocess import normalize_embeddings_batch
                embeddings_norm = normalize_embeddings_batch(outputs[0])
                
                if embeddings_norm and len(embeddings_norm) > 0:
                    embedding = embeddings_norm[0]
                    logger.info(f"Enrollment {user_id}: ✓ Embedding extracted from full frame")
            
            except Exception as e:
                logger.debug(f"Embedding extraction from full frame failed: {e}")
        
        # === ACCEPTANCE DECISION ===
        if embedding is not None:
            # ACCEPT: Embedding successfully extracted
            response["recognition"]["embedding_extracted"] = True
            session["embeddings"].append(embedding)
            session["collected_frames"] += 1
            session["state"] = "EMBEDDING_AGGREGATE"
            session["last_frame_time"] = time.time()
            
            response["state"] = session["state"]
            response["enrollment"]["collected_frames"] = session["collected_frames"]
            
            if session["collected_frames"] >= session["target_frames"]:
                response["enrollment"]["is_complete"] = True
                logger.info(f"Enrollment {user_id}: ✓ Complete ({session['collected_frames']}/5)")
            else:
                logger.info(f"Enrollment {user_id}: ✓ Frame {session['collected_frames']}/{session['target_frames']}")
        else:
            # REJECT: Embedding extraction failed
            response["error"] = "Could not extract face embedding from frame"
            response["state"] = "REJECTED"
            logger.debug(f"Enrollment {user_id}: ✗ Frame rejected - embedding extraction failed")
        
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Enrollment frame processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/enrollment/finalize")
async def enrollment_finalize(session_id: str):
    """
    DEPRECATED: Use /enrollment/submit instead
    
    Legacy endpoint kept for backward compatibility.
    Redirects to submit endpoint logic.
    """
    logger.warning(f"Deprecated endpoint /enrollment/finalize called. Use /enrollment/submit instead.")
    
    try:
        if session_id not in ENROLLMENT_SESSIONS:
            raise HTTPException(status_code=404, detail="Session not found")
        
        session = ENROLLMENT_SESSIONS[session_id]
        user_id = session["user_id"]
        
        if session["collected_frames"] < session["target_frames"]:
            raise HTTPException(
                status_code=400,
                detail=f"Not enough frames: {session['collected_frames']}/{session['target_frames']}"
            )
        
        # Aggregate embeddings (mean)
        embeddings = np.array(session["embeddings"], dtype=np.float32)  # (N, 512)
        aggregated = embeddings.mean(axis=0).astype(np.float32)  # (512,)
        
        # Store in demo database
        if add_demo_person(user_id, aggregated):
            logger.info(f"Enrollment finalized: {user_id} ({aggregated.shape[0]}-dim)")
            del ENROLLMENT_SESSIONS[session_id]
            
            return {
                "success": True,
                "user_id": user_id,
                "embedding_dim": int(aggregated.shape[0]),
                "message": "Enrollment complete",
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to store embedding")
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Enrollment finalization failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/enrollment/submit")
async def enrollment_submit(session_id: str):
    """
    Submit completed enrollment: finalize and persist
    
    STRICT VALIDATION:
    1. Validate session_id exists
    2. Validate frames_collected >= REQUIRED_FRAMES
    3. Aggregate embeddings into final embedding
    4. Persist enrolled user data
    5. Mark user as ENROLLED
    6. DELETE enrollment session (cleanup)
    
    Returns on success:
        {
          "status": "success",
          "user_id": "<id>",
          "enrolled": true,
          "embedding_dim": 512
        }
    
    Returns on error: JSON with "status": "error" and "reason"
    """
    try:
        logger.info(f"Enrollment submit called for session_id: {session_id}")
        
        # === STEP 1: VALIDATE SESSION EXISTS ===
        if session_id not in ENROLLMENT_SESSIONS:
            logger.error(f"Session {session_id} not found")
            raise HTTPException(
                status_code=404,
                detail="Session not found"
            )
        
        session = ENROLLMENT_SESSIONS[session_id]
        user_id = session["user_id"]
        
        # === STEP 2: VALIDATE FRAME COUNT ===
        collected = session["collected_frames"]
        required = session["target_frames"]
        
        if collected < required:
            logger.error(f"Enrollment {user_id}: Not enough frames: {collected}/{required}")
            raise HTTPException(
                status_code=400,
                detail=f"Not enough frames: {collected}/{required}"
            )
        
        logger.info(f"Enrollment {user_id}: Validation passed ({collected}/{required} frames)")
        
        # === STEP 3: AGGREGATE EMBEDDINGS ===
        try:
            embeddings_list = session["embeddings"]
            if not embeddings_list or len(embeddings_list) == 0:
                logger.error(f"Enrollment {user_id}: No embeddings collected")
                raise HTTPException(status_code=400, detail="No embeddings collected")
            
            embeddings = np.array(embeddings_list, dtype=np.float32)  # (N, 512)
            aggregated = embeddings.mean(axis=0).astype(np.float32)  # (512,)
            
            logger.info(f"Enrollment {user_id}: Aggregated {len(embeddings_list)} embeddings to {aggregated.shape[0]}-dim")
        except Exception as e:
            logger.error(f"Enrollment {user_id}: Aggregation failed: {e}")
            raise HTTPException(status_code=500, detail=f"Embedding aggregation failed: {str(e)}")
        
        # === STEP 4: PERSIST USER DATA TO SQLITE ===
        try:
            if add_demo_person(user_id, aggregated):
                logger.info(f"Enrollment {user_id}: Persisted to SQLite database")
                
                # EXPLICIT VERIFICATION: Verify insertion actually succeeded
                verify_embedding = get_demo_person(user_id)
                if verify_embedding is None:
                    logger.error(f"Enrollment {user_id}: SQLite insert verification FAILED (not found after insert)")
                    raise HTTPException(status_code=500, detail="SQLite insertion verification failed")
                
                logger.info(f"✓ Enrollment {user_id}: SQLite insert verification SUCCESS (embedding retrieved from SQLite)")
            else:
                logger.error(f"Enrollment {user_id}: Failed to persist to SQLite")
                raise HTTPException(status_code=500, detail="Failed to persist embedding to SQLite")
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Enrollment {user_id}: SQLite persistence failed: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to store embedding: {str(e)}")
        
        # === STEP 5: MARK AS ENROLLED (implicit in add_demo_person) ===
        logger.info(f"Enrollment {user_id}: User marked as ENROLLED in SQLite")
        
        # === STEP 6: DELETE SESSION (cleanup) ===
        try:
            del ENROLLMENT_SESSIONS[session_id]
            logger.info(f"Enrollment {user_id}: Session {session_id} cleaned up")
        except Exception as e:
            logger.warning(f"Enrollment {user_id}: Session cleanup warning: {e}")
        
        # === SUCCESS RESPONSE ===
        response = {
            "status": "success",
            "user_id": user_id,
            "enrolled": True,
            "embedding_dim": int(aggregated.shape[0]),
            "frames_collected": collected,
        }
        
        logger.info(f"Enrollment {user_id}: COMPLETE ✓ ({aggregated.shape[0]}-dim embedding)")
        return response
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Enrollment submit failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# AUTHENTICATION ENDPOINTS
# ============================================================================

@router.post("/authentication/start")
async def authentication_start(user_id: str = "demo_user"):
    """
    Start authentication session
    
    Returns:
        session_id: Unique session identifier
        state: Current state (DETECTING)
    """
    try:
        # Check enrollment - use 'is not None' instead of 'not' to handle numpy arrays
        enrolled_embedding = get_demo_person(user_id)
        if enrolled_embedding is None:
            logger.warning(f"✗ Authentication start: User {user_id} not found in SQLite")
            raise HTTPException(
                status_code=400,
                detail=f"User {user_id} not enrolled in SQLite"
            )
        
        logger.info(f"✓ Authentication start: User {user_id} found in SQLite (dim={len(enrolled_embedding)})")
        
        session_id = str(uuid.uuid4())
        
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "state": "DETECTING",
            "error": None,
            "start_time": time.time(),
            "last_decision": None,
        }
        
        AUTH_SESSIONS[session_id] = session
        
        logger.info(f"Authentication session created: {session_id} for {user_id}")
        
        return {
            "success": True,
            "session_id": session_id,
            "user_id": user_id,
            "state": "DETECTING",
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"✗ Authentication start failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/authentication/frame")
async def authentication_frame(session_id: str, request: FrameRequest):
    """
    Process single frame during authentication
    
    Steps:
    1. Detect face
    2. Check liveness
    3. Check depth (if enabled)
    4. Extract recognition embedding
    5. Run decision engine
    
    Returns:
        Frame metadata with detection, liveness, recognition, decision
    """
    # Import locally to ensure lifespan context has populated them
    from core.lifespan import face_detector as detector, liveness_detector as liveness, face_recognizer as recognizer
    
    try:
        # Validate session
        if session_id not in AUTH_SESSIONS:
            raise HTTPException(status_code=404, detail="Session not found")
        
        session = AUTH_SESSIONS[session_id]
        user_id = session["user_id"]
        
        # Check timeout (5 minutes)
        if time.time() - session["start_time"] > 300:
            del AUTH_SESSIONS[session_id]
            raise HTTPException(status_code=408, detail="Session timeout")
        
        # Decode image
        image = decode_base64_image(request.image_base64)
        frame_id = int(time.time() * 1000) % 100000
        
        response = {
            "frame_id": frame_id,
            "timestamp": time.time(),
            "mode": "authentication",
            "state": session["state"],
            "error": None,
            "detection": {"success": False},
            "liveness": {"score": None, "status": "unknown"},
            "depth": {"score": None, "enabled": ENABLE_DEPTH_ESTIMATION},
            "recognition": {"score": None},
            "decision": {
                "decision": "UNKNOWN",
                "fused_score": None,
                "explanation": "",
            },
        }
        
        # === STEP 1: DETECT FACE ===
        if not detector:
            response["error"] = "Face detector not available"
            return response
        
        faces = detector.detect_faces(image)
        
        if not faces or len(faces) == 0:
            response["state"] = "DETECTING"
            response["error"] = "No face detected"
            return response
        
        face = faces[0]
        bbox = face.get("bbox", [])
        landmarks = face.get("landmarks_5", [])
        
        response["detection"] = {
            "success": True,
            "bbox": bbox,
            "confidence": face.get("conf", 0.0),
        }
        
                # === STEP 2: CHECK LIVENESS ===
        if not liveness:
            response["error"] = "Liveness detector not available"
        else:
            try:
                liveness_results = liveness.detect_faces(image, faces)

                liveness_score = 0.0  # default - assume spoof
                is_real = False

                if liveness_results and len(liveness_results) > 0:
                    first_face = liveness_results[0]
                    liveness_info = first_face.get("liveness", {})

                    # ✅ Get the actual decision flag
                    is_real = liveness_info.get("is_real", False)

                    # ✅ Get logit_diff for proper sigmoid conversion
                    logit_diff = liveness_info.get("logit_diff", 0.0)

                    # ✅ Convert logit_diff → proper probability (0.0 to 1.0)
                    import math
                    liveness_score = 1.0 / (1.0 + math.exp(-logit_diff))

                    # Log for debugging
                    logger.info(
                        f"Liveness: is_real={is_real}, "
                        f"logit_diff={logit_diff:.3f}, "
                        f"probability={liveness_score:.3f} ({liveness_score*100:.1f}%)"
                    )

                    response["liveness"]["score"] = liveness_score
                    response["liveness"]["is_real"] = is_real

                    if not is_real:
                        response["state"] = "LIVENESS_FAILED"

                        # ✅ FIXED: use "decision" key not "final_decision"
                        response["decision"]["decision"] = "REJECT"
                        response["decision"]["fused_score"] = float(liveness_score)
                        response["decision"]["explanation"] = (
                            f"Spoof detected (confidence: {liveness_score*100:.1f}%)"
                        )
                        response["liveness"]["status"] = "spoof"

                        # ✅ ADD explainability for rejection
                        response["explainability"] = {
                            "decision": "REJECT",
                            "signals": {
                                "liveness": {
                                    "status": "❌ FAILED",
                                    "value": round(liveness_score * 100, 1),
                                    "detail": (
                                        f"Face appears spoofed "
                                        f"(only {liveness_score*100:.1f}% real confidence)"
                                    )
                                },
                                "recognition": {
                                    "status": "⚪ SKIPPED",
                                    "value": None,
                                    "detail": "Skipped - liveness check failed first"
                                },
                                "depth": {
                                    "status": "⚪ DISABLED",
                                    "value": None,
                                    "detail": "Depth estimation not enabled"
                                }
                            },
                            "reasons": [
                                f"❌ Liveness failed - possible photo/video attack detected "
                                f"(only {liveness_score*100:.1f}% real confidence)"
                            ]
                        }

                        logger.warning(
                            f"🚨 SPOOF DETECTED: "
                            f"probability={liveness_score:.3f}, "
                            f"logit_diff={logit_diff:.3f}"
                        )
                        return response  # ✅ Stop here!

                    else:
                        response["liveness"]["status"] = "live"
                        logger.info(
                            f"✅ Liveness PASSED: "
                            f"probability={liveness_score:.3f} ({liveness_score*100:.1f}%)"
                        )

                else:
                    # No liveness results - treat as spoof for safety
                    logger.warning("⚠️ No liveness results - treating as spoof")
                    response["liveness"]["status"] = "unknown"
                    response["state"] = "LIVENESS_FAILED"
                    response["decision"]["decision"] = "REJECT"  # ✅ Fixed key
                    response["decision"]["fused_score"] = 0.0
                    response["explainability"] = {
                        "decision": "REJECT",
                        "signals": {
                            "liveness": {
                                "status": "❌ FAILED",
                                "value": 0.0,
                                "detail": "No face detected by liveness model"
                            },
                            "recognition": {
                                "status": "⚪ SKIPPED",
                                "value": None,
                                "detail": "Skipped - liveness check failed"
                            },
                            "depth": {
                                "status": "⚪ DISABLED",
                                "value": None,
                                "detail": "Depth estimation not enabled"
                            }
                        },
                        "reasons": ["❌ No liveness result - treating as spoof for safety"]
                    }
                    return response

            except Exception as e:
                logger.error(f"Liveness check failed: {e}")
                response["error"] = f"Liveness check error: {str(e)}"
        
        # === STEP 3: CHECK DEPTH (IF ENABLED) ===
        depth_score = None
        if ENABLE_DEPTH_ESTIMATION and depth_estimator:
            try:
                from core.depth.depth_roi_handler import create_roi_handler
                from core.depth.depth_utils import compute_roi_statistics
                
                depth_map = depth_estimator.predict(image)
                roi_handler = create_roi_handler(image, face)
                roi = roi_handler.extract_roi()
                
                if roi is not None and depth_map is not None:
                    depth_score = compute_roi_statistics(depth_map, roi)["mean"]
                    response["depth"]["score"] = float(depth_score) if depth_score else None
                    
                    DEPTH_THRESHOLD = 0.3
                    if depth_score is not None and depth_score < DEPTH_THRESHOLD:
                        response["state"] = "DEPTH_CHECK"
                        response["decision"]["decision"] = "REJECT"
                        response["decision"]["fused_score"] = depth_score
                        response["decision"]["explanation"] = f"Flat presentation detected (depth: {depth_score:.3f})"
                        session["last_decision"] = response["decision"]
                        return response
            
            except Exception as e:
                logger.warning(f"Depth check failed: {e}")
        
        # === STEP 4: EXTRACT RECOGNITION EMBEDDING ===
        if not recognizer:
            response["error"] = "Face recognizer not available"
            return response
        
        recognition_score = 0.0
        try:
            if not landmarks or len(landmarks) == 0:
                response["error"] = "No landmarks detected"
                return response
            
            # Get current embedding
            face_data = [{"landmarks_5": landmarks}]
            embeddings = recognizer._extract_embeddings(image, face_data)
            
            if not embeddings:
                response["error"] = "Embedding extraction failed"
                return response
            
            current_embedding = embeddings[0]
            
            # Get enrolled embedding from SQLite
            enrolled_embedding = get_demo_person(user_id)
            if enrolled_embedding is None:
                logger.warning(f"✗ Recognition: User {user_id} not found in SQLite")
                response["error"] = f"User {user_id} not enrolled in SQLite"
                return response
            
            logger.debug(f"✓ Recognition: Loaded enrollment for {user_id} from SQLite (dim={len(enrolled_embedding)})")
            
            # Compute similarity (L2 distance → similarity)
            diff = current_embedding - enrolled_embedding
            l2_distance = np.sqrt(np.sum(diff ** 2))
            # Convert distance to similarity (0-1)
            recognition_score = max(0.0, 1.0 - (float(l2_distance) / 2.0))  # Normalized
            
            response["recognition"]["score"] = float(recognition_score)
        
        except Exception as e:
            logger.error(f"✗ Recognition failed: {e}")
            response["error"] = f"Recognition error: {str(e)}"
            return response
        
                # === STEP 5: MAKE DECISION ===
        response["state"] = "DECISION_MADE"
        
        decision_label = "UNKNOWN"
        fused_score = 0.0
        explanation = ""
        RECOGNITION_THRESHOLD = 0.5

        if ENABLE_DECISION_ENGINE and decision_engine:
            try:
                decision = decision_engine.make_decision(
                    recognition_score=float(recognition_score),
                    liveness_score=float(liveness_score),
                    depth_score=float(depth_score) if depth_score is not None else None,
                    face_id=user_id,
                )

                # ✅ FIX: Check correct attribute name
                if hasattr(decision, 'decision'):
                    decision_label = decision.decision
                elif hasattr(decision, 'label'):
                    decision_label = decision.label
                elif hasattr(decision, 'result'):
                    decision_label = decision.result
                else:
                    # Fallback if attribute not found
                    decision_label = "ACCEPT" if float(recognition_score) > RECOGNITION_THRESHOLD else "REJECT"

                if hasattr(decision, 'fused_score'):
                    fused_score = float(decision.fused_score)
                elif hasattr(decision, 'score'):
                    fused_score = float(decision.score)
                else:
                    fused_score = float(recognition_score)

                if ENABLE_EXPLAINABILITY and hasattr(decision, 'explanation'):
                    explanation = decision.explanation

            except Exception as e:
                logger.warning(f"Decision engine failed: {e}, using fallback")
                decision_label = "ACCEPT" if float(recognition_score) > RECOGNITION_THRESHOLD else "REJECT"
                fused_score = float(recognition_score)
        else:
            decision_label = "ACCEPT" if float(recognition_score) > RECOGNITION_THRESHOLD else "REJECT"
            fused_score = float(recognition_score)

        response["decision"]["decision"] = decision_label
        response["decision"]["fused_score"] = float(fused_score)
        response["decision"]["explanation"] = explanation

        # ✅ ADD EXPLAINABILITY - tells user WHY decision was made
        reasons = []
        if decision_label == "ACCEPT":
            reasons.append(f"✅ Face is real ({liveness_score*100:.1f}% liveness confidence)")
            reasons.append(f"✅ Identity matched ({recognition_score*100:.1f}% similarity)")
        else:
            if not is_real:
                reasons.append(
                    f"❌ Liveness failed - possible photo/video attack "
                    f"(only {liveness_score*100:.1f}% real confidence)"
                )
            if float(recognition_score) <= RECOGNITION_THRESHOLD:
                reasons.append(
                    f"❌ Face not recognized "
                    f"(similarity {recognition_score*100:.1f}% "
                    f"below {RECOGNITION_THRESHOLD*100:.0f}% threshold)"
                )

        response["explainability"] = {
            "decision": decision_label,
            "signals": {
                "liveness": {
                    "status": "✅ PASSED" if is_real else "❌ FAILED",
                    "value": round(liveness_score * 100, 1),
                    "detail": (
                        f"Face appears {'real' if is_real else 'spoofed'} "
                        f"({liveness_score*100:.1f}% confidence)"
                    )
                },
                "recognition": {
                    "status": (
                        "✅ MATCHED" if float(recognition_score) > RECOGNITION_THRESHOLD
                        else "❌ NO MATCH"
                    ),
                    "value": round(float(recognition_score) * 100, 1),
                    "detail": (
                        f"Face similarity: {recognition_score*100:.1f}% "
                        f"(threshold: {RECOGNITION_THRESHOLD*100:.0f}%)"
                    )
                },
                "depth": {
                    "status": "⚪ DISABLED" if not ENABLE_DEPTH_ESTIMATION else "✅ ENABLED",
                    "value": round(float(depth_score) * 100, 1) if depth_score else None,
                    "detail": "Depth estimation not enabled" if not ENABLE_DEPTH_ESTIMATION else f"Depth score: {depth_score:.3f}"
                }
            },
            "reasons": reasons
        }

        session["last_decision"] = response["decision"]
        logger.info(f"Authentication decision: {decision_label} (score: {fused_score:.3f})")
        logger.info(f"📊 Explainability: {reasons}")

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Authentication frame processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# DATABASE MANAGEMENT ENDPOINTS
# ============================================================================

@router.get("/enrollment/check")
async def check_enrollment():
    """
    Check enrollment status: list all enrolled users from SQLite
    
    Data source: ONLY SQLite (persistent database)
    
    Returns:
        {
            "enrolled": [list of person_ids],
            "count": N,
            "source": "SQLite persistent database"
        }
    """
    try:
        persons = get_all_enrolled_users()
        logger.info(f"✓ CHECK ENROLLMENT: Found {len(persons)} enrolled users in SQLite")
        
        return {
            "success": True,
            "enrolled": persons,
            "count": len(persons),
            "source": "SQLite persistent database",
        }
    except Exception as e:
        logger.error(f"✗ CHECK ENROLLMENT failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/database/persons")
async def database_persons():
    """List enrolled persons from SQLite"""
    try:
        persons = get_all_enrolled_users()
        
        return {
            "success": True,
            "persons": persons,
            "count": len(persons),
            "source": "SQLite persistent database",
        }
    except Exception as e:
        logger.error(f"Failed to list persons: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/database/reset")
async def database_reset():
    """Clear all enrollments from SQLite"""
    try:
        success = db_manager.clear_database()
        
        # Clear sessions
        ENROLLMENT_SESSIONS.clear()
        AUTH_SESSIONS.clear()
        
        if success:
            logger.info("✓ Demo database cleared (SQLite + sessions)")
        
            return {
                "success": True,
                "message": "SQLite database cleared",
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to clear SQLite database")
    except Exception as e:
        logger.error(f"Failed to reset database: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# UI ENDPOINTS
# ============================================================================

@router.get("/")
async def demo_ui():
    """Serve demo HTML interface"""
    ui_path = Path(__file__).parent.parent / "static" / "demo.html"
    
    if not ui_path.exists():
        raise HTTPException(status_code=404, detail="Demo UI not found")
    
    return FileResponse(ui_path, media_type="text/html")


@router.get("/config")
async def demo_config():
    """Return feature configuration for UI"""
    return {
        "features": {
            "depth": ENABLE_DEPTH_ESTIMATION,
            "decision_engine": ENABLE_DECISION_ENGINE,
            "explainability": ENABLE_EXPLAINABILITY,
        },
        "enrollment": {
            "target_frames": 5,
            "liveness_threshold": 0.5,
            "depth_threshold": 0.3,
        },
        "authentication": {
            "recognition_threshold": 0.5,
            "liveness_threshold": 0.5,
        },
    }
