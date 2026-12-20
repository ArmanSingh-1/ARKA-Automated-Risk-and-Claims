import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARKA_AUTO_TRAIN", "true")
os.environ.pop("ADMIN_API_KEY", None)
