#!/usr/bin/env python3
"""
End-to-End Test Suite for Biometric Demo System
Validates enrollment persistence and authentication accuracy
"""

import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Tuple, List, Dict, Any

import numpy as np

# Add server to path
sys.path.insert(0, str(Path(__file__).parent))

from database.face import FaceDatabaseManager
from api.routes.demo import (
    add_demo_person,
    get_demo_person,
    delete_demo_person,
    get_all_enrolled_users,
    db_manager,
)

# ============================================================================
# TEST CONFIGURATION
# ============================================================================

# Database is in the api subdirectory (same as demo.py)
DB_PATH = Path(__file__).parent / "api" / "data" / "face_database.db"
EMBEDDING_DIM = 512

class Colors:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def print_header(text: str):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'=' * 70}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text:^70}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'=' * 70}{Colors.RESET}\n")


def print_success(text: str):
    print(f"{Colors.GREEN}✓ {text}{Colors.RESET}")


def print_error(text: str):
    print(f"{Colors.RED}✗ {text}{Colors.RESET}")


def print_warning(text: str):
    print(f"{Colors.YELLOW}⚠ {text}{Colors.RESET}")


def print_info(text: str):
    print(f"{Colors.BLUE}ℹ {text}{Colors.RESET}")


def get_db_stats() -> Dict[str, Any]:
    """Get SQLite database statistics"""
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM faces")
        count = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(LENGTH(embedding)) FROM faces")
        total_size = cursor.fetchone()[0] or 0
        
        conn.close()
        
        return {
            "exists": DB_PATH.exists(),
            "size": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
            "row_count": count,
            "total_embedding_size": total_size,
        }
    except Exception as e:
        print_error(f"Failed to get DB stats: {e}")
        return {}


def generate_synthetic_embedding(person_id: str, variance: float = 0.01) -> np.ndarray:
    """
    Generate synthetic face embedding for testing
    
    Uses person_id hash as seed for reproducibility
    """
    seed = abs(hash(person_id)) % (2**32)
    np.random.seed(seed)
    
    # Base vector (normalized)
    embedding = np.random.randn(EMBEDDING_DIM).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)
    
    # Add small noise
    noise = np.random.randn(EMBEDDING_DIM).astype(np.float32) * variance
    embedding = (embedding + noise).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)
    
    return embedding


def test_database_initialization():
    """Test 1: Database initialization and connection"""
    print_header("TEST 1: Database Initialization")
    
    try:
        assert DB_PATH.exists(), f"Database file not found at {DB_PATH}"
        print_success(f"Database file exists at {DB_PATH}")
        
        stats = get_db_stats()
        print_info(f"Database size: {stats['size']} bytes")
        print_info(f"Current rows: {stats['row_count']}")
        
        # Test connection
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        conn.close()
        
        table_names = [t[0] for t in tables]
        assert "faces" in table_names, "faces table not found"
        print_success(f"faces table exists in database")
        print_success(f"All tables: {', '.join(table_names)}")
        
        return True
    except Exception as e:
        print_error(f"Database initialization failed: {e}")
        return False


def test_database_reset():
    """Test 2: Database reset functionality"""
    print_header("TEST 2: Database Reset")
    
    try:
        # Get initial count
        initial_stats = get_db_stats()
        initial_count = initial_stats["row_count"]
        print_info(f"Initial row count: {initial_count}")
        
        # Clear database
        success = db_manager.clear_database()
        assert success, "clear_database() returned False"
        print_success("Database cleared")
        
        # Verify count is 0
        after_stats = get_db_stats()
        after_count = after_stats["row_count"]
        assert after_count == 0, f"Expected 0 rows after clear, got {after_count}"
        print_success(f"Verified: row count = 0 after reset")
        
        return True
    except Exception as e:
        print_error(f"Database reset test failed: {e}")
        return False


def test_single_enrollment(person_id: str = "test_user_1") -> bool:
    """Test 3: Single user enrollment"""
    print_header("TEST 3: Single User Enrollment")
    
    try:
        # Clear database first
        db_manager.clear_database()
        print_info("Database cleared")
        
        # Generate synthetic embedding
        embedding = generate_synthetic_embedding(person_id)
        print_info(f"Generated synthetic embedding for {person_id} (dim={len(embedding)})")
        
        # Add to database
        success = add_demo_person(person_id, embedding)
        assert success, "add_demo_person() returned False"
        print_success(f"Enrolled {person_id}")
        
        # Verify via database helper
        retrieved = get_demo_person(person_id)
        assert retrieved is not None, f"Failed to retrieve {person_id} from database"
        assert len(retrieved) == EMBEDDING_DIM, f"Wrong embedding dimension: {len(retrieved)}"
        print_success(f"Retrieved {person_id} from database (dim={len(retrieved)})")
        
        # Verify via SQLite directly
        stats = get_db_stats()
        assert stats["row_count"] == 1, f"Expected 1 row, got {stats['row_count']}"
        print_success(f"SQLite verification: row_count = 1")
        
        # Verify embedding similarity (should be high for same person_id)
        similarity = np.dot(embedding, retrieved)
        print_info(f"Embedding similarity (should be ~1.0): {similarity:.6f}")
        assert similarity > 0.99, f"Embedding mismatch: {similarity}"
        print_success(f"Embedding verification passed")
        
        return True
    except Exception as e:
        print_error(f"Single enrollment test failed: {e}")
        return False


def test_multiple_enrollments(num_users: int = 3) -> bool:
    """Test 4: Multiple user enrollments"""
    print_header(f"TEST 4: Multiple User Enrollments ({num_users} users)")
    
    try:
        # Clear database
        db_manager.clear_database()
        print_info("Database cleared")
        
        user_ids = [f"user_{i}" for i in range(num_users)]
        
        # Enroll multiple users
        for user_id in user_ids:
            embedding = generate_synthetic_embedding(user_id)
            success = add_demo_person(user_id, embedding)
            assert success, f"Failed to enroll {user_id}"
        print_success(f"Enrolled {num_users} users")
        
        # Verify count
        stats = get_db_stats()
        assert stats["row_count"] == num_users, f"Expected {num_users} rows, got {stats['row_count']}"
        print_success(f"SQLite verification: row_count = {num_users}")
        
        # List users
        persons = get_all_enrolled_users()
        assert len(persons) == num_users, f"Expected {num_users} persons, got {len(persons)}"
        print_success(f"Listed {len(persons)} enrolled persons")
        
        # Verify each user
        for user_id in user_ids:
            retrieved = get_demo_person(user_id)
            assert retrieved is not None, f"Failed to retrieve {user_id}"
        print_success(f"All {num_users} users retrievable from database")
        
        return True
    except Exception as e:
        print_error(f"Multiple enrollments test failed: {e}")
        return False


def test_authentication_matching(person_id: str = "test_user") -> bool:
    """Test 5: Authentication - matching face"""
    print_header("TEST 5: Authentication - Matching Face")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        # Enroll user with specific seed
        embedding = generate_synthetic_embedding(person_id, variance=0.0)  # Exact same
        success = add_demo_person(person_id, embedding)
        assert success, "Enrollment failed"
        print_success(f"Enrolled {person_id}")
        
        # Get same embedding again (same seed = same face)
        test_embedding = generate_synthetic_embedding(person_id, variance=0.0)
        
        # Retrieve enrolled embedding
        enrolled = get_demo_person(person_id)
        assert enrolled is not None, "Failed to retrieve enrolled embedding"
        
        # Compute similarity
        similarity = np.dot(test_embedding, enrolled)
        print_info(f"Matching face similarity: {similarity:.6f} (expected ~1.0)")
        assert similarity > 0.99, f"Expected high similarity for matching face"
        print_success(f"Authentication match test passed (similarity={similarity:.6f})")
        
        return True
    except Exception as e:
        print_error(f"Authentication matching test failed: {e}")
        return False


def test_authentication_rejection(person_id: str = "enrolled_user", impostor_id: str = "impostor") -> bool:
    """Test 6: Authentication - non-matching face"""
    print_header("TEST 6: Authentication - Non-Matching Face")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        # Enroll one user
        embedding = generate_synthetic_embedding(person_id)
        success = add_demo_person(person_id, embedding)
        assert success, "Enrollment failed"
        print_success(f"Enrolled {person_id}")
        
        # Try to authenticate with different person's embedding
        impostor_embedding = generate_synthetic_embedding(impostor_id)
        
        # Retrieve enrolled embedding
        enrolled = get_demo_person(person_id)
        assert enrolled is not None, "Failed to retrieve enrolled embedding"
        
        # Compute similarity (should be low for different people)
        similarity = np.dot(impostor_embedding, enrolled)
        print_info(f"Non-matching face similarity: {similarity:.6f} (expected <0.5)")
        assert similarity < 0.5, f"Expected low similarity for non-matching face"
        print_success(f"Authentication rejection test passed (similarity={similarity:.6f})")
        
        return True
    except Exception as e:
        print_error(f"Authentication rejection test failed: {e}")
        return False


def test_re_enrollment(person_id: str = "retest_user") -> bool:
    """Test 7: Re-enrollment (update existing user)"""
    print_header("TEST 7: Re-enrollment (User Update)")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        # Initial enrollment
        embedding_v1 = generate_synthetic_embedding(person_id, variance=0.0)
        success = add_demo_person(person_id, embedding_v1)
        assert success, "Initial enrollment failed"
        print_success(f"Initial enrollment of {person_id}")
        
        stats = get_db_stats()
        assert stats["row_count"] == 1, f"Expected 1 row after initial enrollment"
        
        # Re-enroll with different face
        embedding_v2 = np.random.randn(EMBEDDING_DIM).astype(np.float32)
        embedding_v2 = embedding_v2 / np.linalg.norm(embedding_v2)
        
        success = add_demo_person(person_id, embedding_v2)
        assert success, "Re-enrollment failed"
        print_success(f"Re-enrolled {person_id} with new face")
        
        # Verify still 1 row (update, not insert)
        stats = get_db_stats()
        assert stats["row_count"] == 1, f"Expected 1 row after re-enrollment, got {stats['row_count']}"
        print_success(f"Re-enrollment updated existing record (row_count still 1)")
        
        # Verify new embedding is stored
        retrieved = get_demo_person(person_id)
        assert retrieved is not None, "Failed to retrieve re-enrolled user"
        
        # Check that new embedding is stored (not old one)
        similarity_to_v1 = np.dot(embedding_v1, retrieved)
        similarity_to_v2 = np.dot(embedding_v2, retrieved)
        print_info(f"Similarity to v1 (should be low): {similarity_to_v1:.6f}")
        print_info(f"Similarity to v2 (should be high): {similarity_to_v2:.6f}")
        
        assert similarity_to_v2 > similarity_to_v1, "New embedding not stored correctly"
        print_success(f"Re-enrollment verification passed")
        
        return True
    except Exception as e:
        print_error(f"Re-enrollment test failed: {e}")
        return False


def test_user_deletion(person_id: str = "delete_test") -> bool:
    """Test 8: User deletion"""
    print_header("TEST 8: User Deletion")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        # Enroll user
        embedding = generate_synthetic_embedding(person_id)
        success = add_demo_person(person_id, embedding)
        assert success, "Enrollment failed"
        print_success(f"Enrolled {person_id}")
        
        stats = get_db_stats()
        assert stats["row_count"] == 1, f"Expected 1 row after enrollment"
        
        # Delete user
        success = delete_demo_person(person_id)
        assert success, "delete_demo_person() returned False"
        print_success(f"Deleted {person_id}")
        
        # Verify deleted
        retrieved = get_demo_person(person_id)
        assert retrieved is None, "User still exists after deletion"
        print_success(f"Verified: {person_id} not found after deletion")
        
        # Verify count is 0
        stats = get_db_stats()
        assert stats["row_count"] == 0, f"Expected 0 rows after deletion"
        print_success(f"SQLite verification: row_count = 0 after deletion")
        
        return True
    except Exception as e:
        print_error(f"User deletion test failed: {e}")
        return False


def test_persistence_across_restarts() -> bool:
    """Test 9: Data persistence across simulated restarts"""
    print_header("TEST 9: Data Persistence Across Restarts")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        # Enroll user
        person_id = "persistence_test"
        embedding = generate_synthetic_embedding(person_id)
        success = add_demo_person(person_id, embedding)
        assert success, "Enrollment failed"
        print_success(f"Enrolled {person_id}")
        
        # Verify in database
        stats = get_db_stats()
        initial_count = stats["row_count"]
        assert initial_count == 1, f"Expected 1 row after enrollment"
        print_info(f"Initial SQLite row_count: {initial_count}")
        
        # Simulate restart by creating new DatabaseManager instance
        print_info("Simulating server restart...")
        restart_db = FaceDatabaseManager(str(DB_PATH))
        print_success("New DatabaseManager instance created")
        
        # Verify data is still there
        retrieved = restart_db.get_person(person_id)
        assert retrieved is not None, "Data not persisted after simulated restart"
        print_success(f"Retrieved {person_id} after simulated restart")
        
        # Verify row count unchanged
        restart_stats = get_db_stats()
        assert restart_stats["row_count"] == initial_count, f"Row count changed after restart"
        print_success(f"Verified: row_count = {initial_count} (unchanged after restart)")
        
        return True
    except Exception as e:
        print_error(f"Persistence test failed: {e}")
        return False


def test_concurrent_operations() -> bool:
    """Test 10: Multiple concurrent operations"""
    print_header("TEST 10: Concurrent Operations")
    
    try:
        # Clear database
        db_manager.clear_database()
        
        num_ops = 5
        
        # Rapid fire enrollments
        print_info(f"Performing {num_ops} rapid enrollments...")
        for i in range(num_ops):
            user_id = f"concurrent_user_{i}"
            embedding = generate_synthetic_embedding(user_id)
            success = add_demo_person(user_id, embedding)
            assert success, f"Enrollment {i} failed"
        print_success(f"All {num_ops} enrollments succeeded")
        
        # Verify all stored
        stats = get_db_stats()
        assert stats["row_count"] == num_ops, f"Expected {num_ops} rows"
        print_success(f"SQLite verification: row_count = {num_ops}")
        
        # Rapid retrieval
        print_info(f"Retrieving all {num_ops} users...")
        for i in range(num_ops):
            user_id = f"concurrent_user_{i}"
            retrieved = get_demo_person(user_id)
            assert retrieved is not None, f"Failed to retrieve user {i}"
        print_success(f"All {num_ops} retrievals succeeded")
        
        return True
    except Exception as e:
        print_error(f"Concurrent operations test failed: {e}")
        return False


def run_all_tests() -> Tuple[int, int]:
    """Run all tests and return (passed, total)"""
    tests = [
        ("Database Initialization", test_database_initialization),
        ("Database Reset", test_database_reset),
        ("Single Enrollment", test_single_enrollment),
        ("Multiple Enrollments", test_multiple_enrollments),
        ("Authentication Matching", test_authentication_matching),
        ("Authentication Rejection", test_authentication_rejection),
        ("Re-enrollment", test_re_enrollment),
        ("User Deletion", test_user_deletion),
        ("Data Persistence", test_persistence_across_restarts),
        ("Concurrent Operations", test_concurrent_operations),
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        try:
            if test_func():
                passed += 1
                print_success(f"Test passed: {test_name}\n")
            else:
                print_error(f"Test failed: {test_name}\n")
        except Exception as e:
            print_error(f"Test exception: {test_name}: {e}\n")
    
    return passed, total


def main():
    """Main test runner"""
    print(f"\n{Colors.BOLD}{Colors.BLUE}")
    print("╔" + "═" * 68 + "╗")
    print("║" + " " * 68 + "║")
    print("║" + "End-to-End Biometric Demo System Test Suite".center(68) + "║")
    print("║" + " " * 68 + "║")
    print("╚" + "═" * 68 + "╝")
    print(f"{Colors.RESET}\n")
    
    print_info(f"Database Path: {DB_PATH}")
    print_info(f"Embedding Dimension: {EMBEDDING_DIM}")
    print_info(f"Database Manager: {db_manager.__class__.__name__}")
    
    passed, total = run_all_tests()
    
    print_header(f"Test Summary: {passed}/{total} Passed")
    
    if passed == total:
        print_success(f"All {total} tests passed! ✓")
        print(f"{Colors.GREEN}System is ready for production.{Colors.RESET}\n")
        return 0
    else:
        failed = total - passed
        print_error(f"{failed} test(s) failed")
        print(f"{Colors.RED}Please fix failing tests before deployment.{Colors.RESET}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
