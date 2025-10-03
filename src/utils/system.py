"""
System utilities for device management, mounting, and system operations.
"""

import os
import subprocess
import shutil
import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import psutil
import time


class SystemError(Exception):
    """Exception for system operation errors"""
    pass


class SystemUtils:
    """Utilities for system operations"""
    
    @staticmethod
    def run_command(command: List[str], check: bool = True, timeout: int = 30) -> subprocess.CompletedProcess:
        """Run a system command safely"""
        try:
            result = subprocess.run(
                command,
                check=check,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result
        except subprocess.CalledProcessError as e:
            raise SystemError(f"Command failed: {' '.join(command)}\nError: {e.stderr}")
        except subprocess.TimeoutExpired:
            raise SystemError(f"Command timed out: {' '.join(command)}")
    
    @staticmethod
    def is_root() -> bool:
        """Check if running as root"""
        return os.geteuid() == 0
    
    @staticmethod
    def ensure_root():
        """Ensure running as root, raise exception if not"""
        if not SystemUtils.is_root():
            raise SystemError("This operation requires root privileges")
    
    @staticmethod
    def get_mount_points() -> Dict[str, str]:
        """Get current mount points"""
        mount_points = {}
        try:
            with open('/proc/mounts', 'r') as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2:
                        device = parts[0]
                        mount_point = parts[1]
                        mount_points[device] = mount_point
        except IOError:
            pass
        return mount_points
    
    @staticmethod
    def is_mounted(device_path: str) -> bool:
        """Check if device is mounted"""
        mount_points = SystemUtils.get_mount_points()
        return device_path in mount_points
    
    @staticmethod
    def get_mount_point(device_path: str) -> Optional[str]:
        """Get mount point for device"""
        mount_points = SystemUtils.get_mount_points()
        return mount_points.get(device_path)
    
    @staticmethod
    def mount_device(device_path: str, mount_point: str, fs_type: str = None, options: List[str] = None) -> bool:
        """Mount a device"""
        SystemUtils.ensure_root()
        
        # Create mount point if it doesn't exist
        Path(mount_point).mkdir(parents=True, exist_ok=True)
        
        # Build mount command
        cmd = ["mount"]
        if fs_type:
            cmd.extend(["-t", fs_type])
        if options:
            cmd.extend(["-o", ",".join(options)])
        cmd.extend([device_path, mount_point])
        
        try:
            SystemUtils.run_command(cmd)
            return True
        except SystemError:
            return False
    
    @staticmethod
    def unmount_device(mount_point: str, force: bool = False) -> bool:
        """Unmount a device"""
        SystemUtils.ensure_root()
        
        cmd = ["umount"]
        if force:
            cmd.append("-f")
        cmd.append(mount_point)
        
        try:
            SystemUtils.run_command(cmd)
            return True
        except SystemError:
            return False
    
    @staticmethod
    def sync_filesystems():
        """Sync all filesystems"""
        SystemUtils.run_command(["sync"])
    
    @staticmethod
    def get_device_info(device_path: str) -> Dict[str, Any]:
        """Get detailed device information using lsblk"""
        try:
            result = SystemUtils.run_command([
                "lsblk", "-J", "-o", 
                "NAME,SIZE,TYPE,MOUNTPOINT,FSTYPE,LABEL,UUID,PARTUUID,MODEL,VENDOR,SERIAL,HOTPLUG,RM",
                device_path
            ])
            data = json.loads(result.stdout)
            return data
        except (SystemError, json.JSONDecodeError):
            return {}
    
    @staticmethod
    def get_filesystem_usage(mount_point: str) -> Tuple[int, int, int]:
        """Get filesystem usage (total, used, free) in bytes"""
        try:
            stat = shutil.disk_usage(mount_point)
            return stat.total, stat.total - stat.free, stat.free
        except OSError:
            return 0, 0, 0
    
    @staticmethod
    def get_boot_device() -> Optional[str]:
        """Get the current boot device"""
        try:
            # Check /proc/cmdline for root device
            with open('/proc/cmdline', 'r') as f:
                cmdline = f.read().strip()
            
            # Look for root= parameter
            root_match = re.search(r'root=([^\s]+)', cmdline)
            if root_match:
                root_spec = root_match.group(1)
                
                # Handle PARTUUID
                if root_spec.startswith('PARTUUID='):
                    partuuid = root_spec[9:]
                    result = SystemUtils.run_command([
                        "lsblk", "-o", "NAME,PARTUUID", "-n"
                    ])
                    for line in result.stdout.strip().split('\n'):
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] == partuuid:
                            device_name = parts[0].strip()
                            # Extract base device (remove partition number)
                            if device_name.startswith('├─') or device_name.startswith('└─'):
                                device_name = device_name[2:]
                            
                            # Convert partition name to base device
                            if 'p' in device_name and device_name[-1].isdigit():
                                base_device = device_name.rsplit('p', 1)[0]
                            elif device_name[-1].isdigit():
                                base_device = device_name.rstrip('0123456789')
                            else:
                                base_device = device_name
                            
                            return f"/dev/{base_device}"
                
                # Handle direct device reference
                elif root_spec.startswith('/dev/'):
                    # Extract base device from partition
                    device_name = root_spec[5:]  # Remove /dev/
                    if 'p' in device_name and device_name[-1].isdigit():
                        base_device = device_name.rsplit('p', 1)[0]
                    elif device_name[-1].isdigit():
                        base_device = device_name.rstrip('0123456789')
                    else:
                        base_device = device_name
                    
                    return f"/dev/{base_device}"
            
            # Fallback: check what's mounted on /
            mount_points = SystemUtils.get_mount_points()
            for device, mount_point in mount_points.items():
                if mount_point == '/':
                    # Extract base device
                    device_name = device.replace('/dev/', '')
                    if 'p' in device_name and device_name[-1].isdigit():
                        base_device = device_name.rsplit('p', 1)[0]
                    elif device_name[-1].isdigit():
                        base_device = device_name.rstrip('0123456789')
                    else:
                        base_device = device_name
                    
                    return f"/dev/{base_device}"
                    
        except (IOError, SystemError):
            pass
        
        return None
    
    @staticmethod
    def probe_partition_table(device_path: str):
        """Force kernel to re-read partition table"""
        SystemUtils.ensure_root()
        try:
            SystemUtils.run_command(["partprobe", device_path])
            time.sleep(2)  # Give kernel time to process
        except SystemError:
            # Try alternative method
            try:
                SystemUtils.run_command(["blockdev", "--rereadpt", device_path])
                time.sleep(2)
            except SystemError:
                pass


class DeviceUtils:
    """Utilities for device discovery and management"""
    
    @staticmethod
    def list_block_devices() -> List[str]:
        """List all block devices"""
        devices = []
        try:
            result = SystemUtils.run_command(["lsblk", "-d", "-n", "-o", "NAME"])
            for line in result.stdout.strip().split('\n'):
                device_name = line.strip()
                if device_name:
                    devices.append(f"/dev/{device_name}")
        except SystemError:
            pass
        return devices
    
    @staticmethod
    def is_removable(device_path: str) -> bool:
        """Check if device is removable"""
        device_name = device_path.replace('/dev/', '')
        try:
            with open(f'/sys/block/{device_name}/removable', 'r') as f:
                return f.read().strip() == '1'
        except IOError:
            return False
    
    @staticmethod
    def is_read_only(device_path: str) -> bool:
        """Check if device is read-only"""
        device_name = device_path.replace('/dev/', '')
        try:
            with open(f'/sys/block/{device_name}/ro', 'r') as f:
                return f.read().strip() == '1'
        except IOError:
            return False
    
    @staticmethod
    def get_device_size(device_path: str) -> int:
        """Get device size in bytes"""
        try:
            result = SystemUtils.run_command([
                "blockdev", "--getsize64", device_path
            ])
            return int(result.stdout.strip())
        except (SystemError, ValueError):
            return 0
    
    @staticmethod
    def is_system_disk(device_path: str) -> bool:
        """Check if device contains system partitions"""
        # Check if any partition is mounted on critical mount points
        critical_mounts = ['/', '/boot', '/home', '/usr', '/var']
        
        try:
            result = SystemUtils.run_command([
                "lsblk", "-n", "-o", "NAME,MOUNTPOINT", device_path
            ])
            
            for line in result.stdout.strip().split('\n'):
                parts = line.split()
                if len(parts) >= 2:
                    mount_point = parts[1]
                    if mount_point in critical_mounts:
                        return True
                        
        except SystemError:
            pass
        
        return False
    
    @staticmethod
    def get_partition_list(device_path: str) -> List[str]:
        """Get list of partitions for a device"""
        partitions = []
        try:
            result = SystemUtils.run_command([
                "lsblk", "-n", "-o", "NAME", device_path
            ])
            
            device_name = device_path.replace('/dev/', '')
            for line in result.stdout.strip().split('\n'):
                part_name = line.strip()
                if part_name and part_name != device_name:
                    # Remove tree characters if present
                    if part_name.startswith('├─') or part_name.startswith('└─'):
                        part_name = part_name[2:]
                    partitions.append(f"/dev/{part_name}")
                    
        except SystemError:
            pass
        
        return partitions


class FileSystemUtils:
    """Utilities for filesystem operations"""
    
    @staticmethod
    def create_filesystem(device_path: str, fs_type: str, label: str = None, options: List[str] = None) -> bool:
        """Create filesystem on device"""
        SystemUtils.ensure_root()
        
        cmd = ["mkfs", "-t", fs_type]
        
        # Add label if specified
        if label:
            if fs_type in ["vfat", "fat32", "fat16"]:
                cmd.extend(["-n", label])
            elif fs_type in ["ext2", "ext3", "ext4"]:
                cmd.extend(["-L", label])
            elif fs_type == "ntfs":
                cmd.extend(["-L", label])
        
        # Add additional options
        if options:
            cmd.extend(options)
        
        cmd.append(device_path)
        
        try:
            SystemUtils.run_command(cmd, timeout=300)  # Longer timeout for formatting
            return True
        except SystemError:
            return False
    
    @staticmethod
    def set_filesystem_label(device_path: str, fs_type: str, label: str) -> bool:
        """Set filesystem label"""
        SystemUtils.ensure_root()
        
        try:
            if fs_type in ["ext2", "ext3", "ext4"]:
                SystemUtils.run_command(["e2label", device_path, label])
            elif fs_type in ["vfat", "fat32", "fat16"]:
                SystemUtils.run_command(["fatlabel", device_path, label])
            elif fs_type == "ntfs":
                SystemUtils.run_command(["ntfslabel", device_path, label])
            else:
                return False
            return True
        except SystemError:
            return False
    
    @staticmethod
    def check_filesystem(device_path: str, fs_type: str, fix_errors: bool = False) -> bool:
        """Check filesystem for errors"""
        SystemUtils.ensure_root()
        
        try:
            if fs_type in ["ext2", "ext3", "ext4"]:
                cmd = ["e2fsck"]
                if fix_errors:
                    cmd.append("-p")  # Automatically fix
                else:
                    cmd.append("-n")  # No changes, check only
                cmd.append(device_path)
                
            elif fs_type in ["vfat", "fat32", "fat16"]:
                cmd = ["fsck.fat"]
                if fix_errors:
                    cmd.append("-a")  # Automatically fix
                else:
                    cmd.append("-r")  # Read-only check
                cmd.append(device_path)
            else:
                return True  # Assume OK for unsupported filesystems
            
            result = SystemUtils.run_command(cmd, check=False)
            return result.returncode in [0, 1]  # 0 = no errors, 1 = errors corrected
            
        except SystemError:
            return False
