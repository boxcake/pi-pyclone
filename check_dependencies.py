#!/usr/bin/env python3
"""
Dependency validation script for pi-pyclone
Checks that all required Python packages and system tools are available
"""

import sys
import subprocess
import importlib.util
from typing import List, Tuple

def check_python_dependencies() -> Tuple[List[str], List[str]]:
    """Check Python package dependencies"""
    required_packages = [
        'rich',
        'click', 
        'psutil',
        'yaml',  # pyyaml imports as 'yaml'
    ]
    
    available = []
    missing = []
    
    for package in required_packages:
        try:
            spec = importlib.util.find_spec(package)
            if spec is not None:
                available.append(package)
            else:
                missing.append(package)
        except ImportError:
            missing.append(package)
    
    return available, missing

def check_system_tools() -> Tuple[List[str], List[str]]:
    """Check required system tools"""
    required_tools = [
        'lsblk',      # List block devices
        'mount',      # Mount filesystems
        'umount',     # Unmount filesystems
        'sync',       # Sync filesystems
        'blockdev',   # Block device utilities
        'partprobe',  # Update partition tables
        'mkfs.ext4',  # Make ext4 filesystem
        'mkfs.vfat',  # Make FAT filesystem
        'e2fsck',     # Check ext2/3/4 filesystems
        'fsck.fat',   # Check FAT filesystems
        'e2label',    # Set ext2/3/4 labels
        'fatlabel',   # Set FAT labels
    ]
    
    available = []
    missing = []
    
    for tool in required_tools:
        try:
            result = subprocess.run(
                ['which', tool], 
                capture_output=True, 
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                available.append(tool)
            else:
                missing.append(tool)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            missing.append(tool)
    
    return available, missing

def print_results(title: str, available: List[str], missing: List[str]):
    """Print formatted results"""
    print(f"\n{title}:")
    print("=" * len(title))
    
    if available:
        print(f"✓ Available ({len(available)}):")
        for item in sorted(available):
            print(f"  • {item}")
    
    if missing:
        print(f"\n✗ Missing ({len(missing)}):")
        for item in sorted(missing):
            print(f"  • {item}")
    
    if not missing:
        print("✓ All dependencies satisfied!")

def suggest_installation(missing_packages: List[str], missing_tools: List[str]):
    """Suggest installation commands for missing dependencies"""
    if missing_packages:
        print(f"\nTo install missing Python packages:")
        print(f"  pip install {' '.join(missing_packages)}")
    
    if missing_tools:
        print(f"\nTo install missing system tools:")
        print(f"  # Debian/Ubuntu/Raspberry Pi OS:")
        print(f"  sudo apt update")
        print(f"  sudo apt install util-linux e2fsprogs dosfstools parted coreutils")
        print(f"  ")
        print(f"  # CentOS/RHEL/Fedora:")
        print(f"  sudo dnf install util-linux e2fsprogs dosfstools parted coreutils")

def main():
    """Main validation function"""
    print("Pi-PyClone Dependency Validator")
    print("=" * 35)
    
    # Check Python version
    python_version = sys.version_info
    print(f"Python version: {python_version.major}.{python_version.minor}.{python_version.micro}")
    
    if python_version < (3, 8):
        print("✗ ERROR: Python 3.8+ required")
        sys.exit(1)
    else:
        print("✓ Python version OK")
    
    # Check Python dependencies
    py_available, py_missing = check_python_dependencies()
    print_results("Python Dependencies", py_available, py_missing)
    
    # Check system tools
    sys_available, sys_missing = check_system_tools()
    print_results("System Tools", sys_available, sys_missing)
    
    # Summary and suggestions
    total_missing = len(py_missing) + len(sys_missing)
    
    if total_missing == 0:
        print(f"\n🎉 All dependencies satisfied! Pi-PyClone should work correctly.")
        sys.exit(0)
    else:
        print(f"\n⚠️  {total_missing} dependencies missing.")
        suggest_installation(py_missing, sys_missing)
        sys.exit(1)

if __name__ == "__main__":
    main()
