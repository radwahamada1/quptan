"""Double-click (or run with pythonw) to start Quptan without a console window."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quptan.app import main
sys.exit(main())
