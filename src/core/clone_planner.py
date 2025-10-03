"""
Clone operation planning and validation.
"""

from datetime import timedelta
from typing import List, Optional, Dict, Any
import math

from ..models.device import Device, Partition, PartitionType, FileSystemType
from ..models.plan import (
    CloneOptions, ClonePlan, CloneOperation, OperationType, 
    ValidationResult, RootResizeMode
)
from ..utils.validation import PlanValidator
from ..utils.progress import EstimationUtils


class ClonePlanner:
    """Creates and validates clone plans"""
    
    def create_plan(self, source: Device, destination: Device, options: CloneOptions) -> ClonePlan:
        """Create a complete clone plan"""
        plan = ClonePlan(
            source=source,
            destination=destination,
            options=options
        )
        
        # Generate operations in order
        operations = []
        
        # 1. Create partition table
        operations.append(self._create_partition_table_operation(destination))
        
        # 2. Create partitions
        partition_ops = self._create_partition_operations(source, destination, options)
        operations.extend(partition_ops)
        
        # 3. Format partitions
        format_ops = self._create_format_operations(source, destination, options)
        operations.extend(format_ops)
        
        # 4. Copy data
        copy_ops = self._create_copy_operations(source, destination, options)
        operations.extend(copy_ops)
        
        # 5. Update configuration
        config_ops = self._create_config_operations(source, destination, options)
        operations.extend(config_ops)
        
        # 6. Verification (if requested)
        if options.verify_clone:
            verify_ops = self._create_verification_operations(source, destination)
            operations.extend(verify_ops)
        
        plan.operations = operations
        
        # Calculate final destination layout
        plan.final_destination_layout = self._calculate_final_layout(source, destination, options)
        
        # Estimate total duration
        plan.estimated_total_duration = self._estimate_total_duration(operations)
        
        return plan
    
    def validate_plan(self, plan: ClonePlan) -> ValidationResult:
        """Validate a complete clone plan"""
        return PlanValidator.validate_complete_plan(
            plan.source, 
            plan.destination, 
            plan.options
        )
    
    def _create_partition_table_operation(self, destination: Device) -> CloneOperation:
        """Create operation to initialize partition table"""
        return CloneOperation(
            operation_type=OperationType.CREATE_PARTITION_TABLE,
            description=f"Create new partition table on {destination.name}",
            dest_path=destination.path,
            estimated_duration=timedelta(seconds=10)
        )
    
    def _create_partition_operations(self, source: Device, destination: Device, 
                                   options: CloneOptions) -> List[CloneOperation]:
        """Create operations to create partitions"""
        operations = []
        
        # Get source partitions in order
        source_partitions = sorted(source.partitions, key=lambda p: p.number)
        
        for partition in source_partitions:
            # Skip swap partitions if not including swap
            if partition.filesystem == FileSystemType.SWAP and not options.include_swap:
                continue
            
            # Calculate size for this partition
            new_size = self._calculate_partition_size(partition, source, destination, options)
            
            operation = CloneOperation(
                operation_type=OperationType.CREATE_PARTITION,
                description=f"Create partition {partition.number} ({partition.filesystem.value}, {self._format_bytes(new_size)})",
                dest_path=f"{destination.path}p{partition.number}" if "nvme" in destination.path or "mmcblk" in destination.path else f"{destination.path}{partition.number}",
                size_bytes=new_size,
                estimated_duration=timedelta(seconds=5),
                metadata={
                    "partition_number": partition.number,
                    "filesystem_type": partition.filesystem.value,
                    "original_size": partition.size_bytes
                }
            )
            operations.append(operation)
        
        return operations
    
    def _create_format_operations(self, source: Device, destination: Device,
                                options: CloneOptions) -> List[CloneOperation]:
        """Create operations to format partitions"""
        operations = []
        
        for partition in source.partitions:
            if partition.filesystem == FileSystemType.SWAP and not options.include_swap:
                continue
                
            if partition.filesystem == FileSystemType.UNKNOWN:
                continue
            
            dest_path = self._get_destination_partition_path(destination, partition.number)
            
            operation = CloneOperation(
                operation_type=OperationType.FORMAT_PARTITION,
                description=f"Format {dest_path} as {partition.filesystem.value}",
                dest_path=dest_path,
                estimated_duration=EstimationUtils.estimate_format_time(
                    partition.size_bytes, partition.filesystem.value
                ),
                metadata={
                    "filesystem_type": partition.filesystem.value,
                    "label": partition.label
                }
            )
            operations.append(operation)
        
        return operations
    
    def _create_copy_operations(self, source: Device, destination: Device,
                              options: CloneOptions) -> List[CloneOperation]:
        """Create operations to copy data"""
        operations = []
        
        for partition in source.partitions:
            # Skip unmounted partitions unless forced
            if not partition.is_mounted and not options.force_overwrite:
                continue
                
            # Skip swap partitions
            if partition.filesystem == FileSystemType.SWAP:
                continue
            
            dest_path = self._get_destination_partition_path(destination, partition.number)
            
            # Determine copy method based on partition type
            if partition.mount_point == "/":
                description = f"Copy root filesystem to {dest_path}"
                metadata = {"exclude_patterns": self._get_root_exclude_patterns(options)}
            else:
                description = f"Copy {partition.mount_point or partition.name} to {dest_path}"
                metadata = {}
            
            operation = CloneOperation(
                operation_type=OperationType.COPY_DATA,
                description=description,
                source_path=partition.device_path,
                dest_path=dest_path,
                size_bytes=partition.used_bytes,
                estimated_duration=EstimationUtils.estimate_copy_time(
                    partition.used_bytes,
                    source.device_type.value,
                    destination.device_type.value
                ),
                metadata=metadata
            )
            operations.append(operation)
        
        return operations
    
    def _create_config_operations(self, source: Device, destination: Device,
                                options: CloneOptions) -> List[CloneOperation]:
        """Create operations to update boot configuration"""
        operations = []
        
        if options.boot_config_mode.value == "preserve":
            return operations
        
        # Update fstab
        operations.append(CloneOperation(
            operation_type=OperationType.UPDATE_FSTAB,
            description="Update /etc/fstab with new device references",
            estimated_duration=timedelta(seconds=5),
            metadata={"mode": options.boot_config_mode.value}
        ))
        
        # Update cmdline.txt
        operations.append(CloneOperation(
            operation_type=OperationType.UPDATE_CMDLINE,
            description="Update boot cmdline.txt with new root device",
            estimated_duration=timedelta(seconds=5),
            metadata={"mode": options.boot_config_mode.value}
        ))
        
        return operations
    
    def _create_verification_operations(self, source: Device, destination: Device) -> List[CloneOperation]:
        """Create operations to verify the clone"""
        operations = []
        
        # Verify each copied partition
        for partition in source.partitions:
            if partition.filesystem == FileSystemType.SWAP:
                continue
                
            dest_path = self._get_destination_partition_path(destination, partition.number)
            
            operation = CloneOperation(
                operation_type=OperationType.VERIFY_DATA,
                description=f"Verify data integrity on {dest_path}",
                source_path=partition.device_path,
                dest_path=dest_path,
                estimated_duration=timedelta(minutes=2)
            )
            operations.append(operation)
        
        return operations
    
    def _calculate_partition_size(self, partition: Partition, source: Device, 
                                destination: Device, options: CloneOptions) -> int:
        """Calculate the size for a partition on the destination"""
        
        # For non-root partitions, keep original size
        if partition.partition_type != PartitionType.ROOT:
            return partition.size_bytes
        
        # Handle root partition based on resize mode
        if options.root_resize.mode == RootResizeMode.PRESERVE:
            return partition.size_bytes
        
        elif options.root_resize.mode == RootResizeMode.CUSTOM:
            return options.root_resize.custom_size_bytes or partition.size_bytes
        
        elif options.root_resize.mode == RootResizeMode.FILL:
            # Calculate available space for root partition
            used_by_other_partitions = sum(
                p.size_bytes for p in source.partitions 
                if p.partition_type != PartitionType.ROOT
            )
            available_space = destination.size_bytes - used_by_other_partitions
            
            # Leave some space for partition table overhead
            overhead = 1024 * 1024  # 1MB overhead
            return max(partition.size_bytes, available_space - overhead)
        
        return partition.size_bytes
    
    def _calculate_final_layout(self, source: Device, destination: Device,
                              options: CloneOptions) -> List[Partition]:
        """Calculate final partition layout on destination"""
        final_partitions = []
        
        for partition in source.partitions:
            if partition.filesystem == FileSystemType.SWAP and not options.include_swap:
                continue
            
            new_size = self._calculate_partition_size(partition, source, destination, options)
            dest_path = self._get_destination_partition_path(destination, partition.number)
            
            new_partition = Partition(
                number=partition.number,
                device_path=dest_path,
                size_bytes=new_size,
                start_sector=0,  # Would be calculated during actual partitioning
                end_sector=0,
                filesystem=partition.filesystem,
                label=partition.label,
                partition_type=partition.partition_type,
                is_bootable=partition.is_bootable,
                used_bytes=partition.used_bytes  # Will be the same after clone
            )
            final_partitions.append(new_partition)
        
        return final_partitions
    
    def _estimate_total_duration(self, operations: List[CloneOperation]) -> timedelta:
        """Estimate total time for all operations"""
        total_seconds = 0
        
        for operation in operations:
            if operation.estimated_duration:
                total_seconds += operation.estimated_duration.total_seconds()
        
        # Add some buffer time (10% overhead)
        total_seconds *= 1.1
        
        return timedelta(seconds=total_seconds)
    
    def _get_destination_partition_path(self, destination: Device, partition_number: int) -> str:
        """Get the path for a partition on the destination device"""
        if "nvme" in destination.path or "mmcblk" in destination.path:
            return f"{destination.path}p{partition_number}"
        else:
            return f"{destination.path}{partition_number}"
    
    def _get_root_exclude_patterns(self, options: CloneOptions) -> List[str]:
        """Get exclude patterns for root filesystem copy"""
        default_excludes = [
            "/dev/*",
            "/proc/*", 
            "/sys/*",
            "/tmp/*",
            "/run/*",
            "/mnt/*",
            "/media/*",
            "/lost+found",
            "/.gvfs"
        ]
        
        # Add user-specified excludes
        all_excludes = default_excludes + options.exclude_patterns
        
        return all_excludes
    
    def _format_bytes(self, bytes_value: int) -> str:
        """Format bytes into human-readable string"""
        if bytes_value == 0:
            return "0 B"
        
        units = ["B", "KB", "MB", "GB", "TB"]
        unit_index = 0
        size = float(bytes_value)
        
        while size >= 1024 and unit_index < len(units) - 1:
            size /= 1024
            unit_index += 1
        
        if unit_index == 0:
            return f"{int(size)} {units[unit_index]}"
        else:
            return f"{size:.1f} {units[unit_index]}"


class ScenarioPlanner:
    """Helper for creating plans from common scenarios"""
    
    @staticmethod
    def create_sd_to_nvme_plan(source: Device, destination: Device) -> ClonePlan:
        """Create optimized plan for SD card to NVMe migration"""
        from ..models.plan import CloneOptions, RootResizeConfig, BootConfigMode
        
        options = CloneOptions(
            root_resize=RootResizeConfig.preserve(),
            boot_config_mode=BootConfigMode.PARTUUID,
            verify_clone=True,
            create_backup=True
        )
        
        planner = ClonePlanner()
        return planner.create_plan(source, destination, options)
    
    @staticmethod
    def create_backup_plan(source: Device, destination: Device) -> ClonePlan:
        """Create plan for creating a backup"""
        from ..models.plan import CloneOptions, RootResizeConfig, BootConfigMode
        
        options = CloneOptions(
            root_resize=RootResizeConfig.fill(),
            boot_config_mode=BootConfigMode.DEVICE,
            verify_clone=True,
            create_backup=False
        )
        
        planner = ClonePlanner()
        return planner.create_plan(source, destination, options)
