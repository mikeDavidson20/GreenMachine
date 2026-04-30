from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import app as app

# Ensure Flask can resolve templates/static when running under /api
app.template_folder = str(ROOT / "templates")
app.static_folder = str(ROOT / "static")
