#!/usr/bin/env python3
"""
SURI Phase 1: Verification Script
==================================

This script validates that all Phase 1 components are installed and working.

Usage:
    python verify_setup.py
"""

import sys
import logging
import asyncio
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

def check_imports():
    """Verify all required packages are installed."""
    logger.info("Checking Python imports...")
    required = {
        'fastapi': 'FastAPI',
        'uvicorn': 'Uvicorn',
        'cv2': 'OpenCV',
        'numpy': 'NumPy',
        'onnxruntime': 'ONNX Runtime',
        'sqlalchemy': 'SQLAlchemy',
        'pydantic': 'Pydantic',
    }
    
    for module, name in required.items():
        try:
            __import__(module)
            logger.info(f"  ✓ {name}")
        except ImportError as e:
            logger.error(f"  ✗ {name}: {e}")
            return False
    return True

def check_models():
    """Verify all ONNX model files exist."""
    logger.info("\nChecking model files...")
    weights_dir = Path(__file__).parent / 'weights'
    
    models = {
        'detector.onnx': 0.1,
        'liveness.onnx': 0.6,
        'recognizer.onnx': 7.0,
        'tracker.onnx': 3.5,
    }
    
    for model, expected_size_mb in models.items():
        path = weights_dir / model
        if path.exists():
            actual_size_mb = path.stat().st_size / (1024**2)
            logger.info(f"  ✓ {model}: {actual_size_mb:.1f} MB")
        else:
            logger.error(f"  ✗ {model}: NOT FOUND")
            return False
    return True

def check_config():
    """Verify configuration files."""
    logger.info("\nChecking configuration...")
    try:
        from config.models import MODEL_CONFIGS, validate_model_paths, validate_directories
        validate_directories()
        validate_model_paths()
        logger.info("  ✓ Model configuration valid")
        return True
    except Exception as e:
        logger.error(f"  ✗ Config validation failed: {e}")
        return False

def check_database():
    """Verify database initialization."""
    logger.info("\nChecking database...")
    try:
        from database.models import Base
        from database.session import engine
        
        async def init_db():
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("  ✓ Database initialized")
            return True
        
        result = asyncio.run(init_db())
        return result
    except Exception as e:
        logger.error(f"  ✗ Database initialization failed: {e}")
        return False

def check_models_load():
    """Verify all ONNX models load without errors."""
    logger.info("\nLoading ONNX models...")
    try:
        import onnxruntime as ort
        from config.models import MODEL_CONFIGS
        
        models_to_check = [
            ('Face Detector', 'face_detector'),
            ('Liveness Detector', 'liveness_detector'),
            ('Face Recognizer', 'face_recognizer'),
        ]
        
        for display_name, model_key in models_to_check:
            model_path = MODEL_CONFIGS[model_key]['model_path']
            try:
                session = ort.InferenceSession(
                    str(model_path),
                    providers=['CPUExecutionProvider']
                )
                logger.info(f"  ✓ {display_name} loaded")
                del session
            except Exception as e:
                logger.error(f"  ✗ {display_name} failed: {str(e)[:100]}")
                return False
        
        return True
    except Exception as e:
        logger.error(f"  ✗ Model loading failed: {e}")
        return False

def check_app_startup():
    """Verify FastAPI app initializes successfully."""
    logger.info("\nChecking app startup...")
    try:
        from main import app
        from core.lifespan import lifespan
        
        async def test_startup():
            try:
                async with lifespan(app):
                    logger.info("  ✓ App startup successful")
                    return True
            except Exception as e:
                logger.error(f"  ✗ App startup failed: {e}")
                return False
        
        result = asyncio.run(test_startup())
        return result
    except Exception as e:
        logger.error(f"  ✗ App initialization failed: {e}")
        return False

def main():
    """Run all verification checks."""
    logger.info("=" * 60)
    logger.info("SURI Phase 1: Environment Verification")
    logger.info("=" * 60)
    
    checks = [
        ("Python Imports", check_imports),
        ("Model Files", check_models),
        ("Configuration", check_config),
        ("Database", check_database),
        ("ONNX Models", check_models_load),
        ("App Startup", check_app_startup),
    ]
    
    results = []
    for check_name, check_func in checks:
        try:
            result = check_func()
            results.append((check_name, result))
        except Exception as e:
            logger.error(f"Unexpected error in {check_name}: {e}")
            results.append((check_name, False))
    
    logger.info("\n" + "=" * 60)
    logger.info("VERIFICATION SUMMARY")
    logger.info("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for check_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        logger.info(f"{check_name}: {status}")
    
    logger.info("=" * 60)
    logger.info(f"Result: {passed}/{total} checks passed")
    logger.info("=" * 60)
    
    if passed == total:
        logger.info("\n✓ Phase 1 setup is COMPLETE and READY FOR USE")
        logger.info("\nTo start the server, run:")
        logger.info("  python run.py")
        return 0
    else:
        logger.error("\n✗ Some checks failed. Please review the errors above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
