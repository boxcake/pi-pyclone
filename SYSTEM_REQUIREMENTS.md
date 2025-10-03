# System Requirements and Dependencies

## Python Dependencies

Pi-PyClone uses only standard Python packages available on PyPI:

- **rich>=13.0.0** - Beautiful terminal interfaces and progress bars
- **click>=8.0.0** - Command line interface framework
- **psutil>=5.9.0** - System and process utilities
- **pyyaml>=6.0** - YAML configuration file support
- **typing-extensions>=4.0.0** - Type hints for older Python versions

## System Requirements

### Operating System
- **Linux only** - Designed specifically for Raspberry Pi OS and other Linux distributions
- **Root privileges required** - Must run as root/sudo for disk operations

### Required System Tools

Pi-PyClone relies on standard Linux utilities that should be pre-installed on most systems:

**Essential tools:**
- `lsblk` - List block devices (from util-linux package)
- `mount`/`umount` - Mount/unmount filesystems (from util-linux)
- `blockdev` - Block device utilities (from util-linux)
- `sync` - Synchronize filesystem caches (from coreutils)

**Filesystem tools:**
- `mkfs.*` - Make filesystem tools (various packages)
- `e2fsck` - ext2/3/4 filesystem checker (from e2fsprogs)
- `fsck.fat` - FAT filesystem checker (from dosfstools)
- `e2label` - ext2/3/4 label utility (from e2fsprogs)
- `fatlabel` - FAT label utility (from dosfstools)

**Partitioning tools:**
- `partprobe` - Inform kernel of partition table changes (from parted)

### Package Installation

On Debian/Ubuntu/Raspberry Pi OS:
```bash
sudo apt update
sudo apt install util-linux e2fsprogs dosfstools parted coreutils
```

On CentOS/RHEL/Fedora:
```bash
sudo yum install util-linux e2fsprogs dosfstools parted coreutils
# or on newer versions:
sudo dnf install util-linux e2fsprogs dosfstools parted coreutils
```

### Verification

Check if required tools are available:
```bash
# Check essential utilities
which lsblk mount umount blockdev sync
which mkfs.ext4 mkfs.vfat e2fsck fsck.fat
which partprobe

# Test basic functionality
lsblk --version
parted --version
```

## Why No Python Partitioning Libraries?

Pi-PyClone intentionally uses system utilities instead of Python bindings like `python-parted` for several reasons:

1. **Reliability** - System tools are battle-tested and stable
2. **Availability** - Pre-installed on most Linux systems
3. **Compatibility** - Works across different Linux distributions
4. **Maintenance** - No complex Python bindings to maintain
5. **Safety** - Well-established tools with known behavior

## Raspberry Pi Compatibility

Pi-PyClone is designed to work on:
- **Raspberry Pi OS** (Debian-based)
- **Ubuntu** for Raspberry Pi
- **Other ARM64/ARM32 Linux distributions**

Tested on:
- Raspberry Pi 4B and 5
- Raspberry Pi Zero 2 W
- Standard Linux x86_64 systems (for testing)

## Installation Verification

After installing pi-pyclone, verify the system is ready:

```bash
# Install pi-pyclone
pip install pi-pyclone

# Check if all dependencies are satisfied
pi-pyclone --help

# Verify system tools (as root)
sudo pi-pyclone --version
```

If you encounter missing system tools, install them using your distribution's package manager as shown above.
