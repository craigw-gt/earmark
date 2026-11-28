#!/usr/bin/env bash
# Downloads the Kokoro voice model (about 350MB) into ./models
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  if [ ! -s "models/$f" ]; then
    echo "Downloading $f..."
    curl -fL --retry 3 -o "models/$f.part" "$BASE/$f"
    mv "models/$f.part" "models/$f"
  fi
done
echo "Models ready."
