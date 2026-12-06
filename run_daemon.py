"""Start the collector without depending on the working directory.

Used by the autostart entry: at logon Windows runs the command from
`C:\\Windows\\System32`, where `python -m sentinel` cannot find the package.
This script puts its own folder on `sys.path` first, so it works from anywhere.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from sentinel.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(["daemon", "--quiet"]))
