"""
Interactive command-line user interface for pi-pyclone.
"""

import sys
from typing import List, Optional, Dict, Any
from pathlib import Path

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn
    from rich.text import Text
    from rich.columns import Columns
except ImportError:
    print("Error: Rich library is required for the interactive UI.")
    print("Install with: pip install rich")
    sys.exit(1)

from ..core.device_manager import DeviceManager
from ..core.clone_planner import ClonePlanner
from ..models.device import Device, format_bytes, parse_size
from ..models.plan import (
    CloneOptions, RootResizeConfig, RootResizeMode, BootConfigMode,
    SCENARIO_TEMPLATES, create_options_from_scenario
)
from ..utils.validation import SafetyValidator


class InteractiveUI:
    """Interactive command-line interface for pi-pyclone"""
    
    def __init__(self):
        self.console = Console()
        self.device_manager = DeviceManager()
        self.planner = ClonePlanner()
        
    def run(self) -> bool:
        """Main interactive flow"""
        try:
            self.show_welcome()
            
            # Safety check first
            if not self._check_prerequisites():
                return False
            
            source_device = self.select_source_device()
            if not source_device:
                return False
                
            dest_device = self.select_destination_device(source_device)
            if not dest_device:
                return False
                
            clone_options = self.configure_clone_options(source_device, dest_device)
            if not clone_options:
                return False
                
            plan = self.create_and_review_plan(source_device, dest_device, clone_options)
            if not plan:
                return False
            
            if self.confirm_execution(plan):
                return self.execute_clone(plan)
            
            return False
            
        except KeyboardInterrupt:
            self.console.print("\n[yellow]Operation cancelled by user[/yellow]")
            return False
        except Exception as e:
            self.console.print(f"[red]Error: {e}[/red]")
            return False
    
    def show_welcome(self):
        """Display welcome message and tool information"""
        welcome_text = """
[bold blue]Pi-PyClone[/bold blue] - Raspberry Pi Disk Cloning Tool

A modern, safe replacement for rpi-clone with enhanced features:
• Interactive guided setup
• Comprehensive safety checks  
• Real-time progress monitoring
• Flexible partition resizing options
• Automatic boot configuration updates

[yellow]⚠ Important:[/yellow] This tool performs destructive operations on storage devices.
Always backup important data before proceeding.
        """
        
        panel = Panel(welcome_text.strip(), title="[bold]Welcome[/bold]", border_style="blue")
        self.console.print(panel)
        self.console.print()
    
    def _check_prerequisites(self) -> bool:
        """Check system prerequisites"""
        with self.console.status("[bold green]Checking system prerequisites..."):
            validation_result = SafetyValidator.validate_system_state()
        
        if validation_result.has_errors():
            self.console.print("[red]System prerequisite check failed:[/red]")
            for error in validation_result.get_errors():
                self.console.print(f"  • {error.message}")
                if error.suggestion:
                    self.console.print(f"    [dim]{error.suggestion}[/dim]")
            return False
        
        if validation_result.has_warnings():
            self.console.print("[yellow]System warnings:[/yellow]")
            for warning in validation_result.get_warnings():
                self.console.print(f"  • {warning.message}")
            
            if not Confirm.ask("Continue despite warnings?"):
                return False
        
        return True
    
    def select_source_device(self) -> Optional[Device]:
        """Interactive source device selection"""
        self.console.print("[bold]Step 1: Select Source Device[/bold]")
        
        with self.console.status("[bold green]Discovering bootable devices..."):
            devices = self.device_manager.discover_bootable_devices()
        
        if not devices:
            self.console.print("[red]No suitable source devices found.[/red]")
            self.console.print("Make sure you have a bootable Pi system connected.")
            return None
        
        # Auto-detect current boot device
        current_boot = self.device_manager.get_current_boot_device()
        
        if len(devices) == 1 and current_boot and devices[0].path == current_boot.path:
            self.console.print(f"[green]✓[/green] Auto-detected source: {devices[0].display_name}")
            self.console.print(f"  Path: {devices[0].path}")
            if Confirm.ask("Use this device as source?", default=True):
                return devices[0]
        
        # Show device selection table
        table = Table(title="Available Source Devices", show_header=True)
        table.add_column("", style="cyan", width=3)
        table.add_column("Device", style="magenta", min_width=20)
        table.add_column("Size", justify="right")
        table.add_column("Partitions", style="dim", min_width=30)
        table.add_column("Status", style="green")
        
        for i, device in enumerate(devices, 1):
            status = "[green]CURRENT BOOT[/green]" if current_boot and device.path == current_boot.path else ""
            partitions = self._format_partitions_summary(device.partitions)
            
            table.add_row(
                str(i),
                device.display_name,
                device.size_human,
                partitions,
                status
            )
        
        self.console.print(table)
        
        while True:
            try:
                choice = Prompt.ask(
                    "Select source device",
                    choices=[str(i) for i in range(1, len(devices) + 1)],
                    default="1" if current_boot and current_boot in devices else None
                )
                selected_device = devices[int(choice) - 1]
                
                # Show device details
                self._show_device_details(selected_device)
                
                if Confirm.ask(f"Use {selected_device.display_name} as source?"):
                    return selected_device
                    
            except (ValueError, IndexError):
                self.console.print("[red]Invalid selection[/red]")
    
    def select_destination_device(self, source_device: Device) -> Optional[Device]:
        """Interactive destination device selection with safety checks"""
        self.console.print("\n[bold]Step 2: Select Destination Device[/bold]")
        
        with self.console.status("[bold green]Discovering destination devices..."):
            devices = self.device_manager.discover_destination_devices(exclude=source_device)
        
        if not devices:
            self.console.print("[red]No suitable destination devices found.[/red]")
            self.console.print("Connect a USB drive, SD card, or other storage device.")
            return None
        
        # Show devices with compatibility and safety information
        table = Table(title="Available Destination Devices", show_header=True)
        table.add_column("", style="cyan", width=3)
        table.add_column("Device", style="magenta", min_width=20)
        table.add_column("Size", justify="right")
        table.add_column("Available", justify="right")
        table.add_column("Compatibility", style="green")
        
        compatibility_info = []
        for device in devices:
            compat_result = SafetyValidator.validate_device_compatibility(source_device, device)
            if compat_result.has_errors():
                compatibility_info.append("[red]Issues[/red]")
            elif compat_result.has_warnings():
                compatibility_info.append("[yellow]Warnings[/yellow]")
            else:
                compatibility_info.append("[green]Good[/green]")
        
        for i, (device, compat) in enumerate(zip(devices, compatibility_info), 1):
            table.add_row(
                str(i),
                device.display_name,
                device.size_human,
                device.available_space_human,
                compat
            )
        
        self.console.print(table)
        
        # Show detailed warnings for each device
        for i, device in enumerate(devices, 1):
            warnings = self.device_manager.get_device_warnings(device)
            if warnings:
                self.console.print(f"\n[yellow]⚠ Device {i} warnings:[/yellow]")
                for warning in warnings:
                    self.console.print(f"  • {warning}")
        
        while True:
            try:
                choice = Prompt.ask(
                    "\nSelect destination device",
                    choices=[str(i) for i in range(1, len(devices) + 1)]
                )
                selected = devices[int(choice) - 1]
                
                # Show detailed validation
                validation_result = SafetyValidator.validate_destination_device(selected, source_device)
                
                if validation_result.has_errors():
                    self.console.print("[red]Cannot use this device:[/red]")
                    for error in validation_result.get_errors():
                        self.console.print(f"  • {error.message}")
                    continue
                
                # Show device details and warnings
                self._show_device_details(selected)
                
                if validation_result.has_warnings():
                    self.console.print("[yellow]Warnings:[/yellow]")
                    for warning in validation_result.get_warnings():
                        self.console.print(f"  • {warning.message}")
                
                # Final safety confirmation
                if self._is_risky_destination(selected):
                    if not Confirm.ask(f"[red]WARNING: This will COMPLETELY ERASE {selected.display_name}. Are you absolutely sure?[/red]"):
                        continue
                
                if Confirm.ask(f"Use {selected.display_name} as destination?"):
                    return selected
                    
            except (ValueError, IndexError):
                self.console.print("[red]Invalid selection[/red]")
    
    def configure_clone_options(self, source: Device, dest: Device) -> Optional[CloneOptions]:
        """Interactive configuration of clone options"""
        self.console.print("\n[bold]Step 3: Configure Clone Options[/bold]")
        
        # Offer scenario-based quick setup
        if self._offer_scenario_selection(source, dest):
            scenario_name = self._select_scenario(source, dest)
            if scenario_name:
                options = create_options_from_scenario(scenario_name)
                self.console.print(f"[green]✓[/green] Using {SCENARIO_TEMPLATES[scenario_name]['name']} configuration")
                return options
        
        # Manual configuration
        self.console.print("\n[bold]Manual Configuration[/bold]")
        options = CloneOptions()
        
        # Root partition resize strategy
        options.root_resize = self._configure_root_resize(source, dest)
        
        # Boot configuration updates
        options.boot_config_mode = self._configure_boot_updates(source, dest)
        
        # Advanced options
        if Confirm.ask("Configure advanced options?", default=False):
            options = self._configure_advanced_options(options, source, dest)
        
        return options
    
    def _configure_root_resize(self, source: Device, dest: Device) -> RootResizeConfig:
        """Configure root partition resizing"""
        root_partition = source.get_root_partition()
        if not root_partition:
            return RootResizeConfig.preserve()
        
        available_space = dest.size_bytes - sum(
            p.size_bytes for p in source.partitions 
            if p.partition_type.name != "ROOT"
        )
        
        self.console.print(f"\n[bold]Root Partition Configuration[/bold]")
        self.console.print(f"Current root partition: {root_partition.size_human}")
        self.console.print(f"Root partition used: {root_partition.used_human} ({root_partition.usage_percent:.1f}%)")
        self.console.print(f"Maximum available space: {format_bytes(available_space)}")
        
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("", style="cyan", width=3)
        table.add_column("Option", style="magenta")
        table.add_column("Description", style="dim")
        
        choices = [
            ("preserve", f"Keep original size ({root_partition.size_human})"),
            ("fill", f"Expand to fill available space ({format_bytes(available_space)})"),
            ("custom", "Set custom size")
        ]
        
        for i, (value, desc) in enumerate(choices, 1):
            table.add_row(str(i), value.title(), desc)
        
        self.console.print(table)
        
        while True:
            choice = Prompt.ask("Select resize mode", choices=["1", "2", "3"], default="1")
            
            if choice == "1":
                return RootResizeConfig.preserve()
            elif choice == "2":
                return RootResizeConfig.fill()
            else:
                custom_size = self._configure_custom_size(root_partition, available_space)
                if custom_size:
                    return custom_size
    
    def _configure_custom_size(self, root_partition: Partition, max_available: int) -> Optional[RootResizeConfig]:
        """Configure custom root partition size"""
        min_size = int(root_partition.used_bytes * 1.2)  # 20% buffer
        
        while True:
            self.console.print(f"Minimum size: {format_bytes(min_size)}")
            self.console.print(f"Maximum size: {format_bytes(max_available)}")
            
            size_input = Prompt.ask(
                "Enter root partition size (e.g., 20G, 5000M)",
                default=format_bytes(root_partition.size_bytes)
            )
            
            try:
                size_bytes = parse_size(size_input)
                
                if size_bytes < min_size:
                    self.console.print(f"[red]Size too small. Minimum: {format_bytes(min_size)}[/red]")
                    continue
                    
                if size_bytes > max_available:
                    self.console.print(f"[red]Size too large. Maximum: {format_bytes(max_available)}[/red]")
                    continue
                
                return RootResizeConfig.custom(size_bytes)
                
            except ValueError as e:
                self.console.print(f"[red]Invalid size format: {e}[/red]")
    
    def _configure_boot_updates(self, source: Device, dest: Device) -> BootConfigMode:
        """Configure boot configuration update mode"""
        self.console.print(f"\n[bold]Boot Configuration[/bold]")
        
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("", style="cyan", width=3)
        table.add_column("Mode", style="magenta")
        table.add_column("Description", style="dim")
        
        choices = [
            ("partuuid", "Use PARTUUID references (recommended)"),
            ("device", "Use device names (/dev/nvme0n1p1, etc.)"),
            ("preserve", "Don't change boot configuration")
        ]
        
        for i, (value, desc) in enumerate(choices, 1):
            table.add_row(str(i), value.upper(), desc)
        
        self.console.print(table)
        
        # Provide recommendation based on device types
        if source.device_type != dest.device_type:
            self.console.print("[yellow]Recommendation: Use PARTUUID for different device types[/yellow]")
            default_choice = "1"
        else:
            default_choice = "1"
        
        choice = Prompt.ask("Select boot configuration mode", 
                          choices=["1", "2", "3"], default=default_choice)
        
        mode_map = {
            "1": BootConfigMode.PARTUUID,
            "2": BootConfigMode.DEVICE, 
            "3": BootConfigMode.PRESERVE
        }
        
        return mode_map[choice]
    
    def _offer_scenario_selection(self, source: Device, dest: Device) -> bool:
        """Check if scenario templates are applicable"""
        # Determine applicable scenarios
        applicable = []
        
        if source.is_sd_card and dest.is_nvme:
            applicable.append("sd_to_nvme")
        if dest.is_usb:
            applicable.append("nvme_to_usb")
        
        applicable.append("backup")  # Always applicable
        
        return len(applicable) > 0
    
    def _select_scenario(self, source: Device, dest: Device) -> Optional[str]:
        """Let user select from applicable scenarios"""
        self.console.print("\n[bold]Quick Setup Scenarios[/bold]")
        
        # Determine applicable scenarios
        scenarios = []
        if source.is_sd_card and dest.is_nvme:
            scenarios.append("sd_to_nvme")
        if dest.is_usb:
            scenarios.append("nvme_to_usb")
        scenarios.append("backup")
        
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("", style="cyan", width=3)
        table.add_column("Scenario", style="magenta")
        table.add_column("Description", style="dim")
        
        for i, scenario_key in enumerate(scenarios, 1):
            template = SCENARIO_TEMPLATES[scenario_key]
            table.add_row(str(i), template["name"], template["description"])
        
        # Add manual option
        table.add_row(str(len(scenarios) + 1), "Manual Configuration", "Configure all options manually")
        
        self.console.print(table)
        
        choices = [str(i) for i in range(1, len(scenarios) + 2)]
        choice = Prompt.ask("Select configuration method", choices=choices, default="1")
        
        choice_idx = int(choice) - 1
        if choice_idx < len(scenarios):
            return scenarios[choice_idx]
        else:
            return None  # Manual configuration
    
    def _configure_advanced_options(self, options: CloneOptions, source: Device, dest: Device) -> CloneOptions:
        """Configure advanced clone options"""
        self.console.print("\n[bold]Advanced Options[/bold]")
        
        # Verification
        options.verify_clone = Confirm.ask("Verify clone integrity after completion?", default=True)
        
        # Backup
        options.create_backup = Confirm.ask("Create backup of original boot files?", default=True)
        
        # Exclude patterns
        if Confirm.ask("Add custom exclude patterns?", default=False):
            patterns = []
            while True:
                pattern = Prompt.ask("Enter exclude pattern (empty to finish)", default="")
                if not pattern:
                    break
                patterns.append(pattern)
            options.exclude_patterns.extend(patterns)
        
        return options
    
    def create_and_review_plan(self, source: Device, dest: Device, options: CloneOptions):
        """Create plan and show detailed review"""
        self.console.print("\n[bold]Step 4: Review Clone Plan[/bold]")
        
        with self.console.status("[bold green]Creating clone plan..."):
            plan = self.planner.create_plan(source, dest, options)
            validation_results = self.planner.validate_plan(plan)
        
        # Show plan overview
        self._display_plan_overview(plan)
        
        # Show validation results
        if validation_results.has_errors():
            self._display_validation_errors(validation_results)
            return None
        
        if validation_results.has_warnings():
            self._display_validation_warnings(validation_results)
            if not Confirm.ask("Continue despite warnings?"):
                return None
        
        # Detailed review options
        while True:
            self.console.print("\n[bold]Plan Review Options:[/bold]")
            review_table = Table(show_header=False, box=None, padding=(0, 2))
            review_table.add_column("", style="cyan", width=3)
            review_table.add_column("Option", style="magenta")
            
            review_table.add_row("1", "Show detailed steps")
            review_table.add_row("2", "Proceed with clone")
            review_table.add_row("3", "Back to configuration")
            review_table.add_row("4", "Quit")
            
            self.console.print(review_table)
            
            choice = Prompt.ask("Select option", choices=["1", "2", "3", "4"], default="2")
            
            if choice == "1":
                self._display_detailed_steps(plan)
            elif choice == "2":
                return plan
            elif choice == "3":
                return None  # Go back
            else:
                return None  # Quit
    
    def _display_plan_overview(self, plan):
        """Display high-level plan overview"""
        content_lines = []
        
        # Basic info
        content_lines.append(f"[bold]Source:[/bold] {plan.source.display_name}")
        content_lines.append(f"[bold]Destination:[/bold] {plan.destination.display_name}")
        content_lines.append("")
        
        # Summary statistics
        content_lines.append("[bold]Summary:[/bold]")
        content_lines.append(f"• {len(plan.partition_operations)} partition operations")
        content_lines.append(f"• {len(plan.data_operations)} data copy operations") 
        content_lines.append(f"• {len(plan.config_operations)} configuration updates")
        content_lines.append(f"• {format_bytes(plan.total_data_size)} to copy")
        content_lines.append(f"• {plan.estimated_duration} estimated duration")
        content_lines.append(f"• {plan.final_free_space_human} free space after clone")
        
        panel = Panel(
            "\n".join(content_lines),
            title="[bold blue]Clone Plan Overview[/bold blue]",
            border_style="blue"
        )
        
        self.console.print(panel)
    
    def _display_detailed_steps(self, plan):
        """Display detailed operation steps"""
        self.console.print("\n[bold]Detailed Clone Steps:[/bold]")
        
        for i, operation in enumerate(plan.operations, 1):
            duration = ""
            if operation.estimated_duration:
                total_seconds = int(operation.estimated_duration.total_seconds())
                if total_seconds < 60:
                    duration = f"({total_seconds}s)"
                else:
                    duration = f"({total_seconds//60}m {total_seconds%60}s)"
            
            self.console.print(f"{i:2d}. {operation.description} {duration}")
    
    def _display_validation_errors(self, validation_results):
        """Display validation errors"""
        self.console.print("[red]Plan validation failed:[/red]")
        for error in validation_results.get_errors():
            self.console.print(f"  • {error.message}")
            if error.suggestion:
                self.console.print(f"    [dim]{error.suggestion}[/dim]")
    
    def _display_validation_warnings(self, validation_results):
        """Display validation warnings"""
        self.console.print("[yellow]Plan validation warnings:[/yellow]")
        for warning in validation_results.get_warnings():
            self.console.print(f"  • {warning.message}")
            if warning.suggestion:
                self.console.print(f"    [dim]{warning.suggestion}[/dim]")
    
    def confirm_execution(self, plan) -> bool:
        """Final confirmation before execution"""
        self.console.print("\n[bold red]⚠ FINAL CONFIRMATION ⚠[/bold red]")
        
        destructive_ops = [op for op in plan.operations if op.is_destructive]
        if destructive_ops:
            self.console.print("[red]The following operations will PERMANENTLY modify/erase data:[/red]")
            for op in destructive_ops:
                self.console.print(f"  • {op.description}")
        
        self.console.print(f"\n[bold]This will completely erase {plan.destination.display_name}[/bold]")
        
        if not Confirm.ask("[red]Are you absolutely certain you want to proceed?[/red]"):
            return False
        
        # Double confirmation for safety
        return Confirm.ask("[red]Last chance - really proceed with clone?[/red]")
    
    def execute_clone(self, plan) -> bool:
        """Execute the clone plan with progress tracking"""
        # This would normally import and use CloneExecutor
        # For now, just show a placeholder
        self.console.print("\n[bold green]Clone execution would start here...[/bold green]")
        self.console.print("This requires the CloneExecutor implementation.")
        return True
    
    def _format_partitions_summary(self, partitions) -> str:
        """Format partition list for display"""
        if not partitions:
            return "No partitions"
        
        summary_parts = []
        for p in partitions[:3]:  # Show first 3 partitions
            mount_info = f" ({p.mount_point})" if p.mount_point else ""
            summary_parts.append(f"{p.name}: {p.size_human}{mount_info}")
        
        if len(partitions) > 3:
            summary_parts.append(f"... +{len(partitions)-3} more")
        
        return " | ".join(summary_parts)
    
    def _show_device_details(self, device: Device):
        """Show detailed device information"""
        details = []
        details.append(f"Path: {device.path}")
        details.append(f"Size: {device.size_human}")
        details.append(f"Type: {device.device_type.value}")
        
        if device.model:
            details.append(f"Model: {device.model}")
        
        details.append(f"Partitions: {len(device.partitions)}")
        
        for partition in device.partitions:
            mount_info = f" mounted on {partition.mount_point}" if partition.mount_point else ""
            details.append(f"  • {partition.name}: {partition.size_human} ({partition.filesystem.value}){mount_info}")
        
        info_panel = Panel(
            "\n".join(details),
            title=f"[bold]{device.display_name}[/bold]",
            border_style="dim"
        )
        
        self.console.print(info_panel)
    
    def _is_risky_destination(self, device: Device) -> bool:
        """Check if destination device is risky"""
        # Any device with existing partitions is considered risky
        return len(device.partitions) > 0 or device.size_bytes > 100 * 1024 * 1024 * 1024  # >100GB
