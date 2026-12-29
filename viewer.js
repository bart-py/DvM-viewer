// ---------- Pas statische pagina-elementen toe vanuit SETUP ----------
(function pasSetupToe() {
  if (SETUP.taal) document.documentElement.lang = SETUP.taal;
  if (SETUP.tabTitel) document.title = SETUP.tabTitel;
  if (SETUP.paginaTitel) {
    document.getElementById('pagina-titel').textContent = SETUP.paginaTitel;
  }
  if (SETUP.faviconPad) {
    let link = document.querySelector("link[rel~='icon']");
    if (!link) {
      link = document.createElement('link');
      link.rel = 'icon';
      document.head.appendChild(link);
    }
    link.href = SETUP.faviconPad;
  }
})();

// ---------- Globale state ----------
let alleFotos = [];
let huidigeIndex = 0;
let toonOverzicht = false;

let alleSets = [];        // [{ id, titel }]
let actieveSet = null;    // { id, titel }

const bgAudio = new Audio();
bgAudio.loop = true;
bgAudio.preload = 'auto';

let huidigeBgPad = null;
let isTTSActief = false;
let isTTSPauze = false;
let huidigeTTSHtml = '';
let gebruikTTS = false;
let isGedempt = false;
let bgGestart = [];

// ---------- Element-referenties ----------
const playPauseKnop = document.getElementById('play-pause-knop');
const muteKnop = document.getElementById('mute-knop');
const fotoNummerInput = document.getElementById('foto-nummer');
const fotoTotaal = document.getElementById('foto-totaal');
const vorigeKnop = document.getElementById('vorige-knop');
const volgendeKnop = document.getElementById('volgende-knop');

const startScherm = document.getElementById('start-scherm');
const startLijst = document.getElementById('start-lijst');
const startSchermTitel = document.getElementById('start-scherm-titel');
const overzichtKnop = document.getElementById('overzicht-knop');
const fotoContainer = document.getElementById('foto-container');
const tekstBlok = document.getElementById('tekst-blok');

// ---------- Hulp: pad opbouwen ----------
function fotoPad(map, relatief) {
  if (!relatief) return null;
  if (/^(https?:)?\/\//.test(relatief) || relatief.startsWith('/')) return relatief;
  return SETUP.dataMap + '/' + actieveSet.id + '/' + map + '/' + relatief;
}

// ---------- Hulp: HTML strippen ----------
function stripHtml(html) {
  const div = document.createElement('div');
  div.innerHTML = html;
  return (div.textContent || div.innerText || '').replace(/\s+/g, ' ').trim();
}

// ---------- Hulp: URL-parameters ----------
function leesParams() {
  const p = new URLSearchParams(location.search);
  return {
    set: p.get('set'),
    foto: p.get('foto')
  };
}

function leesFotoParam() {
  const params = new URLSearchParams(location.search);
  const n = parseInt(params.get('foto'), 10);
  if (Number.isInteger(n) && n >= 1 && n <= alleFotos.length) return n - 1;
  return null;
}

// ---------- sets.json laden ----------
async function laadSets() {
  try {
    const r = await fetch(SETUP.dataMap + '/' + SETUP.setsBestand);
    if (!r.ok) throw new Error('geen sets.json');
    const data = await r.json();
    alleSets = (data.sets || []).filter((s) => s && s.id);
  } catch (err) {
    console.warn('sets.json niet geladen:', err);
    alleSets = [];
  }
}

// ---------- Set kiezen ----------
async function kiesSet(setId) {
  // Bepaal welke set
  let gekozen = null;
  if (setId) {
    gekozen = alleSets.find((s) => s.id === setId);
  }
  if (!gekozen && SETUP.standaardSet) {
    gekozen = alleSets.find((s) => s.id === SETUP.standaardSet);
  }
  if (!gekozen && alleSets.length) {
    gekozen = alleSets[0];
  }

  if (!gekozen) {
    // Fallback: geen sets.json → oude modus
    actieveSet = { id: '', titel: '' };
    return;
  }

  actieveSet = { id: gekozen.id, titel: gekozen.titel || gekozen.id };
}

// ---------- Data laden ----------
async function laadData() {
  await laadSets();

  const params = leesParams();
  await kiesSet(params.set);

  // Indexpad bepalen
  let indexPad;
  if (actieveSet.id) {
    indexPad = SETUP.dataMap + '/' + actieveSet.id + '/' + SETUP.indexBestand;
  } else {
    indexPad = SETUP.dataMap + '/' + SETUP.indexBestand;
  }

  const response = await fetch(indexPad);
  const index = await response.json();
  const mappen = index.fotos || [];

  if (mappen.length === 0) {
    document.getElementById('algemene-tekst').textContent =
      'Geen foto\'s gevonden in ' + indexPad + '.';
    fotoContainer.classList.remove('verborgen');
    tekstBlok.classList.remove('verborgen');
    return;
  }

  const resultaten = await Promise.all(
    mappen.map(async (map) => {
      const pad = SETUP.dataMap + '/' +
        (actieveSet.id ? actieveSet.id + '/' : '') +
        map + '/' + SETUP.dataBestandPerMap;
      try {
        const r = await fetch(pad);
        const data = await r.json();
        return { map, data };
      } catch (err) {
        console.warn('Kon ' + pad + ' niet laden:', err);
        return null;
      }
    })
  );

  alleFotos = resultaten.filter(Boolean);

  if (alleFotos.length === 0) {
    document.getElementById('algemene-tekst').textContent =
      'Geen geldige foto-mappen gevonden.';
    fotoContainer.classList.remove('verborgen');
    tekstBlok.classList.remove('verborgen');
    return;
  }

  bgGestart = alleFotos.map(() => false);
  fotoNummerInput.max = alleFotos.length;

  bouwStartLijst();

  // QR-link: ?foto=N krijgt voorrang op het startscherm
  const startIndex = leesFotoParam();
  if (startIndex !== null) {
    toonFoto(startIndex);
  } else if (SETUP.toonStartScherm) {
    toonStartScherm();
  } else {
    toonFoto(0);
  }
}

// ---------- Startscherm / overzicht ----------
function bouwStartLijst() {
  startLijst.innerHTML = '';

  // Kop: set-titel indien aanwezig
  if (SETUP.startSchermTitel) {
    startSchermTitel.textContent = SETUP.startSchermTitel +
      (actieveSet && actieveSet.titel ? ' — ' + actieveSet.titel : '');
    startSchermTitel.style.display = '';
  } else {
    startSchermTitel.style.display = 'none';
  }

  alleFotos.forEach(({ data }, i) => {
    const li = document.createElement('li');
    const knop = document.createElement('button');
    knop.type = 'button';

    const nummer = document.createElement('span');
    nummer.className = 'nummer';
    nummer.textContent = (i + 1) + '.';
    knop.appendChild(nummer);

    const titel = document.createElement('span');
    titel.className = 'titel';
    titel.textContent = stripHtml(data.titel) || ('Foto ' + (i + 1));
    knop.appendChild(titel);

    knop.addEventListener('click', () => toonFoto(i));

    li.appendChild(knop);
    startLijst.appendChild(li);
  });
}

function toonStartScherm() {
  toonOverzicht = true;

  stopTTS();
  sluitDetailZonderHerstart();

  bgAudio.pause();
  huidigeBgPad = null;

  startScherm.classList.remove('verborgen');
  fotoContainer.classList.add('verborgen');
  tekstBlok.classList.add('verborgen');

  overzichtKnop.classList.add('verborgen');

  document.title = (actieveSet && actieveSet.titel)
    ? actieveSet.titel + ' — ' + SETUP.tabTitel
    : SETUP.tabTitel;

  werkNavigatieBij();
  updateKnoppen();
}

function toonFotoScherm() {
  toonOverzicht = false;

  startScherm.classList.add('verborgen');
  fotoContainer.classList.remove('verborgen');
  tekstBlok.classList.remove('verborgen');

  overzichtKnop.classList.remove('verborgen');
}

// ---------- Foto tonen ----------
function toonFoto(index) {
  if (index < 0 || index >= alleFotos.length) return;

  toonFotoScherm();

  stopTTS();
  sluitDetailZonderHerstart();

  huidigeIndex = index;
  const { map, data } = alleFotos[index];

  document.title = data.titel
    ? stripHtml(data.titel) + ' — ' + SETUP.tabTitel
    : SETUP.tabTitel;

  document.getElementById('hoofdafbeelding').src = fotoPad(map, data.hoofdafbeelding);
  document.getElementById('algemene-tekst').innerHTML = data.tekst;
  fotoNummerInput.value = index + 1;

  toonHotspots(map, data.hotspots || []);
  startAchtergrond(fotoPad(map, data.audio));

  huidigeTTSHtml = data.tekst;

  werkNavigatieBij();
  updateKnoppen();
}

function werkNavigatieBij() {
  fotoTotaal.textContent = '/ ' + alleFotos.length;
}

function toonHotspots(map, hotspots) {
  const laag = document.getElementById('hotspot-laag');
  laag.innerHTML = '';
  hotspots.forEach((spot, i) => {
    const knop = document.createElement('button');
    knop.className = 'hotspot';
    knop.type = 'button';
    knop.textContent = i + 1;
    knop.setAttribute('aria-label', stripHtml(spot.titel));
    knop.style.left = (spot.x * 100) + '%';
    knop.style.top = (spot.y * 100) + '%';
    knop.addEventListener('click', () => openDetail(map, spot));
    laag.appendChild(knop);
  });
}

// ---------- Achtergrondmuziek ----------
async function startAchtergrond(pad) {
  if (pad && pad === huidigeBgPad && !bgAudio.paused) return;

  if (!pad) {
    bgAudio.pause();
    huidigeBgPad = null;
    return;
  }

  if (pad !== huidigeBgPad) {
    bgAudio.src = pad;
    bgAudio.loop = true;
    bgAudio.volume = isGedempt ? 0 : 1;
    huidigeBgPad = pad;
  }

  try {
    await bgAudio.play();
  } catch (err) {
    const hervat = () => {
      document.removeEventListener('click', hervat);
      document.removeEventListener('touchstart', hervat);
      if (huidigeBgPad === pad) bgAudio.play().catch(() => {});
    };
    document.addEventListener('click', hervat, { once: true });
    document.addEventListener('touchstart', hervat, { once: true });
  }
}

// ---------- Detail ----------
function openDetail(map, spot) {
  document.getElementById('detail-afbeelding').src = fotoPad(map, spot.afbeelding);
  document.getElementById('detail-afbeelding').alt = stripHtml(spot.titel);
  document.getElementById('detail-titel').innerHTML = spot.titel;
  document.getElementById('detail-uitleg').innerHTML = spot.uitleg;
  document.getElementById('detail-modal').classList.remove('verborgen');

  if (spot.audio) {
    startAchtergrond(fotoPad(map, spot.audio));
  }

  huidigeTTSHtml = spot.uitleg;
  stopTTS();
  updateKnoppen();
}

function sluitDetail() {
  document.getElementById('detail-modal').classList.add('verborgen');
  const { map, data } = alleFotos[huidigeIndex];
  huidigeTTSHtml = data.tekst;
  stopTTS();
  if (data.audio) startAchtergrond(fotoPad(map, data.audio));
  updateKnoppen();
}

function sluitDetailZonderHerstart() {
  document.getElementById('detail-modal').classList.add('verborgen');
}

// ---------- TTS ----------
function toggleTTS() {
  if (!huidigeTTSHtml) return;
  const platteTekst = stripHtml(huidigeTTSHtml);

  if (isTTSActief && !isTTSPauze) {
    if ('speechSynthesis' in window && speechSynthesis.speaking) speechSynthesis.pause();
    isTTSPauze = true;
    updateKnoppen();
    return;
  }

  if (isTTSActief && isTTSPauze) {
    if ('speechSynthesis' in window && speechSynthesis.paused) speechSynthesis.resume();
    else startTTS(platteTekst);
    isTTSPauze = false;
    updateKnoppen();
    return;
  }

  startTTS(platteTekst);
}

function startTTS(tekst) {
  if (!('speechSynthesis' in window)) return;

  gebruikTTS = true;
  isTTSActief = true;
  isTTSPauze = false;

  const uiting = new SpeechSynthesisUtterance(tekst);
  uiting.lang = SETUP.ttsTaal || 'nl-BE';

  uiting.onend = () => {
    isTTSActief = false;
    isTTSPauze = false;
    updateKnoppen();
  };
  uiting.onerror = () => {
    isTTSActief = false;
    isTTSPauze = false;
    updateKnoppen();
  };

  speechSynthesis.cancel();
  speechSynthesis.speak(uiting);
  updateKnoppen();
}

function stopTTS() {
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  isTTSActief = false;
  isTTSPauze = false;
}

// ---------- Mute ----------
function toggleMute() {
  isGedempt = !isGedempt;
  bgAudio.volume = isGedempt ? 0 : 1;
  updateKnoppen();
}

// ---------- Knoppen ----------
function updateKnoppen() {
  if (isTTSActief && !isTTSPauze) {
    playPauseKnop.textContent = '⏸';
    playPauseKnop.setAttribute('aria-label', 'Pauzeer voorlezen');
  } else {
    playPauseKnop.textContent = '▶';
    playPauseKnop.setAttribute('aria-label', isTTSPauze ? 'Hervat voorlezen' : 'Start voorlezen');
  }

  muteKnop.textContent = isGedempt ? '🔇' : '🔊';
  muteKnop.setAttribute('aria-label', isGedempt ? 'Muziek aan' : 'Muziek dempen');

  const uit = toonOverzicht;
  playPauseKnop.disabled = uit;
  muteKnop.disabled = uit;
  vorigeKnop.disabled = uit || huidigeIndex === 0;
  volgendeKnop.disabled = uit || huidigeIndex === alleFotos.length - 1;
  fotoNummerInput.disabled = uit;
}

// ---------- Navigatie ----------
function gaNaar(index) {
  if (toonOverzicht) return;
  if (index < 0 || index >= alleFotos.length || index === huidigeIndex) return;
  toonFoto(index);
}

vorigeKnop.addEventListener('click', () => gaNaar(huidigeIndex - 1));
volgendeKnop.addEventListener('click', () => gaNaar(huidigeIndex + 1));

fotoNummerInput.addEventListener('change', () => {
  const n = parseInt(fotoNummerInput.value, 10);
  if (isNaN(n) || n < 1 || n > alleFotos.length) {
    fotoNummerInput.value = huidigeIndex + 1;
    return;
  }
  if (n - 1 !== huidigeIndex) gaNaar(n - 1);
});

fotoNummerInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') { e.preventDefault(); fotoNummerInput.blur(); }
});

document.addEventListener('keydown', (e) => {
  if (e.target === fotoNummerInput) return;
  if (toonOverzicht) return;
  if (e.key === 'ArrowLeft') gaNaar(huidigeIndex - 1);
  if (e.key === 'ArrowRight') gaNaar(huidigeIndex + 1);
});

document.getElementById('sluit-knop').addEventListener('click', sluitDetail);
document.getElementById('detail-modal').addEventListener('click', (e) => {
  if (e.target.id === 'detail-modal') sluitDetail();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') sluitDetail();
});

playPauseKnop.addEventListener('click', toggleTTS);
muteKnop.addEventListener('click', toggleMute);

overzichtKnop.addEventListener('click', () => {
  if (!toonOverzicht) toonStartScherm();
});

bgAudio.addEventListener('error', () => bgAudio.pause());

// ---------- Start ----------
laadData().catch(err => {
  console.error(err);
  const pad = actieveSet && actieveSet.id
    ? SETUP.dataMap + '/' + actieveSet.id + '/' + SETUP.indexBestand
    : SETUP.dataMap + '/' + SETUP.indexBestand;
  document.getElementById('algemene-tekst').textContent =
    'Kon ' + pad + ' niet laden. Open de pagina via een lokale server.';
  fotoContainer.classList.remove('verborgen');
  tekstBlok.classList.remove('verborgen');
});