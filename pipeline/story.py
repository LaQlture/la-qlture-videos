"""Vidéo « Histoire racontée » : un sujet raconté phrase par phrase, photo d'archive (Wikimedia Commons) ou carte
mot-clé + sous-titres synchronisés. En haut : « HISTOIRE N°N » + le titre (qui ne doit pas dévoiler la chute)."""
import math, os, re
from PIL import Image, ImageDraw, ImageOps
from common import *
from common import _dummy
import images

CX = W // 2 - 30           # centre décalé à gauche (icônes TikTok à droite)
CARD_Y, CARD_W, CARD_H = 400, 880, 470
IMG_Y, IMG_W, IMG_H, ZOOM = 300, 880, 680, 1.08
CAP_Y = 1110
PALETTE = [(124, 92, 255), (255, 92, 138), (0, 168, 255), (255, 159, 28), (46, 204, 113), (231, 76, 60)]
DEMAIN = {"quiz": "Abonne-toi : demain, un nouveau quiz t'attend !",
          "histoire": "Abonne-toi : demain, une nouvelle histoire t'attend !"}

# petits mots qui ne doivent jamais finir un sous-titre ni une ligne (ils annoncent la suite)
WEAK = set("""de d' du des la le les l' un une à au aux et ou en pour par sur sous dans avec sans chez vers
que qu' qui dont où ne n' se s' ce c' cet cette ces son sa ses leur leurs mon ma mes ton ta tes notre votre
il elle ils elles on je j' tu nous vous y est a très plus moins si mais car donc comme""".split())

def _weak(w):
    w = w.lower().strip("«»\"“”(),")
    return w in WEAK or (len(w) >= 2 and w[-1] in "'’" and w[:-1] + "'" in WEAK)

def _ends_phrase(w):
    return w.rstrip("»\"”)").endswith((",", ".", ";", ":", "!", "?", "…"))

NBSP = "\u00a0"
def tokens(text):
    """Mots, en gardant collés les guillemets et la ponctuation française (« mot », mot ?) avec une espace insécable."""
    text = re.sub(r"«\s+", "«" + NBSP, text); text = re.sub(r"\s+([»?!:;])", NBSP + r"\1", text)
    return [w for w in text.split(" ") if w]

def _cap(w): return w.lstrip("«" + NBSP)[:1].isupper()

def chunks(text, maxc=30, minc=12):
    """Découpe une phrase en sous-titres (≤ 2 lignes) aux endroits naturels :
    après la ponctuation si possible, jamais après un petit mot (« de », « la », « pour »…)."""
    words = tokens(text); out = []; i = 0
    while i < len(words):
        j = i; length = 0; best = None
        while j < len(words) and (length + len(words[j]) + (1 if j > i else 0) <= maxc or j == i):
            length += len(words[j]) + (1 if j > i else 0); j += 1
            if length >= minc and _ends_phrase(words[j - 1]): best = j   # coupe à la ponctuation
        if j >= len(words): end = len(words)
        elif best: end = best
        else:
            end = j
            # ne pas finir sur « de », « la »… ni couper un nombre de son unité (« 2,4 | millimètres »)
            # ni séparer un nom propre en deux (« Saint | Mary's »)
            while end - 1 > i and (_weak(words[end - 1]) or re.fullmatch(r"\d+([.,]\d+)?", words[end - 1])
                                   or (_cap(words[end - 1]) and _cap(words[end]) and end - 1 > i + 1)): end -= 1
            if len(" ".join(words[i:end])) < 8: end = j                      # jamais un sous-titre minuscule
        out.append(" ".join(words[i:end])); i = end
    # pas de dernier morceau minuscule : on le recolle au précédent
    if len(out) > 1 and len(out[-1]) <= 10:
        last = out.pop(); out[-1] += " " + last
    return out

def balanced_lines(text, f, maxw, strict=True):
    """1 ou 2 lignes équilibrées ; la 1re ligne ne finit jamais sur un petit mot et aucune ligne n'a un mot seul.
    strict : renvoie None si la seule coupe possible est mauvaise (on essaie alors une police plus petite)."""
    if _dummy.textlength(text, font=f) <= maxw: return [text]
    words = tokens(text); best = None
    for k in range(1, len(words)):
        l1, l2 = " ".join(words[:k]), " ".join(words[k:])
        w1, w2 = _dummy.textlength(l1, font=f), _dummy.textlength(l2, font=f)
        if max(w1, w2) > maxw: continue
        name = _cap(words[k - 1]) and _cap(words[k])          # ne pas couper « Louis | Béroud »
        num = bool(re.fullmatch(r"\d+([.,]\d+)?", words[k - 1]))                   # ni « 2,4 | mm »
        cost = abs(w1 - w2) + (10000 if _weak(words[k - 1]) else 0) + (5000 if (k == 1 and len(words[0]) <= 5) or (k == len(words) - 1 and len(words[-1]) <= 5) else 0) \
            + (3000 if name else 0) + (3000 if num else 0)
        if best is None or cost < best[0]: best = (cost, [l1, l2])
    if not best or (strict and best[0] >= 3000): return None
    return best[1]

class Story:
    def __init__(self, c, work):
        self.c, self.work = c, work
        self.num = c.get("numero")
        assert self.num, "il manque le champ « numero » (numéro de l'histoire, voir historique.md)"
        self.segs = [dict(s) for s in c["segments"]]
        self.segs.append(dict(texte=DEMAIN[c.get("demain", "quiz")], carte="ABONNE-TOI", outro=True))

    def voices(self):
        n_img = 0
        for s in self.segs:
            if s.get("image"):
                s["img"], s["credit"] = images.fetch(s["image"], self.work)
                n_img += bool(s["img"])
        print(f"images : {n_img} / {sum(1 for s in self.segs if s.get('image'))} téléchargées", flush=True)
        t = 0.3
        for k, s in enumerate(self.segs):
            s["dur"] = say(s.get("tts", s["texte"]), os.path.join(self.work, f"s{k}.wav"))
            s["t0"] = t; s["start"] = t - (0.3 if k == 0 else 0.15)
            t += s["dur"] + (0.32 if not s.get("outro") else 0)
            # sous-titres : morceaux répartis au prorata du nombre de caractères
            # durée d'affichage de chaque sous-titre ≈ temps que met la voix à le dire (lettres + pauses de ponctuation)
            cs = chunks(s["texte"])
            w = [len(x) + (6 if x.rstrip("»\"”").endswith((".", "!", "?", "…")) else 3 if _ends_phrase(x) else 1) for x in cs]
            tot = sum(w); acc = s["t0"]
            s["caps"] = []
            for x, ww in zip(cs, w):
                s["caps"].append((acc, x)); acc += s["dur"] * ww / tot
        self.total = round((t + 1.4) * FPS) / FPS
        for k, s in enumerate(self.segs):
            s["end"] = self.segs[k + 1]["start"] if k + 1 < len(self.segs) else self.total
            s["color"] = PALETTE[k % len(PALETTE)]

    def timeline(self):
        # une scène par segment (durées arrondies à l'image)
        tl, acc = [], 0.0
        for k, s in enumerate(self.segs):
            end = round(s["end"] * FPS) / FPS
            tl.append((f"s{k}", round((end - acc) * FPS) / FPS)); acc = end
        return tl

    # ---------- dessin ----------
    def card_img(self, s):
        txt = s["carte"].upper() if not s.get("keep_case") else s["carte"]
        col = s["color"]
        im, pad = rr_image(CARD_W, CARD_H, 48, col, shadow=True)
        # léger dégradé
        ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
        for yy in range(CARD_H):
            od.line([(pad, pad + yy), (pad + CARD_W, pad + yy)], fill=(0, 0, 0, int(70 * yy / CARD_H)))
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([pad, pad, pad + CARD_W - 1, pad + CARD_H - 1], 48, fill=255)
        im.paste(Image.alpha_composite(im, ov), (0, 0), mask)
        d = ImageDraw.Draw(im)
        for size in (170, 150, 130, 112, 96, 84, 74, 66):
            f = font(size, "Black"); lines = wrap(txt, f, CARD_W - 110)
            if len(lines) * size * 1.12 <= CARD_H - 90 and all(_dummy.textlength(l, font=f) <= CARD_W - 110 for l in lines): break
        lh = f.size * 1.12; y0 = pad + CARD_H / 2 - lh * (len(lines) - 1) / 2
        for k, ln in enumerate(lines):
            d.text((pad + CARD_W / 2 + 4, y0 + k * lh + 6), ln, font=f, fill=(0, 0, 0, 90), anchor="mm")
            d.text((pad + CARD_W / 2, y0 + k * lh), ln, font=f, fill=WHITE, anchor="mm")
        return im, pad

    def header(self, im, t):
        d = ImageDraw.Draw(im)
        lab = f"HISTOIRE N°{self.num}"; f = font(34, "Black"); pw = int(d.textlength(lab, font=f) + 50)
        pill, _ = rr_image(pw, 58, 29, YELLOW); im.alpha_composite(pill, (60, 160))
        d.text((60 + pw / 2, 190), lab, font=f, fill=(25, 20, 40), anchor="mm")
        # titre de l'histoire à droite du numéro (1 ligne, sinon 2 lignes plus petites)
        x0 = 60 + pw + 22; maxw = 940 - x0; title = self.c.get("titre", "")
        for size, lines_max in ((38, 1), (34, 1), (30, 2), (27, 2)):
            ft = font(size, "Black"); lines = balanced_lines(title, ft, maxw, strict=False) or wrap(title, ft, maxw)
            if len(lines) <= lines_max and all(d.textlength(l, font=ft) <= maxw for l in lines): break
        lines = lines[:2]; lh = ft.size * 1.15; y0 = 190 - lh * (len(lines) - 1) / 2
        for k, ln in enumerate(lines): d.text((x0, y0 + k * lh), ln, font=ft, fill=WHITE, anchor="lm")
        y = 245
        d.rounded_rectangle([60, y, 940, y + 12], 6, fill=(255, 255, 255, 45))
        d.rounded_rectangle([60, y, 60 + 880 * min(1, t / self.total), y + 12], 6, fill=YELLOW)

    # ---------- photo d'archive ----------
    def photo_assets(self, s):
        src = Image.open(s["img"]).convert("RGB")
        big = ImageOps.fit(src, (int(IMG_W * ZOOM), int(IMG_H * ZOOM)), Image.LANCZOS, centering=(0.5, 0.4))
        frame, fp = rr_image(IMG_W, IMG_H, 40, (20, 20, 40), shadow=True)
        mask = Image.new("L", (IMG_W, IMG_H), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, IMG_W - 1, IMG_H - 1], 40, fill=255)
        txt = s["carte"].upper(); size = 72
        while _dummy.textlength(txt, font=font(size, "Black")) > IMG_W - 140 and size > 40: size -= 4
        f = font(size, "Black"); tw = _dummy.textlength(txt, font=f)
        pill, pp = rr_image(int(tw + 80), size + 50, (size + 50) // 2, s["color"], shadow=True)
        ImageDraw.Draw(pill).text((pp + (tw + 80) / 2, pp + (size + 50) / 2 + 3), txt, font=f, fill=WHITE, anchor="mm")
        return dict(big=big, frame=frame, fp=fp, mask=mask, pill=pill, pp=pp)

    def draw_photo(self, im, s, P, t, p):
        z = 1 + (ZOOM - 1) * min(1, max(0, (t - s["start"]) / max(s["end"] - s["start"], 0.5)))
        bw, bh = P["big"].size; cw, ch = bw / z, bh / z
        box = ((bw - cw) / 2, (bh - ch) / 2 * 0.8, (bw + cw) / 2, (bh - ch) / 2 * 0.8 + ch)
        ph = P["big"].resize((IMG_W, IMG_H), Image.BILINEAR, box=box).convert("RGBA"); ph.putalpha(P["mask"])
        layer = P["frame"].copy(); layer.alpha_composite(ph, (P["fp"], P["fp"]))
        sc = 0.85 + 0.15 * ease_back(p)
        paste(im, layer, CX - IMG_W // 2 - P["fp"], IMG_Y - P["fp"], alpha=min(1, p * 2), scale=sc)
        if p > 0.3:
            lp = (p - 0.3) / 0.7; pw = P["pill"].width
            paste(im, P["pill"], CX - pw // 2, IMG_Y + IMG_H - 70 - P["pp"], alpha=min(1, lp * 2), scale=0.8 + 0.2 * ease_back(lp))
        if s.get("credit"):
            ImageDraw.Draw(im).text((CX, IMG_Y + IMG_H + 55), s["credit"][:70], font=font(22, "SemiBold"), fill=(200, 200, 230, 170), anchor="mm")

    def caption(self, im, s, t):
        cur = None
        for st, x in s["caps"]:
            if t >= st: cur = (st, x)
        if cur is None:
            if s is not self.segs[0]: return
            cur = s["caps"][0]
        st, x = cur; p = 1.0 if t < 0.3 else (t - st) / 0.12
        for size in (78, 72, 66, 60, 56):
            f = font(size, "Black"); lines = balanced_lines(x, f, 840, strict=size > 56)
            if lines: break
        else: lines = wrap(x, f, 840)
        lh = int(f.size * 1.2)
        bw = int(max(_dummy.textlength(l, font=f) for l in lines) + 70); bh = int(len(lines) * lh + 40)
        box, bp = rr_image(bw, bh, 28, (10, 10, 30, 200))
        bd = ImageDraw.Draw(box)
        for k, ln in enumerate(lines):
            bd.text((bp + bw / 2, bp + 20 + lh / 2 + k * lh), ln, font=f, fill=YELLOW, anchor="mm")
        paste(im, box, CX - bw // 2 - bp, CAP_Y - bp, scale=0.92 + 0.08 * ease_back(p))

    def draw(self, k, t_local, card):
        s = self.segs[k]; t = s["start"] + t_local; im = BG.copy()
        self.header(im, t)
        p = 1.0 if k == 0 and t < 0.5 else (t - s["start"]) / 0.35
        if s.get("img"):
            self.draw_photo(im, s, card, t, p)
        else:
            ci, cp = card
            float_y = 6 * math.sin(t * 2 * math.pi / 3.0)
            paste(im, ci, CX - CARD_W // 2 - cp, CARD_Y - cp + float_y, alpha=min(1, p * 2), scale=0.75 + 0.25 * ease_back(p))
        if s.get("outro"):
            if t > s["t0"] + 0.4:
                lp = (t - s["t0"] - 0.4) / 0.35
                btn, bp = cta_button("+ ABONNE-TOI", 640, 110, 52)
                paste(im, btn, CX - 320 - bp, 1290 - bp, alpha=min(1, lp * 2), scale=(0.8 + 0.2 * ease_back(lp)) * (1 + 0.04 * math.sin(t * 2 * math.pi / 0.9)))
            nxt = "Demain : un nouveau quiz" if self.c.get("demain", "quiz") == "quiz" else "Demain : une nouvelle histoire"
            ImageDraw.Draw(im).text((CX, 1470), nxt, font=font(46, "Bold"), fill=SOFT, anchor="mm")
        self.caption(im, s, t)
        # rappel visuel d'abonnement à mi-parcours (sans voix)
        mid = self.total * 0.5
        if mid <= t < mid + 3.2 and not s.get("outro"):
            lp = (t - mid) / 0.35; out = max(0, (t - mid - 2.8) / 0.4)
            btn, bp = cta_button("+ Abonne-toi pour la suite", 620, 84, 38)
            paste(im, btn, CX - 310 - bp, 1360 - bp, alpha=min(1, lp * 2) * (1 - out), scale=0.85 + 0.15 * ease_back(lp))
        return im

    def frame_fn(self, name):
        k = int(name[1:]); s = self.segs[k]
        card = self.photo_assets(s) if s.get("img") else self.card_img(s)
        return lambda t: self.draw(k, t, card)

    def check_frames(self):
        out = [("s0", 0.0)]
        for k in (1, len(self.segs) // 2, len(self.segs) - 1):
            s = self.segs[k]; out.append((f"s{k}", s["t0"] - s["start"] + min(1.0, s["dur"] * 0.5)))
        return out

    def audio(self, tl, wav):
        tr = Track(self.total)
        for k, s in enumerate(self.segs):
            tr.add(tr.voice, load(f"{self.work}/s{k}.wav"), s["t0"])
            if k > 0: tr.add(tr.sfx, WHOOSH, s["start"], 0.12)
            tr.add(tr.sfx, POP, s["start"] + 0.12, 0.15)
        tr.add(tr.sfx, DING, self.segs[-1]["t0"] + 0.4, 0.2)
        mixdown(tr, wav, music_gain=0.5, soft=True)
