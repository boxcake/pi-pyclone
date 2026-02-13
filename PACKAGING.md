# Packaging Guide for pi-pyclone

This guide covers how to build and distribute pi-pyclone to PyPI.

## Prerequisites

1. Python 3.8+
2. Build tools:
   ```bash
   pip install build twine
   ```

## Building the Package

1. **Clean previous builds:**
   ```bash
   rm -rf build/ dist/ *.egg-info/
   ```

2. **Build the package:**
   ```bash
   python -m build
   ```

   This creates both source distribution (.tar.gz) and wheel (.whl) in the `dist/` directory.

## Testing the Package Locally

1. **Install in development mode:**
   ```bash
   pip install -e .
   ```

2. **Test the installation:**
   ```bash
   pi-pyclone --help
   ```

## Publishing to PyPI

### Test PyPI (Recommended First)

1. **Upload to Test PyPI:**
   ```bash
   python -m twine upload --repository testpypi dist/*
   ```

2. **Test installation from Test PyPI:**
   ```bash
   pip install -i https://test.pypi.org/simple/ pi-pyclone
   ```

### Production PyPI

1. **Upload to PyPI:**
   ```bash
   python -m twine upload dist/*
   ```

2. **Install from PyPI:**
   ```bash
   pip install pi-pyclone
   ```

## Version Management

1. Update version in `pi_pyclone/__init__.py`
2. Update any version references in documentation
3. Create a git tag:
   ```bash
   git tag v0.1.0
   git push origin v0.1.0
   ```

## Release Checklist

- [ ] Update version number
- [ ] Update CHANGELOG.md
- [ ] Run tests: `pytest`
- [ ] Check code formatting: `black --check .`
- [ ] Check type hints: `mypy pi_pyclone/`
- [ ] Build package: `python -m build`
- [ ] Test on Test PyPI
- [ ] Create git tag
- [ ] Upload to PyPI
- [ ] Verify installation

## Package Structure

```
pi-pyclone/
├── pyproject.toml       # Modern Python packaging config
├── LICENSE              # MIT license
├── README.md            # Package description for PyPI
├── .gitignore          # Git ignore patterns
├── pi_pyclone/         # Main package directory
│   ├── __init__.py     # Package version and metadata
│   ├── main.py         # Entry point
│   ├── py.typed        # Type hint marker
│   ├── core/           # Core functionality
│   ├── models/         # Data models
│   ├── ui/             # User interfaces
│   └── utils/          # Utilities
└── tests/              # Test directory
```

## Distribution Files

After building, you'll have:

- `dist/pi_pyclone-0.1.0.tar.gz` - Source distribution
- `dist/pi_pyclone-0.1.0-py3-none-any.whl` - Wheel distribution

Both should be uploaded to PyPI.
