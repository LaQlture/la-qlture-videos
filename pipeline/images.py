"""Images d'archives libres (Wikimedia Commons) pour les vidéos « histoire ».

Chercher des images (à faire en écrivant le contenu) :
    python3 pipeline/images.py chercher "Statue of Liberty 1886"
    → liste de fichiers « File:… » avec taille et licence

Télécharger pour vérifier à l'œil (ouvrir ensuite le .jpg avec l'outil Read) :
    python3 pipeline/images.py voir "File:Xxx.jpg"

Dans le JSON, mettre le titre exact du fichier dans le champ "image" du segment.
make.py télécharge les images toutes seules ; si une image échoue, la carte texte est utilisée à la place.
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request

UA = "laqlture-videos/1.0 (https://github.com/LaQlture/la-qlture-videos)"
API = "https://commons.wikimedia.org/w/api.php"


def _get(url, binary=False, tries=6):
    """Requête avec User-Agent (obligatoire chez Wikimedia) et patience en cas de 429 (trop de requêtes)."""
    for k in range(tries):
        try:
            time.sleep(0.8)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
            return data if binary else json.loads(data)
        except Exception as e:
            if k == tries - 1: raise
            wait = 5 * (k + 1)
            ra = getattr(e, "headers", None) and e.headers.get("Retry-After")
            if ra and str(ra).isdigit(): wait = max(wait, int(ra))
            time.sleep(min(wait, 40))


def _clean(x):
    return html.unescape(re.sub(r"<[^>]+>", "", x or "")).strip()


def info(title, width=960):   # 960 px : taille de vignette standard Wikimedia (les autres tailles sont limitées)
    q = urllib.parse.urlencode({"action": "query", "format": "json", "titles": title, "prop": "imageinfo",
                                "iiprop": "url|size|extmetadata", "iiurlwidth": width})
    pages = _get(f"{API}?{q}")["query"]["pages"]
    page = next(iter(pages.values()))
    ii = page["imageinfo"][0]; md = ii.get("extmetadata", {})
    url = ii.get("thumburl") or ii["url"]
    if "thumb.wikimedia.org" not in url and width > 120:
        # image plus petite que la vignette demandée : Wikimedia renvoie l'original, qui est bloqué ici ;
        # on redemande la plus grande taille de vignette standard inférieure à la largeur de l'original
        std = [s for s in (120, 250, 330, 500, 960) if s < (ii.get("width") or 0)]
        if std: return info(title, std[-1])
    lic = _clean(md.get("LicenseShortName", {}).get("value", ""))
    artist = re.sub(r"\s+", " ", _clean(md.get("Artist", {}).get("value", "")))
    half = len(artist) // 2
    if half and artist[:half] == artist[half:]: artist = artist[:half]
    if re.search(r"unknown|inconnu|anonym", artist, re.I): artist = ""
    return dict(url=url, w=ii.get("width"), h=ii.get("height"), licence=lic, auteur=artist[:60])


def credit(meta):
    lic = meta["licence"] or "Wikimedia Commons"
    if re.search(r"public domain|domaine public|^pd|cc0", lic, re.I):
        return "Image : Wikimedia Commons (domaine public)"
    return f"Image : {meta['auteur'] or 'Wikimedia Commons'} · {lic}"


HD = (1280, 1920, 2560, 3840)   # tailles de vignette Wikimedia qui passent (vérifié le 01/12/2026)

def info_hd(title, min_h=2050):
    """Comme info(), mais assez grande pour remplir un écran vertical 1080×1920 sans flou :
    hauteur ≥ min_h si l'original le permet."""
    base = info(title)
    w, h = base.get("w") or 0, base.get("h") or 0
    if not w or not h: return base
    need = min_h * w / h
    sizes = [s for s in HD if s < w]                       # vignettes réelles uniquement (l'original est bloqué)
    order = [s for s in sizes if s >= need] + sorted([s for s in sizes if s < need], reverse=True)
    for s in order:
        q = urllib.parse.urlencode({"action": "query", "format": "json", "titles": title, "prop": "imageinfo",
                                    "iiprop": "url", "iiurlwidth": s})
        ii = next(iter(_get(f"{API}?{q}")["query"]["pages"].values()))["imageinfo"][0]
        if "/thumb/" in (ii.get("thumburl") or ""): return info(title, s)
    return base

def fetch(title, work, hd=False):
    """Télécharge l'image dans le dossier de travail (960 px de large, ou haute définition si hd=True).
    Retourne (chemin, crédit) ou (None, None)."""
    os.makedirs(os.path.join(work, "img"), exist_ok=True)
    path = os.path.join(work, "img", re.sub(r"[^A-Za-z0-9._-]", "_", title)[:120] + (".hd" if hd else "") + ".img")
    try:
        import io
        from PIL import Image
        if os.path.exists(path):
            try: Image.open(path).verify()
            except Exception: os.remove(path)
        meta = None
        if hd and not os.path.exists(path):
            # haute définition : un essai rapide ; Wikimedia limite fort les grandes vignettes → sinon 960 px
            try:
                meta = info_hd(title); data = _get(meta["url"], binary=True, tries=2)
                Image.open(io.BytesIO(data)).verify(); open(path, "wb").write(data)
            except Exception as e:
                print(f"[image] HD refusée pour {title!r} ({str(e)[:40]}) → version 960 px", flush=True); meta = None
        if meta is None: meta = info(title)
        if not os.path.exists(path):
            data = _get(meta["url"], binary=True)
            Image.open(io.BytesIO(data)).verify()      # n'enregistre que de vraies images
            open(path, "wb").write(data)
        return path, credit(meta)
    except Exception as e:
        print(f"[image] échec pour {title!r} : {e} → carte texte à la place", flush=True)
        return None, None


def search(text, n=10):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": text,
                                "gsrnamespace": 6, "gsrlimit": n, "prop": "imageinfo", "iiprop": "size|extmetadata|mime"})
    pages = _get(f"{API}?{q}").get("query", {}).get("pages", {})
    for p in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        ii = p["imageinfo"][0]
        if ii.get("mime") not in ("image/jpeg", "image/png"): continue
        lic = _clean(ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", ""))
        print(f"{p['title']}  |  {ii['width']}x{ii['height']}  |  {lic}")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("chercher", "voir"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "chercher":
        search(" ".join(sys.argv[2:]))
    else:
        t = sys.argv[2]; path, cr = fetch(t, "/tmp/laqlture/apercu", hd=True)
        if path:
            from PIL import Image
            im = Image.open(path).convert("RGB"); W0, H0 = im.size
            out = path[:-4] + ".jpg"; im.thumbnail((720, 720)); im.save(out)
            ok = "OK plein écran" if H0 >= 1700 else f"TROP PETITE pour le plein écran ({H0} px de haut) : en choisir une autre"
            print(out); print(cr); print(f"taille : {W0}x{H0} → {ok}")
