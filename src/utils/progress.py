"""
Progress tracking and reporting utilities.
"""

import time
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from threading import Lock


@dataclass
class ProgressInfo:
    """Information about operation progress"""
    operation_name: str
    total_items: int
    completed_items: int = 0
    total_bytes: int = 0
    completed_bytes: int = 0
    start_time: Optional[datetime] = None
    current_item: Optional[str] = None
    
    @property
    def percent_complete(self) -> float:
        """Percentage complete (0-100)"""
        if self.total_items == 0:
            return 0.0
        return min(100.0, (self.completed_items / self.total_items) * 100)
    
    @property
    def bytes_percent_complete(self) -> float:
        """Percentage complete by bytes (0-100)"""
        if self.total_bytes == 0:
            return 0.0
        return min(100.0, (self.completed_bytes / self.total_bytes) * 100)
    
    @property
    def elapsed_time(self) -> timedelta:
        """Time elapsed since start"""
        if not self.start_time:
            return timedelta(0)
        return datetime.now() - self.start_time
    
    @property
    def estimated_remaining_time(self) -> Optional[timedelta]:
        """Estimated time remaining"""
        if not self.start_time or self.completed_bytes == 0:
            return None
        
        elapsed = self.elapsed_time.total_seconds()
        if elapsed == 0:
            return None
        
        bytes_per_second = self.completed_bytes / elapsed
        remaining_bytes = self.total_bytes - self.completed_bytes
        
        if bytes_per_second > 0:
            remaining_seconds = remaining_bytes / bytes_per_second
            return timedelta(seconds=remaining_seconds)
        
        return None
    
    @property
    def transfer_rate(self) -> float:
        """Current transfer rate in bytes per second"""
        if not self.start_time:
            return 0.0
        
        elapsed = self.elapsed_time.total_seconds()
        if elapsed == 0:
            return 0.0
        
        return self.completed_bytes / elapsed
    
    @property
    def transfer_rate_human(self) -> str:
        """Human-readable transfer rate"""
        rate = self.transfer_rate
        
        if rate == 0:
            return "0 B/s"
        
        units = ["B/s", "KB/s", "MB/s", "GB/s"]
        unit_index = 0
        
        while rate >= 1024 and unit_index < len(units) - 1:
            rate /= 1024
            unit_index += 1
        
        return f"{rate:.1f} {units[unit_index]}"


class ProgressTracker:
    """Thread-safe progress tracking"""
    
    def __init__(self):
        self._lock = Lock()
        self._progress: Dict[str, ProgressInfo] = {}
        self._callbacks: Dict[str, Callable] = {}
        self._overall_progress = 0.0
    
    def start_operation(self, operation_id: str, operation_name: str, 
                       total_items: int = 0, total_bytes: int = 0):
        """Start tracking a new operation"""
        with self._lock:
            self._progress[operation_id] = ProgressInfo(
                operation_name=operation_name,
                total_items=total_items,
                total_bytes=total_bytes,
                start_time=datetime.now()
            )
    
    def update_progress(self, operation_id: str, completed_items: int = None, 
                       completed_bytes: int = None, current_item: str = None):
        """Update progress for an operation"""
        with self._lock:
            if operation_id not in self._progress:
                return
            
            progress = self._progress[operation_id]
            
            if completed_items is not None:
                progress.completed_items = completed_items
            
            if completed_bytes is not None:
                progress.completed_bytes = completed_bytes
            
            if current_item is not None:
                progress.current_item = current_item
            
            # Call callback if registered
            if operation_id in self._callbacks:
                self._callbacks[operation_id](progress)
    
    def increment_progress(self, operation_id: str, items: int = 1, bytes_amount: int = 0):
        """Increment progress counters"""
        with self._lock:
            if operation_id not in self._progress:
                return
            
            progress = self._progress[operation_id]
            progress.completed_items += items
            progress.completed_bytes += bytes_amount
            
            # Call callback if registered
            if operation_id in self._callbacks:
                self._callbacks[operation_id](progress)
    
    def finish_operation(self, operation_id: str):
        """Mark operation as complete"""
        with self._lock:
            if operation_id not in self._progress:
                return
            
            progress = self._progress[operation_id]
            progress.completed_items = progress.total_items
            progress.completed_bytes = progress.total_bytes
            
            # Call callback if registered
            if operation_id in self._callbacks:
                self._callbacks[operation_id](progress)
    
    def get_progress(self, operation_id: str) -> Optional[ProgressInfo]:
        """Get current progress for an operation"""
        with self._lock:
            return self._progress.get(operation_id)
    
    def register_callback(self, operation_id: str, callback: Callable[[ProgressInfo], None]):
        """Register callback for progress updates"""
        with self._lock:
            self._callbacks[operation_id] = callback
    
    def set_overall_progress(self, percent: float):
        """Set overall progress percentage"""
        with self._lock:
            self._overall_progress = max(0.0, min(100.0, percent))
    
    def get_overall_progress(self) -> float:
        """Get overall progress percentage"""
        with self._lock:
            return self._overall_progress
    
    def get_all_progress(self) -> Dict[str, ProgressInfo]:
        """Get progress for all operations"""
        with self._lock:
            return self._progress.copy()


class EstimationUtils:
    """Utilities for time and progress estimation"""
    
    @staticmethod
    def estimate_copy_time(total_bytes: int, device_type_source: str, 
                          device_type_dest: str) -> timedelta:
        """Estimate time to copy data based on device types"""
        
        # Typical transfer rates (bytes per second)
        device_rates = {
            "sd_card": 20 * 1024 * 1024,    # 20 MB/s
            "nvme": 200 * 1024 * 1024,      # 200 MB/s  
            "usb": 30 * 1024 * 1024,        # 30 MB/s
            "sata": 100 * 1024 * 1024,      # 100 MB/s
            "emmc": 50 * 1024 * 1024,       # 50 MB/s
        }
        
        # Use the slower of the two devices
        source_rate = device_rates.get(device_type_source, 20 * 1024 * 1024)
        dest_rate = device_rates.get(device_type_dest, 20 * 1024 * 1024)
        effective_rate = min(source_rate, dest_rate)
        
        # Add overhead factor (typical rsync overhead is 10-20%)
        overhead_factor = 1.2
        
        estimated_seconds = (total_bytes / effective_rate) * overhead_factor
        return timedelta(seconds=estimated_seconds)
    
    @staticmethod
    def estimate_format_time(partition_size_bytes: int, filesystem_type: str) -> timedelta:
        """Estimate time to format a partition"""
        
        # Base time per GB for different filesystems (seconds)
        format_rates = {
            "vfat": 0.5,
            "fat32": 0.5, 
            "ext2": 2.0,
            "ext3": 3.0,
            "ext4": 4.0,
            "ntfs": 5.0,
        }
        
        gb_size = partition_size_bytes / (1024 ** 3)
        rate = format_rates.get(filesystem_type, 3.0)  # Default to ext3 rate
        
        # Minimum format time is 5 seconds
        estimated_seconds = max(5, gb_size * rate)
        
        return timedelta(seconds=estimated_seconds)
    
    @staticmethod
    def estimate_partition_creation_time(num_partitions: int) -> timedelta:
        """Estimate time to create partition table and partitions"""
        # Base time: 10 seconds for partition table + 5 seconds per partition
        estimated_seconds = 10 + (num_partitions * 5)
        return timedelta(seconds=estimated_seconds)


class ProgressReporter:
    """Human-readable progress reporting"""
    
    @staticmethod
    def format_progress_bar(percent: float, width: int = 40) -> str:
        """Create a text progress bar"""
        filled = int((percent / 100) * width)
        bar = "█" * filled + "░" * (width - filled)
        return f"[{bar}] {percent:5.1f}%"
    
    @staticmethod
    def format_time_remaining(time_remaining: Optional[timedelta]) -> str:
        """Format remaining time as human-readable string"""
        if not time_remaining:
            return "unknown"
        
        total_seconds = int(time_remaining.total_seconds())
        
        if total_seconds < 60:
            return f"{total_seconds}s"
        elif total_seconds < 3600:
            minutes = total_seconds // 60
            seconds = total_seconds % 60
            return f"{minutes}m {seconds}s"
        else:
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            return f"{hours}h {minutes}m"
    
    @staticmethod
    def format_bytes_transferred(completed: int, total: int) -> str:
        """Format bytes transferred as human-readable string"""
        def format_bytes(bytes_val):
            if bytes_val == 0:
                return "0 B"
            
            units = ["B", "KB", "MB", "GB", "TB"]
            unit_index = 0
            size = float(bytes_val)
            
            while size >= 1024 and unit_index < len(units) - 1:
                size /= 1024
                unit_index += 1
            
            return f"{size:.1f} {units[unit_index]}"
        
        completed_str = format_bytes(completed)
        total_str = format_bytes(total)
        
        return f"{completed_str} / {total_str}"
    
    @staticmethod
    def create_status_summary(progress_info: ProgressInfo) -> str:
        """Create a comprehensive status summary"""
        lines = []
        
        # Operation name and progress bar
        lines.append(f"Operation: {progress_info.operation_name}")
        
        if progress_info.total_bytes > 0:
            percent = progress_info.bytes_percent_complete
            progress_bar = ProgressReporter.format_progress_bar(percent)
            lines.append(f"Progress: {progress_bar}")
            
            # Data transfer info
            bytes_info = ProgressReporter.format_bytes_transferred(
                progress_info.completed_bytes, progress_info.total_bytes
            )
            lines.append(f"Data: {bytes_info} ({progress_info.transfer_rate_human})")
        
        elif progress_info.total_items > 0:
            percent = progress_info.percent_complete
            progress_bar = ProgressReporter.format_progress_bar(percent)
            lines.append(f"Progress: {progress_bar}")
            lines.append(f"Items: {progress_info.completed_items} / {progress_info.total_items}")
        
        # Time information
        elapsed = progress_info.elapsed_time
        if elapsed.total_seconds() > 0:
            elapsed_str = ProgressReporter.format_time_remaining(elapsed)
            lines.append(f"Elapsed: {elapsed_str}")
            
            remaining = progress_info.estimated_remaining_time
            if remaining:
                remaining_str = ProgressReporter.format_time_remaining(remaining)
                lines.append(f"Remaining: {remaining_str}")
        
        # Current item
        if progress_info.current_item:
            # Truncate long paths
            item = progress_info.current_item
            if len(item) > 60:
                item = "..." + item[-57:]
            lines.append(f"Current: {item}")
        
        return "\n".join(lines)
