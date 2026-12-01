"""Fabrique une vidéo à partir d'un fichier de contenu JSON.

Usage : python pipeline/make.py contenu/AAAA-MM-JJ_type.json
Sortie : videos/AAAA-MM-JJ_type.mp4 + planche de vérification dans /tmp/laqlture/<date>/verif.jpg
"""
import json, multiprocessing as mp, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import encode, assemble, duration, FPS, free_voice

MIN_DUR = 62.0   # monétisation TikTok : plus d'1 minute
OBJ = None

def _render(args):
    name, dur, path = args
    encode(path, dur, OBJ.frame_fn(name))
    return name

def check_legende(c):
    """La description TikTok doit commencer par « Quiz n°N » / « Histoire n°N » (jamais « #N », que TikTok prendrait
    pour un hashtag) et avoir 5 hashtags maximum (limite TikTok)."""
    import re
    leg = c.get("legende", ""); n = c.get("numero")
    attendu = f"{'Quiz' if c['type'] == 'quiz' else 'Histoire'} n°{n}"
    if not leg.startswith(attendu):
        raise SystemExit(f"LÉGENDE : elle doit commencer par « {attendu} » (actuellement : {leg[:40]!r})")
    tags = re.findall(r"#\w+", leg)   # tout « # » compte comme hashtag pour TikTok : d'où « n°6 » et pas « #6 »
    if len(tags) > 5:
        raise SystemExit(f"LÉGENDE : {len(tags)} hashtags, TikTok en accepte 5 maximum ({' '.join(tags)})")
    if len(leg) > 2000:
        raise SystemExit("LÉGENDE : trop longue")
    print(f"légende OK : « {attendu} », {len(tags)} hashtags", flush=True)

def main(src):
    global OBJ
    c = json.load(open(src))
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    work = f"/tmp/laqlture/{c['date']}_{c['type']}"; os.makedirs(work, exist_ok=True)
    if c["type"] == "quiz":
        from quiz import Quiz; OBJ = Quiz(c, work)
    elif c["type"] == "histoire":
        from story import Story; OBJ = Story(c, work)
    else:
        raise SystemExit("type inconnu : " + c["type"])
    check_legende(c)
    t = time.time()
    # voix (+ synchro) dans un processus séparé : les modèles (plusieurs Go) sont libérés à la fin,
    # sinon le montage en parallèle manque de mémoire
    ctx = mp.get_context("fork"); q = ctx.Queue()
    def _child():
        try:
            OBJ.voices(); free_voice(); q.put(("ok", OBJ.__dict__))
        except BaseException as e:
            q.put(("erreur", repr(e)))
    pr = ctx.Process(target=_child); pr.start(); st, res = q.get(); pr.join()
    if st != "ok": raise SystemExit(f"échec de la voix : {res}")
    OBJ.__dict__.update(res)
    tl = OBJ.timeline(); total = sum(d for _, d in tl)
    print(f"voix OK ({time.time()-t:.0f}s) — durée prévue {total:.1f}s", flush=True)
    if total < MIN_DUR:
        raise SystemExit(f"TROP COURT : {total:.1f}s < {MIN_DUR}s — allonger le texte")

    # planche de vérification (les moments les plus chargés)
    from PIL import Image
    frames = [OBJ.frame_fn(n)(tt).convert("RGB").resize((360, 640)) for n, tt in OBJ.check_frames()]
    sheet = Image.new("RGB", (360 * len(frames), 640))
    for k, f in enumerate(frames): sheet.paste(f, (360 * k, 0))
    sheet.save(f"{work}/verif.jpg", quality=88)

    jobs = [(n, d, f"{work}/{n}.mp4") for n, d in tl]
    with mp.get_context("fork").Pool(max(1, min(4, os.cpu_count() or 2))) as pool:
        for n in pool.imap_unordered(_render, jobs): print("scène", n, flush=True)
    wav = f"{work}/mix.wav"; OBJ.audio(tl, wav)
    os.makedirs(f"{repo}/videos", exist_ok=True)
    out = f"{repo}/videos/{c['date']}_{c['type']}.mp4"
    assemble([j[2] for j in jobs], wav, out)
    d = duration(out)
    print(json.dumps({"video": out, "duree": round(d, 1), "verif": f"{work}/verif.jpg", "temps_s": round(time.time() - t)}))
    if d < MIN_DUR: raise SystemExit("vidéo trop courte")

if __name__ == "__main__":
    main(sys.argv[1])
