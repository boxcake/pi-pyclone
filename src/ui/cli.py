"""
Command-line interface for automated/scripted usage of pi-pyclone.
"""

import argparse
import sys
import json
from typing import List, Optional
from pathlib import Path

from ..core.device_manager import DeviceManager
from ..core.clone_planner import ClonePlanner
from ..models.device import Device, parse_size
from ..models.plan import (
    CloneOptions, RootResizeConfig, RootResizeMode, BootConfigMode,
    create_options_from_scenario
)
from ..utils.validation import PlanValidator


class HeadlessCLI:
    """Command-line interface for automated/scripted usage"""
    
    def __init__(self):
        self.device_manager = DeviceManager()
        self.planner = ClonePlanner()
        self.parser = self._create_parser()
    
    def run(self, args: List[str]) -> bool:
        """Run in headless mode with command-line arguments"""
        try:
            parsed_args = self.parser.parse_args(args)
            
            # Validate arguments
            if not self._validate_args(parsed_args):
                return False
            
            # Get devices
            source_device = self._get_source_device(parsed_args.source)
            if not source_device:
                print(f"Error: Cannot find or access source device {parsed_args.source}")
                return False
            
            dest_device = self._get_destination_device(parsed_args.dest)
            if not dest_device:
                print(f"Error: Cannot find or access destination device {parsed_args.dest}")
                return False
            
            # Create options from arguments
            options = self._create_options_from_args(parsed_args)
            
            # Create plan
            plan = self.planner.create_plan(source_device, dest_device, options)
            
            # Validate plan
            validation_result = self.planner.validate_plan(plan)
            if validation_result.has_errors():
                print("Error: Plan validation failed:")
                for error in validation_result.get_errors():
                    print(f"  • {error.message}")
                return False
            
            if validation_result.has_warnings() and not parsed_args.force:
                print("Warning: Plan has warnings:")
                for warning in validation_result.get_warnings():
                    print(f"  • {warning.message}")
                print("Use --force to proceed despite warnings.")
                return False
            
            # Execute based on mode
            if parsed_args.dry_run:
                return self._show_dry_run(plan, parsed_args.quiet)
            elif parsed_args.force or self._confirm_headless_execution(plan):
                return self._execute_headless(plan, parsed_args.quiet)
            else:
                return False
                
        except Exception as e:
            print(f"Error: {e}")
            return False
    
    def _create_parser(self) -> argparse.ArgumentParser:
        """Create argument parser"""
        parser = argparse.ArgumentParser(
            description="Pi-PyClone: Raspberry Pi disk cloning tool",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  # Clone SD card to NVMe with default settings
  pi-pyclone --source /dev/mmcblk0 --dest /dev/nvme0n1
  
  # Use scenario template
  pi-pyclone --source /dev/mmcblk0 --dest /dev/nvme0n1 --scenario sd-to-nvme
  
  # Custom root partition size
  pi-pyclone --source /dev/mmcblk0 --dest /dev/sda \\
             --root-resize custom --root-size 20G
  
  # Dry run to see what would happen
  pi-pyclone --source /dev/mmcblk0 --dest /dev/sda --dry-run
  
  # Unattended operation
  pi-pyclone --source /dev/mmcblk0 --dest /dev/sda --force --quiet
            """
        )
        
        # Required arguments
        parser.add_argument("--source", required=True, 
                          help="Source device path (e.g., /dev/mmcblk0)")
        parser.add_argument("--dest", required=True,
                          help="Destination device path (e.g., /dev/nvme0n1)")
        
        # Clone configuration
        parser.add_argument("--root-resize", 
                          choices=["preserve", "fill", "custom"],
                          default="preserve",
                          help="Root partition resize mode (default: preserve)")
        parser.add_argument("--root-size", 
                          help="Custom root size when using --root-resize=custom (e.g., 20G, 5000M)")
        parser.add_argument("--boot-config", 
                          choices=["partuuid", "device", "preserve"],
                          default="partuuid",
                          help="Boot configuration update mode (default: partuuid)")
        
        # Execution control
        parser.add_argument("--dry-run", action="store_true",
                          help="Show plan without executing")
        parser.add_argument("--force", action="store_true",
                          help="Skip confirmations and warnings")
        parser.add_argument("--quiet", action="store_true",
                          help="Minimize output")
        
        # Scenario shortcuts
        parser.add_argument("--scenario", 
                          choices=["sd-to-nvme", "nvme-to-usb", "backup"],
                          help="Use predefined scenario template")
        
        # Advanced options
        parser.add_argument("--no-verify", action="store_true",
                          help="Skip clone verification")
        parser.add_argument("--no-backup", action="store_true",
                          help="Don't backup original boot files")
        parser.add_argument("--exclude", action="append", default=[],
                          help="Add exclude pattern (can be used multiple times)")
        
        # Output options
        parser.add_argument("--json", action="store_true",
                          help="Output results in JSON format")
        
        return parser
    
    def _validate_args(self, args) -> bool:
        """Validate command line arguments"""
        # Check root resize consistency
        if args.root_resize == "custom" and not args.root_size:
            print("Error: --root-size is required when using --root-resize=custom")
            return False
        
        if args.root_resize != "custom" and args.root_size:
            print("Warning: --root-size specified but --root-resize is not 'custom'")
        
        # Check scenario vs manual options
        if args.scenario and (args.root_resize != "preserve" or 
                             args.boot_config != "partuuid"):
            print("Warning: Scenario settings will override manual configuration")
        
        # Validate size format if provided
        if args.root_size:
            try:
                parse_size(args.root_size)
            except ValueError as e:
                print(f"Error: Invalid root size format: {e}")
                return False
        
        return True
    
    def _get_source_device(self, device_path: str) -> Optional[Device]:
        """Get and validate source device"""
        # Ensure path starts with /dev/
        if not device_path.startswith('/dev/'):
            device_path = f'/dev/{device_path}'
        
        device = self.device_manager.analyze_device(device_path)
        if not device:
            return None
        
        # Basic validation
        validation_issues = self.device_manager.validate_device_access(device)
        if validation_issues:
            print("Source device issues:")
            for issue in validation_issues:
                print(f"  • {issue}")
            return None
        
        return device
    
    def _get_destination_device(self, device_path: str) -> Optional[Device]:
        """Get and validate destination device"""
        # Ensure path starts with /dev/
        if not device_path.startswith('/dev/'):
            device_path = f'/dev/{device_path}'
        
        device = self.device_manager.analyze_device(device_path)
        if not device:
            return None
        
        # Basic validation
        validation_issues = self.device_manager.validate_device_access(device)
        if validation_issues:
            print("Destination device issues:")
            for issue in validation_issues:
                print(f"  • {issue}")
            return None
        
        return device
    
    def _create_options_from_args(self, args) -> CloneOptions:
        """Create CloneOptions from parsed arguments"""
        # Start with scenario if specified
        if args.scenario:
            scenario_map = {
                "sd-to-nvme": "sd_to_nvme",
                "nvme-to-usb": "nvme_to_usb", 
                "backup": "backup"
            }
            options = create_options_from_scenario(scenario_map[args.scenario])
        else:
            options = CloneOptions()
        
        # Override with manual settings
        if args.root_resize == "preserve":
            options.root_resize = RootResizeConfig.preserve()
        elif args.root_resize == "fill":
            options.root_resize = RootResizeConfig.fill()
        elif args.root_resize == "custom" and args.root_size:
            size_bytes = parse_size(args.root_size)
            options.root_resize = RootResizeConfig.custom(size_bytes)
        
        # Boot config mode
        boot_config_map = {
            "partuuid": BootConfigMode.PARTUUID,
            "device": BootConfigMode.DEVICE,
            "preserve": BootConfigMode.PRESERVE
        }
        options.boot_config_mode = boot_config_map[args.boot_config]
        
        # Other options
        options.verify_clone = not args.no_verify
        options.create_backup = not args.no_backup
        options.exclude_patterns.extend(args.exclude)
        options.quiet = args.quiet
        options.dry_run = args.dry_run
        
        return options
    
    def _show_dry_run(self, plan, quiet: bool = False) -> bool:
        """Show what would be done without actually doing it"""
        if quiet:
            # Minimal output for scripts
            print("DRY RUN - No changes made")
            print(f"Operations: {len(plan.operations)}")
            print(f"Data to copy: {plan.total_data_size}")
            print(f"Estimated time: {plan.estimated_duration}")
            return True
        
        print("DRY RUN - The following operations would be performed:")
        print()
        print(f"Source: {plan.source.display_name}")
        print(f"Destination: {plan.destination.display_name}")
        print()
        
        print("Operations:")
        for i, op in enumerate(plan.operations, 1):
            duration = ""
            if op.estimated_duration:
                total_seconds = int(op.estimated_duration.total_seconds())
                if total_seconds < 60:
                    duration = f" ({total_seconds}s)"
                else:
                    duration = f" ({total_seconds//60}m)"
            
            print(f"  {i:2d}. {op.description}{duration}")
        
        print()
        print(f"Total estimated time: {plan.estimated_duration}")
        print(f"Data to copy: {plan.total_data_size}")
        print(f"Free space after: {plan.final_free_space_human}")
        
        return True
    
    def _confirm_headless_execution(self, plan) -> bool:
        """Confirm execution in headless mode"""
        print("Clone plan created successfully.")
        print(f"This will COMPLETELY ERASE {plan.destination.display_name}")
        print("Type 'yes' to confirm, anything else to abort:")
        
        try:
            response = input().strip().lower()
            return response == "yes"
        except (EOFError, KeyboardInterrupt):
            return False
    
    def _execute_headless(self, plan, quiet: bool = False) -> bool:
        """Execute clone in headless mode"""
        if not quiet:
            print("Starting clone operation...")
        
        # This would normally use CloneExecutor
        # For now, just show placeholder
        print("Clone execution would start here...")
        print("This requires the CloneExecutor implementation.")
        
        return True


def create_cli_parser() -> argparse.ArgumentParser:
    """Create the main CLI parser for the entry point"""
    parser = argparse.ArgumentParser(
        description="Pi-PyClone: Raspberry Pi disk cloning tool"
    )
    
    parser.add_argument("--interactive", action="store_true",
                       help="Force interactive mode (default if no other args)")
    parser.add_argument("--version", action="version", version="pi-pyclone 0.1.0")
    
    # Add subcommands for different modes
    subparsers = parser.add_subparsers(dest="mode", help="Operation mode")
    
    # Interactive mode (default)
    interactive_parser = subparsers.add_parser("interactive", 
                                             help="Interactive guided mode")
    
    # Clone command (headless)
    clone_parser = subparsers.add_parser("clone", help="Direct clone operation")
    
    # Add all the headless CLI arguments to clone subcommand
    cli = HeadlessCLI()
    for action in cli.parser._actions:
        if action.dest not in ['help']:
            clone_parser.add_argument(*action.option_strings, **{
                k: v for k, v in vars(action).items() 
                if k not in ['option_strings', 'dest', 'container']
            })
    
    return parser
