"""Entry point for the frozen build.

`sentinel/__main__.py` relies on package-relative imports, which do not work when
PyInstaller runs it as a top-level script. This module imports the package
properly and hands over to the same CLI.
"""

import sys

from sentinel.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["gui"]))
