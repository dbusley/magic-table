#!/bin/bash
# One game: a local model against Forge's AI, red deck on both sides.
# Usage: ./practice-run.command [MODEL]      (default gemma-3-4b)
cd "$(dirname "$0")" || exit 1
. tools/mac-launch.sh
prepare "$@"
python3 play.py decks/red.txt decks/red.txt --ada "local:$MODEL" --ben ai --votes 5 --show || { pause; exit 1; }
