"""Télécharge une photo exportée de Canva et la range dans le dépôt (JPEG ≤ 1080 px, qualité 85).

Usage : python3 pipeline/get_photo.py <url d'export Canva> photos/<date>_<type>/<nom>.jpg
"""
import io, os, sys, urllib.request
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

def main(url, dest):
    if not url.startswith("https://export-download.canva.com/"):
        raise SystemExit("URL refusée : seules les exportations Canva (export-download.canva.com) sont acceptées")
    full = dest if os.path.isabs(dest) else os.path.join(REPO, dest)
    data = urllib.request.urlopen(url, timeout=90).read()
    im = Image.open(io.BytesIO(data)); im.load()
    im = im.convert("RGB")
    if min(im.size) < 400: raise SystemExit(f"image trop petite : {im.size}")
    if max(im.size) > 1080: im.thumbnail((1080, 1080), Image.LANCZOS)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    im.save(full, "JPEG", quality=85, optimize=True)
    print(f"OK {dest} {im.size[0]}x{im.size[1]} {os.path.getsize(full) // 1024} Ko")

if __name__ == "__main__":
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
