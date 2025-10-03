"""Tests for device models and data structures."""

import pytest
from pi_pyclone.models.device import (
    Device, Partition, DeviceType, PartitionType, FileSystemType,
    format_bytes, parse_size, detect_device_type, filesystem_from_string
)


class TestDeviceModel:
    """Test the Device model class."""
    
    def test_device_creation(self):
        """Test basic device creation."""
        device = Device(
            path="/dev/sda",
            name="sda",
            size_bytes=64 * 1024**3,  # 64GB
            device_type=DeviceType.USB,
            model="Test Drive",
            removable=True
        )
        
        assert device.path == "/dev/sda"
        assert device.name == "sda"
        assert device.size_bytes == 64 * 1024**3
        assert device.device_type == DeviceType.USB
        assert device.is_usb is True
        assert device.is_sd_card is False
        assert device.is_nvme is False
    
    def test_device_display_name(self):
        """Test device display name generation."""
        device = Device(
            path="/dev/sda",
            name="sda",
            size_bytes=64 * 1024**3,
            device_type=DeviceType.USB,
            model="SanDisk Ultra",
            vendor="SanDisk"
        )
        
        display_name = device.display_name
        assert "sda" in display_name
        assert "SanDisk Ultra" in display_name
        assert "64.0 GB" in display_name
    
    def test_device_size_human(self):
        """Test human-readable size formatting."""
        device = Device(
            path="/dev/sda",
            name="sda", 
            size_bytes=1024**3,  # 1GB
            device_type=DeviceType.USB
        )
        
        assert device.size_human == "1.0 GB"
    
    def test_partition_methods(self):
        """Test device partition helper methods."""
        device = Device(
            path="/dev/sda",
            name="sda",
            size_bytes=64 * 1024**3,
            device_type=DeviceType.USB
        )
        
        # Add test partitions
        boot_partition = Partition(
            number=1,
            device_path="/dev/sda1",
            size_bytes=256 * 1024**2,  # 256MB
            start_sector=2048,
            end_sector=526335,
            filesystem=FileSystemType.VFAT,
            partition_type=PartitionType.BOOT,
            is_bootable=True
        )
        
        root_partition = Partition(
            number=2,
            device_path="/dev/sda2",
            size_bytes=63 * 1024**3,  # 63GB
            start_sector=526336,
            end_sector=134217727,
            filesystem=FileSystemType.EXT4,
            partition_type=PartitionType.ROOT,
            mount_point="/"
        )
        
        device.partitions = [boot_partition, root_partition]
        
        # Test helper methods
        assert device.get_partition(1) == boot_partition
        assert device.get_partition(3) is None
        assert device.get_boot_partition() == boot_partition
        assert device.get_root_partition() == root_partition


class TestPartitionModel:
    """Test the Partition model class."""
    
    def test_partition_creation(self):
        """Test basic partition creation."""
        partition = Partition(
            number=1,
            device_path="/dev/sda1",
            size_bytes=256 * 1024**2,  # 256MB
            start_sector=2048,
            end_sector=526335,
            filesystem=FileSystemType.VFAT,
            label="BOOT",
            uuid="1234-5678",
            mount_point="/boot"
        )
        
        assert partition.number == 1
        assert partition.device_path == "/dev/sda1"
        assert partition.filesystem == FileSystemType.VFAT
        assert partition.name == "sda1"
    
    def test_partition_properties(self):
        """Test partition calculated properties."""
        partition = Partition(
            number=2,
            device_path="/dev/sda2",
            size_bytes=10 * 1024**3,  # 10GB
            start_sector=526336,
            end_sector=21495807,
            filesystem=FileSystemType.EXT4,
            used_bytes=6 * 1024**3   # 6GB used
        )
        
        assert partition.size_human == "10.0 GB"
        assert partition.used_human == "6.0 GB"
        assert partition.usage_percent == 60.0
        assert partition.free_bytes == 4 * 1024**3  # 4GB free


class TestUtilityFunctions:
    """Test utility functions for device handling."""
    
    def test_format_bytes(self):
        """Test byte formatting function."""
        assert format_bytes(0) == "0 B"
        assert format_bytes(512) == "512 B"
        assert format_bytes(1024) == "1.0 KB"
        assert format_bytes(1024**2) == "1.0 MB"
        assert format_bytes(1024**3) == "1.0 GB"
        assert format_bytes(1024**4) == "1.0 TB"
        assert format_bytes(1536) == "1.5 KB"  # 1.5 KB
    
    def test_parse_size(self):
        """Test size parsing function."""
        assert parse_size("1024") == 1024
        assert parse_size("1K") == 1024
        assert parse_size("1KB") == 1024
        assert parse_size("1M") == 1024**2
        assert parse_size("1MB") == 1024**2
        assert parse_size("1G") == 1024**3
        assert parse_size("1GB") == 1024**3
        assert parse_size("1.5GB") == int(1.5 * 1024**3)
        
        # Test case insensitive
        assert parse_size("1gb") == 1024**3
        assert parse_size("1Gb") == 1024**3
        
        # Test with spaces
        assert parse_size("1 GB") == 1024**3
        assert parse_size(" 2 MB ") == 2 * 1024**2
    
    def test_parse_size_invalid(self):
        """Test size parsing with invalid input."""
        with pytest.raises(ValueError):
            parse_size("invalid")
        
        with pytest.raises(ValueError):
            parse_size("1XB")  # Invalid unit
        
        with pytest.raises(ValueError):
            parse_size("")
    
    def test_detect_device_type(self):
        """Test device type detection."""
        # Test SD card detection
        assert detect_device_type("/dev/mmcblk0", {}) == DeviceType.SD_CARD
        assert detect_device_type("/dev/mmcblk1", {}) == DeviceType.SD_CARD
        
        # Test NVMe detection
        assert detect_device_type("/dev/nvme0n1", {}) == DeviceType.NVME
        assert detect_device_type("/dev/nvme1n1", {}) == DeviceType.NVME
        
        # Test removable device detection
        assert detect_device_type("/dev/sda", {"removable": True}) == DeviceType.USB
        
        # Test SATA detection
        assert detect_device_type("/dev/sda", {"transport": "sata"}) == DeviceType.SATA
        
        # Test eMMC detection
        assert detect_device_type("/dev/mmcblk0boot0", {}) == DeviceType.SD_CARD
    
    def test_filesystem_from_string(self):
        """Test filesystem type parsing."""
        assert filesystem_from_string("ext4") == FileSystemType.EXT4
        assert filesystem_from_string("EXT4") == FileSystemType.EXT4
        assert filesystem_from_string("vfat") == FileSystemType.VFAT
        assert filesystem_from_string("fat32") == FileSystemType.FAT32
        assert filesystem_from_string("ntfs") == FileSystemType.NTFS
        assert filesystem_from_string("swap") == FileSystemType.SWAP
        assert filesystem_from_string("unknown") == FileSystemType.UNKNOWN
        assert filesystem_from_string("") == FileSystemType.UNKNOWN


class TestEnums:
    """Test enum definitions and behavior."""
    
    def test_device_type_enum(self):
        """Test DeviceType enum."""
        assert DeviceType.SD_CARD.value == "sd_card"
        assert DeviceType.NVME.value == "nvme"
        assert DeviceType.USB.value == "usb"
        assert DeviceType.SATA.value == "sata"
        assert DeviceType.UNKNOWN.value == "unknown"
    
    def test_partition_type_enum(self):
        """Test PartitionType enum."""
        assert PartitionType.BOOT.value == "boot"
        assert PartitionType.ROOT.value == "root"
        assert PartitionType.SWAP.value == "swap"
        assert PartitionType.DATA.value == "data"
        assert PartitionType.UNKNOWN.value == "unknown"
    
    def test_filesystem_type_enum(self):
        """Test FileSystemType enum."""
        assert FileSystemType.EXT4.value == "ext4"
        assert FileSystemType.VFAT.value == "vfat"
        assert FileSystemType.FAT32.value == "fat32"
        assert FileSystemType.NTFS.value == "ntfs"
        assert FileSystemType.SWAP.value == "swap"
        assert FileSystemType.UNKNOWN.value == "unknown"
