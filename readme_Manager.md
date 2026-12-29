# Interactieve gids — manager

Lokale tool om leerstofsets te beheren: 
- sets aan/uit vinken, 
- titels aanpassen en volgorde bepalen, 
- de aanpassingen wegschrijven en 
- QR-codes printen.

## Snelstart

1. Installeer eenmalig Python (zie hieronder).
2. Dubbelklik op `manager.bat` (Windows) of `manager.command` (macOS),
   of voer `./manager.sh` uit (Linux).
3. De browser opent automatisch. Bewerk sets, klik **Schrijf alles weg**.
4. Upload de veranderingen naar Github.

Stop de server met **Ctrl+C** in het venster.

## Manager starten

- **Windows**: dubbelklik op `manager.bat`.
- **macOS**: dubbelklik op `manager.command` (eenmalig: rechtsklik → Openen).
- **Linux**: `./manager.sh` in de terminal.

De browser opent automatisch op `http://localhost:5001/`.
Stop de server met **Ctrl+C** in het venster.


## Wat kun je doen?

**Tab "Sets"**
- Vink een set aan/uit → bepaalt of ze in `sets.json` komt.
- Pas de titel aan.
- Verplaats sets met ↑ ↓.
- Klap een set open om de volgorde van de fotomappen te bepalen.
- Klik **Schrijf alles weg** → schrijft `data/sets.json` en per set `data/<set>/index.json`.

**Tab "QR-codes"**
- Vul de basis-URL in (bv. je GitHub Pages-adres).
- Kies een set.
- **Toon QR-codes** → toont de codes op het scherm.
- **Print QR-codes** → opent de printweergave. De blauwe "Foto N"-tekst
  is in de PDF een klikbare link naar de juiste foto.


## Data-structuur

In de folder **data** vind je al je sets die je gemaakt hebt.
Daarnaast bevinden zich daar ook speciale **.json** bestanden.
Deze bevatten de info welke data juist op de website moet komen, en in welke volgorde.
Het zijn deze .json bestanden die je met de manager kan aanpassen.

data/
├── sets.json ← gegenereerd door de manager
└── set-a/
        ├── set.json ← optioneel: { "titel": "Basisbegrippen" }
        ├── index.json ← gegenereerd door de manager
        ├── 01-foto/
        │       ├── data.json
        │       └── ... (afbeeldingen, audio)
        └── 02-foto/
                └── data.json
				└── ... (afbeeldingen, audio)


## Een nieuwe set toevoegen


- maak een map `data/<set-id>/` aan met daarin per foto een submap met een `data.json`.
- Open daarna de manager, geef je voorkeur in volgorde in en **Schrijf alles weg**.
- Indien gewenst kan je ook de QR-codes van de nieuwe set genereren.

Daarna dien je de veranderingen naar github te uploaden,
en kan je op je website van github de nieuwe set bewonderen.


## Eenmalig: Python installeren

Manager maakt gebruik van Python. Indien dit nog niet op je toestel staat,
kan je dit zo installeren:

- **Windows**: [python.org/downloads](https://www.python.org/downloads/) — vink
  "Add Python to PATH" aan tijdens de installatie.
- **macOS**: `brew install python` of [python.org/downloads](https://www.python.org/downloads/).
- **Linux**: `sudo apt install python3` (of je pakketbeheerder).

Flask wordt automatisch geïnstalleerd bij de eerste start.

## Problemen?

- **"Flask ontbreekt"** → script probeert het zelf te installeren; lukt dat
  niet, voer uit: `python -m pip install flask`.
- **Poort 5001 bezet** → het script kiest automatisch een vrije poort en
  toont de juiste URL in het venster.
- **Geen sets gevonden** → controleer of `data/<set>/<foto>/data.json` bestaat.
- **QR-codes niet in PDF** → gebruik **Print QR-codes** (niet de
  browserprintknop). De codes worden dan opnieuw getekend voor de PDF.
