#!/bin/bash
# Does the help work? Twenty rounds, each played once plain and once with help. This takes hours.
# Usage: ./mirror-test.command [MODEL]      (default gemma-3-4b)
cd "$(dirname "$0")" || exit 1
. tools/mac-launch.sh
prepare "$@"
python3 play.py decks/red.txt decks/red.txt --ada "local:$MODEL" --ben ai --compare --votes 5 --games 20 || { pause; exit 1; }
