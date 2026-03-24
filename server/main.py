import logging
import uvicorn
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from core.lifespan import lifespan
from api.endpoints import router
from api.routes import demo
from middleware.cors import setup_cors
from config.logging_config import get_logging_config
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi import Request

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


app = FastAPI(
    title="SURI",
    description="A desktop application for automated attendance tracking using Artificial Intelligence.",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
setup_cors(app)

# Include API router
app.include_router(router)
app.include_router(demo.router, prefix="/demo", tags=["demo"])

# Mount static files for demo UI
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    logger.info(f"Static files mounted from {static_dir}")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler to prevent leaking details and ensure JSON response"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal Server Error",
            "detail": str(exc) if os.getenv("ENVIRONMENT") != "production" else None,
        },
    )


# REPLACE the current root endpoint with this:
@app.get("/")
async def root():
    """Serve the demo UI"""
    demo_file = Path(__file__).parent / "static" / "demo.html"
    if demo_file.exists():
        return FileResponse(str(demo_file))
    return {"message": "Face Detection API is running", "status": "healthy"}

@app.get("/models")
async def get_available_models():
    """Get information about available models"""
    from core.lifespan import face_detector, liveness_detector, face_recognizer

    models_info = {}

    # Check if face_detector exists and is actually functional
    if (
        face_detector
        and hasattr(face_detector, "detector")
        and face_detector.detector is not None
    ):
        models_info["face_detector"] = {
            "available": True,
        }
    else:
        models_info["face_detector"] = {"available": False}

    # Check if liveness_detector exists and is actually functional
    if (
        liveness_detector
        and hasattr(liveness_detector, "ort_session")
        and liveness_detector.ort_session is not None
    ):
        models_info["liveness_detector"] = {
            "available": True,
        }
    else:
        models_info["liveness_detector"] = {"available": False}

    # Check if face_recognizer exists and is actually functional
    if (
        face_recognizer
        and hasattr(face_recognizer, "session")
        and face_recognizer.session is not None
    ):
        models_info["face_recognizer"] = {"available": True}
    else:
        models_info["face_recognizer"] = {"available": False}

    return {"models": models_info}


if __name__ == "__main__":
    import os
    from database.migrate import run_migrations

    # Run database migrations before starting the server
    run_migrations()

    logging_config = get_logging_config()
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8700,
        log_config=logging_config,
    )
