"""Test configuration for pytest."""

import pytest
import sys
from pathlib import Path

# Add the package to Python path for testing
sys.path.insert(0, str(Path(__file__).parent.parent))

# Test fixtures and configuration
@pytest.fixture
def mock_device_data():
    """Sample device data for testing."""
    return {
        "name": "sda",
        "size_bytes": 64 * 1024 * 1024 * 1024,  # 64GB
        "device_type": "usb",
        "model": "SanDisk Ultra",
        "vendor": "SanDisk",
        "removable": True,
        "read_only": False
    }

@pytest.fixture
def mock_partition_data():
    """Sample partition data for testing."""
    return {
        "name": "sda1",
        "size": "60G",
        "fstype": "ext4",
        "label": "rootfs",
        "uuid": "12345678-1234-5678-9abc-123456789012",
        "partuuid": "87654321-4321-8765-cba9-876543210987",
        "mountpoint": "/",
        "type": "part"
    }

# Skip tests that require root privileges
requires_root = pytest.mark.skipif(
    not hasattr(pytest, "_called_from_test") and os.geteuid() != 0,
    reason="requires root privileges"
)

# Skip tests that require actual hardware
requires_hardware = pytest.mark.skipif(
    True,  # Always skip in CI/testing environment
    reason="requires actual hardware devices"
)
