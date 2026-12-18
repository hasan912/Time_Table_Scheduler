import os
import sys

# Make `import structures`, `import scheduler` ... work when pytest runs from any folder.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
