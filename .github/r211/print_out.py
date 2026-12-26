"""THROWAWAY (R211): print the walk outputs into the job log (artifacts cannot be fetched from the
session): text files whole, pictures as JPEG base64 between markers."""
import base64, io, sys
from pathlib import Path
from PIL import Image
out = Path(sys.argv[1])
for f in sorted(out.rglob("*")):
    if f.is_dir():
        continue
    if f.suffix.lower() in (".png", ".jpg"):
        im = Image.open(f).convert("RGB")
        if im.width > 1600:
            im = im.resize((1600, int(im.height * 1600 / im.width)))
        b = io.BytesIO(); im.save(b, "JPEG", quality=60)
        s = base64.b64encode(b.getvalue()).decode()
        print(f"R211-IMG-BEGIN {f.relative_to(out).as_posix()}")
        for i in range(0, len(s), 4000):
            print("R211-IMG " + s[i:i + 4000])
        print(f"R211-IMG-END {f.relative_to(out).as_posix()}")
    else:
        print(f"R211-FILE-BEGIN {f.relative_to(out).as_posix()}")
        try:
            print(f.read_text(encoding="utf-8", errors="replace"))
        except Exception as e:
            print("unreadable", e)
        print(f"R211-FILE-END {f.relative_to(out).as_posix()}")
