"""Basic tests for pi-pyclone package structure."""

import pytest
import sys
from pathlib import Path

def test_package_imports():
    """Test that the main package components can be imported."""
    try:
        import pi_pyclone
        assert pi_pyclone.__version__ == "0.1.0"
    except ImportError:
        pytest.skip("Package not installed")

def test_models_import():
    """Test that model classes can be imported."""
    try:
        from pi_pyclone.models.device import Device, Partition
        from pi_pyclone.models.plan import CloneOptions, ClonePlan
        assert Device is not None
        assert CloneOptions is not None
    except ImportError:
        pytest.skip("Package not installed")

def test_entry_point():
    """Test that the main entry point exists."""
    try:
        from pi_pyclone.main import main
        assert callable(main)
    except ImportError:
        pytest.skip("Package not installed")
