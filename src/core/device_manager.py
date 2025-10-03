"""
Device discovery and management functionality.
"""

import os
import json
import re
from typing import List, Optional, Dict, Any
from pathlib import Path

from ..models.device import Device, Partition, DeviceType, PartitionType, FileSystemType
from ..models.device import detect_device_type, detect_partition_type, filesystem_from_string
from ..utils.system import SystemUtils, DeviceUtils


class DeviceManager:
    """Manages device discovery and analysis"""
    
    def __init__(self):
        self._device_cache: Dict[str, Device] = {}
        self._cache_timeout = 30  # Cache devices for 30 seconds
    
    def discover_all_devices(self, force_refresh: bool = False) -> List[Device]:
        """Discover all available storage devices"""
        if force_refresh:
            self._device_cache.clear()
        
        devices = []
        block_devices = DeviceUtils.list_block_devices()
        
        for device_path in block_devices:
            try:
                device = self.analyze_device(device_path)
                if device:
                    devices.append(device)
            except Exception as e:
                # Log error but continue with other devices
                print(f"Warning: Failed to analyze {device_path}: {e}")
                continue
        
        return devices
    
    def discover_bootable_devices(self) -> List[Device]:
        """Discover devices that could be clone sources"""
        all_devices = self.discover_all_devices()
        bootable_devices = []
        
        for device in all_devices:
            # Check if device has boot and root partitions
            has_boot = any(p.partition_type == PartitionType.BOOT or p.is_bootable for p in device.partitions)
            has_root = any(p.partition_type == PartitionType.ROOT or p.mount_point == "/" for p in device.partitions)
            
            if has_boot and has_root:
                bootable_devices.append(device)
            elif len(device.partitions) >= 2:
                # Might be bootable even without clear indicators
                bootable_devices.append(device)
        
        return bootable_devices
    
    def discover_destination_devices(self, exclude: Device = None, min_size_gb: int = 1) -> List[Device]:
        """Discover suitable destination devices"""
        all_devices = self.discover_all_devices()
        destinations = []
        
        for device in all_devices:
            # Skip excluded device
            if exclude and device.path == exclude.path:
                continue
            
            # Skip if too small
            min_size_bytes = min_size_gb * 1024 * 1024 * 1024
            if device.size_bytes < min_size_bytes:
                continue
            
            # Skip if read-only
            if device.read_only:
                continue
            
            # Skip system disks (very important safety check)
            if DeviceUtils.is_system_disk(device.path):
                continue
            
            destinations.append(device)
        
        return destinations
    
    def analyze_device(self, device_path: str) -> Optional[Device]:
        """Perform deep analysis of a device"""
        if device_path in self._device_cache:
            return self._device_cache[device_path]
        
        if not os.path.exists(device_path):
            return None
        
        try:
            # Get basic device information
            device_info = self._get_device_info(device_path)
            if not device_info:
                return None
            
            # Create device object
            device = Device(
                path=device_path,
                name=device_info.get("name", Path(device_path).name),
                size_bytes=device_info.get("size_bytes", 0),
                device_type=device_info.get("device_type", DeviceType.UNKNOWN),
                model=device_info.get("model"),
                vendor=device_info.get("vendor"),
                serial=device_info.get("serial"),
                removable=device_info.get("removable", False),
                read_only=device_info.get("read_only", False)
            )
            
            # Analyze partitions
            device.partitions = self._analyze_partitions(device_path)
            
            # Cache the result
            self._device_cache[device_path] = device
            
            return device
            
        except Exception as e:
            print(f"Error analyzing device {device_path}: {e}")
            return None
    
    def get_current_boot_device(self) -> Optional[Device]:
        """Get the device the system currently boots from"""
        boot_device_path = SystemUtils.get_boot_device()
        if boot_device_path:
            return self.analyze_device(boot_device_path)
        return None
    
    def refresh_device(self, device_path: str) -> Optional[Device]:
        """Refresh cached device information"""
        if device_path in self._device_cache:
            del self._device_cache[device_path]
        return self.analyze_device(device_path)
    
    def _get_device_info(self, device_path: str) -> Optional[Dict[str, Any]]:
        """Get basic device information"""
        try:
            # Use lsblk to get device information
            result = SystemUtils.run_command([
                "lsblk", "-J", "-d", "-o",
                "NAME,SIZE,TYPE,MODEL,VENDOR,SERIAL,HOTPLUG,RM,RO",
                device_path
            ])
            
            data = json.loads(result.stdout)
            if not data.get("blockdevices"):
                return None
            
            device_data = data["blockdevices"][0]
            
            # Parse size
            size_str = device_data.get("size", "0")
            size_bytes = self._parse_size_from_lsblk(size_str)
            
            # Determine device type
            device_type = detect_device_type(device_path, device_data)
            
            return {
                "name": device_data.get("name", ""),
                "size_bytes": size_bytes,
                "device_type": device_type,
                "model": device_data.get("model", "").strip() or None,
                "vendor": device_data.get("vendor", "").strip() or None,
                "serial": device_data.get("serial", "").strip() or None,
                "removable": device_data.get("rm") == "1",
                "read_only": device_data.get("ro") == "1"
            }
            
        except (SystemError, json.JSONDecodeError, KeyError):
            # Fallback to basic information
            return {
                "name": Path(device_path).name,
                "size_bytes": DeviceUtils.get_device_size(device_path),
                "device_type": DeviceType.UNKNOWN,
                "removable": DeviceUtils.is_removable(device_path),
                "read_only": DeviceUtils.is_read_only(device_path)
            }
    
    def _analyze_partitions(self, device_path: str) -> List[Partition]:
        """Analyze partitions on a device"""
        partitions = []
        
        try:
            # Get partition information
            result = SystemUtils.run_command([
                "lsblk", "-J", "-o",
                "NAME,SIZE,START,FSTYPE,LABEL,UUID,PARTUUID,MOUNTPOINT,TYPE",
                device_path
            ])
            
            data = json.loads(result.stdout)
            if not data.get("blockdevices"):
                return partitions
            
            device_data = data["blockdevices"][0]
            children = device_data.get("children", [])
            
            for i, part_data in enumerate(children, 1):
                # Skip if not a partition
                if part_data.get("type") != "part":
                    continue
                
                # Parse partition information
                part_name = part_data.get("name", "")
                part_path = f"/dev/{part_name}"
                
                # Get size and start sector
                size_bytes = self._parse_size_from_lsblk(part_data.get("size", "0"))
                
                # Get filesystem information
                fs_type_str = part_data.get("fstype", "")
                filesystem = filesystem_from_string(fs_type_str) if fs_type_str else FileSystemType.UNKNOWN
                
                # Get mount information
                mount_point = part_data.get("mountpoint")
                is_mounted = mount_point is not None
                
                # Calculate usage if mounted
                used_bytes = 0
                if mount_point:
                    try:
                        total, used, free = SystemUtils.get_filesystem_usage(mount_point)
                        used_bytes = used
                    except:
                        pass
                
                # Determine if bootable (simplified check)
                is_bootable = (
                    filesystem in [FileSystemType.VFAT, FileSystemType.FAT32] and
                    (mount_point == "/boot" or "/boot" in (mount_point or ""))
                )
                
                # Create partition object
                partition = Partition(
                    number=i,
                    device_path=part_path,
                    size_bytes=size_bytes,
                    start_sector=0,  # Would need parted for accurate start sector
                    end_sector=0,    # Would need parted for accurate end sector
                    filesystem=filesystem,
                    label=part_data.get("label") or None,
                    uuid=part_data.get("uuid") or None,
                    partuuid=part_data.get("partuuid") or None,
                    mount_point=mount_point,
                    used_bytes=used_bytes,
                    is_bootable=is_bootable,
                    is_mounted=is_mounted
                )
                
                # Determine partition type
                partition.partition_type = detect_partition_type(partition, part_data)
                
                partitions.append(partition)
                
        except (SystemError, json.JSONDecodeError, KeyError) as e:
            print(f"Warning: Could not analyze partitions for {device_path}: {e}")
        
        return partitions
    
    def _parse_size_from_lsblk(self, size_str: str) -> int:
        """Parse size string from lsblk output"""
        if not size_str:
            return 0
        
        # Remove any whitespace
        size_str = size_str.strip()
        
        # Extract number and unit
        match = re.match(r'^(\d+(?:\.\d+)?)\s*([A-Z]*)$', size_str.upper())
        if not match:
            return 0
        
        number = float(match.group(1))
        unit = match.group(2) or "B"
        
        # Convert to bytes
        multipliers = {
            "B": 1,
            "K": 1024,
            "M": 1024**2,
            "G": 1024**3,
            "T": 1024**4,
        }
        
        multiplier = multipliers.get(unit, 1)
        return int(number * multiplier)
    
    def validate_device_access(self, device: Device) -> List[str]:
        """Validate that we can access the device properly"""
        issues = []
        
        # Check if device exists
        if not os.path.exists(device.path):
            issues.append(f"Device {device.path} does not exist")
            return issues
        
        # Check read access
        try:
            with open(device.path, 'rb') as f:
                f.read(512)
        except PermissionError:
            issues.append("Insufficient permissions to read device")
        except OSError as e:
            issues.append(f"Cannot read device: {e}")
        
        # Check if device is busy
        if any(p.is_mounted for p in device.partitions):
            mounted_parts = [p.name for p in device.partitions if p.is_mounted]
            issues.append(f"Device has mounted partitions: {', '.join(mounted_parts)}")
        
        return issues
    
    def get_device_warnings(self, device: Device) -> List[str]:
        """Get warnings about device suitability"""
        warnings = []
        
        # Check if device is system disk
        if DeviceUtils.is_system_disk(device.path):
            warnings.append("This appears to be a system disk - NEVER use as clone destination")
        
        # Check if device is very small
        if device.size_bytes < 1024 * 1024 * 1024:  # Less than 1GB
            warnings.append("Device is very small - may not be suitable")
        
        # Check if device is read-only
        if device.read_only:
            warnings.append("Device is read-only")
        
        # Check for existing data
        if device.partitions:
            warnings.append(f"Device has {len(device.partitions)} existing partitions that will be erased")
        
        return warnings
