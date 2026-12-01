"""Vidéo « Histoire racontée » : un sujet raconté phrase par phrase, photo d'archive (Wikimedia Commons) ou carte
mot-clé + sous-titres synchronisés. En haut : « HISTOIRE N°N » + le titre (qui ne doit pas dévoiler la chute)."""
import math, os, re
from PIL import Image, ImageDraw, ImageOps, ImageFilter
from common import *
from common import _dummy
import images

# Zone sûre TikTok (vérifiée sur téléphone le 30/11) : le téléphone rogne ~60 px de chaque côté, la barre du haut
# couvre y 140-230, les icônes la droite (x > 900, y 910-1740) et la description le bas (y > 1530).
CX, SX0, SW = 500, 110, 780
CARD_Y, CARD_W, CARD_H = 470, 780, 450
PB_Y0, PB_H = 380, 1200        # image plein écran (toute la largeur), sous l'en-tête
PILL_Y, CAP_YP = 1130, 1265    # mot-clé et sous-titres posés PAR-DESSUS le bas de l'image
CAP_Y = 1100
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
            if s.get("photo"):    # photo Canva rangée dans le dépôt (photos/<date>_<type>/…)
                full = s["photo"] if os.path.isabs(s["photo"]) else os.path.join(REPO, s["photo"])
                s["img"], s["credit"] = (full, None) if os.path.exists(full) else (None, None)
                n_img += bool(s["img"])
            elif s.get("image"):  # image d'archive Wikimedia Commons
                s["img"], s["credit"] = images.fetch(s["image"], self.work)
                n_img += bool(s["img"])
        print(f"images : {n_img} / {sum(1 for s in self.segs if s.get('image') or s.get('photo'))} téléchargées", flush=True)
        # une image reste affichée (plein écran) sur les segments suivants tant qu'aucune autre n'arrive
        last = None
        for s in self.segs:
            if s.get("outro"): break
            if s.get("img"): last = (s["img"], s.get("credit")); s["img_new"] = True
            elif last: s["img"], s["credit"] = last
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
            if s.get("img"):   # début d'affichage de l'image (zoom lent continu d'un segment à l'autre)
                s["img_t0"] = s["start"] if s.get("img_new") or k == 0 else self.segs[k - 1]["img_t0"]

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
        pill, _ = rr_image(pw, 58, 29, YELLOW); im.alpha_composite(pill, (SX0, 260))
        d.text((SX0 + pw / 2, 290), lab, font=f, fill=(25, 20, 40), anchor="mm")
        # titre de l'histoire à droite du numéro (1 ligne, sinon 2 lignes plus petites)
        x0 = SX0 + pw + 22; maxw = SX0 + SW - x0; title = self.c.get("titre", "")
        for size, lines_max in ((38, 1), (34, 1), (30, 2), (27, 2)):
            ft = font(size, "Black"); lines = balanced_lines(title, ft, maxw, strict=False) or wrap(title, ft, maxw)
            if len(lines) <= lines_max and all(d.textlength(l, font=ft) <= maxw for l in lines): break
        lines = lines[:2]; lh = ft.size * 1.15; y0 = 290 - lh * (len(lines) - 1) / 2
        for k, ln in enumerate(lines): d.text((x0, y0 + k * lh), ln, font=ft, fill=WHITE, anchor="lm")
        y = 345
        d.rounded_rectangle([SX0, y, SX0 + SW, y + 12], 6, fill=(255, 255, 255, 45))
        d.rounded_rectangle([SX0, y, SX0 + SW * min(1, t / self.total), y + 12], 6, fill=YELLOW)

    # ---------- image plein écran (archive Wikimedia ou photo Canva) ----------
    _src, _fade = {}, None
    def _sources(self, path):
        """Image nette « contenue » + fond flouté plein cadre (aucune partie de l'image n'est perdue)."""
        if path not in Story._src:
            src = Image.open(path).convert("RGB")
            bg = ImageOps.fit(src, (W // 4, PB_H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(10)).resize((W, PB_H), Image.BILINEAR)
            bg = Image.blend(bg, Image.new("RGB", bg.size, (10, 8, 30)), 0.45)
            r_area, r_img = W / PB_H, src.width / src.height
            cover = abs(r_img / r_area - 1) < 0.25          # format proche de l'écran : plein cadre direct
            sc = max(W / src.width, PB_H / src.height) if cover else min(W / src.width, PB_H / src.height)
            fg = src.resize((int(src.width * sc * 1.15), int(src.height * sc * 1.15)), Image.LANCZOS)
            Story._src[path] = (bg, fg, cover)
        return Story._src[path]

    def photo_layer(self, seg, t):
        if Story._fade is None:
            a = np.ones(PB_H); a[:50] = np.linspace(0, 1, 50); a[-280:] = np.linspace(1, 0, 280) ** 1.4
            Story._fade = Image.fromarray((np.repeat(a[:, None], W, axis=1) * 255).astype(np.uint8), "L")
        bg, fg, cover = self._sources(seg["img"])
        z = (1.0 + min(0.012 * max(0.0, t - seg["img_t0"]), 0.15)) / 1.15   # zoom lent (fg pré-agrandi ×1,15)
        tw, th = (W, PB_H) if cover else (int(fg.width * z), int(fg.height * z))
        if cover:
            cw, ch = W / z, PB_H / z
            if cw > fg.width or ch > fg.height: sc = max(cw / fg.width, ch / fg.height); cw, ch = cw / sc, ch / sc
            x0 = (fg.width - cw) / 2; y0 = (fg.height - ch) * 0.45
            img = fg.resize((W, PB_H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
            layer = img.convert("RGBA")
        else:
            img = fg.resize((tw, th), Image.BILINEAR)
            layer = bg.convert("RGBA"); layer.paste(img, ((W - tw) // 2, (PB_H - th) // 2 - 60))
        layer = Image.alpha_composite(layer, Image.new("RGBA", layer.size, (8, 6, 24, 50)))   # texte bien lisible
        layer.putalpha(Story._fade)
        return layer

    def draw_photo(self, im, k, t, pill, pp, p):
        s = self.segs[k]; prev = self.segs[k - 1] if k > 0 else None
        a_new = 1.0 if (not s.get("img_new") or k == 0) else min(1.0, (t - s["start"]) / 0.45)
        if a_new < 1 and prev is not None and prev.get("img"):     # fondu enchaîné entre deux images
            im.alpha_composite(self.photo_layer(prev, t), (0, PB_Y0))
        paste(im, self.photo_layer(s, t), 0, PB_Y0, alpha=a_new)
        if s.get("credit"):
            d = ImageDraw.Draw(im); c = s["credit"][:60]
            d.text((SX0 + 2, PB_Y0 + 42), c, font=font(22, "SemiBold"), fill=(0, 0, 0, 160), anchor="lm")
            d.text((SX0, PB_Y0 + 40), c, font=font(22, "SemiBold"), fill=(235, 235, 255, 190), anchor="lm")
        paste(im, pill, CX - pill.width // 2, PILL_Y - pp, alpha=min(1, p * 2), scale=0.6 + 0.4 * ease_back(p))

    def pill_img(self, s):
        txt = s["carte"].upper(); size = 64
        while _dummy.textlength(txt, font=font(size, "Black")) > SW - 60 and size > 36: size -= 4
        f = font(size, "Black"); tw = _dummy.textlength(txt, font=f)
        pill, pp = rr_image(int(tw + 80), size + 46, (size + 46) // 2, s["color"], shadow=True)
        d = ImageDraw.Draw(pill)
        d.text((pp + (tw + 80) / 2 + 3, pp + (size + 46) / 2 + 6), txt, font=f, fill=(0, 0, 0, 90), anchor="mm")
        d.text((pp + (tw + 80) / 2, pp + (size + 46) / 2 + 3), txt, font=f, fill=WHITE, anchor="mm")
        return pill, pp

    def caption(self, im, s, t):
        cur = None
        for st, x in s["caps"]:
            if t >= st: cur = (st, x)
        if cur is None:
            if s is not self.segs[0]: return
            cur = s["caps"][0]
        st, x = cur; p = 1.0 if t < 0.3 else (t - st) / 0.12
        for size in (78, 72, 66, 60, 56):
            f = font(size, "Black"); lines = balanced_lines(x, f, 720, strict=size > 56)
            if lines: break
        else: lines = wrap(x, f, 720)
        lh = int(f.size * 1.2)
        bw = int(max(_dummy.textlength(l, font=f) for l in lines) + 70); bh = int(len(lines) * lh + 40)
        box, bp = rr_image(bw, bh, 28, (10, 10, 30, 200))
        bd = ImageDraw.Draw(box)
        for k, ln in enumerate(lines):
            bd.text((bp + bw / 2, bp + 20 + lh / 2 + k * lh), ln, font=f, fill=YELLOW, anchor="mm")
        paste(im, box, CX - bw // 2 - bp, (CAP_YP if s.get("img") else CAP_Y) - bp, scale=0.92 + 0.08 * ease_back(p))

    def draw(self, k, t_local, card):
        s = self.segs[k]; t = s["start"] + t_local; im = BG.copy()
        p = 1.0 if k == 0 and t < 0.5 else (t - s["start"]) / 0.35
        if s.get("img"): self.draw_photo(im, k, t, card[0], card[1], p)
        self.header(im, t)
        if not s.get("img"):
            ci, cp = card
            float_y = 6 * math.sin(t * 2 * math.pi / 3.0)
            paste(im, ci, CX - CARD_W // 2 - cp, CARD_Y - cp + float_y, alpha=min(1, p * 2), scale=0.75 + 0.25 * ease_back(p))
        if s.get("outro"):
            if t > s["t0"] + 0.4:
                lp = (t - s["t0"] - 0.4) / 0.35
                btn, bp = cta_button("+ ABONNE-TOI", 640, 110, 52)
                paste(im, btn, CX - 320 - bp, 1345 - bp, alpha=min(1, lp * 2), scale=(0.8 + 0.2 * ease_back(lp)) * (1 + 0.04 * math.sin(t * 2 * math.pi / 0.9)))
            nxt = "Demain : un nouveau quiz" if self.c.get("demain", "quiz") == "quiz" else "Demain : une nouvelle histoire"
            ImageDraw.Draw(im).text((CX, 1500), nxt, font=font(46, "Bold"), fill=SOFT, anchor="mm")
        self.caption(im, s, t)
        # rappel visuel d'abonnement à mi-parcours (sans voix)
        mid = self.total * 0.5
        if mid <= t < mid + 3.2 and not s.get("outro"):
            lp = (t - mid) / 0.35; out = max(0, (t - mid - 2.8) / 0.4)
            btn, bp = cta_button("+ Abonne-toi pour la suite", 620, 84, 38)
            paste(im, btn, CX - 310 - bp, (440 if s.get("img") else 1400) - bp, alpha=min(1, lp * 2) * (1 - out), scale=0.85 + 0.15 * ease_back(lp))
        return im

    def frame_fn(self, name):
        k = int(name[1:]); s = self.segs[k]
        card = self.pill_img(s) if s.get("img") else self.card_img(s)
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
            # aucun bruitage entre les images (demandé le 30/11 : insupportable)
        mixdown(tr, wav, music_gain=0.5, soft=True)
