# PHASE 5: UI & LIVE CAMERA DEMO
## Architecture Design Document

**Status**: DESIGN (not yet implemented)
**Date**: 2026-01-23
**Phase**: 5 (UI & Demonstration)

---

## 1. SYSTEM OVERVIEW

### 1.1 Goal
Create a clean, professional demo interface that allows:
- Face enrollment (single-user, self-enrollment only)
- Live authentication using laptop/webcam
- Real-time visualization (bounding boxes, decisions, confidence scores)
- Optional explainability display

### 1.2 Design Principles

**Separation of Concerns**:
- UI layer: Pure presentation (HTML/JS)
- Backend layer: FastAPI routes (NEW, isolated from core)
- Core layer: Existing decision pipeline (LOCKED, no modifications)

**Safety**:
- Camera access is optional and user-initiated
- No raw images stored permanently (only embeddings)
- Single user database per demo instance
- Easy reset/clear for testing

**Non-Goals**:
- Do NOT modify decision logic, thresholds, or weights
- Do NOT add new ML models
- Do NOT claim performance metrics from demo
- Do NOT store raw face images

---

## 2. TECHNOLOGY STACK

### Frontend
**Choice**: HTML5 + Vanilla JavaScript
- **Why**: Simplest, no dependencies, works in any browser
- WebSocket for real-time frame streaming OR HTTP POST polling
- OpenCV.js for client-side visualization (optional)

### Backend
**Choice**: FastAPI (existing)
- **Why**: Already integrated, supports WebSocket, async
- NEW demo routes separate from existing attendance/recognition routes
- Reuses existing models from `core.lifespan`

### Embedding Database
**Choice**: In-memory dict (for single-user demo)
- **Key**: User ID (e.g., "demo_user")
- **Value**: Aggregated embedding vector (512-dim numpy array)
- Persisted to JSON file for demo session

---

## 3. DATA STRUCTURES

### 3.1 Enrollment State Machine
```
IDLE
  ↓ [Start]
DETECTING  (waiting for face)
  ↓ [Face detected]
LIVENESS_CHECK  (checking liveness)
  ↓ [Passed]
EMBEDDING_EXTRACT  (extracting embedding)
  ↓ [Extracted]
EMBEDDING_AGGREGATE  (collecting N frames)
  ↓ [N frames collected]
SUCCESS  (stored)
  ↓ [Reset]
IDLE

[Any stage] → ERROR → IDLE [if condition fails]
```

### 3.2 Authentication State Machine
```
IDLE
  ↓ [Start]
DETECTING  (waiting for face)
  ↓ [Face detected]
PIPELINE_RUN  (full detection→liveness→depth→recognition→decision)
  ↓
DECISION_MADE  (accept/reject)
  ↓
RESULT  (display)
  ↓ [Reset]
IDLE
```

### 3.3 Frame Metadata Packet (Server → Client)
```json
{
  "frame_id": 123,
  "timestamp": 1704067200.5,
  "mode": "enrollment|authentication",
  "state": "DETECTING|LIVENESS_CHECK|EMBEDDING_EXTRACT|...",
  
  "detection": {
    "success": true,
    "bbox": [x1, y1, x2, y2],
    "confidence": 0.95
  },
  
  "liveness": {
    "score": 0.87,
    "status": "live|spoof|unknown"
  },
  
  "depth": {
    "enabled": false,
    "score": null
  },
  
  "recognition": {
    "score": null,  // In enrollment, null
    "person_id": "demo_user"  // In auth
  },
  
  "decision": {
    "decision": "ACCEPT|REJECT",
    "fused_score": 0.91,
    "explanation": "High liveness + recognition"
  },
  
  "enrollment": {
    "target_frames": 5,
    "collected_frames": 2
  },
  
  "error": null
}
```

---

## 4. API ROUTES

### 4.1 Demo Mode Routes

**GET `/demo/`**
- Returns: HTML UI page
- Purpose: Load demo interface

**POST `/demo/enrollment/start`**
- Body: `{ "user_id": "demo_user" }`
- Returns: `{ "session_id": "...", "state": "DETECTING" }`
- Purpose: Start enrollment session

**POST `/demo/enrollment/frame`**
- Body: `{ "session_id": "...", "image_base64": "..." }`
- Returns: Frame metadata packet (above)
- Purpose: Process frame during enrollment

**POST `/demo/enrollment/finalize`**
- Body: `{ "session_id": "..." }`
- Returns: `{ "success": true, "stored_embedding_dim": 512 }`
- Purpose: Finalize enrollment after N frames collected

**POST `/demo/authentication/start`**
- Body: `{ "user_id": "demo_user" }`
- Returns: `{ "session_id": "...", "state": "DETECTING" }`
- Purpose: Start authentication session

**POST `/demo/authentication/frame`**
- Body: `{ "session_id": "...", "image_base64": "..." }`
- Returns: Frame metadata packet (above)
- Purpose: Process frame during authentication

**GET `/demo/database/persons`**
- Returns: List of enrolled person IDs
- Purpose: Check enrollment status

**POST `/demo/database/reset`**
- Returns: `{ "success": true, "message": "Database cleared" }`
- Purpose: Clear enrollment for testing

---

## 5. ENROLLMENT FLOW (Backend)

### 5.1 Pseudocode

```python
enrollment_session = {
    "session_id": "uuid",
    "user_id": "demo_user",
    "embeddings": [],  # List of 512-dim vectors
    "target_count": 5,
    "state": "DETECTING",
    "error": None
}

def process_enrollment_frame(session, image):
    # Step 1: Detect face
    faces = face_detector.detect(image)
    if not faces:
        return {
            "success": False,
            "state": "DETECTING",
            "error": "No face detected"
        }
    
    face = faces[0]  # Take first face
    
    # Step 2: Check liveness
    liveness_score = liveness_detector.score(image, face)
    if liveness_score < LIVENESS_THRESHOLD:
        return {
            "success": False,
            "state": "LIVENESS_CHECK",
            "error": "Spoof detected"
        }
    
    # Step 3: Check depth (if enabled)
    if ENABLE_DEPTH_ESTIMATION:
        depth_score = depth_estimator.score(image, face)
        if depth_score < DEPTH_THRESHOLD:
            return {
                "success": False,
                "state": "DEPTH_CHECK",
                "error": "Flat presentation detected"
            }
    
    # Step 4: Extract embedding
    embedding = face_recognizer.extract_embedding(image, face)
    if embedding is None:
        return {
            "success": False,
            "state": "EMBEDDING_EXTRACT",
            "error": "Failed to extract embedding"
        }
    
    # Step 5: Aggregate
    session["embeddings"].append(embedding)
    collected = len(session["embeddings"])
    target = session["target_count"]
    
    return {
        "success": True,
        "state": "EMBEDDING_AGGREGATE",
        "collected_frames": collected,
        "target_frames": target,
        "is_complete": collected >= target
    }

def finalize_enrollment(session):
    # Aggregate N embeddings (mean)
    embeddings = np.array(session["embeddings"])  # Shape: (N, 512)
    aggregated = embeddings.mean(axis=0)  # Shape: (512,)
    
    # Store in database
    db.add_person(session["user_id"], aggregated)
    
    return {
        "success": True,
        "user_id": session["user_id"],
        "embedding_dim": 512
    }
```

---

## 6. AUTHENTICATION FLOW (Backend)

### 6.1 Pseudocode

```python
auth_session = {
    "session_id": "uuid",
    "user_id": "demo_user",
    "state": "DETECTING",
    "last_decision": None
}

def process_auth_frame(session, image):
    # Step 1: Detect face
    faces = face_detector.detect(image)
    if not faces:
        return {
            "success": False,
            "state": "DETECTING",
            "error": "No face detected"
        }
    
    face = faces[0]
    bbox = face["bbox"]
    
    # Step 2: Liveness
    liveness_score = liveness_detector.score(image, face)
    
    # Step 3: Depth (if enabled)
    depth_score = None
    if ENABLE_DEPTH_ESTIMATION:
        depth_score = depth_estimator.score(image, face)
    
    # Step 4: Recognition (get embedding)
    embedding = face_recognizer.extract_embedding(image, face)
    stored_embedding = db.get_person(session["user_id"])
    
    recognition_score = similarity(embedding, stored_embedding)
    
    # Step 5: Decision
    if ENABLE_DECISION_ENGINE:
        decision = fusion_engine.make_decision(
            recognition_score=recognition_score,
            liveness_score=liveness_score,
            depth_score=depth_score
        )
    else:
        # Fallback to simple fusion
        decision = simple_decision(recognition_score, liveness_score)
    
    # Step 6: Explainability
    explanation = ""
    if ENABLE_EXPLAINABILITY:
        explanation = explainability.explain(decision)
    
    return {
        "success": True,
        "state": "DECISION_MADE",
        "detection": { "bbox": bbox, "confidence": ... },
        "liveness": { "score": liveness_score },
        "depth": { "score": depth_score, "enabled": ENABLE_DEPTH_ESTIMATION },
        "recognition": { "score": recognition_score },
        "decision": {
            "label": decision.label,  # ACCEPT / REJECT
            "fused_score": decision.fused_score,
            "explanation": explanation
        }
    }
```

---

## 7. FRONTEND (HTML/JS)

### 7.1 UI Layout

```
┌────────────────────────────────────────┐
│          BIOMETRIC AUTH DEMO            │
├────────────────────────────────────────┤
│                                        │
│  [ Video Feed / Canvas ]               │
│  - Face bounding box (dynamic)         │
│  - Decision label + color              │
│  - Confidence score                    │
│                                        │
├────────────────────────────────────────┤
│                                        │
│  Status: DETECTING                     │
│  Confidence: 0.87                      │
│  [Explainability text, if enabled]     │
│                                        │
├────────────────────────────────────────┤
│  [ ENROLLMENT ] [ AUTHENTICATION ]     │
│  [ STOP CAMERA ] [ RESET DATABASE ]    │
│                                        │
└────────────────────────────────────────┘
```

### 7.2 Key Functionality

**Camera Access**:
- Start: User clicks button
- Stop: User clicks button or timeout
- Error handling: graceful fallback if no camera

**Real-Time Updates**:
- Fetch frames via `POST /demo/enrollment/frame` OR `POST /demo/authentication/frame`
- Poll every 100ms (10 FPS)
- Update canvas with bounding box + decision label

**Visualization**:
- Draw face bounding box (green if accepted, red if rejected)
- Display confidence score (top-right)
- Show state (top-left)
- Show explanation text (if enabled)

**Mode Switching**:
- Button to toggle enrollment/authentication
- Clear session state when switching

---

## 8. SAFETY & PRIVACY MEASURES

### 8.1 No Raw Image Storage
- Frames captured by client, sent to server
- Server processes, returns decision + metadata
- Server does NOT save frames to disk
- Only embeddings (512-dim vectors) are stored

### 8.2 Camera Access Control
- Start button initiates camera
- Stop button immediately stops capture
- No automatic capture
- Clear permission request

### 8.3 Database Isolation
- Demo uses separate in-memory + file-based database
- NOT connected to production attendance database
- Easy to reset (`POST /demo/database/reset`)

### 8.4 Session Isolation
- Each enrollment/auth session has unique `session_id`
- Timeout after 5 minutes inactivity
- No cross-session data leakage

---

## 9. CONFIGURATION RESPECT

The UI must dynamically respect these flags:

### Depth Estimation
- If `ENABLE_DEPTH_ESTIMATION = True`:
  - Show depth score in results
  - Enrollment checks depth threshold
  - Auth includes depth in decision
- If `False`:
  - Hide depth fields
  - Skip depth computation

### Decision Engine
- If `ENABLE_DECISION_ENGINE = True`:
  - Use full fusion logic for decision
- If `False`:
  - Use simple thresholding (for fallback)

### Explainability
- If `ENABLE_EXPLAINABILITY = True`:
  - Display explanation text
  - Show which signals contributed
- If `False`:
  - Hide explanation fields

---

## 10. QUALITY REQUIREMENTS

- **Separation**: UI code in `/api/routes/demo.py` and `/static/demo.html`
- **Error Handling**: Graceful fallback for all failure modes
- **Logging**: Track enrollment/auth sessions for verification
- **Performance**: <100ms per frame, no blocking operations
- **Testing**: Manual camera tests + automated API tests

---

## 11. VERIFICATION CHECKLIST

- [ ] Enrollment using laptop camera works
- [ ] Authentication using laptop camera works
- [ ] Spoof attempts (photo/video) rejected
- [ ] Decisions match backend logic
- [ ] Explainability matches decisions
- [ ] Configuration flags respected
- [ ] Phase 1–4 tests still pass (no regression)
- [ ] No raw images stored
- [ ] Camera stops cleanly on user action
- [ ] Database can be cleared for testing

---

## NEXT STEPS

1. Implement `/api/routes/demo.py` with enrollment/auth endpoints
2. Implement session management and state machine
3. Create `/static/demo.html` with camera access and visualization
4. Test enrollment → authentication flow
5. Test with spoofs (printed photo, video replay)
6. Verify Phase 1–4 tests still pass
7. Document demo usage in README
