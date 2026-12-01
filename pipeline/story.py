"""Vidéo « Histoire » (refonte du 01/12/2026, style documentaire) :
- une VRAIE photo plein écran (1080×1920) par phrase, avec un lent mouvement de caméra (zoom ou panoramique)
  et un fondu enchaîné entre les photos ;
- AUCUN titre ni bandeau en haut, aucun bouton, aucun bruitage : seulement la voix (+ nappe musicale très légère) ;
- sous-titres courts en bas, synchronisés mot à mot sur la voix (le mot prononcé est surligné), jamais un petit
  mot (« de », « la », « lui »…) en fin de ligne ou tout seul.

Champs d'un segment : "texte" (affiché et lu), "tts" (lecture différente, facultatif), "image" (« File:… » de
Wikimedia Commons) ou "photo" (chemin d'une photo du dépôt), "cadrage" (point d'intérêt horizontal 0-1, défaut 0,5),
"mouvement" (« zoom_avant », « zoom_arriere », « gauche », « droite » ; défaut : alterné).
"""
import math, os, re, difflib, unicodedata, subprocess
import numpy as np
from PIL import Image, ImageDraw
from common import *
from common import _dummy
import images

NBSP = "\u00a0"

CX = 500                      # centre de la zone sûre TikTok (le téléphone rogne ~60 px de chaque côté, icônes à droite)
SUB_Y = 1330                  # centre vertical des sous-titres (au-dessus de la description TikTok, y > 1530)
SUB_W = 740                   # largeur max d'une ligne de sous-titre
FONT_SUB = 60
FADE = 0.5                    # fondu enchaîné entre deux photos (s)
GAP = 0.35                    # silence entre deux phrases (s)
MARGE = 1.12                  # marge de l'image pour le mouvement de caméra
OUTRO = "Abonne-toi pour ne rater aucune histoire !"
MOVES = ["zoom_avant", "droite", "zoom_arriere", "gauche"]
MUSIC_DB = -30                # nappe musicale : très, très légère (dB sous la voix)

# petits mots qui ne doivent jamais finir une ligne ni rester seuls
WEAK = set("""de d' du des la le les l' un une à au aux et ou en pour par sur sous dans avec sans chez vers
que qu' qui dont où ne n' se s' ce c' cet cette ces son sa ses leur leurs lui mon ma mes ton ta tes notre votre
il elle ils elles on je j' tu nous vous y est a très plus moins si mais car donc comme
tout toute tous toutes quelques plusieurs chaque deux trois quatre cinq six sept huit neuf dix cent mille""".split())

def _weak(w):
    w = w.lower().strip("«»\"“”(),.;:!?…" + NBSP).replace("’", "'")
    if re.fullmatch(r"(l|c|s|n|qu|j|m|t)'(a|ai|as|ont|est|était|il|elle|ils|on|en|y)", w): return True   # « l'a », « c'est »
    return w in WEAK or (len(w) >= 2 and w[-1] == "'" and w in WEAK)

def _cap(w): return w.lstrip("«" + NBSP)[:1].isupper()
def _name_cut(a, b): return _cap(a) and _cap(b) and not re.search(r"[,.;:!?…»]$", a)    # « Louis | Béroud »

def _norm(w):
    w = unicodedata.normalize("NFD", w.lower()); w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", w)

NBSP = " "
def tokens(text):
    """Mots affichés ; guillemets et ponctuation française restent collés (« mot », mot ?)."""
    text = re.sub(r"«\s+", "«" + NBSP, text); text = re.sub(r"\s+([»?!:;])", NBSP + r"\1", text)
    return [w for w in text.split(" ") if w]

def _w(txt): return _dummy.textlength(txt, font=font(FONT_SUB, "ExtraBold"))

def lines_of(words):
    """1 ou 2 lignes équilibrées ; jamais de petit mot en fin de 1re ligne ni de mot isolé. None si impossible."""
    if _w(" ".join(words)) <= SUB_W: return [words]
    best = None
    for k in range(1, len(words)):
        a, b = words[:k], words[k:]
        wa, wb = _w(" ".join(a)), _w(" ".join(b))
        if max(wa, wb) > SUB_W: continue
        cost = abs(wa - wb) + (10000 if _weak(a[-1]) else 0) + (6000 if len(a) == 1 or len(b) == 1 else 0) \
            + (8000 if _name_cut(a[-1], b[0]) else 0) - (150 if re.search(r"[,.;:!?…»]$", a[-1]) else 0)
        if best is None or cost < best[0]: best = (cost, [a, b])
    return best[1] if best else None

def group_words(words, max_chars=34):
    """Regroupe les mots d'une phrase en sous-titres courts (≤ 2 lignes) coupés aux endroits naturels :
    après la ponctuation si possible, jamais après un petit mot, jamais un mot seul à la fin."""
    out, i = [], 0
    while i < len(words):
        j, n, best = i, 0, None
        while j < len(words) and (n + len(words[j]) + (j > i) <= max_chars or j == i):
            n += len(words[j]) + (j > i); j += 1
            if n >= 12 and re.search(r"[,.;:!?…»]$", words[j - 1]): best = j
        end = len(words) if j >= len(words) else (best or j)
        if end < len(words) and not best:
            while end - 1 > i + 1 and (_weak(words[end - 1]) or _name_cut(words[end - 1], words[end])): end -= 1
        if 0 < len(words) - end <= 1:                     # ne jamais laisser un mot tout seul derrière
            end = len(words) if lines_of(words[i:]) else max(i + 1, end - 1)
        grp = words[i:end]
        while lines_of(grp) is None and len(grp) > 2: grp = grp[:-1]
        out.append(grp); i += len(grp)
    return out


class Story:
    def __init__(self, c, work):
        self.c, self.work = c, work
        self.num = c.get("numero")
        assert self.num, "il manque le champ « numero » (numéro de l'histoire, voir historique.md)"
        self.segs = [dict(s) for s in c["segments"]]
        self.segs.append(dict(texte=OUTRO, outro=True))

    # ---------- images ----------
    def load_images(self):
        ok = 0
        for k, s in enumerate(self.segs):
            if s.get("photo"):
                full = s["photo"] if os.path.isabs(s["photo"]) else os.path.join(REPO, s["photo"])
                s["img"], s["credit"] = (full, None) if os.path.exists(full) else (None, None)
            elif s.get("image"):
                s["img"], s["credit"] = images.fetch(s["image"], self.work, hd=True)
            if s.get("img"):
                ok += 1
                h = Image.open(s["img"]).size[1]
                if h < 1400:
                    print(f"⚠️ image peu nette en plein écran (segment {k + 1}, {h} px de haut) : "
                          f"{s.get('image') or s.get('photo')}", flush=True)
        print(f"images : {ok} / {len(self.segs) - 1} segments ont leur propre photo", flush=True)
        last = None
        for s in self.segs:     # sans photo : on garde la précédente (avec un autre mouvement de caméra)
            if s.get("img"): last = (s["img"], s.get("credit"))
            elif last: s["img"], s["credit"] = last
        first = next((s for s in self.segs if s.get("img")), None)
        if not first: raise SystemExit("aucune image : impossible de faire la vidéo")
        for s in self.segs:
            if not s.get("img"): s["img"], s["credit"] = first["img"], first.get("credit")
        for k, s in enumerate(self.segs):
            s.setdefault("mouvement", MOVES[k % len(MOVES)])

    # ---------- voix + synchronisation mot à mot ----------
    def voices(self):
        self.load_images()
        t = 0.15
        for k, s in enumerate(self.segs):
            s["dur"] = say(s.get("tts", s["texte"]), os.path.join(self.work, f"s{k}.wav"), speed=1.0)
            s["t0"] = t; t += s["dur"] + GAP
        self.total = round((t + 1.0) * FPS) / FPS
        for k, s in enumerate(self.segs):
            s["start"] = 0.0 if k == 0 else s["t0"] - GAP / 2
            s["end"] = self.segs[k + 1]["t0"] - GAP / 2 if k + 1 < len(self.segs) else self.total
        free_voice()
        self.align()

    def align(self):
        """Heure de chaque mot affiché, d'après la reconnaissance vocale de la voix générée (faster-whisper)."""
        try:
            from faster_whisper import WhisperModel
            asr = WhisperModel("small", device="cpu", compute_type="int8")
        except Exception as e:
            print("synchro mot à mot indisponible (répartition au prorata) :", e, flush=True); asr = None
        for k, s in enumerate(self.segs):
            words = tokens(s["texte"]); times = None
            if asr is not None:
                a = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", os.path.join(self.work, f"s{k}.wav"),
                                                           "-f", "f32le", "-ac", "1", "-ar", "16000", "-"]), np.float32)
                segs, _ = asr.transcribe(a, language="fr", word_timestamps=True)
                heard = [w for sg in segs for w in (sg.words or [])]
                if heard: times = self._match(words, heard, s["dur"])
            if times is None:   # secours : au prorata du nombre de lettres
                L = [len(w) + 1 for w in words]; tot = sum(L); acc = 0; times = []
                for l in L: times.append(acc / tot * s["dur"]); acc += l
            s["times"] = [s["t0"] + x for x in times]
            s["words"] = words
            s["groups"] = group_words(words)

    @staticmethod
    def _match(words, heard, dur):
        a = [_norm(w) for w in words]; b = [_norm(h.word) for h in heard]
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        t = [None] * len(words)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for o in range(i2 - i1): t[i1 + o] = heard[j1 + o].start
            elif tag == "replace":
                for o in range(i2 - i1): t[i1 + o] = heard[min(j1 + o * (j2 - j1) // max(i2 - i1, 1), j2 - 1)].start
        known = [(i, x) for i, x in enumerate(t) if x is not None]
        if len(known) < max(2, len(words) // 3): return None
        known = [(-1, 0.0)] + known + [(len(words), dur)]
        for (i1, x1), (i2, x2) in zip(known, known[1:]):
            for i in range(i1 + 1, i2): t[i] = x1 + (x2 - x1) * (i - i1) / (i2 - i1)
        for i in range(1, len(t)): t[i] = max(t[i], t[i - 1])
        return [max(0.0, x - 0.05) for x in t]

    def timeline(self):
        tl, acc = [], 0.0
        for k, s in enumerate(self.segs):
            end = round(s["end"] * FPS) / FPS
            tl.append((f"s{k}", round((end - acc) * FPS) / FPS)); acc = end
        return tl

    # ---------- image plein écran ----------
    _src, _grade = {}, None
    def _source(self, path):
        if path not in Story._src:
            im = Image.open(path).convert("RGB")
            sc = max(1080 * MARGE / im.width, 1920 * MARGE / im.height)     # couvre tout l'écran + marge
            Story._src[path] = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.LANCZOS)
        return Story._src[path]

    def shot(self, k, t):
        """Image plein écran du segment k à l'instant t (mouvement lent et continu sur tout le segment)."""
        s = self.segs[k]; src = self._source(s["img"]); sw, sh = src.size
        p = min(1.0, max(0.0, (t - s["start"]) / max(s["end"] - s["start"] + FADE, 0.5)))
        p = 0.5 - 0.5 * math.cos(math.pi * p)                # départ et arrivée en douceur
        mv = s["mouvement"]
        zz = {"zoom_avant": 1.0 + 0.10 * p, "zoom_arriere": 1.10 - 0.10 * p}.get(mv, 1.04)
        cw, ch = min(1080 * MARGE / zz, sw), min(1920 * MARGE / zz, sh)
        cx = s.get("cadrage", 0.5) * sw
        if mv in ("gauche", "droite"):                       # panoramique (plus ample si l'image est large)
            span = max(40.0, min((sw - cw) * 0.5, 0.18 * sw))
            cx += (span / 2) * (1 - 2 * p) * (1 if mv == "gauche" else -1)
        x0 = min(max(cx - cw / 2, 0), sw - cw); y0 = (sh - ch) * 0.45
        return src.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))

    def grade(self):
        """Vignettage léger + dégradé sombre en bas (lisibilité des sous-titres) et en haut (barre TikTok)."""
        if Story._grade is None:
            y = np.linspace(0, 1, H)[:, None]; x = np.linspace(-1, 1, W)[None, :]
            a = np.clip((y - 0.52) / 0.38, 0, 1) ** 1.3 * 170
            a = a + np.clip((0.12 - y) / 0.12, 0, 1) * 70
            a = a + (np.clip(np.abs(x) - 0.55, 0, 1) / 0.45) ** 2 * 60
            g = Image.new("RGBA", (W, H), (4, 4, 12, 255)); g.putalpha(Image.fromarray(np.clip(a, 0, 220).astype(np.uint8), "L"))
            Story._grade = g
        return Story._grade

    # ---------- sous-titres ----------
    def subtitle(self, im, s, t):
        groups, times = s["groups"], s["times"]
        if not groups or (s is not self.segs[0] and t < times[0] - 0.25): return
        idx, gi, cur = 0, 0, None
        for g in groups:                                    # groupe courant = dernier groupe commencé
            if cur is None or times[idx] <= t: cur, gi = g, idx
            idx += len(g)
        lines = lines_of(cur) or [cur]
        f = font(FONT_SUB, "ExtraBold"); lh = int(FONT_SUB * 1.22)
        d = ImageDraw.Draw(im); y0 = SUB_Y - lh * (len(lines) - 1) / 2; wi = gi
        for li, ln in enumerate(lines):
            x = CX - _w(" ".join(ln)) / 2; y = y0 + li * lh
            for w in ln:
                now = times[wi] <= t and (wi + 1 >= len(times) or times[wi + 1] > t)
                d.text((x, y), w, font=f, fill=YELLOW if now else WHITE, anchor="lm", stroke_width=7, stroke_fill=(0, 0, 0))
                x += _w(w + " "); wi += 1

    def draw(self, k, t_local):
        s = self.segs[k]; t = s["start"] + t_local
        im = self.shot(k, t).convert("RGBA")
        if k > 0 and t_local < FADE and self.segs[k - 1]["img"] != s["img"]:   # fondu enchaîné entre photos
            im = Image.blend(self.shot(k - 1, t).convert("RGBA"), im, 0.5 - 0.5 * math.cos(math.pi * t_local / FADE))
        im.alpha_composite(self.grade())
        if s.get("credit") and "domaine public" not in s["credit"]:     # crédit obligatoire (licences CC)
            ImageDraw.Draw(im).text((CX, 262), s["credit"][:70], font=font(20, "SemiBold"), fill=(230, 230, 240, 150),
                                    anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 120))
        self.subtitle(im, s, t)
        return im

    def frame_fn(self, name):
        k = int(name[1:])
        return lambda t: self.draw(k, t)

    def check_frames(self):
        out = [("s0", 0.0)]
        for k in (1, len(self.segs) // 3, 2 * len(self.segs) // 3, len(self.segs) - 2):
            s = self.segs[k]; out.append((f"s{k}", s["t0"] - s["start"] + min(1.2, s["dur"] * 0.5)))
        return out

    # ---------- son : la voix, et une nappe musicale à peine audible ----------
    def audio(self, tl, wav):
        tr = Track(self.total)
        for k, s in enumerate(self.segs):
            tr.add(tr.voice, load(f"{self.work}/s{k}.wav"), s["t0"])
        voice = tr.voice / max(np.abs(tr.voice).max(), 1e-6) * 0.8
        pad = ambient_pad(self.total)[: len(voice)]; pad = pad / max(np.abs(pad).max(), 1e-6)
        kk = int(0.08 * SR); env = np.convolve(np.abs(voice), np.ones(kk) / kk, mode="same")
        duck = 1 - 0.5 * np.clip(env / 0.03, 0, 1); kd = int(0.3 * SR); duck = np.convolve(duck, np.ones(kd) / kd, mode="same")
        mix = voice + pad * duck * 0.8 * 10 ** (MUSIC_DB / 20)
        end = int(self.total * SR); mix = mix[:end]
        fo = int(1.0 * SR); mix[-fo:] *= np.linspace(1, 0, fo)
        mix /= max(1.0, np.abs(mix).max() / 0.95)
        f32 = wav + ".f32"; open(f32, "wb").write(np.stack([mix, mix], 1).astype(np.float32).tobytes())
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", f32,
                        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), wav], check=True)
        os.remove(f32)


def ambient_pad(total):
    """Nappe douce et lente (accords tenus, sans rythme ni percussion), originale et libre de droits."""
    chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 52, 55, 60], [55, 59, 62, 67]]
    mf = lambda m: 440 * 2 ** ((m - 69) / 12)
    bar = 8.0; N = int(total * SR) + SR; out = np.zeros(N)
    for b in range(int(total / bar) + 2):
        ch = chords[b % len(chords)]; st = int(b * bar * SR); n = int((bar + 2) * SR); tt = np.arange(n) / SR
        env = np.minimum(tt / 2.5, 1) * np.clip((bar + 2 - tt) / 2.5, 0, 1)
        x = sum(np.sin(2 * np.pi * mf(m) * tt) + 0.4 * np.sin(2 * np.pi * mf(m) * 1.004 * tt + 1.3) for m in ch) * env
        if st >= N: break
        j = min(N, st + n); out[st:j] += x[: j - st]
    for _ in range(3): out = np.convolve(out, np.ones(24) / 24, mode="same")   # son feutré, sans aigus
    return out
