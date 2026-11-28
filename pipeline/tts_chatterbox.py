"""Worker Chatterbox Multilingual (licence MIT, Resemble AI) — lancé avec le python du venv dédié.
Protocole : une ligne JSON par requête sur stdin {"text":…, "path":…} → une ligne JSON {"ok":true} sur stdout."""
import json, os, re, sys
# stdout réservé au protocole : tout ce que les bibliothèques affichent part sur stderr
PROTO = os.fdopen(os.dup(1), "w"); os.dup2(2, 1); sys.stdout = sys.stderr
import torch, torchaudio as ta
from num2words import num2words
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

REF = os.environ.get("CB_REF")            # wav de référence (timbre) ; sinon voix par défaut du modèle
EXAG = float(os.environ.get("CB_EXAG", "0.5")); CFG = float(os.environ.get("CB_CFG", "0.5"))

def norm(t):
    t = re.sub(r"(\d+),(\d+)", lambda m: num2words(int(m[1]), lang="fr") + " virgule " + num2words(int(m[2]), lang="fr"), t)
    t = re.sub(r"(\d)[  ](\d{3})", r"\1\2", t)
    t = re.sub(r"\d+", lambda m: num2words(int(m[0]), lang="fr"), t)
    return t.replace("«", "").replace("»", "").replace("…", "...")

import difflib, unicodedata
def words(t):
    t = unicodedata.normalize("NFD", norm(t).lower()); t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z]+", " ", t.replace("-", " ")).split()

try:   # contrôle automatique : on fait relire chaque passage et on régénère s'il ne colle pas au texte
    import librosa
    from faster_whisper import WhisperModel
    ASR = WhisperModel("small", device="cpu", compute_type="int8")
except Exception:
    ASR = None

def score(wav, sr, text):
    if ASR is None: return 1.0
    a = librosa.resample(wav.squeeze(0).numpy(), orig_sr=sr, target_sr=16000)
    heard = words(" ".join(x.text for x in ASR.transcribe(a, language="fr", beam_size=3)[0]))
    exp = words(text)
    r = difflib.SequenceMatcher(a=exp, b=heard).ratio()
    return r - 0.08 * max(0, len(heard) - len(exp) - 1)       # mots en trop = répétition / bafouillage

m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
if REF: m.prepare_conditionals(REF, exaggeration=EXAG)
print(json.dumps({"ready": True}), file=PROTO, flush=True)
for line in sys.stdin:
    r = json.loads(line); best = None
    for k in range(int(os.environ.get("CB_TRIES", "4"))):
        torch.manual_seed(r.get("seed", int(os.environ.get("CB_SEED", "1234"))) + 97 * k)
        w = m.generate(norm(r["text"]), language_id="fr", exaggeration=EXAG, cfg_weight=CFG)
        sc = score(w, m.sr, r["text"])
        if best is None or sc > best[0]: best = (sc, w)
        if sc >= 0.85: break
    ta.save(r["path"], best[1], m.sr)
    print(json.dumps({"ok": True, "score": round(best[0], 2), "essais": k + 1}), file=PROTO, flush=True)
