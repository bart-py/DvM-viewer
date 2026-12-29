#!/usr/bin/env python3
"""
Lokale manager voor de interactieve gids.

Start:
    python manager.py
    of dubbelklik op manager.bat / manager.command / manager.sh.

Wat het script doet:
    1. Controleert of Flask geïnstalleerd is; zo niet, probeert het te installeren.
    2. Zoekt de data-map naast dit script (of maakt ze aan).
    3. Kiest een vrije poort (5001 als die vrij is, anders 5002, 5003, ...).
    4. Opent de browser op de juiste URL.
    5. Start de webserver.

Je kunt dit script naast index.html / viewer.html / data/ zetten en het
direct uitvoeren. De manager leest data/<set>/<foto>/data.json, laat je sets
en fotomappen ordenen, schrijft data/sets.json + data/<set>/index.json weg,
genereert QR-codes per set, en kan wijzigingen committen naar GitHub.
"""

import json
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

# ---------- Config ----------
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR / "data"
SETS_BESTAND = "sets.json"
SET_JSON = "set.json"
INDEX_BESTAND = "index.json"
DATA_BESTAND = "data.json"

START_POORT = 5001


# ---------- Flask controleren / installeren ----------
def zorg_voor_flask():
    try:
        import flask  # noqa: F401
        return
    except ImportError:
        pass

    print("Flask is niet geïnstalleerd. Poging om te installeren via pip…")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "flask"])
    except subprocess.CalledProcessError:
        print()
        print("Automatische installatie mislukt.")
        print("Installeer Flask handmatig met:")
        print(f"    {sys.executable} -m pip install flask")
        sys.exit(1)

    try:
        import flask  # noqa: F401
    except ImportError:
        print("Flask is geïnstalleerd maar kan niet geïmporteerd worden.")
        print("Start een nieuwe terminal en probeer opnieuw.")
        sys.exit(1)

    print("Flask geïnstalleerd.")


zorg_voor_flask()

from flask import Flask, jsonify, request, render_template_string  # noqa: E402

app = Flask(__name__)


# ---------- Hulp: vrije poort kiezen ----------
def kies_vrije_poort(start=START_POORT):
    poort = start
    while poort < start + 50:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", poort))
                return poort
            except OSError:
                poort += 1
    raise RuntimeError(f"Geen vrije poort gevonden tussen {start} en {start + 50}.")


# ---------- Git-hulpfuncties ----------
def git_run(*args, cwd=None, timeout=30):
    """Voert een git-commando uit. Geeft (ok, stdout, stderr) terug."""
    if cwd is None:
        cwd = SCRIPT_DIR
    try:
        resultaat = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return (
            resultaat.returncode == 0,
            resultaat.stdout.strip(),
            resultaat.stderr.strip(),
        )
    except FileNotFoundError:
        return (False, "", "git is niet geïnstalleerd of niet in PATH.")
    except subprocess.TimeoutExpired:
        return (False, "", "git-commando duurde te lang.")


def git_status_info():
    """Geeft info over de repo: of het een repo is, remote, branch, wijzigingen."""
    info = {
        "is_repo": False,
        "remote": None,
        "branch": None,
        "gewijzigd": [],
        "kan_committen": False,
    }

    ok, _, _ = git_run("rev-parse", "--is-inside-work-tree")
    if not ok:
        return info
    info["is_repo"] = True

    ok, out, _ = git_run("remote", "get-url", "origin")
    if ok and out:
        info["remote"] = out

    ok, out, _ = git_run("rev-parse", "--abbrev-ref", "HEAD")
    if ok and out:
        info["branch"] = out

    ok, out, _ = git_run("status", "--porcelain")
    if ok:
        for regel in out.splitlines():
            if regel.strip():
                info["gewijzigd"].append(regel)

    info["kan_committen"] = bool(info["remote"]) and bool(info["gewijzigd"])
    return info


# ---------- Hulp: sets inlezen ----------
def lees_sets():
    if not DATA_DIR.exists():
        return []

    sets = []
    for setmap in sorted(DATA_DIR.iterdir()):
        if not setmap.is_dir():
            continue
        set_id = setmap.name

        titel = set_id
        set_json_pad = setmap / SET_JSON
        if set_json_pad.exists():
            try:
                with open(set_json_pad, encoding="utf-8") as f:
                    sj = json.load(f)
                if isinstance(sj.get("titel"), str) and sj["titel"].strip():
                    titel = sj["titel"].strip()
            except Exception as e:
                print(f"set.json onleesbaar ({set_id}): {e}")

        fotos = []
        for fotomap in sorted(setmap.iterdir()):
            if not fotomap.is_dir():
                continue
            data_pad = fotomap / DATA_BESTAND
            if not data_pad.exists():
                continue
            try:
                with open(data_pad, encoding="utf-8") as f:
                    data = json.load(f)
                fotos.append({
                    "map": fotomap.name,
                    "titel": data.get("titel", "") if isinstance(data.get("titel"), str) else "",
                })
            except Exception as e:
                print(f"data.json onleesbaar ({set_id}/{fotomap.name}): {e}")

        if not fotos:
            continue

        sets.append({
            "id": set_id,
            "titel": titel,
            "fotos": fotos,
            "ingeschakeld": True,
        })

    sets_pad = DATA_DIR / SETS_BESTAND
    if sets_pad.exists():
        try:
            with open(sets_pad, encoding="utf-8") as f:
                bestaand = json.load(f)
            volgorde = {s["id"]: i for i, s in enumerate(bestaand.get("sets", []))}
            uitgesloten = {s["id"] for s in bestaand.get("sets", [])}
            sets.sort(key=lambda s: (volgorde.get(s["id"], 999999), s["id"]))
            for s in sets:
                if s["id"] not in uitgesloten:
                    s["ingeschakeld"] = False
        except Exception as e:
            print(f"sets.json onleesbaar: {e}")

    for s in sets:
        index_pad = DATA_DIR / s["id"] / INDEX_BESTAND
        if index_pad.exists():
            try:
                with open(index_pad, encoding="utf-8") as f:
                    idx = json.load(f)
                volgorde = {naam: i for i, naam in enumerate(idx.get("fotos", []))}
                s["fotos"].sort(key=lambda f: (volgorde.get(f["map"], 999999), f["map"]))
            except Exception as e:
                print(f"index.json onleesbaar ({s['id']}): {e}")

    return sets


# ---------- Hulp: sets wegschrijven ----------
def schrijf_sets(sets_data):
    if not DATA_DIR.exists():
        DATA_DIR.mkdir(parents=True)

    sets_json = {
        "sets": [
            {"id": s["id"], "titel": s["titel"]}
            for s in sets_data if s.get("ingeschakeld")
        ]
    }
    with open(DATA_DIR / SETS_BESTAND, "w", encoding="utf-8") as f:
        json.dump(sets_json, f, indent=2, ensure_ascii=False)

    for s in sets_data:
        setmap = DATA_DIR / s["id"]
        if not setmap.exists():
            continue
        index_json = {
            "fotos": [f["map"] for f in s["fotos"] if f.get("ingeschakeld", True)]
        }
        with open(setmap / INDEX_BESTAND, "w", encoding="utf-8") as f:
            json.dump(index_json, f, indent=2, ensure_ascii=False)

    return len(sets_json["sets"]), len(sets_data)


# ---------- Routes ----------
@app.route("/")
def index():
    return render_template_string(PAGINA)


@app.route("/api/sets", methods=["GET"])
def api_sets():
    return jsonify(lees_sets())


@app.route("/api/sets", methods=["POST"])
def api_sets_schrijf():
    try:
        data = request.get_json(force=True)
        sets_data = data.get("sets", [])
        aantal_sets, aantal_index = schrijf_sets(sets_data)
        return jsonify({
            "ok": True,
            "sets": aantal_sets,
            "index": aantal_index,
        })
    except Exception as e:
        return jsonify({"ok": False, "fout": str(e)}), 500


@app.route("/api/git/status", methods=["GET"])
def api_git_status():
    return jsonify(git_status_info())


@app.route("/api/git/commit", methods=["POST"])
def api_git_commit():
    try:
        data = request.get_json(force=True) or {}
        bericht = (data.get("bericht") or "").strip()
        if not bericht:
            bericht = "Update sets via manager"

        info = git_status_info()
        if not info["is_repo"]:
            return jsonify({"ok": False, "fout": "Map is geen Git-repository."}), 400
        if not info["remote"]:
            return jsonify({"ok": False, "fout": "Geen Git-remote (origin) ingesteld."}), 400
        if not info["gewijzigd"]:
            return jsonify({"ok": False, "fout": "Geen wijzigingen om te committen."}), 400

        # 1. add alles (gewijzigd, nieuw, verwijderd)
        ok, out, err = git_run("add", "-A")
        if not ok:
            return jsonify({"ok": False, "fout": "git add faalde: " + (err or out)}), 500

        # 2. commit
        ok, out, err = git_run("commit", "-m", bericht)
        if not ok:
            return jsonify({"ok": False, "fout": "git commit faalde: " + (err or out)}), 500

        # 3. push
        ok, out, err = git_run("push", timeout=60)
        if not ok:
            return jsonify({
                "ok": False,
                "fout": "git push faalde: " + (err or out),
                "hint": "Mogelijk moet je inloggen. Voer één keer handmatig "
                        "'git push' uit in de terminal en vul je PAT in.",
            }), 500

        return jsonify({
            "ok": True,
            "bericht": bericht,
            "commit": out,
            "push": err or "Push geslaagd.",
        })
    except Exception as e:
        return jsonify({"ok": False, "fout": str(e)}), 500


# ---------- HTML-pagina ----------
PAGINA = """<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Manager — sets, QR & Git</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, sans-serif;
           background: #f5f5f5; color: #222; }
    header { padding: 1rem 1.5rem; background: #fff; border-bottom: 1px solid #ddd; }
    header h1 { margin: 0; font-size: 1.3rem; }
    header p  { margin: 0.4rem 0 0; color: #555; font-size: 0.9rem; }
    main { max-width: 1000px; margin: 0 auto; padding: 1rem; }
    section { background: #fff; border-radius: 8px; padding: 1rem 1.25rem;
              margin-bottom: 1rem; }
    h2 { margin: 0 0 0.75rem; font-size: 1.1rem; }
    button { font: inherit; padding: 0.45rem 0.9rem; border: 1px solid #0078d4;
             background: #0078d4; color: #fff; border-radius: 6px; cursor: pointer; }
    button:hover { background: #0063b1; }
    button.secundair { background: #fff; color: #0078d4; }
    button.secundair:hover { background: #eef6fd; }
    button:disabled { opacity: 0.5; cursor: not-allowed; }

    /* Tabs */
    #tabs { display: flex; gap: 0.25rem; margin-bottom: 1rem; }
    #tabs button {
      background: #fff; color: #555; border: 1px solid #ddd;
      border-radius: 6px 6px 0 0; padding: 0.5rem 1rem;
    }
    #tabs button.actief {
      background: #0078d4; color: #fff; border-color: #0078d4;
    }
    .tab-pane { display: none; }
    .tab-pane.actief { display: block; }

    details.set-blok { border: 1px solid #ddd; border-radius: 8px;
                       background: #fafafa; margin-bottom: 0.6rem; }
    details.set-blok[open] { background: #fff; }
    details.set-blok > summary {
      list-style: none; cursor: pointer; padding: 0.6rem 0.75rem;
      display: flex; align-items: center; gap: 0.5rem; user-select: none;
    }
    details.set-blok > summary::-webkit-details-marker { display: none; }
    details.set-blok > summary::before {
      content: '▸'; color: #0078d4; font-size: 1.4rem;
      transition: transform 0.15s; display: inline-block;
      width: 1.6rem; line-height: 1; flex: 0 0 auto;
    }
    details.set-blok[open] > summary::before { transform: rotate(90deg); }

    .set-kop { display: flex; align-items: center; gap: 0.5rem;
               flex: 1; min-width: 0; }
    .set-kop input[type="checkbox"] { width: 1.1rem; height: 1.1rem;
                                      cursor: pointer; flex: 0 0 auto; }
    .set-kop input[type="text"] {
      flex: 1; min-width: 0; padding: 0.3rem 0.5rem; border: 1px solid #ccc;
      border-radius: 6px; font: inherit; background: #fff;
    }
    .set-kop .aantal { color: #555; font-size: 0.85rem;
                       flex: 0 0 auto; white-space: nowrap; }
    .set-pijlen { display: flex; gap: 0.2rem; flex: 0 0 auto; }
    .set-pijlen button { padding: 0.2rem 0.5rem; font-size: 0.9rem;
                         background: #fff; color: #0078d4; }
    .set-inhoud { padding: 0 0.75rem 0.75rem; }

    .set-lijst { list-style: none; margin: 0; padding: 0; }
    .set-lijst li {
      display: flex; align-items: center; gap: 0.5rem; padding: 0.4rem 0.5rem;
      background: #fff; border: 1px solid #ddd; border-radius: 6px;
      margin-bottom: 0.3rem; cursor: grab;
    }
    .set-lijst li.dragging { opacity: 0.4; }
    .set-lijst li.drop-target { border-color: #0078d4; background: #eef6fd; }
    .set-lijst li.uitgesloten { opacity: 0.5; }
    .set-lijst .handvat { cursor: grab; color: #999; user-select: none; }
    .set-lijst .nr { font-weight: 700; color: #0078d4; min-width: 2rem; }
    .set-lijst .naam { flex: 1; }
    .set-lijst .titel { color: #555; font-size: 0.9rem; }
    .set-lijst .knoppen { display: flex; gap: 0.25rem; }
    .set-lijst .knoppen button { padding: 0.2rem 0.5rem; font-size: 0.9rem;
                                 background: #fff; color: #0078d4; }

    .rij { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center;
           margin-top: 0.6rem; }
    #status { font-size: 0.9rem; color: #555; margin-top: 0.6rem; }
    #status.fout { color: #b00020; }
    #melding { color: #555; }

    #basis-url { flex:1; min-width:280px; padding:0.4rem 0.6rem;
                 border:1px solid #ccc; border-radius:6px; font:inherit; }
    #qr-set-kiezer { padding:0.4rem 0.6rem; border:1px solid #ccc;
                     border-radius:6px; font:inherit; }
    #qr-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.8rem;
               margin-top: 1rem; }
    .qr-kaart { border: 1px solid #ccc; border-radius: 8px; padding: 0.6rem;
                text-align: center; background: #fff;
                page-break-inside: avoid; break-inside: avoid; }
    .qr-kaart .nummer {
      font-weight: 700; color: #0078d4; font-size: 0.9rem;
      text-decoration: none;
    }
    .qr-kaart a.nummer:hover,
    .qr-kaart a.nummer:focus {
      text-decoration: underline;
      outline: none;
    }
    .qr-kaart .titel { font-size: 0.95rem; font-weight: 600;
                       margin: 0.2rem 0 0.4rem; min-height: 2.4em; }
    .qr-kaart .qr-code {
      display: flex;
      justify-content: center;
      align-items: center;
    }
    .qr-kaart .qr-code canvas,
    .qr-kaart .qr-code img {
      max-width: 180px;
      height: auto;
    }

    /* Git-tab */
    #git-info { font-size: 0.9rem; line-height: 1.6; }
    #git-info code { background: #f0f0f0; padding: 0.1rem 0.3rem;
                     border-radius: 3px; font-size: 0.85rem; }
    #git-wijzigingen { background: #fafafa; border: 1px solid #ddd;
                       border-radius: 6px; padding: 0.5rem;
                       font-family: ui-monospace, monospace;
                       font-size: 0.8rem; white-space: pre-wrap;
                       max-height: 10rem; overflow-y: auto;
                       margin-top: 0.5rem; }
    #git-bericht { flex: 1; min-width: 260px; padding: 0.4rem 0.6rem;
                   border: 1px solid #ccc; border-radius: 6px; font: inherit; }
    #git-status { font-size: 0.9rem; margin-top: 0.6rem; color: #555; }
    #git-status.fout { color: #b00020; }
    #git-status.ok { color: #107c10; }

    @media print {
      body > *:not(#print-vel) { display: none !important; }
      #print-vel { display: block !important; }
      #print-vel h1 { font-size: 1.2rem; margin: 0 0 0.5rem; }
      #print-vel p { margin: 0 0 1rem; color: #444; font-size: 0.9rem; }
      #print-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.8rem; }
      .qr-kaart a.nummer { color: #0078d4; text-decoration: none; }
    }
    #print-vel { display: none; }
  </style>
</head>
<body>
  <header>
    <h1>Manager — sets, QR & Git</h1>
    <p>Vink sets aan/uit, pas titels aan, orden sets en fotomappen. Klik daarna op <strong>Schrijf alles weg</strong>.</p>
  </header>

  <main>
    <div id="tabs">
      <button type="button" id="tab-sets" class="actief">Sets</button>
      <button type="button" id="tab-qr">QR-codes</button>
      <button type="button" id="tab-git">Git</button>
    </div>

    <!-- Tab: Sets -->
    <section id="pane-sets" class="tab-pane actief">
      <h2>Sets</h2>
      <p style="margin-top:0;color:#555;font-size:0.9rem;">
        Vink een set aan om ze in <code>sets.json</code> op te nemen.
        Verplaats sets met ↑ ↓. Klap een set open om de volgorde van de fotomappen te bepalen.
      </p>
      <div id="sets-container"><p id="melding">Laden…</p></div>

      <div class="rij">
        <button type="button" id="schrijf-knop" disabled>Schrijf alles weg</button>
        <button type="button" id="herlaad-knop" class="secundair">Herlaad uit data/</button>
      </div>
      <p id="status"></p>
    </section>

    <!-- Tab: QR -->
    <section id="pane-qr" class="tab-pane">
      <h2>QR-codes</h2>
      <p style="margin-top:0;color:#555;font-size:0.9rem;">
        De QR-codes bevatten een <strong>http(s)-adres</strong> dat vanaf andere
        toestellen bereikbaar is (bv. je GitHub Pages-URL, of
        <code>http://&lt;jouw-ip&gt;:8000/viewer.html</code> op je lokale netwerk).
        Een <code>file://</code>-pad werkt alleen op deze pc.
      </p>
      <div class="rij">
        <label for="basis-url" style="font-size:0.9rem;">Basis-URL van de viewer:</label>
        <input type="text" id="basis-url">
      </div>
      <div class="rij">
        <label for="qr-set-kiezer" style="font-size:0.9rem;">Set:</label>
        <select id="qr-set-kiezer"></select>
        <button type="button" id="maak-qr-knop" class="secundair">Toon QR-codes</button>
        <button type="button" id="print-qr-knop">Print QR-codes</button>
      </div>
      <div id="qr-grid"></div>
    </section>

    <!-- Tab: Git -->
    <section id="pane-git" class="tab-pane">
      <h2>Git — commit naar GitHub</h2>
      <p style="margin-top:0;color:#555;font-size:0.9rem;">
        Deze knop voert <code>git add -A</code>, <code>git commit</code> en
        <code>git push</code> uit. Alle wijzigingen in de repo worden
        meegenomen (inclusief nieuwe bestanden en verwijderingen).
      </p>
      <div id="git-info">Laden…</div>
      <div class="rij">
        <label for="git-bericht" style="font-size:0.9rem;">Commit-bericht:</label>
        <input type="text" id="git-bericht" value="Update sets via manager">
      </div>
      <div class="rij">
        <button type="button" id="git-commit-knop" disabled>Commit &amp; push naar GitHub</button>
        <button type="button" id="git-herlaad-knop" class="secundair">Ververs status</button>
      </div>
      <p id="git-status"></p>
    </section>
  </main>

  <!-- Alleen zichtbaar bij printen -->
  <div id="print-vel">
    <h1 id="print-titel">QR-codes</h1>
    <p id="print-subtitel"></p>
    <div id="print-grid"></div>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/qrcodejs@1.0.0/qrcode.min.js"></script>
  <script>
  // ---------- State ----------
  let sets = [];
  let sleepContext = null;

  const setsContainer = document.getElementById('sets-container');
  const statusEl      = document.getElementById('status');
  const schrijfKnop   = document.getElementById('schrijf-knop');
  const herlaadKnop   = document.getElementById('herlaad-knop');
  const basisUrlInput = document.getElementById('basis-url');
  const qrSetKiezer   = document.getElementById('qr-set-kiezer');
  const maakQrKnop    = document.getElementById('maak-qr-knop');
  const printQrKnop   = document.getElementById('print-qr-knop');
  const qrGrid        = document.getElementById('qr-grid');
  const printTitel    = document.getElementById('print-titel');
  const printSubtitel = document.getElementById('print-subtitel');
  const printGrid     = document.getElementById('print-grid');
  const gitInfo       = document.getElementById('git-info');
  const gitBericht    = document.getElementById('git-bericht');
  const gitCommitKnop = document.getElementById('git-commit-knop');
  const gitHerlaadKnop = document.getElementById('git-herlaad-knop');
  const gitStatus     = document.getElementById('git-status');

  basisUrlInput.value = new URL('viewer.html', location.href).href;

  function zetStatus(tekst, isFout = false) {
    statusEl.textContent = tekst || '';
    statusEl.classList.toggle('fout', !!isFout);
  }

  function zetGitStatus(tekst, soort = '') {
    gitStatus.textContent = tekst || '';
    gitStatus.className = soort;
  }

  // ---------- Tabs ----------
  function toonTab(naam) {
    document.querySelectorAll('#tabs button').forEach((b) => b.classList.remove('actief'));
    document.querySelectorAll('.tab-pane').forEach((p) => p.classList.remove('actief'));
    document.getElementById('tab-' + naam).classList.add('actief');
    document.getElementById('pane-' + naam).classList.add('actief');
  }
  document.getElementById('tab-sets').addEventListener('click', () => toonTab('sets'));
  document.getElementById('tab-qr').addEventListener('click', () => toonTab('qr'));
  document.getElementById('tab-git').addEventListener('click', () => {
    toonTab('git');
    laadGitStatus();
  });

  // ---------- Laden ----------
  async function laadSets() {
    zetStatus('Laden…');
    try {
      const r = await fetch('/api/sets');
      const data = await r.json();
      sets = data.map((s) => ({
        ...s,
        fotos: s.fotos.map((f) => ({ ...f, ingeschakeld: true })),
      }));
      toonSets();
      vulQrSetKiezer();
      schrijfKnop.disabled = sets.length === 0;
      zetStatus(sets.length + ' set(s) geladen.');
    } catch (err) {
      zetStatus('Kon sets niet laden: ' + err.message, true);
    }
  }

  // ---------- Sets renderen ----------
  function toonSets() {
    setsContainer.innerHTML = '';
    if (sets.length === 0) {
      setsContainer.innerHTML = '<p id="melding">Geen sets gevonden in data/.</p>';
      return;
    }

    sets.forEach((set, setIdx) => {
      const blok = document.createElement('details');
      blok.className = 'set-blok';

      const openSleutel = 'manager-open-' + set.id;
      if (sessionStorage.getItem(openSleutel) === '1') blok.open = true;
      blok.addEventListener('toggle', () => {
        sessionStorage.setItem(openSleutel, blok.open ? '1' : '0');
      });

      const summary = document.createElement('summary');
      const kop = document.createElement('div');
      kop.className = 'set-kop';

      const setCb = document.createElement('input');
      setCb.type = 'checkbox';
      setCb.checked = set.ingeschakeld;
      setCb.title = 'Set opnemen in sets.json';
      setCb.addEventListener('click', (e) => e.stopPropagation());
      setCb.addEventListener('change', () => {
        set.ingeschakeld = setCb.checked;
        vulQrSetKiezer();
      });

      const titelInput = document.createElement('input');
      titelInput.type = 'text';
      titelInput.value = set.titel;
      titelInput.title = 'mapnaam: ' + set.id;
      titelInput.addEventListener('click', (e) => e.stopPropagation());
      titelInput.addEventListener('input', () => {
        set.titel = titelInput.value;
        vulQrSetKiezer();
      });

      const aantal = document.createElement('span');
      aantal.className = 'aantal';
      aantal.textContent = set.fotos.filter((f) => f.ingeschakeld).length + '/' +
                           set.fotos.length + " foto's";

      kop.appendChild(setCb);
      kop.appendChild(titelInput);
      kop.appendChild(aantal);

      const pijlen = document.createElement('div');
      pijlen.className = 'set-pijlen';

      const setOmhoog = document.createElement('button');
      setOmhoog.type = 'button';
      setOmhoog.textContent = '↑';
      setOmhoog.title = 'Set omhoog';
      setOmhoog.disabled = setIdx === 0;
      setOmhoog.addEventListener('click', (e) => {
        e.preventDefault(); e.stopPropagation();
        verplaatsSet(setIdx, setIdx - 1);
      });

      const setOmlaag = document.createElement('button');
      setOmlaag.type = 'button';
      setOmlaag.textContent = '↓';
      setOmlaag.title = 'Set omlaag';
      setOmlaag.disabled = setIdx === sets.length - 1;
      setOmlaag.addEventListener('click', (e) => {
        e.preventDefault(); e.stopPropagation();
        verplaatsSet(setIdx, setIdx + 1);
      });

      pijlen.appendChild(setOmhoog);
      pijlen.appendChild(setOmlaag);

      summary.appendChild(kop);
      summary.appendChild(pijlen);
      blok.appendChild(summary);

      const inhoud = document.createElement('div');
      inhoud.className = 'set-inhoud';

      const lijst = document.createElement('ul');
      lijst.className = 'set-lijst';

      set.fotos.forEach((item, i) => {
        const li = document.createElement('li');
        li.draggable = true;
        if (!item.ingeschakeld) li.classList.add('uitgesloten');

        const handvat = document.createElement('span');
        handvat.className = 'handvat';
        handvat.textContent = '⋮⋮';

        const nr = document.createElement('span');
        nr.className = 'nr';
        nr.textContent = (i + 1) + '.';

        const naam = document.createElement('span');
        naam.className = 'naam';
        naam.textContent = item.map;

        const titelSpan = document.createElement('span');
        titelSpan.className = 'titel';
        titelSpan.textContent = item.titel || '';

        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.checked = item.ingeschakeld;
        cb.addEventListener('change', () => {
          item.ingeschakeld = cb.checked;
          li.classList.toggle('uitgesloten', !cb.checked);
          aantal.textContent = set.fotos.filter((f) => f.ingeschakeld).length + '/' +
                               set.fotos.length + " foto's";
        });

        const knoppen = document.createElement('span');
        knoppen.className = 'knoppen';

        const omhoog = document.createElement('button');
        omhoog.type = 'button';
        omhoog.textContent = '↑';
        omhoog.disabled = i === 0;
        omhoog.addEventListener('click', () => verplaatsFoto(setIdx, i, i - 1));

        const omlaag = document.createElement('button');
        omlaag.type = 'button';
        omlaag.textContent = '↓';
        omlaag.disabled = i === set.fotos.length - 1;
        omlaag.addEventListener('click', () => verplaatsFoto(setIdx, i, i + 1));

        knoppen.appendChild(omhoog);
        knoppen.appendChild(omlaag);

        li.appendChild(handvat);
        li.appendChild(nr);
        li.appendChild(naam);
        li.appendChild(titelSpan);
        li.appendChild(cb);
        li.appendChild(knoppen);

        li.addEventListener('dragstart', (e) => {
          sleepContext = { setId: set.id, index: i };
          li.classList.add('dragging');
          e.dataTransfer.effectAllowed = 'move';
          e.dataTransfer.setData('text/plain', String(i));
        });
        li.addEventListener('dragend', () => {
          li.classList.remove('dragging');
          sleepContext = null;
          lijst.querySelectorAll('li').forEach((el) => el.classList.remove('drop-target'));
        });
        li.addEventListener('dragover', (e) => {
          e.preventDefault();
          if (!sleepContext || sleepContext.setId !== set.id || sleepContext.index === i) return;
          li.classList.add('drop-target');
        });
        li.addEventListener('dragleave', () => li.classList.remove('drop-target'));
        li.addEventListener('drop', (e) => {
          e.preventDefault();
          li.classList.remove('drop-target');
          if (!sleepContext || sleepContext.setId !== set.id || sleepContext.index === i) return;
          verplaatsFoto(setIdx, sleepContext.index, i);
        });

        lijst.appendChild(li);
      });

      inhoud.appendChild(lijst);

      const rij = document.createElement('div');
      rij.className = 'rij';

      const aan = document.createElement('button');
      aan.type = 'button'; aan.className = 'secundair'; aan.textContent = 'Alles aan';
      aan.addEventListener('click', () => {
        set.fotos.forEach((f) => (f.ingeschakeld = true));
        toonSets();
      });

      const uit = document.createElement('button');
      uit.type = 'button'; uit.className = 'secundair'; uit.textContent = 'Alles uit';
      uit.addEventListener('click', () => {
        set.fotos.forEach((f) => (f.ingeschakeld = false));
        toonSets();
      });

      const sorteer = document.createElement('button');
      sorteer.type = 'button'; sorteer.className = 'secundair'; sorteer.textContent = 'Sorteer op naam';
      sorteer.addEventListener('click', () => {
        set.fotos.sort((a, b) => a.map.localeCompare(b.map, 'nl'));
        toonSets();
      });

      rij.appendChild(aan); rij.appendChild(uit); rij.appendChild(sorteer);
      inhoud.appendChild(rij);

      blok.appendChild(inhoud);
      setsContainer.appendChild(blok);
    });
  }

  function verplaatsSet(van, naar) {
    if (naar < 0 || naar >= sets.length) return;
    const [item] = sets.splice(van, 1);
    sets.splice(naar, 0, item);
    toonSets();
  }

  function verplaatsFoto(setIdx, van, naar) {
    const set = sets[setIdx];
    if (naar < 0 || naar >= set.fotos.length) return;
    const [item] = set.fotos.splice(van, 1);
    set.fotos.splice(naar, 0, item);
    toonSets();
  }

  // ---------- Schrijven ----------
  schrijfKnop.addEventListener('click', async () => {
    zetStatus('Bezig met schrijven…');
    schrijfKnop.disabled = true;
    try {
      const r = await fetch('/api/sets', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sets }),
      });
      const data = await r.json();
      if (!data.ok) throw new Error(data.fout || 'onbekende fout');
      zetStatus(
        'sets.json + ' + data.index + ' index.json weggeschreven (' +
        data.sets + ' sets actief).'
      );
      laadGitStatus();
    } catch (err) {
      zetStatus('Schrijven mislukt: ' + err.message, true);
    } finally {
      schrijfKnop.disabled = false;
    }
  });

  herlaadKnop.addEventListener('click', laadSets);

  // ---------- QR ----------
  function vulQrSetKiezer() {
    const huidig = qrSetKiezer.value;
    qrSetKiezer.innerHTML = '';
    sets.filter((s) => s.ingeschakeld).forEach((s) => {
      const opt = document.createElement('option');
      opt.value = s.id;
      opt.textContent = s.titel + ' (' + s.id + ')';
      qrSetKiezer.appendChild(opt);
    });
    if (huidig && [...qrSetKiezer.options].some((o) => o.value === huidig)) {
      qrSetKiezer.value = huidig;
    }
  }

  function maakQrKaart(setId, item, nummer) {
    const url = new URL(basisUrlInput.value);
    url.searchParams.set('set', setId);
    url.searchParams.set('foto', String(nummer));

    const kaart = document.createElement('div');
    kaart.className = 'qr-kaart';

    const nr = document.createElement('a');
    nr.className = 'nummer';
    nr.href = url.href;
    nr.textContent = 'Foto ' + nummer;
    nr.target = '_blank';
    nr.rel = 'noopener';

    const titel = document.createElement('div');
    titel.className = 'titel';
    titel.textContent = item.titel || item.map;

    const qrDiv = document.createElement('div');
    qrDiv.className = 'qr-code';
    new QRCode(qrDiv, {
      text: url.href, width: 180, height: 180,
      correctLevel: QRCode.CorrectLevel.M,
    });

    kaart.appendChild(nr);
    kaart.appendChild(titel);
    kaart.appendChild(qrDiv);
    return kaart;
  }

  function bouwQrKaarten(setId) {
    const set = sets.find((s) => s.id === setId);
    if (!set) return null;
    const actieve = set.fotos.filter((f) => f.ingeschakeld);
    const kaarten = [];
    actieve.forEach((item, i) => {
      kaarten.push(maakQrKaart(setId, item, i + 1));
    });
    return { set, kaarten };
  }

  function toonQr() {
    const setId = qrSetKiezer.value;
    if (!setId) { qrGrid.innerHTML = ''; return; }
    const resultaat = bouwQrKaarten(setId);
    if (!resultaat) { qrGrid.innerHTML = ''; return; }
    qrGrid.innerHTML = '';
    resultaat.kaarten.forEach((k) => qrGrid.appendChild(k));
  }

  maakQrKnop.addEventListener('click', toonQr);

  printQrKnop.addEventListener('click', () => {
    const setId = qrSetKiezer.value;
    if (!setId) return;
    const set = sets.find((s) => s.id === setId);
    if (!set) return;
    const actieve = set.fotos.filter((f) => f.ingeschakeld);
    if (actieve.length === 0) return;

    printTitel.textContent = 'QR-codes — ' + set.titel;
    printSubtitel.textContent = actieve.length + ' item(s) — ' + new Date().toLocaleString('nl-BE');
    printGrid.innerHTML = '';
    actieve.forEach((item, i) => {
      printGrid.appendChild(maakQrKaart(setId, item, i + 1));
    });

    setTimeout(() => window.print(), 200);
  });

  // ---------- Git ----------
  async function laadGitStatus() {
    gitInfo.textContent = 'Laden…';
    gitCommitKnop.disabled = true;
    zetGitStatus('');
    try {
      const r = await fetch('/api/git/status');
      const info = await r.json();

      if (!info.is_repo) {
        gitInfo.innerHTML =
          'Deze map is <strong>geen Git-repository</strong>. ' +
          'Commit-knop is uitgeschakeld.';
        return;
      }

      const regels = [];
      regels.push('<div><strong>Repository:</strong> ja</div>');
      if (info.remote) {
        regels.push('<div><strong>Remote:</strong> <code>' + escapeHtml(info.remote) + '</code></div>');
      } else {
        regels.push('<div><strong>Remote:</strong> <em>geen origin ingesteld</em></div>');
      }
      if (info.branch) {
        regels.push('<div><strong>Branch:</strong> <code>' + escapeHtml(info.branch) + '</code></div>');
      }

      if (info.gewijzigd.length === 0) {
        regels.push('<div style="margin-top:0.5rem;"><strong>Wijzigingen:</strong> geen — alles is gecommit.</div>');
      } else {
        regels.push('<div style="margin-top:0.5rem;"><strong>Wijzigingen (' +
          info.gewijzigd.length + '):</strong></div>');
        regels.push('<div id="git-wijzigingen">' +
          escapeHtml(info.gewijzigd.join('\\n')) + '</div>');
      }

      gitInfo.innerHTML = regels.join('');

      if (!info.remote) {
        zetGitStatus('Geen remote ingesteld. Voeg er één toe met: git remote add origin <url>', 'fout');
      } else if (info.gewijzigd.length === 0) {
        zetGitStatus('Geen wijzigingen om te committen.', '');
      } else {
        gitCommitKnop.disabled = false;
        zetGitStatus('Klaar om te committen.', '');
      }
    } catch (err) {
      gitInfo.textContent = 'Kon git-status niet laden: ' + err.message;
    }
  }

  gitHerlaadKnop.addEventListener('click', laadGitStatus);

  gitCommitKnop.addEventListener('click', async () => {
    gitCommitKnop.disabled = true;
    zetGitStatus('Bezig met committen en pushen…', '');
    try {
      const r = await fetch('/api/git/commit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bericht: gitBericht.value }),
      });
      const data = await r.json();
      if (!data.ok) {
        let msg = data.fout || 'onbekende fout';
        if (data.hint) msg += ' — ' + data.hint;
        zetGitStatus(msg, 'fout');
        return;
      }
      zetGitStatus('Gecommit en gepusht: "' + data.bericht + '". ' +
        'GitHub Pages werkt over 1-2 min bij.', 'ok');
      laadGitStatus();
    } catch (err) {
      zetGitStatus('Fout: ' + err.message, 'fout');
    } finally {
      gitCommitKnop.disabled = false;
    }
  });

  function escapeHtml(s) {
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  }

  // ---------- Start ----------
  laadSets();
  laadGitStatus();
  </script>
</body>
</html>
"""


# ---------- Main ----------
def open_browser_na_vertraging(url, seconden=1.0):
    def _open():
        time.sleep(seconden)
        try:
            webbrowser.open(url)
        except Exception as e:
            print(f"Kon browser niet openen: {e}")
    threading.Thread(target=_open, daemon=True).start()


def main():
    if not DATA_DIR.exists():
        print(f"Let op: {DATA_DIR} bestaat niet. Maak de map aan of pas DATA_DIR aan.")
    else:
        print(f"Data-map: {DATA_DIR}")

    poort = kies_vrije_poort(START_POORT)
    url = f"http://localhost:{poort}/"

    print()
    print("=" * 60)
    print("  Manager — sets, QR & Git")
    print("=" * 60)
    print(f"  Open: {url}")
    print("  Stop: Ctrl+C in dit venster")
    print("=" * 60)
    print()

    open_browser_na_vertraging(url, seconden=1.0)

    try:
        app.run(host="127.0.0.1", port=poort, debug=False)
    except KeyboardInterrupt:
        print("\nServer gestopt.")


if __name__ == "__main__":
    main()