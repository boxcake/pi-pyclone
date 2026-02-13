"""
Data models for devices, partitions, and clone operations.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict, Any
from pathlib import Path
import re


class DeviceType(Enum):
    """Types of storage devices"""
    SD_CARD = "sd_card"
    NVME = "nvme"
    USB = "usb"
    SATA = "sata"
    EMMC = "emmc"
    UNKNOWN = "unknown"


class PartitionType(Enum):
    """Types of partitions"""
    BOOT = "boot"
    ROOT = "root"
    SWAP = "swap"
    DATA = "data"
    EXTENDED = "extended"
    UNKNOWN = "unknown"


class FileSystemType(Enum):
    """Supported filesystem types"""
    VFAT = "vfat"
    FAT32 = "fat32"
    FAT16 = "fat16"
    EXT2 = "ext2"
    EXT3 = "ext3"
    EXT4 = "ext4"
    NTFS = "ntfs"
    SWAP = "swap"
    UNKNOWN = "unknown"


@dataclass
class Partition:
    """Represents a disk partition"""
    number: int
    device_path: str
    size_bytes: int
    start_sector: int
    end_sector: int
    filesystem: FileSystemType
    label: Optional[str] = None
    uuid: Optional[str] = None
    partuuid: Optional[str] = None
    mount_point: Optional[str] = None
    used_bytes: int = 0
    partition_type: PartitionType = PartitionType.UNKNOWN
    is_bootable: bool = False
    is_mounted: bool = False
    
    @property
    def size_human(self) -> str:
        """Human-readable size string"""
        return format_bytes(self.size_bytes)
    
    @property
    def used_human(self) -> str:
        """Human-readable used space string"""
        return format_bytes(self.used_bytes)
    
    @property
    def usage_percent(self) -> float:
        """Usage percentage (0-100)"""
        if self.size_bytes == 0:
            return 0.0
        return (self.used_bytes / self.size_bytes) * 100
    
    @property
    def free_bytes(self) -> int:
        """Free space in bytes"""
        return max(0, self.size_bytes - self.used_bytes)
    
    @property
    def name(self) -> str:
        """Partition name (e.g., sda1, mmcblk0p1)"""
        return Path(self.device_path).name


@dataclass
class Device:
    """Represents a storage device"""
    path: str
    name: str
    size_bytes: int
    device_type: DeviceType
    model: Optional[str] = None
    vendor: Optional[str] = None
    serial: Optional[str] = None
    removable: bool = False
    read_only: bool = False
    partitions: List[Partition] = field(default_factory=list)
    
    @property
    def size_human(self) -> str:
        """Human-readable size string"""
        return format_bytes(self.size_bytes)
    
    @property
    def display_name(self) -> str:
        """User-friendly display name"""
        parts = [self.name]
        if self.model:
            parts.append(self.model)
        if self.vendor and self.vendor not in (self.model or ""):
            parts.append(self.vendor)
        parts.append(f"({self.size_human})")
        return " ".join(parts)
    
    @property
    def is_sd_card(self) -> bool:
        """True if this is an SD card"""
        return self.device_type == DeviceType.SD_CARD
    
    @property
    def is_nvme(self) -> bool:
        """True if this is an NVMe device"""
        return self.device_type == DeviceType.NVME
    
    @property
    def is_usb(self) -> bool:
        """True if this is a USB device"""
        return self.device_type == DeviceType.USB
    
    def get_partition(self, number: int) -> Optional[Partition]:
        """Get partition by number"""
        for partition in self.partitions:
            if partition.number == number:
                return partition
        return None
    
    def get_boot_partition(self) -> Optional[Partition]:
        """Get the boot partition"""
        for partition in self.partitions:
            if partition.partition_type == PartitionType.BOOT or partition.is_bootable:
                return partition
        return None
    
    def get_root_partition(self) -> Optional[Partition]:
        """Get the root partition"""
        for partition in self.partitions:
            if partition.partition_type == PartitionType.ROOT or partition.mount_point == "/":
                return partition
        return None
    
    @property
    def total_used_bytes(self) -> int:
        """Total used space across all partitions"""
        return sum(p.used_bytes for p in self.partitions)
    
    @property
    def available_space_bytes(self) -> int:
        """Available unpartitioned space"""
        partitioned_space = sum(p.size_bytes for p in self.partitions)
        return max(0, self.size_bytes - partitioned_space)
    
    @property
    def available_space_human(self) -> str:
        """Human-readable available space"""
        return format_bytes(self.available_space_bytes)


def format_bytes(bytes_value: int) -> str:
    """Format bytes into human-readable string"""
    if bytes_value == 0:
        return "0 B"
    
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    unit_index = 0
    size = float(bytes_value)
    
    while size >= 1024 and unit_index < len(units) - 1:
        size /= 1024
        unit_index += 1
    
    if unit_index == 0:
        return f"{int(size)} {units[unit_index]}"
    else:
        return f"{size:.1f} {units[unit_index]}"


def parse_size(size_str: str) -> int:
    """Parse human-readable size string to bytes"""
    size_str = size_str.strip().upper()
    
    # Extract number and unit
    match = re.match(r'^(\d+(?:\.\d+)?)\s*([A-Z]*)$', size_str)
    if not match:
        raise ValueError(f"Invalid size format: {size_str}")
    
    number = float(match.group(1))
    unit = match.group(2) or "B"
    
    # Convert to bytes
    multipliers = {
        "B": 1,
        "K": 1024, "KB": 1024,
        "M": 1024**2, "MB": 1024**2,
        "G": 1024**3, "GB": 1024**3,
        "T": 1024**4, "TB": 1024**4,
    }
    
    if unit not in multipliers:
        raise ValueError(f"Unknown unit: {unit}")
    
    return int(number * multipliers[unit])


def detect_device_type(device_path: str, device_info: Dict[str, Any]) -> DeviceType:
    """Detect device type from path and system information"""
    path_lower = device_path.lower()
    
    if "mmcblk" in path_lower:
        return DeviceType.SD_CARD
    elif "nvme" in path_lower:
        return DeviceType.NVME
    elif device_info.get("removable", False):
        return DeviceType.USB
    elif "sata" in str(device_info.get("transport", "")).lower():
        return DeviceType.SATA
    elif "emmc" in path_lower:
        return DeviceType.EMMC
    else:
        return DeviceType.UNKNOWN


def detect_partition_type(partition: Partition, mount_info: Dict[str, Any]) -> PartitionType:
    """Detect partition type from filesystem and mount information"""
    if partition.mount_point == "/":
        return PartitionType.ROOT
    elif partition.mount_point and "/boot" in partition.mount_point:
        return PartitionType.BOOT
    elif partition.filesystem == FileSystemType.SWAP:
        return PartitionType.SWAP
    elif partition.is_bootable and partition.filesystem in [FileSystemType.VFAT, FileSystemType.FAT32]:
        return PartitionType.BOOT
    else:
        return PartitionType.UNKNOWN


def filesystem_from_string(fs_string: str) -> FileSystemType:
    """Convert filesystem string to enum"""
    fs_map = {
        "vfat": FileSystemType.VFAT,
        "fat32": FileSystemType.FAT32,
        "fat16": FileSystemType.FAT16,
        "ext2": FileSystemType.EXT2,
        "ext3": FileSystemType.EXT3,
        "ext4": FileSystemType.EXT4,
        "ntfs": FileSystemType.NTFS,
        "swap": FileSystemType.SWAP,
    }
    return fs_map.get(fs_string.lower(), FileSystemType.UNKNOWN)
