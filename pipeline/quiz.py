"""Vidéo « Quiz » : 10 questions de facile à expert, sans écran titre (la question 1 est à l'écran dès la 1re image,
avec l'accroche « Seuls les vrais cerveaux font 10/10 »), 1re réponse avant 5 s, rappel abonnement après la question 5,
fin = barème + appel au partage."""
import math, os
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw
from common import *
from common import _dummy
import images

L = "ABC"
CX0, CW = 110, 780         # zone sûre TikTok (x 110-890 : rognage téléphone + icônes à droite)
QY, QH = 420, 320
OY, OH, OG = 785, 140, 24
CXM = CX0 + CW // 2        # centre horizontal de la zone sûre
# mise en page avec vraie photo (Canva) en bandeau au-dessus de la question
LAY_TXT = dict(QY=QY, QH=QH, PH=0, OY=OY, OH=OH, OG=OG, TIM=1385, FACT=1322, QF=(64, 54))
LAY_PH = dict(QY=405, QH=470, PH=250, OY=900, OH=118, OG=16, TIM=1395, FACT=1335, QF=(56, 48))
STK, STK_X, STK_Y = 170, CX0 + CW - 40, QY - 8   # sticker illustré (emoji) de la question

ACCROCHE = ("SEULS LES VRAIS CERVEAUX", "FONT 10/10 !")
MID_TTS = "Déjà la moitié ! Abonne-toi pour le quiz de demain. La suite est plus dure !"
OUTRO_TTS = "Alors, tu as eu combien ? Partage ce quiz à un pote, pour voir s'il fait mieux que toi !"
BAREME = [("10/10", "Légende"), ("8-9", "Génie"), ("5-7", "Cultivé"), ("0-4", "Débutant")]
COUNTDOWN = {"FACILE": 2.0, "MOYEN": 2.0, "DIFFICILE": 3.0, "EXPERT": 3.0}

def check_icon(size, color):
    s = 4; im = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([0, 0, size * s - 1, size * s - 1], fill=WHITE)
    pts = [(0.27, 0.53), (0.43, 0.68), (0.73, 0.36)]
    d.line([(p[0] * size * s, p[1] * size * s) for p in pts], fill=color, width=int(size * s * 0.12), joint="curve")
    return im.resize((size, size), Image.LANCZOS)

class Quiz:
    def __init__(self, c, work):
        self.c, self.Q, self.work = c, c["questions"], work
        self.num = c.get("numero")
        assert self.num, "il manque le champ « numero » (numéro du quiz, voir historique.md)"
        assert len(self.Q) == 10, "il faut exactement 10 questions"
        for q in self.Q:
            assert len(q["opts"]) == 3 and 0 <= q["ans"] <= 2 and q["level"] in LEVELS, q

    # ---------- voix ----------
    def voices(self):
        # photo-réponse : image d'archive Wikimedia Commons (champ "image"), révélée avec la bonne réponse
        n_img = 0
        for q in self.Q:
            if q.get("image") and not q.get("photo"):
                path, cred = images.fetch(q["image"], self.work)
                if path: q["photo"], q["credit"] = path, cred; n_img += 1
        if any(q.get("image") for q in self.Q):
            print(f"images : {n_img} / {sum(1 for q in self.Q if q.get('image'))} téléchargées", flush=True)
        items = {"mid": MID_TTS, "outro": OUTRO_TTS}
        for i, q in enumerate(self.Q, 1):
            # pas de « Question N » à l'oral : on lit directement la question (rythme plus rapide)
            items[f"q{i}"] = q.get('tts_q', q['q'])
            items[f"a{i}"] = f"Réponse {L[q['ans']]} : {q['tts_ans']}"
        self.DUR = {k: say(t, os.path.join(self.work, f"{k}.wav")) for k, t in items.items()}

    # ---------- timings ----------
    def q_timing(self, i):
        qd, ad = self.DUR[f"q{i}"], self.DUR[f"a{i}"]; cd = COUNTDOWN[self.Q[i - 1]["level"]]
        tv = 0.05 if i == 1 else 0.2
        t_cd = max(tv + qd + 0.25, 1.5); t_rev = t_cd + cd; t_ans = t_rev + 0.15
        return dict(t_voice=tv, t_cd=t_cd, t_rev=t_rev, t_ans=t_ans, cd=cd, end=round((t_ans + ad + 0.45) * FPS) / FPS)

    def timeline(self):
        r = lambda x: round(x * FPS) / FPS
        tl = []
        for i in range(1, 11):
            tl.append((f"q{i}", self.q_timing(i)["end"]))
            if i == 5: tl.append(("mid", r(0.3 + self.DUR["mid"] + 0.5)))
        tl.append(("outro", r(0.3 + self.DUR["outro"] + 2.0)))
        return tl

    # ---------- dessin ----------
    def assets(self, q):
        a = {}
        L_ = LAY_PH if q.get("photo") else LAY_TXT; a["L"] = L_
        qc, pad = rr_image(CW, L_["QH"], 36, WHITE, shadow=True); dr = ImageDraw.Draw(qc)
        if L_["PH"]:   # bandeau du haut : « ? » mystère pendant la question (la photo montre la RÉPONSE)
            m = Image.new("L", (CW, L_["PH"]), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, CW - 1, L_["PH"] + 60], 36, fill=255)
            y = np.linspace(0, 1, L_["PH"])[:, None, None]
            g = np.array(ACCENT)[None, None, :] * (1 - y) + np.array(NAVY)[None, None, :] * y
            myst = Image.fromarray(np.repeat(g, CW, axis=1).astype(np.uint8), "RGB").convert("RGBA")
            md = ImageDraw.Draw(myst)
            for xx in range(30, CW, 46):
                for yy in range(24, L_["PH"], 46): md.ellipse([xx - 3, yy - 3, xx + 3, yy + 3], fill=(255, 255, 255, 40))
            md.text((CW / 2 + 5, L_["PH"] / 2 + 7), "?", font=font(170, "Black"), fill=(0, 0, 0, 80), anchor="mm")
            md.text((CW / 2, L_["PH"] / 2), "?", font=font(170, "Black"), fill=WHITE, anchor="mm")
            qc.paste(myst, (pad, pad), m)
            ph = photo(q["photo"], CW, L_["PH"], fy=q.get("photo_y", 0.5))
            band = Image.new("RGBA", (CW, L_["PH"]), (0, 0, 0, 0)); band.paste(ph, (0, 0), m)
            a["band"] = band
        f = font(L_["QF"][0]); lines = wrap(q["q"], f, CW - 110)
        if len(lines) > 3: f = font(L_["QF"][1]); lines = wrap(q["q"], f, CW - 100)
        th = L_["QH"] - L_["PH"]
        lh = f.size * 1.22; y0 = pad + L_["PH"] + th / 2 - lh * (len(lines) - 1) / 2
        for k, ln in enumerate(lines): dr.text((pad + CW / 2, y0 + k * lh), ln, font=f, fill=NAVY, anchor="mm")
        a["q"], a["qpad"] = qc, pad
        OH = L_["OH"]
        for k, o in enumerate(q["opts"]):
            for state in ("normal", "correct", "wrong"):
                if state == "correct": im, p = rr_image(CW, OH, 34, GREEN, border=(160, 255, 200), bw=5, shadow=True)
                elif state == "wrong": im, p = rr_image(CW, OH, 34, (40, 36, 70), border=(70, 60, 110), bw=3, shadow=True)
                else: im, p = rr_image(CW, OH, 34, CARD, border=CARD_BORDER, bw=3, shadow=True)
                dr = ImageDraw.Draw(im); bx, by, br = p + 80, p + OH / 2, 44
                bub, _ = rr_image(br * 2, br * 2, br, WHITE if state == "correct" else ACCENT if state == "normal" else (70, 62, 110))
                im.alpha_composite(bub, (int(bx - br), int(by - br)))
                dr.text((bx, by + 2), L[k], font=font(50, "Black"), fill=GREEN if state == "correct" else WHITE if state == "normal" else (150, 140, 180), anchor="mm")
                fo = font(56 if len(o) < 16 else 46, "Bold")
                dr.text((p + 150, by + 2), o, font=fo, fill=WHITE if state != "wrong" else (140, 130, 170), anchor="lm")
                if state == "correct": im.alpha_composite(check_icon(78, GREEN), (p + CW - 110, int(by - 39)))
                a[(k, state)], a["opad"] = im, p
        return a

    def header(self, base, i, level):
        d = ImageDraw.Draw(base)
        fl = font(36, "Black"); tw = d.textlength(level, font=fl)
        pill, _ = rr_image(int(tw + 60), 64, 32, LEVELS[level])
        if i == 1:
            # 1re image de la vidéo : numéro du quiz + accroche défi, pas d'écran titre (dans la zone sûre TikTok)
            d.text((CX0, 226), f"QUIZ N°{self.num}  ·  QUESTION 1/10", font=font(32, "Bold"), fill=(200, 200, 255), anchor="lm")
            base.alpha_composite(pill, (int(CX0 + CW - tw - 60), 194))
            d.text((CX0 + CW - (tw + 60) / 2, 227), level, font=fl, fill=(20, 20, 30), anchor="mm")
            for (txt, y, size, col) in ((ACCROCHE[0], 285, 60, WHITE), (ACCROCHE[1], 346, 68, YELLOW)):
                while d.textlength(txt, font=font(size, "Black")) > CW and size > 30: size -= 2
                d.text((CX0 + CW / 2 + 3, y + 4), txt, font=font(size, "Black"), fill=(0, 0, 0, 120), anchor="mm")
                d.text((CX0 + CW / 2, y), txt, font=font(size, "Black"), fill=col, anchor="mm")
            return
        d.text((CX0, 300), "QUESTION", font=font(40, "Bold"), fill=(200, 200, 255), anchor="lm")
        qw = d.textlength("QUESTION ", font=font(40, "Bold"))
        d.text((CX0 + qw, 300), f"{i}", font=font(60, "Black"), fill=WHITE, anchor="lm")
        nw = d.textlength(f"{i}", font=font(60, "Black"))
        d.text((CX0 + qw + nw + 6, 305), "/10", font=font(40, "Bold"), fill=(200, 200, 255), anchor="lm")
        sw = d.textlength("/10", font=font(40, "Bold"))
        d.text((CX0 + qw + nw + sw + 22, 305), f"·  QUIZ N°{self.num}", font=font(28, "Bold"), fill=(170, 170, 230), anchor="lm")
        base.alpha_composite(pill, (int(CX0 + CW - tw - 60), 268))
        d.text((CX0 + CW - (tw + 60) / 2, 301), level, font=fl, fill=(20, 20, 30), anchor="mm")
        self.progress(d, i, 362, 14)

    def progress(self, d, done, y, h):
        seg = (CW - 9 * 10) / 10
        for k in range(10):
            x = CX0 + k * (seg + 10)
            d.rounded_rectangle([x, y, x + seg, y + h], h // 2, fill=LEVELS[self.Q[k]["level"]] if k < done else (255, 255, 255, 40))

    def timer(self, base, t_in, total=3.0, cy=1385):
        s = 2; R = 86; size = (R + 14) * 2
        im = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = size * s / 2
        d.ellipse([c - R * s, c - R * s, c + R * s, c + R * s], fill=(20, 22, 60, 235), outline=(255, 255, 255, 50), width=10 * s)
        frac = max(0.0, 1 - t_in / total); n = min(3, int(math.ceil(total - t_in - 1e-6)))
        col = [GREEN, YELLOW, (255, 80, 80)][3 - max(n, 1)]
        if frac > 0: d.arc([c - R * s, c - R * s, c + R * s, c + R * s], -90, -90 + 360 * frac, fill=col, width=12 * s)
        im = im.resize((size, size), Image.LANCZOS); dd = ImageDraw.Draw(im)
        sc = 1 + 0.25 * max(0, 1 - (t_in % 1.0) / 0.25)
        dd.text((size / 2, size / 2 + 3), str(max(n, 1)), font=font(int(78 * sc), "Black"), fill=WHITE, anchor="mm")
        base.alpha_composite(im, (CXM - size // 2, cy - size // 2))

    def fact_pill(self, base, text, p, y=1322):
        f = font(44, "Bold"); tw = _dummy_len(text, f); w = int(tw + 80)
        im, pad = rr_image(w, 96, 48, YELLOW)
        ImageDraw.Draw(im).text((pad + w / 2, pad + 50), text, font=f, fill=(25, 20, 40), anchor="mm")
        paste(base, im, CXM - w // 2 - pad, y - pad, alpha=ease_out(p), scale=0.85 + 0.15 * ease_back(p))

    def draw_q(self, i, t, A, T):
        q = self.Q[i - 1]; im = BG.copy(); self.header(im, i, q["level"])
        if i == 1: t = t + 2.0   # question 1 : tout est déjà à l'écran dès la 1re image (pas d'animation d'entrée)
        T = T if i != 1 else {k: (v + 2.0 if k in ("t_cd", "t_rev", "t_ans") else v) for k, v in T.items()}
        L_ = A["L"]
        paste(im, A["q"], CX0 - A["qpad"], L_["QY"] - A["qpad"] + (1 - ease_out(t / 0.3)) * 60, alpha=min(1, t / 0.2), scale=0.9 + 0.1 * ease_back(t / 0.35))
        if "band" in A and t >= T["t_rev"]:   # révélation de la photo-réponse
            rp = (t - T["t_rev"]) / 0.35
            paste(im, A["band"], CX0, L_["QY"], alpha=min(1, rp), scale=1 + 0.06 * (1 - ease_out(rp)))
            if q.get("credit") and rp >= 1:   # crédit de la photo (licences CC)
                dc = ImageDraw.Draw(im); y = L_["QY"] + L_["PH"] - 16
                dc.text((CX0 + CW - 17, y + 1), q["credit"][:55], font=font(18, "SemiBold"), fill=(0, 0, 0, 170), anchor="rm")
                dc.text((CX0 + CW - 18, y), q["credit"][:55], font=font(18, "SemiBold"), fill=(245, 245, 255, 220), anchor="rm")
        if q.get("emoji") and not q.get("photo"):   # illustration en « sticker » sur le coin haut-droit de la question
            ep = (t - 0.25) / 0.4
            if ep > 0:
                ang = 10 + int(round(5 * math.sin(t * 2 * math.pi / 2.0)))
                ei = emoji_img(q["emoji"], STK, angle=ang)
                pop = 0.12 * max(0.0, math.sin(min(max(t - T["t_rev"], 0) / 0.4, 1) * math.pi)) if t >= T["t_rev"] else 0
                paste(im, ei, STK_X - ei.width // 2, STK_Y - ei.height // 2, alpha=min(1, ep * 2),
                      scale=max(0.05, (0.3 + 0.7 * ease_back(ep)) * (1 + pop)))
        for k in range(3):
            ts = 0.45 + 0.15 * k
            if t < ts: continue
            lp = (t - ts) / 0.3; y = L_["OY"] + k * (L_["OH"] + L_["OG"]) - A["opad"]; x = CX0 - A["opad"] + (1 - ease_out(lp)) * 400
            if t >= T["t_rev"]:
                rp = t - T["t_rev"]
                if k == q["ans"]: paste(im, A[(k, "correct")], x, y, scale=1 + 0.08 * math.sin(min(rp / 0.35, 1) * math.pi))
                else: paste(im, A[(k, "wrong")], x, y, alpha=1 - 0.45 * min(rp / 0.25, 1))
            else: paste(im, A[(k, "normal")], x, y, alpha=min(1, lp * 1.5))
        if T["t_cd"] <= t < T["t_rev"]: self.timer(im, t - T["t_cd"], T["cd"], cy=L_["TIM"])
        elif t >= T["t_rev"] and q.get("fact"): self.fact_pill(im, q["fact"], (t - T["t_rev"] - 0.25) / 0.35, y=L_["FACT"])
        if T["t_rev"] <= t < T["t_rev"] + 0.15:
            im.alpha_composite(Image.new("RGBA", (W, H), (120, 255, 170, int(70 * (1 - (t - T["t_rev"]) / 0.15)))))
        return im


    def draw_mid(self, t):
        im = BG.copy(); d = ImageDraw.Draw(im); cx = CXM; p = ease_back(t / 0.4)
        big = Image.new("RGBA", (1000, 220), (0, 0, 0, 0)); bd = ImageDraw.Draw(big)
        bd.text((500, 70), "TU ES À LA", font=font(70, "Black"), fill=WHITE, anchor="mm")
        bd.text((500, 165), "MOITIÉ !", font=font(120, "Black"), fill=YELLOW, anchor="mm")
        paste(im, big, cx - 500, 330, scale=max(0.05, 0.6 + 0.4 * p))
        seg = (CW - 9 * 10) / 10
        for k in range(10):
            x = CX0 + k * (seg + 10)
            d.rounded_rectangle([x, 640, x + seg, 660], 10, fill=LEVELS[self.Q[k]["level"]] if k < 5 else (255, 255, 255, 40))
        d.text((cx, 710), "5 / 10", font=font(44, "Black"), fill=SOFT, anchor="mm")
        if t > 0.9:
            lp = (t - 0.9) / 0.35
            d.text((cx, 900), "Tu aimes ces quiz ?", font=font(64, "Black"), fill=WHITE, anchor="mm")
            btn, bp = cta_button("+ ABONNE-TOI", 700, 130, 60)
            paste(im, btn, cx - 350 - bp, 990 - bp, alpha=min(1, lp * 2), scale=(0.8 + 0.2 * ease_back(lp)) * (1 + 0.05 * math.sin((t - 0.9) * 2 * math.pi / 0.9)))
            d.text((cx, 1190), "Une nouvelle vidéo chaque jour", font=font(46, "SemiBold"), fill=SOFT, anchor="mm")
        if t > 2.4:
            lp = (t - 2.4) / 0.35
            pill, pp = rr_image(760, 96, 48, LEVELS["DIFFICILE"])
            ImageDraw.Draw(pill).text((pp + 380, pp + 50), "La suite est plus dure...", font=font(46, "Black"), fill=(25, 20, 40), anchor="mm")
            paste(im, pill, cx - 380 - pp, 1330 - pp, alpha=min(1, lp * 2), scale=0.85 + 0.15 * ease_back(lp))
        return im

    def draw_outro(self, t):
        im = BG.copy(); d = ImageDraw.Draw(im); cx = CXM; p = ease_back(t / 0.4)
        big = Image.new("RGBA", (1000, 200), (0, 0, 0, 0))
        ImageDraw.Draw(big).text((500, 100), "C'EST FINI !", font=font(120, "Black"), fill=YELLOW, anchor="mm")
        paste(im, big, cx - 500, 250, scale=max(0.05, 0.6 + 0.4 * p))
        d.text((cx, 500), f"Quiz n°{self.num} · ton score ?", font=font(64, "Black"), fill=WHITE, anchor="mm")
        cols = [LEVELS["EXPERT"], LEVELS["DIFFICILE"], LEVELS["MOYEN"], LEVELS["FACILE"]]
        for k, ((s_, n), c) in enumerate(zip(BAREME, cols)):
            ts = 0.35 + 0.15 * k
            if t < ts: continue
            lp = (t - ts) / 0.3; card, cp = rr_image(760, 104, 30, CARD, border=c, bw=4); dr = ImageDraw.Draw(card)
            dr.text((cp + 50, cp + 54), s_, font=font(52, "Black"), fill=c, anchor="lm")
            dr.text((cp + 710, cp + 54), n, font=font(50, "Bold"), fill=WHITE, anchor="rm")
            paste(im, card, cx - 380 - cp + (1 - ease_out(lp)) * 300, 600 + k * 128 - cp, alpha=min(1, lp * 1.5))
        if t > 1.2:
            lp = (t - 1.2) / 0.35
            d.text((cx, 1175), "Partage à un pote :", font=font(62, "Black"), fill=WHITE, anchor="mm")
            d.text((cx, 1250), "il fait mieux que toi ?", font=font(62, "Black"), fill=YELLOW, anchor="mm")
            btn, bp = cta_button("PARTAGE CE QUIZ", 700, 120, 54)
            paste(im, btn, cx - 350 - bp, 1320 - bp, alpha=min(1, lp * 2), scale=(0.8 + 0.2 * ease_back(lp)) * (1 + 0.04 * math.sin((t - 1.2) * 2 * math.pi / 0.9)))
            d.text((cx, 1480), "+ abonne-toi : nouveau quiz chaque soir", font=font(40, "SemiBold"), fill=SOFT, anchor="mm")
        return im

    def frame_fn(self, name):
        if name == "mid": return self.draw_mid
        if name == "outro": return self.draw_outro
        i = int(name[1:]); A = self.assets(self.Q[i - 1]); T = self.q_timing(i)
        return lambda t: self.draw_q(i, t, A, T)

    def check_frames(self):
        """Moments les plus chargés, pour vérification visuelle avant publication."""
        out = [("q1", 0.0), ("mid", 3.5), ("outro", 3.0)]
        for i in (1, 7, 10):
            T = self.q_timing(i); out += [(f"q{i}", T["t_cd"] + 1.3), (f"q{i}", T["t_rev"] + 1.0)]
        return out

    # ---------- audio ----------
    def audio(self, tl, wav):
        total = sum(d for _, d in tl); tr = Track(total); t0 = 0.0
        for name, dur in tl:
            if name in ("mid", "outro"):
                tr.add(tr.voice, load(f"{self.work}/{name}.wav"), t0 + 0.3)
                if name == "outro": tr.add(tr.sfx, DING, t0 + 1.2, 0.15)
            else:
                i = int(name[1:]); T = self.q_timing(i)
                tr.add(tr.voice, load(f"{self.work}/q{i}.wav"), t0 + T["t_voice"])
                for k in range(int(T["cd"])): tr.add(tr.sfx, TICK if k % 2 == 0 else TOCK, t0 + T["t_cd"] + k, 0.25)
                tr.add(tr.sfx, DING, t0 + T["t_rev"], 0.22); tr.add(tr.voice, load(f"{self.work}/a{i}.wav"), t0 + T["t_ans"])
            t0 += dur
        mixdown(tr, wav)

def _dummy_len(text, f):
    return _dummy.textlength(text, font=f)
