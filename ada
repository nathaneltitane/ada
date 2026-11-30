#!/usr/bin/env python3
"""ADA launcher. Finds the ada_agent package next to the repository (source/) or in the installed library."""
import os
import sys

here = os.path.dirname(os.path.realpath(__file__))
for candidate in (os.environ.get("ADA_LIBRARY", ""),
				  os.path.join(here, "source"),
				  os.path.join(here, "..", "share", "ada", "library")):
	if candidate and os.path.isdir(os.path.join(candidate, "ada_agent")):
		sys.path.insert(0, os.path.realpath(candidate))
		break
else:
	sys.exit("ada: error: ada_agent package not found (reinstall with install.sh)")

from ada_agent.command_line import main

if __name__ == "__main__":
	sys.exit(main())
