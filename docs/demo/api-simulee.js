/* Démo sans serveur : remplace fetch() et la géolocalisation du navigateur.
 *
 * Les pages employé et admin sont les vraies pages de static/. Seule l'API est
 * simulée ici, avec les mêmes règles que app/services.py. Tout reste dans le
 * navigateur du visiteur : aucun envoi, et sa vraie position n'est jamais lue.
 */
(() => {
  "use strict";

  const CLE = "pointage-demo";
  const FUSEAU = "Europe/Paris";
  const SEUIL_ALERTE_MIN = 720;
  const FENETRE_ECHECS_MS = 900 * 1000;
  const MAX_ECHECS = 5;
  const SITES = {
    "Site Hôtel de Ville": { lat: 48.856614, lon: 2.352222, rayon: 100 },
    "Site Concorde": { lat: 48.865633, lon: 2.321236, rayon: 100 },
    "Site Bastille": { lat: 48.853082, lon: 2.369002, rayon: 150 }
  };
  const EMPLOYES = {
    "Alice": ["Site Hôtel de Ville", "Site Concorde"],
    "Bruno": ["Site Concorde"],
    "Chloé": ["Site Bastille"]
  };

  // --- Heures : stockage en UTC, affichage à l'heure de Paris -------------
  const format = new Intl.DateTimeFormat("sv-SE", {
    timeZone: FUSEAU, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit"
  });
  const enLocal = (iso) => format.format(new Date(iso)).replace(" ", "T");
  function depuisParis(locale) {
    const vise = Date.parse(locale.slice(0, 16) + ":00Z");
    let t = vise;
    for (let i = 0; i < 2; i++) t += vise - Date.parse(enLocal(new Date(t).toISOString()) + "Z");
    return new Date(t);
  }

  // --- État partagé entre les deux pages ----------------------------------
  function etatInitial() {
    const pointages = [];
    const ajouter = (employe, site, type, date, statut = "dans_zone", distance = 20) =>
      pointages.push({ employe, site, type, heure: date.toISOString(), statut_position: statut, distance_m: distance });
    const jour = (recul, hhmm) => {
      const d = enLocal(new Date(Date.now() - recul * 86400000).toISOString()).slice(0, 10);
      return depuisParis(d + "T" + hhmm);
    };
    for (let r = 12; r >= 1; r--) {
      if ([0, 6].includes(jour(r, "12:00").getUTCDay())) continue;
      ajouter("Alice", "Site Hôtel de Ville", "arrivee", jour(r, "08:0" + (r % 6)));
      ajouter("Alice", "Site Hôtel de Ville", "depart", jour(r, "11:3" + (r % 5)));
      ajouter("Chloé", "Site Bastille", "arrivee", jour(r, "06:0" + (r % 4)));
      ajouter("Chloé", "Site Bastille", "depart", jour(r, "09:2" + (r % 7)));
    }
    ajouter("Bruno", "Site Concorde", "arrivee", jour(5, "08:00"));
    ajouter("Bruno", "Site Concorde", "depart", jour(5, "22:20"));
    ajouter("Bruno", "Site Concorde", "arrivee", jour(2, "08:05"), "hors_zone", 520);
    ajouter("Bruno", "Site Concorde", "depart", jour(2, "11:59"));
    ajouter("Chloé", "Site Bastille", "arrivee", new Date(Date.now() - 72 * 60000));
    pointages.sort((a, b) => a.heure.localeCompare(b.heure));
    return {
      position: "sur_site",
      comptes: {
        "Alice": { mdp: "demo-alice", role: "employe" },
        "Bruno": { mdp: "demo-bruno", role: "employe" },
        "Chloé": { mdp: "demo-chloe", role: "employe" },
        "Admin": { mdp: "demo-admin", role: "admin" }
      },
      sessions: {},
      echecs: [],
      pointages
    };
  }

  let secours = null; // si le navigateur refuse localStorage
  function lire() {
    try {
      const brut = localStorage.getItem(CLE);
      if (brut) return JSON.parse(brut);
    } catch { /* stockage indisponible */ }
    if (secours) return secours;
    return ecrire(etatInitial());
  }
  function ecrire(etat) {
    secours = etat;
    try { localStorage.setItem(CLE, JSON.stringify(etat)); } catch { /* idem */ }
    return etat;
  }

  // --- Règles métier ------------------------------------------------------
  class Erreur extends Error {
    constructor(code, detail) { super(detail); this.code = code; }
  }

  function distance(a, b) {
    const rad = (d) => d * Math.PI / 180;
    const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2
      + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2;
    return Math.round(2 * 6371000 * Math.asin(Math.sqrt(h)));
  }

  function controlerSequence(etat, employe, site, type) {
    const dernier = etat.pointages.filter((p) => p.employe === employe && p.site === site).pop();
    if (type === "arrivee" && dernier && dernier.type === "arrivee")
      throw new Erreur(409, "Arrivée déjà enregistrée : pointe d'abord ton départ");
    if (type === "depart" && (!dernier || dernier.type === "depart"))
      throw new Erreur(409, "Aucune arrivée en cours à clôturer");
    return dernier;
  }

  function calculer(etat) {
    const passages = [], ouverts = new Map();
    for (const p of etat.pointages) {
      const cle = p.employe + "|" + p.site;
      if (p.type === "arrivee") { ouverts.set(cle, p); continue; }
      const a = ouverts.get(cle);
      if (!a) continue;
      ouverts.delete(cle);
      const minutes = Math.round((Date.parse(p.heure) - Date.parse(a.heure)) / 6000) / 10;
      passages.push({
        employe: p.employe, site: p.site, minutes,
        debut_local: enLocal(a.heure), fin_local: enLocal(p.heure),
        a_verifier: minutes > SEUIL_ALERTE_MIN,
        statut_debut: a.statut_position, statut_fin: p.statut_position,
        distance_debut: a.distance_m, distance_fin: p.distance_m,
        position_ok: a.statut_position === "dans_zone" && p.statut_position === "dans_zone"
      });
    }
    const enCours = [...ouverts.values()].map((p) => ({
      employe: p.employe, site: p.site, depuis: p.heure, depuis_local: enLocal(p.heure),
      statut_position: p.statut_position, distance_m: p.distance_m
    }));
    return { passages, enCours };
  }

  function connecter(etat, { nom, mot_de_passe }) {
    etat.echecs = etat.echecs.filter((t) => Date.now() - t < FENETRE_ECHECS_MS);
    if (etat.echecs.length >= MAX_ECHECS) throw new Erreur(429, "Trop de tentatives, réessaie dans 15 minutes");
    const compte = Object.hasOwn(etat.comptes, nom) ? etat.comptes[nom] : null;
    if (!compte || compte.mdp !== mot_de_passe) {
      etat.echecs.push(Date.now());
      ecrire(etat);
      throw new Erreur(401, "Nom ou mot de passe incorrect");
    }
    etat.echecs = [];
    const token = crypto.getRandomValues(new Uint32Array(4)).join("-");
    etat.sessions[token] = nom;
    ecrire(etat);
    return { token, role: compte.role, nom };
  }

  function pointer(etat, nom, type, params) {
    const site = (params.get("site") || "").trim();
    if (!(EMPLOYES[nom] || []).includes(site)) throw new Erreur(400, "Site non attribué à cet employé");
    let statut = "absente", ecart = null;
    if (params.has("lat")) {
      ecart = distance({ lat: +params.get("lat"), lon: +params.get("lon") }, SITES[site]);
      statut = ecart <= SITES[site].rayon ? "dans_zone" : "hors_zone";
    }
    controlerSequence(etat, nom, site, type);
    const heure = new Date().toISOString();
    etat.pointages.push({ employe: nom, site, type, heure, statut_position: statut, distance_m: ecart });
    ecrire(etat);
    return { employe: nom, site, type, heure, heure_locale: enLocal(heure), distance_m: ecart, statut_position: statut };
  }

  function saisir(etat, { employe, site, type, heure_locale }) {
    if (!(EMPLOYES[employe] || []).includes(site)) throw new Erreur(400, "Site non attribué à cet employé");
    const date = depuisParis(heure_locale);
    if (date > new Date()) throw new Erreur(400, "Impossible de saisir un pointage dans le futur");
    const dernier = controlerSequence(etat, employe, site, type);
    if (dernier && Date.parse(dernier.heure) >= date.getTime())
      throw new Erreur(400, "L'heure doit être postérieure au dernier pointage de ce site");
    const heure = date.toISOString();
    etat.pointages.push({ employe, site, type, heure, statut_position: "saisie_admin", distance_m: null });
    ecrire(etat);
    return { employe, site, type, heure_locale: enLocal(heure) };
  }

  function exporter(etat, mois) {
    const lignes = calculer(etat).passages.filter((d) => !mois || d.debut_local.startsWith(mois)).map((d) =>
      [d.employe, d.site, d.debut_local, d.fin_local, (d.minutes / 60).toFixed(2).replace(".", ","),
        d.a_verifier ? "oui" : "non"].join(";"));
    return "\ufeff" + ["employe;site;debut;fin;heures;a_verifier", ...lignes].join("\r\n") + "\r\n";
  }

  // --- Routes -------------------------------------------------------------
  function router(url, options) {
    const etat = lire();
    const route = (options.method || "GET") + " " + url.pathname;
    const corps = options.body ? JSON.parse(options.body) : {};
    if (route === "POST /connexion") return connecter(etat, corps);

    const token = ((options.headers || {}).Authorization || "").replace("Bearer ", "");
    const nom = Object.hasOwn(etat.sessions, token) ? etat.sessions[token] : null;
    if (!nom) throw new Erreur(401, "Connexion requise");
    const compte = etat.comptes[nom];
    if (url.pathname.startsWith("/admin/") && compte.role !== "admin")
      throw new Erreur(403, "Accès réservé à l'administration");

    switch (route) {
      case "GET /moi": return { nom, role: compte.role, sites: EMPLOYES[nom] || [] };
      case "POST /deconnexion":
        delete etat.sessions[token];
        ecrire(etat);
        return { message: "Déconnecté" };
      case "POST /moi/mot-de-passe":
        if (corps.nouveau.length < 8) throw new Erreur(400, "Mot de passe trop court (8 caractères minimum)");
        if (corps.nouveau === corps.ancien) throw new Erreur(400, "Le nouveau mot de passe doit être différent de l'ancien");
        if (corps.ancien !== compte.mdp) throw new Erreur(403, "Ancien mot de passe incorrect");
        compte.mdp = corps.nouveau;
        ecrire(etat);
        return { message: "Mot de passe modifié" };
      case "POST /pointages/arrivee": return pointer(etat, nom, "arrivee", url.searchParams);
      case "POST /pointages/depart": return pointer(etat, nom, "depart", url.searchParams);
      case "GET /admin/durees": return calculer(etat).passages;
      case "GET /admin/en-cours": return calculer(etat).enCours;
      case "GET /admin/referentiel": return EMPLOYES;
      case "POST /admin/pointages": return saisir(etat, corps);
      case "GET /admin/export.csv": return exporter(etat, url.searchParams.get("mois"));
      default: throw new Erreur(404, "Route absente de la démo");
    }
  }

  window.fetch = async (adresse, options = {}) => {
    await new Promise((suite) => setTimeout(suite, 120));
    try {
      const resultat = router(new URL(adresse, "https://demo.invalid"), options);
      const texte = typeof resultat === "string" ? resultat : JSON.stringify(resultat);
      return new Response(texte, { status: 200 });
    } catch (e) {
      if (!(e instanceof Erreur)) throw e;
      return new Response(JSON.stringify({ detail: e.message }), { status: e.code });
    }
  };

  // --- Position choisie par le visiteur, jamais la vraie ------------------
  Object.defineProperty(navigator, "geolocation", {
    value: {
      getCurrentPosition(succes, echec) {
        const { position } = lire();
        const site = SITES[document.getElementById("site")?.value];
        setTimeout(() => {
          if (position === "refusee" || !site) return echec({ code: 1 });
          const ecart = position === "hors_zone" ? 0.00486 : 0.0002; // environ 540 m ou 22 m au nord
          succes({ coords: { latitude: site.lat + ecart, longitude: site.lon, accuracy: 12 } });
        }, 350);
      }
    }
  });

  window.demo = {
    choisirPosition(position) { const e = lire(); e.position = position; ecrire(e); },
    position: () => lire().position,
    reinitialiser() { secours = null; ecrire(etatInitial()); }
  };

  // --- Confort : champs préremplis, tableau de bord actualisé en direct ----
  document.addEventListener("DOMContentLoaded", () => {
    const nom = document.getElementById("nom"), mdp = document.getElementById("mdp");
    if (!nom || !mdp) return;
    const estAdmin = document.body.classList.contains("admin");
    nom.value = estAdmin ? "Admin" : "Alice";
    mdp.value = estAdmin ? "demo-admin" : "demo-alice";
    if (estAdmin) window.addEventListener("storage", (e) => {
      if (e.key === CLE && !document.getElementById("ecran-admin").classList.contains("cache"))
        document.getElementById("actualiser").click();
    });
  });
})();
