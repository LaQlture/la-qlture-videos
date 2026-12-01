"""Vidéo « Histoire racontée » : un sujet raconté phrase par phrase, photo d'archive plein écran (Wikimedia Commons)
ou carte mot-clé + sous-titres synchronisés. En haut : « HISTOIRE N°N » + le titre (qui ne doit pas dévoiler la chute)."""
import math, os, re
from PIL import Image, ImageDraw
from common import *
from common import _dummy
import images

CX = 500                   # centre de la zone sûre TikTok (x 110-890 : rognage téléphone + icônes à droite)
SX0, SW = 110, 780         # zone sûre horizontale
CARD_Y, CARD_W, CARD_H = 560, 780, 450
CARD_HE, EMO, EMO_ZONE = 540, 220, 270   # carte avec illustration : emoji en haut, mot-clé en bas
PB_Y0, PB_H = 520, 1180                  # photo plein écran (toute la largeur), sous l'en-tête
PILL_Y, CAP_YP = 1150, 1285              # mot-clé et sous-titres posés PAR-DESSUS le bas de la photo
CAP_Y = 1200
PALETTE = [(124, 92, 255), (255, 92, 138), (0, 168, 255), (255, 159, 28), (46, 204, 113), (231, 76, 60)]
DEMAIN = {"quiz": "Abonne-toi : demain, un nouveau quiz t'attend !",
          "histoire": "Abonne-toi : demain, une nouvelle histoire t'attend !"}

PETITS = {"le", "la", "les", "l'", "un", "une", "des", "de", "du", "d'", "à", "au", "aux", "en", "et", "ou",
          "que", "qu'", "qui", "il", "elle", "ils", "on", "se", "sa", "son", "ses", "ce", "cet", "cette", "ne",
          "n'", "pour", "par", "sur", "dans", "avec", "plus", "très", "est", "a", "mais", "si", "y", "leur", "leurs"}

def chunks(text, maxc=18):
    """Découpe une phrase en sous-titres courts (1 ligne le plus souvent) : coupe après la ponctuation,
    ne termine jamais un morceau par un petit mot (le, de, un…), garde « … » et « ? ! : » collés,
    et ne laisse jamais un petit mot tout seul."""
    toks = []
    for w in text.split():
        if toks and (w in ("?", "!", ":", ";", "»", "».", "»,", "…") or toks[-1] == "«"): toks[-1] += " " + w
        else: toks.append(w)
    out, cur = [], []
    L = lambda ws: len(" ".join(ws))
    for w in toks:
        if cur and L(cur + [w]) > maxc:
            carry = []
            while len(cur) > 1 and cur[-1].lower() in PETITS: carry.insert(0, cur.pop())
            out.append(cur); cur = carry
        cur.append(w)
        if w[-1] in ",.:;!?…" and L(cur) >= 8: out.append(cur); cur = []
    if cur: out.append(cur)
    k = 0   # fusionne les morceaux trop maigres (un seul petit mot) avec leur voisin
    while k < len(out):
        if len(out) > 1 and L(out[k]) <= 7:
            if k + 1 < len(out) and (k == 0 or L(out[k + 1]) <= L(out[k - 1])): out[k] += out.pop(k + 1); continue
            if k > 0: out[k - 1] += out.pop(k); k -= 1; continue
        k += 1
    return [" ".join(c) for c in out]

class Story:
    def __init__(self, c, work):
        self.c, self.work = c, work
        self.num = c.get("numero")
        assert self.num, "il manque le champ « numero » (numéro de l'histoire, voir historique.md)"
        self.segs = [dict(s) for s in c["segments"]]
        self.segs.append(dict(texte=DEMAIN[c.get("demain", "quiz")], carte="ABONNE-TOI", outro=True, emoji="🔔"))

    def _propager_photos(self):
        """Une photo reste affichée (avec son crédit) sur les segments suivants tant qu'aucune autre n'est donnée."""
        last = None
        for s in self.segs:
            if s.get("outro"): break
            if s.get("photo") and not s.get("photo_suite"): last = (s["photo"], s.get("credit")); s["photo_new"] = True
            elif last and not s.get("emoji"): s["photo"], s["credit"] = last; s["photo_suite"] = True

    def voices(self):
        # images d'archives (Wikimedia Commons) : téléchargées puis affichées en plein écran
        n_img = 0
        for s in self.segs:
            if s.get("image"):
                path, cred = images.fetch(s["image"], self.work)
                if path: s["photo"], s["credit"] = path, cred; n_img += 1
        print(f"images : {n_img} / {sum(1 for s in self.segs if s.get('image'))} téléchargées", flush=True)
        self._propager_photos()
        t = 0.3
        for k, s in enumerate(self.segs):
            s["dur"] = say(s.get("tts", s["texte"]), os.path.join(self.work, f"s{k}.wav"))
            s["t0"] = t; s["start"] = t - (0.3 if k == 0 else 0.15)
            t += s["dur"] + (0.32 if not s.get("outro") else 0)
            # sous-titres : morceaux répartis au prorata du nombre de caractères
            # durée d'affichage de chaque sous-titre ≈ temps que met la voix à le dire (lettres + pauses de ponctuation)
            cs = chunks(s["texte"])
            w = [len(x) + (6 if x.rstrip("»\"”").endswith((".", "!", "?", "…")) else 3 if x.rstrip("»\"”)").endswith((",", ";", ":")) else 1) for x in cs]
            tot = sum(w); acc = s["t0"]
            s["caps"] = []
            for x, ww in zip(cs, w):
                s["caps"].append((acc, x)); acc += s["dur"] * ww / tot
        self.total = round((t + 1.4) * FPS) / FPS
        for k, s in enumerate(self.segs):
            s["end"] = self.segs[k + 1]["start"] if k + 1 < len(self.segs) else self.total
            s["color"] = PALETTE[k % len(PALETTE)]
            if s.get("photo"):   # début d'affichage de la photo (pour un zoom lent continu)
                s["photo_t0"] = s["start"] if s.get("photo_new") or k == 0 else self.segs[k - 1]["photo_t0"]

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
        if s.get("photo"):   # pastille du mot-clé, posée à cheval sur le bas de la photo
            f = font(60, "Black")
            while _dummy.textlength(txt, font=f) > SW - 60 and f.size > 36: f = font(f.size - 4, "Black")
            w = int(_dummy.textlength(txt, font=f) + 80)
            im, pad = rr_image(w, 104, 52, s["color"], shadow=True)
            d = ImageDraw.Draw(im)
            d.text((pad + w / 2 + 3, pad + 56), txt, font=f, fill=(0, 0, 0, 90), anchor="mm")
            d.text((pad + w / 2, pad + 53), txt, font=f, fill=WHITE, anchor="mm")
            return im, pad
        col = s["color"]; ch = CARD_HE if s.get("emoji") else CARD_H
        top = EMO_ZONE if s.get("emoji") else 0          # zone réservée à l'illustration
        im, pad = rr_image(CARD_W, ch, 48, col, shadow=True)
        # léger dégradé
        ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
        for yy in range(ch):
            od.line([(pad, pad + yy), (pad + CARD_W, pad + yy)], fill=(0, 0, 0, int(70 * yy / ch)))
        if top:   # halo clair derrière l'illustration
            od.ellipse([pad + CARD_W / 2 - 155, pad + 135 - 125, pad + CARD_W / 2 + 155, pad + 135 + 125], fill=(255, 255, 255, 40))
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([pad, pad, pad + CARD_W - 1, pad + ch - 1], 48, fill=255)
        im.paste(Image.alpha_composite(im, ov), (0, 0), mask)
        d = ImageDraw.Draw(im)
        avail = ch - top - (60 if top else 90)
        for size in (170, 150, 130, 112, 96, 84, 74, 66, 58):
            f = font(size, "Black"); lines = wrap(txt, f, CARD_W - 110)
            if len(lines) * size * 1.12 <= avail and all(_dummy.textlength(l, font=f) <= CARD_W - 110 for l in lines): break
        cy = pad + top + (ch - top) / 2 - (15 if top else 0)
        lh = f.size * 1.12; y0 = cy - lh * (len(lines) - 1) / 2
        for k, ln in enumerate(lines):
            d.text((pad + CARD_W / 2 + 4, y0 + k * lh + 6), ln, font=f, fill=(0, 0, 0, 90), anchor="mm")
            d.text((pad + CARD_W / 2, y0 + k * lh), ln, font=f, fill=WHITE, anchor="mm")
        return im, pad

    def header(self, im, t):
        d = ImageDraw.Draw(im)
        lab = f"HISTOIRE N°{self.num}"; fl = font(34, "Black"); pw = int(d.textlength(lab, font=fl) + 50)
        pill, _ = rr_image(pw, 58, 29, YELLOW); im.alpha_composite(pill, (SX0, 270))
        d.text((SX0 + pw / 2, 300), lab, font=fl, fill=(25, 20, 40), anchor="mm")
        d.text((SX0 + pw + 20, 300), "la.qlture", font=font(34, "Bold"), fill=SOFT, anchor="lm")
        f = font(48, "Black"); lines = balanced(self.c["titre"], f, SW)[:2]   # 2 lignes équilibrées, jamais un mot seul
        for k, ln in enumerate(lines): d.text((SX0, 380 + k * 58), ln, font=f, fill=WHITE, anchor="lm")
        y = 380 + len(lines) * 58 + 2
        d.rounded_rectangle([SX0, y, SX0 + SW, y + 12], 6, fill=(255, 255, 255, 45))
        d.rounded_rectangle([SX0, y, SX0 + SW * min(1, t / self.total), y + 12], 6, fill=YELLOW)

    def caption(self, im, s, t):
        cur = None
        for st, x in s["caps"]:
            if t >= st: cur = (st, x)
        if cur is None:
            if s is not self.segs[0]: return
            cur = s["caps"][0]
        st, x = cur; p = 1.0 if t < 0.3 else (t - st) / 0.12
        for size in (72, 66, 60):   # une seule ligne si possible (en réduisant un peu la taille)…
            f = font(size, "Black")
            if _dummy.textlength(x, font=f) <= 720: lines = [x]; break
        else:                         # …sinon 2 lignes équilibrées
            f = font(72, "Black"); lines = balanced(x, f, 720)
        bw = int(max(_dummy.textlength(l, font=f) for l in lines) + 70); bh = int(len(lines) * 90 + 40)
        box, bp = rr_image(bw, bh, 28, (10, 10, 30, 200))
        bd = ImageDraw.Draw(box)
        for k, ln in enumerate(lines):
            bd.text((bp + bw / 2, bp + 20 + 45 + k * 90), ln, font=f, fill=YELLOW, anchor="mm")
        paste(im, box, CX - bw // 2 - bp, (CAP_YP if s.get("photo") else CAP_Y) - bp, scale=0.92 + 0.08 * ease_back(p))

    def draw(self, k, t_local, card):
        s = self.segs[k]; t = s["start"] + t_local; im = BG.copy()
        ci, cp = card; p = 1.0 if k == 0 and t < 0.5 else (t - s["start"]) / 0.35
        float_y = 6 * math.sin(t * 2 * math.pi / 3.0)
        if s.get("photo"): self.draw_photo(im, k, t, ci, cp, p)
        self.header(im, t)
        if not s.get("photo"): paste(im, ci, CX - CARD_W // 2 - cp, CARD_Y - cp + float_y, alpha=min(1, p * 2), scale=0.75 + 0.25 * ease_back(p))
        if s.get("emoji"):   # illustration : apparition « pop » puis léger balancement
            ep = 1.0 if k == 0 and t < 0.5 else (t - s["start"] - 0.12) / 0.4
            if ep > 0:
                ang = int(round(4 * math.sin(t * 2 * math.pi / 2.2)))
                ei = emoji_img(s["emoji"], EMO, angle=ang)
                bob = 10 * math.sin(t * 2 * math.pi / 1.6)
                paste(im, ei, CX - ei.width // 2, CARD_Y + 150 - ei.height // 2 + float_y + bob - 15,
                      alpha=min(1, ep * 2), scale=max(0.05, 0.3 + 0.7 * ease_back(ep)))
        if s.get("outro"):
            if t > s["t0"] + 0.4:
                lp = (t - s["t0"] - 0.4) / 0.35
                btn, bp = cta_button("+ ABONNE-TOI", 640, 100, 50)
                paste(im, btn, CX - 320 - bp, 1440 - bp, alpha=min(1, lp * 2), scale=(0.8 + 0.2 * ease_back(lp)) * (1 + 0.04 * math.sin(t * 2 * math.pi / 0.9)))
        self.caption(im, s, t)
        # rappel visuel d'abonnement à mi-parcours (sans voix)
        mid = self.total * 0.5
        if mid <= t < mid + 3.2 and not s.get("outro"):
            lp = (t - mid) / 0.35; out = max(0, (t - mid - 2.8) / 0.4)
            btn, bp = cta_button("+ Abonne-toi pour la suite", 620, 84, 38)
            paste(im, btn, CX - 310 - bp, (600 if s.get("photo") else 1440) - bp, alpha=min(1, lp * 2) * (1 - out), scale=0.85 + 0.15 * ease_back(lp))
        return im

    _fade = None
    def photo_layer(self, seg, t):
        """Photo pleine largeur avec zoom lent, bords haut/bas fondus dans le fond, légèrement assombrie."""
        if Story._fade is None:
            a = np.ones(PB_H)
            a[:60] = np.linspace(0, 1, 60); a[-260:] = np.linspace(1, 0, 260) ** 1.4
            Story._fade = Image.fromarray((np.repeat(a[:, None], W, axis=1) * 255).astype(np.uint8), "L")
        zoom = min(1.0 + 0.010 * max(0.0, t - seg["photo_t0"]), 1.15)
        ph = photo(seg["photo"], W, PB_H, zoom=zoom, fy=seg.get("photo_y", 0.5))
        ph = Image.alpha_composite(ph, Image.new("RGBA", ph.size, (8, 6, 24, 55)))   # assombrit un peu : texte lisible
        ph.putalpha(Story._fade)
        return ph

    def draw_photo(self, im, k, t, pill, pp, p):
        s = self.segs[k]; prev = self.segs[k - 1] if k > 0 else None
        a_new = 1.0 if (not s.get("photo_new") or k == 0) else min(1.0, (t - s["start"]) / 0.45)
        if a_new < 1 and prev is not None and prev.get("photo"):   # fondu enchaîné entre deux photos
            im.alpha_composite(self.photo_layer(prev, t), (0, PB_Y0))
        paste(im, self.photo_layer(s, t), 0, PB_Y0, alpha=a_new)
        paste(im, pill, CX - pill.width // 2 - pp, PILL_Y - pp, alpha=min(1, p * 2), scale=0.6 + 0.4 * ease_back(p))
        if s.get("credit"):   # crédit de l'image d'archive (obligatoire pour les licences CC)
            d = ImageDraw.Draw(im); y = PB_Y0 + 40
            d.text((SX0 + SW + 1, y + 1), s["credit"][:60], font=font(22, "SemiBold"), fill=(0, 0, 0, 160), anchor="rm")
            d.text((SX0 + SW, y), s["credit"][:60], font=font(22, "SemiBold"), fill=(235, 235, 250, 210), anchor="rm")

    def frame_fn(self, name):
        k = int(name[1:]); card = self.card_img(self.segs[k])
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
            # pas de bruitage entre les images (demandé : trop agaçant)
            tr.add(tr.sfx, POP, s["start"] + 0.12, 0.07)   # bruitages discrets (demandé)
        tr.add(tr.sfx, DING, self.segs[-1]["t0"] + 0.4, 0.12)
        mixdown(tr, wav, music_gain=0.5, soft=True)
