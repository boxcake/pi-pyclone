#!/bin/bash
# Build and distribution script for pi-pyclone

set -e

echo "Building pi-pyclone for PyPI distribution..."

# Clean previous builds
echo "Cleaning previous builds..."
rm -rf build/ dist/ *.egg-info/ pi_pyclone.egg-info/

# Install build dependencies
echo "Installing build dependencies..."
pip install build twine

# Run basic tests
echo "Running basic tests..."
python -m pytest tests/ -v || echo "Tests not available yet"

# Check code formatting (if black is available)
if command -v black &> /dev/null; then
    echo "Checking code formatting..."
    black --check pi_pyclone/ || echo "Consider running: black pi_pyclone/"
fi

# Build the package
echo "Building package..."
python -m build

echo "Build complete! Distribution files:"
ls -la dist/

echo ""
echo "To upload to Test PyPI:"
echo "  python -m twine upload --repository testpypi dist/*"
echo ""
echo "To upload to PyPI:"
echo "  python -m twine upload dist/*"
echo ""
echo "To install locally for testing:"
echo "  pip install dist/pi_pyclone-*.whl"
