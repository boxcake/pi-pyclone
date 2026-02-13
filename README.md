# Pi-PyClone

A modern, Python-based Raspberry Pi disk cloning tool with enhanced safety, better user experience, and comprehensive validation.

## Features

- **Interactive Guided Setup**: Step-by-step wizard for easy configuration
- **Comprehensive Safety Checks**: Multiple validation layers to prevent data loss
- **Flexible Partition Resizing**: Preserve, fill, or custom size options
- **Automatic Boot Configuration**: Updates cmdline.txt and fstab for new devices
- **Real-time Progress Monitoring**: Detailed progress bars and time estimates
- **Scenario Templates**: Quick setup for common use cases (SD→NVMe, backup, etc.)
- **Both Interactive and Headless Modes**: GUI for beginners, CLI for automation

## Requirements

- Python 3.8+
- Root privileges (sudo)
- Rich library for interactive UI
- Linux system with standard utilities (lsblk, mount, etc.)

## Installation

```bash
git clone https://github.com/yourusername/pi-pyclone
cd pi-pyclone
pip install -r requirements.txt
```

## Usage

### Interactive Mode (Recommended)

```bash
sudo python main.py
```

This launches the interactive wizard that guides you through:
1. Source device selection
2. Destination device selection  
3. Clone configuration
4. Plan review and confirmation
5. Execution with progress monitoring

### Headless Mode

For automation and scripting:

```bash
# Basic clone with default settings
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/nvme0n1

# Use scenario template
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/nvme0n1 --scenario sd-to-nvme

# Custom root partition size
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/sda \
                          --root-resize custom --root-size 20G

# Dry run to see what would happen
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/sda --dry-run

# Unattended operation
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/sda --force --quiet
```

### Command Line Options

```
--source DEVICE         Source device path (e.g., /dev/mmcblk0)
--dest DEVICE           Destination device path (e.g., /dev/nvme0n1)
--root-resize MODE      Root partition resize: preserve, fill, custom
--root-size SIZE        Custom root size (e.g., 20G, 5000M)
--boot-config MODE      Boot config update: partuuid, device, preserve
--scenario TEMPLATE     Use scenario: sd-to-nvme, nvme-to-usb, backup
--dry-run              Show plan without executing
--force                Skip confirmations
--quiet                Minimize output
--no-verify            Skip verification
--exclude PATTERN      Add exclude pattern (repeatable)
```

## Common Scenarios

### SD Card to NVMe Upgrade (Pi 4/5)
```bash
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/nvme0n1 --scenario sd-to-nvme
```

### Create USB Backup
```bash  
sudo python main.py clone --source /dev/nvme0n1 --dest /dev/sda --scenario backup
```

### Custom Configuration
```bash
sudo python main.py clone --source /dev/mmcblk0 --dest /dev/sda \
                          --root-resize custom --root-size 10G \
                          --boot-config partuuid
```

## Safety Features

- **System Disk Protection**: Prevents cloning to mounted system disks
- **Multiple Confirmations**: Requires explicit confirmation for destructive operations
- **Validation Engine**: Comprehensive pre-flight checks
- **Backup Creation**: Automatically backs up original boot configuration
- **Rollback Support**: Can undo configuration changes if needed

## Architecture

The tool is built with a modular architecture:

```
src/
├── core/           # Core functionality
│   ├── device_manager.py    # Device discovery and analysis
│   └── clone_planner.py     # Operation planning
├── models/         # Data models
│   ├── device.py           # Device and partition models
│   └── plan.py             # Clone plan and options
├── ui/             # User interfaces
│   ├── interactive.py      # Interactive CLI
│   └── cli.py              # Headless CLI
└── utils/          # Utilities
    ├── system.py           # System operations
    ├── validation.py       # Safety validation
    └── progress.py         # Progress tracking
```

## Development Status

This is a proof-of-concept implementation. The core architecture and interactive UI are complete, but the actual clone execution (CloneExecutor) needs implementation.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## License

MIT License - see LICENSE file for details.

## Acknowledgments

- Inspired by the original rpi-clone bash script by Bill Wilson
- Built with Python and the Rich library for beautiful terminal output
