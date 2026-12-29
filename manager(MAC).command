#!/bin/bash
# Start de manager. Dubbelklik op dit bestand in Finder.
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
    python3 manager.py
elif command -v python >/dev/null 2>&1; then
    python manager.py
else
    echo
    echo "Python 3 is niet gevonden."
    echo "Installeer Python via https://www.python.org/downloads/"
    echo "of via Homebrew: brew install python"
    echo
    read -n 1 -s -r -p "Druk op een toets om te sluiten…"
fi