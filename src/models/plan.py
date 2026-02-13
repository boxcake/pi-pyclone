"""
Configuration and plan models for clone operations.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict, Any, Union
from datetime import timedelta

from .device import Device, Partition


class RootResizeMode(Enum):
    """Root partition resize strategies"""
    PRESERVE = "preserve"  # Keep original size
    FILL = "fill"         # Expand to fill available space
    CUSTOM = "custom"     # User-specified size


class BootConfigMode(Enum):
    """Boot configuration update strategies"""
    PARTUUID = "partuuid"    # Use PARTUUID references
    DEVICE = "device"        # Use device names
    PRESERVE = "preserve"    # Don't change boot config


class ValidationLevel(Enum):
    """Validation issue severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class RootResizeConfig:
    """Configuration for root partition resizing"""
    mode: RootResizeMode
    custom_size_bytes: Optional[int] = None
    
    @classmethod
    def preserve(cls) -> 'RootResizeConfig':
        return cls(RootResizeMode.PRESERVE)
    
    @classmethod
    def fill(cls) -> 'RootResizeConfig':
        return cls(RootResizeMode.FILL)
    
    @classmethod
    def custom(cls, size_bytes: int) -> 'RootResizeConfig':
        return cls(RootResizeMode.CUSTOM, size_bytes)


@dataclass
class CloneOptions:
    """Configuration options for clone operation"""
    root_resize: RootResizeConfig = field(default_factory=RootResizeConfig.preserve)
    boot_config_mode: BootConfigMode = BootConfigMode.PARTUUID
    verify_clone: bool = True
    create_backup: bool = True
    force_overwrite: bool = False
    exclude_patterns: List[str] = field(default_factory=list)
    include_swap: bool = False
    dry_run: bool = False
    quiet: bool = False
    
    # Advanced options
    sync_options: List[str] = field(default_factory=lambda: ["--archive", "--hard-links", "--xattrs"])
    buffer_size_mb: int = 64
    parallel_copy: bool = True
    verify_checksums: bool = False


@dataclass
class ValidationIssue:
    """Represents a validation issue"""
    level: ValidationLevel
    message: str
    component: str
    suggestion: Optional[str] = None


@dataclass
class ValidationResult:
    """Results of plan validation"""
    issues: List[ValidationIssue] = field(default_factory=list)
    
    def add_info(self, message: str, component: str, suggestion: str = None):
        self.issues.append(ValidationIssue(ValidationLevel.INFO, message, component, suggestion))
    
    def add_warning(self, message: str, component: str, suggestion: str = None):
        self.issues.append(ValidationIssue(ValidationLevel.WARNING, message, component, suggestion))
    
    def add_error(self, message: str, component: str, suggestion: str = None):
        self.issues.append(ValidationIssue(ValidationLevel.ERROR, message, component, suggestion))
    
    def has_errors(self) -> bool:
        return any(issue.level == ValidationLevel.ERROR for issue in self.issues)
    
    def has_warnings(self) -> bool:
        return any(issue.level == ValidationLevel.WARNING for issue in self.issues)
    
    def get_errors(self) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == ValidationLevel.ERROR]
    
    def get_warnings(self) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == ValidationLevel.WARNING]


class OperationType(Enum):
    """Types of clone operations"""
    CREATE_PARTITION_TABLE = "create_partition_table"
    CREATE_PARTITION = "create_partition"
    FORMAT_PARTITION = "format_partition"
    COPY_DATA = "copy_data"
    UPDATE_FSTAB = "update_fstab"
    UPDATE_CMDLINE = "update_cmdline"
    UPDATE_BOOT_CONFIG = "update_boot_config"
    SET_LABEL = "set_label"
    VERIFY_DATA = "verify_data"


@dataclass
class CloneOperation:
    """Represents a single operation in the clone plan"""
    operation_type: OperationType
    description: str
    source_path: Optional[str] = None
    dest_path: Optional[str] = None
    size_bytes: Optional[int] = None
    estimated_duration: Optional[timedelta] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def is_destructive(self) -> bool:
        """True if this operation modifies the destination"""
        destructive_ops = {
            OperationType.CREATE_PARTITION_TABLE,
            OperationType.CREATE_PARTITION,
            OperationType.FORMAT_PARTITION,
            OperationType.COPY_DATA
        }
        return self.operation_type in destructive_ops


@dataclass
class ClonePlan:
    """Complete plan for clone operation"""
    source: Device
    destination: Device
    options: CloneOptions
    operations: List[CloneOperation] = field(default_factory=list)
    estimated_total_duration: Optional[timedelta] = None
    final_destination_layout: List[Partition] = field(default_factory=list)
    
    @property
    def partition_operations(self) -> List[CloneOperation]:
        """Operations that modify partition structure"""
        partition_ops = {
            OperationType.CREATE_PARTITION_TABLE,
            OperationType.CREATE_PARTITION,
            OperationType.FORMAT_PARTITION
        }
        return [op for op in self.operations if op.operation_type in partition_ops]
    
    @property
    def data_operations(self) -> List[CloneOperation]:
        """Operations that copy data"""
        return [op for op in self.operations if op.operation_type == OperationType.COPY_DATA]
    
    @property
    def config_operations(self) -> List[CloneOperation]:
        """Operations that update configuration"""
        config_ops = {
            OperationType.UPDATE_FSTAB,
            OperationType.UPDATE_CMDLINE,
            OperationType.UPDATE_BOOT_CONFIG
        }
        return [op for op in self.operations if op.operation_type in config_ops]
    
    @property
    def total_data_size(self) -> int:
        """Total bytes to be copied"""
        return sum(op.size_bytes or 0 for op in self.data_operations)
    
    @property
    def final_free_space_bytes(self) -> int:
        """Free space remaining after clone"""
        used_space = sum(p.size_bytes for p in self.final_destination_layout)
        return max(0, self.destination.size_bytes - used_space)
    
    @property
    def final_free_space_human(self) -> str:
        """Human-readable free space remaining"""
        from .device import format_bytes
        return format_bytes(self.final_free_space_bytes)
    
    @property
    def estimated_duration(self) -> str:
        """Human-readable estimated duration"""
        if not self.estimated_total_duration:
            return "Unknown"
        
        total_seconds = int(self.estimated_total_duration.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        
        if hours > 0:
            return f"{hours}h {minutes}m"
        elif minutes > 0:
            return f"{minutes}m {seconds}s"
        else:
            return f"{seconds}s"


@dataclass
class ExecutionResult:
    """Result of clone execution"""
    success: bool
    operations_completed: List[CloneOperation] = field(default_factory=list)
    operations_failed: List[CloneOperation] = field(default_factory=list)
    error_message: Optional[str] = None
    total_duration: Optional[timedelta] = None
    bytes_copied: int = 0
    
    @property
    def completion_rate(self) -> float:
        """Percentage of operations completed successfully"""
        total_ops = len(self.operations_completed) + len(self.operations_failed)
        if total_ops == 0:
            return 0.0
        return (len(self.operations_completed) / total_ops) * 100


# Predefined scenario templates
SCENARIO_TEMPLATES = {
    "sd_to_nvme": {
        "name": "SD Card to NVMe SSD",
        "description": "Common upgrade path for Pi 4/5",
        "root_resize": RootResizeConfig.preserve(),
        "boot_config_mode": BootConfigMode.PARTUUID,
        "verify_clone": True,
        "create_backup": True
    },
    
    "nvme_to_usb": {
        "name": "NVMe to USB Backup", 
        "description": "Create bootable backup on USB drive",
        "root_resize": RootResizeConfig.fill(),
        "boot_config_mode": BootConfigMode.DEVICE,
        "verify_clone": True,
        "create_backup": False
    },
    
    "backup": {
        "name": "Full System Backup",
        "description": "Complete bootable backup",
        "root_resize": RootResizeConfig.preserve(),
        "boot_config_mode": BootConfigMode.PRESERVE,
        "verify_clone": True,
        "create_backup": False
    }
}


def create_options_from_scenario(scenario_name: str) -> CloneOptions:
    """Create clone options from predefined scenario"""
    if scenario_name not in SCENARIO_TEMPLATES:
        raise ValueError(f"Unknown scenario: {scenario_name}")
    
    template = SCENARIO_TEMPLATES[scenario_name]
    
    return CloneOptions(
        root_resize=template["root_resize"],
        boot_config_mode=template["boot_config_mode"],
        verify_clone=template["verify_clone"],
        create_backup=template["create_backup"]
    )
