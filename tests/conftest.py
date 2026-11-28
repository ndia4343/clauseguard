"""
Pytest configuration and early module initialization.
Loads project root and initializes C extensions in main thread before test collection.
"""

import os
import sys

# Ensure repository root is on sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Early initialization of faiss in primary thread
try:
    import faiss
except Exception:
    pass
