"""Entry point for the Windows and macOS bundles (PyInstaller): runs ``python -m tempest``."""

import tempest.__main__  # noqa: F401  (parses the arguments and runs the window)
