# Quick setup script to complete the package migration

import shutil
import os
from pathlib import Path

def migrate_package():
    """Migrate from src/ structure to pi_pyclone/ for PyPI packaging"""
    
    src_dir = Path("src")
    dest_dir = Path("pi_pyclone") 
    
    if not src_dir.exists():
        print("Source directory 'src' not found")
        return
    
    print("Migrating package structure for PyPI...")
    
    # Copy all subdirectories and files
    for item in src_dir.rglob("*"):
        if item.is_file():
            # Calculate relative path from src
            rel_path = item.relative_to(src_dir)
            dest_path = dest_dir / rel_path
            
            # Create parent directories if needed
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Copy file
            shutil.copy2(item, dest_path)
            print(f"Copied: {rel_path}")
    
    print("Migration complete!")
    print("You can now run: python -m build")

if __name__ == "__main__":
    migrate_package()
