// setup.js — centrale configuratie
// Pas deze waarden aan naar wens. Laad dit bestand vóór viewer.js.

const SETUP = {
  // ---------- 1. Algemene site-instellingen ----------
  paginaTitel: "DvM's Interactieve gids",   // <h1> in de header
  tabTitel: "Interactieve foto's",          // tekst in de browser-tab
  taal: "nl",                               // <html lang="...">
  ttsTaal: "nl-BE",                         // taal/accent van de voorleesstem
  faviconPad: "",                           // bv. "favicon.ico" (leeg = geen)

  // ---------- 2. Data & paden ----------
  dataMap: "data",                // basismap met index.json + fotomappen
  indexBestand: "index.json",     // overkoepelend indexbestand
  dataBestandPerMap: "data.json", // databestand per foto-map

  // ---------- 3. Startscherm ----------
  toonStartScherm: true,             		// toon bij start een overzichtslijst
  startSchermTitel: "Kies een startpunt" 	// kop boven de lijst (leeg = geen kop)
};