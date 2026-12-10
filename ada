#!/usr/bin/env python3
"""ADA launcher. Finds the ada_agent package next to the repository (source/) or in the installed library."""
import os
import sys

# oldest python that runs ada, as in install

VERSION_PYTHON = (3, 10)
if sys.version_info < VERSION_PYTHON:
	sys.exit(f"ada: error: Python {VERSION_PYTHON[0]}.{VERSION_PYTHON[1]} or newer required, this is {sys.version_info[0]}.{sys.version_info[1]}")

directory_launcher = os.path.dirname(os.path.realpath(__file__))
for directory_candidate in (os.environ.get("ADA_LIBRARY", ""),
				  os.path.join(directory_launcher, "source"),
				  os.path.join(directory_launcher, "..", "share", "ada", "library")):
	if directory_candidate and os.path.isdir(os.path.join(directory_candidate, "ada_agent")):
		sys.path.insert(0, os.path.realpath(directory_candidate))
		break
else:
	sys.exit("ada: error: ada_agent package not found (reinstall with install)")

from ada_agent.command_line import main, signals_end_follow

if __name__ == "__main__":
	signals_end_follow()
	sys.exit(main())
