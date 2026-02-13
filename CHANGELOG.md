# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2024-01-XX

### Added
- Initial release of pi-pyclone
- Interactive command-line interface with rich terminal UI
- Headless CLI mode for automation and scripting
- Comprehensive device discovery and validation
- Multiple partition resize options (preserve, fill, custom)
- Scenario templates for common use cases (SD→NVMe, backup, etc.)
- Safety validation engine with multiple confirmation levels
- Boot configuration updates (cmdline.txt, fstab)
- Progress tracking and time estimation
- Support for common Pi device types (SD, NVMe, USB, etc.)

### Security
- System disk protection to prevent accidental system destruction
- Multiple safety confirmations for destructive operations
- Comprehensive validation before any disk operations

## Project Status

This is an alpha release with core architecture and UI complete. 
The actual clone execution engine still needs implementation.

### What Works
- Device discovery and analysis
- Interactive UI flow
- Plan creation and validation
- Headless CLI with full argument support
- Safety checks and warnings

### What's Missing
- CloneExecutor implementation (actual disk operations)
- Boot configuration file editing
- Test suite
- Error recovery mechanisms

### Planned Features
- Complete clone execution
- Web-based UI option
- Advanced partition management
- Incremental cloning
- Clone verification checksums
- Automated testing framework
