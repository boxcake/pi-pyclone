"""
Main entry point for pi-pyclone.
"""

import sys
import os
from pathlib import Path

# Add src directory to Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.ui.interactive import InteractiveUI
from src.ui.cli import HeadlessCLI, create_cli_parser
from src.utils.system import SystemUtils


def main():
    """Main entry point supporting both interactive and headless modes"""
    
    # Check for root privileges early
    if not SystemUtils.is_root():
        print("Error: pi-pyclone must be run as root")
        print("Use: sudo pi-pyclone")
        sys.exit(1)
    
    # Parse initial arguments to determine mode
    parser = create_cli_parser()
    
    # If no arguments or just --interactive, use interactive mode
    if len(sys.argv) == 1 or (len(sys.argv) == 2 and sys.argv[1] == "--interactive"):
        try:
            ui = InteractiveUI()
            success = ui.run()
        except ImportError as e:
            print("Error: Missing required dependencies for interactive mode")
            print("Install with: pip install rich")
            sys.exit(1)
        except KeyboardInterrupt:
            print("\nOperation cancelled by user")
            sys.exit(1)
        except Exception as e:
            print(f"Error: {e}")
            sys.exit(1)
    else:
        # Parse all arguments for mode detection
        try:
            args = parser.parse_args()
        except SystemExit:
            # argparse calls sys.exit on error, just re-raise
            raise
        
        if args.mode == "interactive" or (not args.mode and args.interactive):
            # Interactive mode explicitly requested
            try:
                ui = InteractiveUI()
                success = ui.run()
            except ImportError:
                print("Error: Missing required dependencies for interactive mode")
                print("Install with: pip install rich")
                sys.exit(1)
        elif args.mode == "clone":
            # Headless clone mode
            cli = HeadlessCLI()
            # Remove the mode argument and pass the rest
            remaining_args = [arg for arg in sys.argv[1:] if arg != "clone"]
            success = cli.run(remaining_args)
        else:
            # Default to headless if arguments provided
            cli = HeadlessCLI()
            success = cli.run(sys.argv[1:])
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
