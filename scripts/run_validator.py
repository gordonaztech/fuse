"""Run the Fuse SN47 validator. See docs/validator.md."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fusesn.cli import main

sys.exit(main(sys.argv[1:]))
