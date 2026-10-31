from pathlib import Path
import sys
from PIL import Image

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
from modules.webui import PAGE

(root / "editor.html").write_text(PAGE, encoding="utf-8")
Image.new("RGBA", (900, 300)).save(root / "empty.png")
