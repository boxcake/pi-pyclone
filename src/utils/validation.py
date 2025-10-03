"""
Validation utilities for safety checks and plan validation.
"""

import os
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path

from ..models.device import Device, Partition, DeviceType, PartitionType
from ..models.plan import CloneOptions, ValidationResult, ValidationLevel
from .system import SystemUtils, DeviceUtils


class SafetyValidator:
    """Comprehensive safety validation for clone operations"""
    
    @staticmethod
    def validate_source_device(device: Device) -> ValidationResult:
        """Validate source device is suitable for cloning"""
        result = ValidationResult()
        
        # Check if device exists
        if not os.path.exists(device.path):
            result.add_error(
                f"Source device {device.path} does not exist",
                "source_device"
            )
            return result
        
        # Check if device is readable
        try:
            with open(device.path, 'rb') as f:
                f.read(512)  # Try to read first sector
        except PermissionError:
            result.add_error(
                "Insufficient permissions to read source device",
                "source_device",
                "Run as root or check device permissions"
            )
        except OSError as e:
            result.add_error(
                f"Cannot read from source device: {e}",
                "source_device"
            )
        
        # Check for required partitions
        boot_partition = device.get_boot_partition()
        root_partition = device.get_root_partition()
        
        if not boot_partition:
            result.add_warning(
                "No boot partition identified - may not be bootable",
                "source_device",
                "Verify device has proper boot configuration"
            )
        
        if not root_partition:
            result.add_error(
                "No root partition identified",
                "source_device",
                "Source must have a root filesystem"
            )
        
        # Check if critical partitions are mounted
        for partition in device.partitions:
            if partition.mount_point in ['/', '/boot']:
                result.add_info(
                    f"Critical partition {partition.name} is mounted on {partition.mount_point}",
                    "source_device"
                )
        
        return result
    
    @staticmethod
    def validate_destination_device(device: Device, source: Device) -> ValidationResult:
        """Validate destination device is suitable and safe"""
        result = ValidationResult()
        
        # Check if device exists
        if not os.path.exists(device.path):
            result.add_error(
                f"Destination device {device.path} does not exist",
                "destination_device"
            )
            return result
        
        # Check if device is writable
        if device.read_only:
            result.add_error(
                "Destination device is read-only",
                "destination_device",
                "Check write protection switch or device properties"
            )
        
        # Check if device is large enough
        if device.size_bytes < source.total_used_bytes:
            result.add_error(
                f"Destination too small: {device.size_human} < {source.size_human} used",
                "destination_device",
                "Use a larger destination device"
            )
        
        # Warn if destination is much larger than source
        if device.size_bytes > source.size_bytes * 4:
            result.add_warning(
                f"Destination much larger than source ({device.size_human} vs {source.size_human})",
                "destination_device",
                "Consider using a smaller device to save cost"
            )
        
        # Critical safety check: ensure not system disk
        if DeviceUtils.is_system_disk(device.path):
            result.add_error(
                "Destination appears to be a system disk with mounted partitions",
                "destination_device",
                "Never clone to your system disk - this will destroy your system"
            )
        
        # Check for mounted partitions
        mounted_partitions = []
        for partition in device.partitions:
            if partition.is_mounted:
                mounted_partitions.append(partition.name)
        
        if mounted_partitions:
            result.add_warning(
                f"Destination has mounted partitions: {', '.join(mounted_partitions)}",
                "destination_device",
                "Unmount partitions before cloning"
            )
        
        # Check if destination has data
        if device.partitions:
            result.add_warning(
                f"Destination has {len(device.partitions)} existing partitions - all data will be erased",
                "destination_device",
                "Backup any important data before proceeding"
            )
        
        return result
    
    @staticmethod
    def validate_device_compatibility(source: Device, destination: Device) -> ValidationResult:
        """Validate source and destination are compatible"""
        result = ValidationResult()
        
        # Check if cloning between different device types
        if source.device_type != destination.device_type:
            type_combinations = {
                (DeviceType.SD_CARD, DeviceType.NVME): "Common upgrade path for Pi 4/5",
                (DeviceType.NVME, DeviceType.USB): "Good for creating backups",
                (DeviceType.SD_CARD, DeviceType.USB): "Valid backup scenario",
                (DeviceType.USB, DeviceType.SD_CARD): "May have boot configuration issues"
            }
            
            combo = (source.device_type, destination.device_type)
            if combo in type_combinations:
                result.add_info(
                    f"Cloning {source.device_type.value} to {destination.device_type.value}: {type_combinations[combo]}",
                    "compatibility"
                )
            else:
                result.add_warning(
                    f"Unusual combination: {source.device_type.value} to {destination.device_type.value}",
                    "compatibility",
                    "Verify this combination works for your use case"
                )
        
        # Check for potential boot issues
        if source.is_sd_card and destination.is_nvme:
            result.add_info(
                "SD to NVMe clone will require boot configuration updates",
                "compatibility"
            )
        elif source.is_nvme and destination.is_usb:
            result.add_warning(
                "NVMe to USB may have boot compatibility issues on some Pi models",
                "compatibility",
                "Test boot thoroughly after cloning"
            )
        
        return result
    
    @staticmethod
    def validate_space_requirements(source: Device, destination: Device, options: CloneOptions) -> ValidationResult:
        """Validate space requirements for clone operation"""
        result = ValidationResult()
        
        # Calculate space requirements based on resize options
        required_space = 0
        source_root = source.get_root_partition()
        
        if not source_root:
            result.add_error("Cannot calculate space requirements without root partition", "space")
            return result
        
        # Boot partition space (usually fixed size)
        boot_partition = source.get_boot_partition()
        if boot_partition:
            required_space += boot_partition.size_bytes
        
        # Root partition space based on resize mode
        if options.root_resize.mode.value == "preserve":
            required_space += source_root.size_bytes
        elif options.root_resize.mode.value == "custom":
            if options.root_resize.custom_size_bytes:
                required_space += options.root_resize.custom_size_bytes
            else:
                result.add_error("Custom size specified but no size value provided", "space")
        else:  # fill mode
            required_space += source_root.used_bytes  # Minimum space needed
        
        # Check if destination has enough space
        if required_space > destination.size_bytes:
            result.add_error(
                f"Not enough space on destination: need {source.size_human}, have {destination.size_human}",
                "space"
            )
        
        # Warn if very tight on space
        safety_margin = destination.size_bytes * 0.05  # 5% safety margin
        if required_space > (destination.size_bytes - safety_margin):
            result.add_warning(
                "Very tight on space - less than 5% free space remaining",
                "space",
                "Consider using preserve or custom resize mode for more control"
            )
        
        return result
    
    @staticmethod
    def validate_clone_options(options: CloneOptions, source: Device, destination: Device) -> ValidationResult:
        """Validate clone options are sensible"""
        result = ValidationResult()
        
        # Validate root resize options
        if options.root_resize.mode.value == "custom":
            if not options.root_resize.custom_size_bytes:
                result.add_error("Custom resize mode requires size specification", "options")
            else:
                source_root = source.get_root_partition()
                if source_root and options.root_resize.custom_size_bytes < source_root.used_bytes:
                    result.add_error(
                        f"Custom size too small: {options.root_resize.custom_size_bytes} < {source_root.used_bytes} used",
                        "options"
                    )
        
        # Validate boot config mode
        if options.boot_config_mode.value == "device" and source.device_type != destination.device_type:
            result.add_warning(
                "Using device names with different device types may cause boot issues",
                "options",
                "Consider using PARTUUID mode for better compatibility"
            )
        
        # Check exclude patterns
        dangerous_patterns = ['/boot/*', '/etc/*', '/bin/*', '/sbin/*', '/usr/*']
        for pattern in options.exclude_patterns:
            if any(dangerous in pattern for dangerous in dangerous_patterns):
                result.add_warning(
                    f"Exclude pattern '{pattern}' may exclude critical system files",
                    "options",
                    "Be very careful with exclude patterns"
                )
        
        return result
    
    @staticmethod
    def validate_system_state() -> ValidationResult:
        """Validate system state is suitable for cloning"""
        result = ValidationResult()
        
        # Check if running as root
        if not SystemUtils.is_root():
            result.add_error(
                "Must run as root for disk operations",
                "system",
                "Use sudo or run as root user"
            )
        
        # Check available tools
        required_tools = ["lsblk", "mount", "umount", "sync", "partprobe", "mkfs"]
        missing_tools = []
        
        for tool in required_tools:
            try:
                SystemUtils.run_command(["which", tool])
            except:
                missing_tools.append(tool)
        
        if missing_tools:
            result.add_error(
                f"Missing required tools: {', '.join(missing_tools)}",
                "system",
                "Install missing packages (util-linux, parted, etc.)"
            )
        
        # Check system load
        try:
            load_avg = os.getloadavg()[0]
            if load_avg > 2.0:
                result.add_warning(
                    f"High system load: {load_avg:.1f}",
                    "system",
                    "Consider waiting for lower system load"
                )
        except OSError:
            pass
        
        # Check available memory
        try:
            with open('/proc/meminfo', 'r') as f:
                meminfo = f.read()
            
            for line in meminfo.split('\n'):
                if line.startswith('MemAvailable:'):
                    available_kb = int(line.split()[1])
                    available_mb = available_kb / 1024
                    
                    if available_mb < 512:  # Less than 512MB available
                        result.add_warning(
                            f"Low available memory: {available_mb:.0f}MB",
                            "system",
                            "Close other applications to free memory"
                        )
                    break
        except (IOError, ValueError):
            pass
        
        return result


class PlanValidator:
    """Validation for complete clone plans"""
    
    @staticmethod
    def validate_complete_plan(source: Device, destination: Device, options: CloneOptions) -> ValidationResult:
        """Perform comprehensive validation of clone plan"""
        result = ValidationResult()
        
        # Run all validation checks
        validators = [
            SafetyValidator.validate_system_state,
            lambda: SafetyValidator.validate_source_device(source),
            lambda: SafetyValidator.validate_destination_device(destination, source),
            lambda: SafetyValidator.validate_device_compatibility(source, destination),
            lambda: SafetyValidator.validate_space_requirements(source, destination, options),
            lambda: SafetyValidator.validate_clone_options(options, source, destination)
        ]
        
        for validator in validators:
            validation_result = validator()
            result.issues.extend(validation_result.issues)
        
        return result
    
    @staticmethod
    def check_destructive_operations(operations) -> List[str]:
        """Identify operations that will destroy data"""
        destructive_ops = []
        
        for op in operations:
            if op.is_destructive:
                if op.dest_path:
                    destructive_ops.append(f"{op.description} on {op.dest_path}")
                else:
                    destructive_ops.append(op.description)
        
        return destructive_ops
