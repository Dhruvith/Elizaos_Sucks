#!/usr/bin/env python3
"""Test runner for the Arbitrage Agent."""

import sys
import subprocess
import os
from pathlib import Path


def run_tests():
    """Run all tests."""
    print("🧪 Running Arbitrage Agent Tests...")
    print("=" * 50)
    
    # Set environment variables for testing
    test_env = os.environ.copy()
    test_env.update({
        "DATABASE_URL": "sqlite:///test.db",
        "REDIS_URL": "redis://localhost:6379/1",
        "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
        "SECRET_KEY": "test-secret-key-for-testing-only",
        "ENCRYPTION_KEY": "test-encryption-key-for-testing-only",
        "OPENAI_API_KEY": "test-openai-key",
        "BOOKMAKER_A_API_KEY": "test-bookmaker-a-key",
        "BOOKMAKER_B_API_KEY": "test-bookmaker-b-key",
        "DEBUG": "true"
    })
    
    try:
        # Run pytest
        result = subprocess.run([
            sys.executable, "-m", "pytest", 
            "tests/", 
            "-v", 
            "--tb=short",
            "--cov=arbitrage_agent",
            "--cov-report=html",
            "--cov-report=term"
        ], env=test_env, check=True)
        
        print("✅ All tests passed!")
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Tests failed with exit code {e.returncode}")
        return False
    except FileNotFoundError:
        print("❌ pytest not found. Install with: pip install pytest pytest-cov")
        return False


def run_linting():
    """Run code linting."""
    print("\n🔍 Running Code Linting...")
    print("=" * 50)
    
    try:
        # Run black
        print("Running black...")
        subprocess.run([sys.executable, "-m", "black", "--check", "arbitrage_agent/"], 
                      check=True, capture_output=True)
        print("✅ Black formatting check passed")
        
        # Run isort
        print("Running isort...")
        subprocess.run([sys.executable, "-m", "isort", "--check-only", "arbitrage_agent/"], 
                      check=True, capture_output=True)
        print("✅ Import sorting check passed")
        
        # Run mypy
        print("Running mypy...")
        subprocess.run([sys.executable, "-m", "mypy", "arbitrage_agent/"], 
                      check=True, capture_output=True)
        print("✅ Type checking passed")
        
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Linting failed: {e}")
        return False
    except FileNotFoundError as e:
        print(f"❌ Linting tool not found: {e}")
        return False


def main():
    """Main test runner function."""
    success = True
    
    # Run linting first
    if not run_linting():
        success = False
    
    # Run tests
    if not run_tests():
        success = False
    
    print("\n" + "=" * 50)
    if success:
        print("✅ All checks passed!")
        sys.exit(0)
    else:
        print("❌ Some checks failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()
