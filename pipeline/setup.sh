#!/usr/bin/env bash
# Installe tout ce qu'il faut pour fabriquer les vidéos (idempotent).
set -euo pipefail
pip install --break-system-packages -q piper-tts onnxruntime soundfile numpy pillow 2>&1 | grep -v -i warning || true
command -v ffmpeg >/dev/null || { echo "ffmpeg manquant"; exit 1; }
DIR="${KOKORO_DIR:-$HOME/.cache/laqlture/kokoro-multi-lang-v1_0}"
if [ ! -f "$DIR/model.onnx" ]; then
  mkdir -p "$(dirname "$DIR")"
  echo "Téléchargement de la voix Kokoro (~330 Mo)…"
  curl -sL --max-time 900 -o /tmp/kokoro.tar.bz2 \
    https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2
  tar -xjf /tmp/kokoro.tar.bz2 -C "$(dirname "$DIR")"
  rm -f /tmp/kokoro.tar.bz2
fi
# voix d'homme Chatterbox (si pipeline/voix.txt la demande)
if grep -q '^chatterbox:' "$(dirname "$0")/voix.txt" 2>/dev/null; then
  if ! python3 -c "import chatterbox" 2>/dev/null; then
    echo "Installation de la voix Chatterbox (~5 min la 1re fois)…"
    # torch version CPU d'abord (la version par défaut embarque CUDA : plusieurs Go, très long)
    pip install --break-system-packages -q torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu 2>&1 | grep -v -i warning || true
    pip install --break-system-packages -q chatterbox-tts 2>&1 | grep -v -i warning || true
  fi
  pip install --break-system-packages -q "tokenizers>=0.22.0,<=0.23.0" faster-whisper num2words 2>&1 | grep -v -i warning || true
  # modèles (Chatterbox + Whisper pour la relecture) ; Hugging Face limite parfois les téléchargements (429) → on réessaie
  for i in 1 2 3 4 5 6; do
    if python3 -c "
from chatterbox.mtl_tts import ChatterboxMultilingualTTS; ChatterboxMultilingualTTS.from_pretrained(device='cpu')
from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')" >/dev/null 2>&1; then break; fi
    echo "  téléchargement des modèles de voix refusé (essai $i), nouvel essai dans 60 s…"; sleep 60
  done
fi
# voix d'homme Piper (si pipeline/voix.txt la demande)
VOIX="$(cat "$(dirname "$0")/voix.txt" 2>/dev/null || echo kokoro)"
case "$VOIX" in
  piper:tom) M=vits-piper-fr_FR-tom-medium ;;
  piper:pierre) M=vits-piper-fr_FR-upmc-medium ;;
  *) M="" ;;
esac
if [ -n "$M" ] && ! ls "$HOME/.cache/laqlture/$M/"*.onnx >/dev/null 2>&1; then
  echo "Téléchargement de la voix $VOIX…"
  curl -sL --max-time 900 -o /tmp/$M.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$M.tar.bz2
  tar -xjf /tmp/$M.tar.bz2 -C "$HOME/.cache/laqlture" && rm -f /tmp/$M.tar.bz2
fi
python3 -c "from piper.phonemize_espeak import EspeakPhonemizer; EspeakPhonemizer().phonemize('fr','test')" >/dev/null
echo "OK : prêt à fabriquer les vidéos"
