#!/usr/bin/env python3
"""
API-Only Test Suite
Tests all biometric demo endpoints without UI
Validates enrollment, authentication, and database operations
"""

import requests
import json
import time
from pathlib import Path

BASE_URL = "http://localhost:8000"

class APITester:
    def __init__(self):
        self.session = requests.Session()
        self.results = []
        
    def test(self, name, func):
        """Run a test and track result"""
        try:
            result = func()
            status = "✅ PASS" if result else "❌ FAIL"
            self.results.append((name, status, result))
            print(f"{status}: {name}")
            return result
        except Exception as e:
            self.results.append((name, f"❌ FAIL: {str(e)}", False))
            print(f"❌ FAIL: {name} - {str(e)}")
            return False
    
    def check_server(self):
        """Check if server is running"""
        try:
            resp = self.session.get(f"{BASE_URL}/health", timeout=2)
            return resp.status_code == 200
        except:
            return False
    
    def test_health(self):
        """Test health endpoint"""
        resp = self.session.get(f"{BASE_URL}/health")
        data = resp.json()
        return resp.status_code == 200 and data.get("status") == "ok"
    
    def test_enrollment_check(self):
        """Test enrollment check endpoint"""
        resp = self.session.get(f"{BASE_URL}/demo/enrollment/check")
        if resp.status_code != 200:
            return False
        data = resp.json()
        return isinstance(data.get("enrolled"), list)
    
    def test_enrollment_start(self):
        """Test enrollment session start"""
        resp = self.session.post(
            f"{BASE_URL}/demo/enrollment/start",
            json={"user_id": "test_api_user"}
        )
        if resp.status_code != 200:
            return False
        data = resp.json()
        self.session_id = data.get("session_id")
        return bool(self.session_id)
    
    def test_authentication_start(self):
        """Test authentication session start"""
        resp = self.session.post(
            f"{BASE_URL}/demo/authentication/start?user_id=test_api_user"
        )
        # Will fail if user not enrolled, but endpoint should exist
        return resp.status_code in [200, 400]
    
    def test_database_persons(self):
        """Test database persons list"""
        resp = self.session.get(f"{BASE_URL}/demo/database/persons")
        if resp.status_code != 200:
            return False
        data = resp.json()
        return isinstance(data.get("persons"), list)
    
    def test_docs_available(self):
        """Test if Swagger docs are available"""
        resp = self.session.get(f"{BASE_URL}/docs")
        return resp.status_code == 200
    
    def run_all(self):
        """Run all tests"""
        print("\n" + "="*70)
        print("API-ONLY TEST SUITE (No UI Required)")
        print("="*70 + "\n")
        
        # Check server first
        if not self.check_server():
            print("❌ ERROR: Backend server not running on {BASE_URL}")
            print("   Start with: python -m uvicorn api.main:app --port 8000")
            return False
        
        print(f"✅ Backend server responding at {BASE_URL}\n")
        
        # Run tests
        self.test("Health Endpoint", self.test_health)
        self.test("Enrollment Check", self.test_enrollment_check)
        self.test("Enrollment Start", self.test_enrollment_start)
        self.test("Authentication Start", self.test_authentication_start)
        self.test("Database Persons", self.test_database_persons)
        self.test("API Documentation", self.test_docs_available)
        
        # Print summary
        print("\n" + "="*70)
        passed = sum(1 for _, status, _ in self.results if "PASS" in status)
        total = len(self.results)
        print(f"SUMMARY: {passed}/{total} tests passed")
        print("="*70 + "\n")
        
        return passed == total

if __name__ == "__main__":
    tester = APITester()
    success = tester.run_all()
    exit(0 if success else 1)
