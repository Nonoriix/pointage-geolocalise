<div align="center">

<img src="static/logo.svg" width="72" alt="">

# Pointage géolocalisé

**Application web de pointage arrivée / départ avec vérification de la position, conteneurisée, servie en HTTPS et déployée sur un serveur cloud durci.**

[![CI](https://github.com/Nonoriix/pointage-geolocalise/actions/workflows/ci.yml/badge.svg)](https://github.com/Nonoriix/pointage-geolocalise/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%20|%203.13%20|%203.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)
![Caddy](https://img.shields.io/badge/Caddy-HTTPS%20auto-1F88C0?logo=caddy&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu%2024.04-E95420?logo=ubuntu&logoColor=white)
![Google Cloud](https://img.shields.io/badge/Google%20Cloud-Compute%20Engine-4285F4?logo=googlecloud&logoColor=white)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)

**[Essayer la démo](https://nonoriix.github.io/pointage-geolocalise/)** · [Démo en images](#-démo-en-images) · [Architecture](#-architecture) · [Compétences](#-compétences-mises-en-œuvre) · [Démarrage](#-démarrage-rapide) · [Déploiement](docs/deploiement.md) · [Sécurité](docs/securite.md) · [Retour d'expérience](docs/retour-experience.md)

</div>

---

## 🎯 Le besoin

Une petite entreprise de nettoyage (une dizaine de salariés, des chantiers chez des clients différents) voulait vérifier que les heures facturées étaient bien réalisées, sans badgeuse, sans application à installer et sans budget.

**La réponse** : une page web installable sur le téléphone. L'employé se connecte, choisit son site et appuie sur **Arrivée** ou **Départ**. L'heure vient du serveur, la position est relevée **une seule fois, au moment du clic**, et comparée au rayon du site. L'administration voit qui est sur site, les heures du mois et les anomalies, et exporte un CSV pour la paie.

> Projet réalisé pendant ma reconversion vers l'administration systèmes et réseaux, de la première ligne de Python jusqu'à la mise en production. **Toutes les données de ce dépôt sont fictives.**

## 📸 Démo en images

[![Démo animée : Alice pointe, le tableau de bord se met à jour](docs/images/demo.gif)](https://nonoriix.github.io/pointage-geolocalise/)

**[▶ Essayer la démo interactive](https://nonoriix.github.io/pointage-geolocalise/)** : les vraies pages de l'application, avec une API simulée dans le navigateur. Données fictives, aucun envoi, la vraie position n'est jamais demandée.

<table>
<tr>
<td width="33%" align="center"><img src="docs/images/mobile-connexion.png" alt="Connexion sur mobile"><br><sub>Connexion</sub></td>
<td width="33%" align="center"><img src="docs/images/mobile-pointage.png" alt="Pointage avec position vérifiée"><br><sub>Arrivée, position vérifiée</sub></td>
<td width="33%" align="center"><img src="docs/images/mobile-doublon.png" alt="Double arrivée refusée"><br><sub>Double arrivée refusée (HTTP 409)</sub></td>
</tr>
</table>

<img src="docs/images/admin-tableau-de-bord.png" alt="Tableau de bord administrateur">
<sub>Tableau de bord : indicateurs du mois, personnes sur site (en jaune : hors zone), totaux par employé.</sub>

<img src="docs/images/admin-alertes-correction.png" alt="Alertes et correction manuelle">
<sub>Passages signalés (vue filtrée) : durée anormale en rouge, position hors zone en jaune, et correction d'un départ oublié.</sub>

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Internet
        T["📱 Téléphone employé"]
        A["💻 Navigateur admin"]
        R["🤖 Robots / scanners"]
    end
    subgraph VM["VM Ubuntu 24.04 · pare-feu 22 / 80 / 443 · fail2ban"]
        subgraph Docker["Docker Compose"]
            C["Caddy<br/>HTTPS Let's Encrypt<br/>en-têtes de sécurité"]
            F["FastAPI (uvicorn)<br/>utilisateur non-root<br/>système de fichiers en lecture seule"]
        end
        D[("data/<br/>SQLite + référentiel JSON")]
        B["backups/<br/>cron 2 h · rotation 30 j"]
    end
    T -- HTTPS --> C
    A -- HTTPS --> C
    R -.->|"/.env, /.git : 404"| C
    C -- "réseau interne :8000" --> F
    F --> D
    D -- "API backup SQLite<br/>+ contrôle d'intégrité" --> B
```

<details>
<summary><b>Déroulé d'un pointage</b> (diagramme de séquence)</summary>

```mermaid
sequenceDiagram
    autonumber
    actor E as Employé
    participant N as Navigateur
    participant C as Caddy
    participant API as FastAPI
    participant DB as SQLite
    E->>N: appuie sur « Arrivée »
    N->>N: geolocation.getCurrentPosition() (une seule fois)
    N->>C: POST /pointages/arrivee?site=…&lat=…&lon=… (Bearer)
    C->>API: proxy interne
    API->>DB: jeton valide et non expiré ?
    API->>API: site attribué ? séquence cohérente ?
    API->>API: distance de Haversine → dans_zone / hors_zone
    API->>DB: INSERT (heure serveur en UTC)
    API-->>N: 200 + heure locale + statut de position
    N-->>E: « Arrivée enregistrée à 08:02 (position vérifiée) »
```
</details>

<details>
<summary><b>Règles de cohérence</b> (machine à états par employé et par site)</summary>

```mermaid
stateDiagram-v2
    [*] --> Libre
    Libre --> SurSite: Arrivée ✔
    SurSite --> Libre: Départ ✔
    SurSite --> SurSite: Arrivée ✘ 409
    Libre --> Libre: Départ ✘ 409
    SurSite --> Alerte: plus de 12 h
    Alerte --> Libre: départ ou correction admin
```
</details>

## 🧰 Compétences mises en œuvre

| Domaine | Ce que j'ai fait | Où le voir |
|---|---|---|
| **Linux** | Environnement WSL2, serveur Ubuntu 24.04, swap, cron, droits (`chmod 600/700`), utilisateur dédié | [`docs/deploiement.md`](docs/deploiement.md) |
| **Durcissement** | SSH par clé uniquement, `PermitRootLogin no`, fail2ban, mises à jour automatiques, ports 22/80/443 seuls | [`docs/securite.md`](docs/securite.md) |
| **Réseau / DNS** | Enregistrement A sur un sous-domaine sans toucher aux MX de la messagerie, diagnostic `dig NS/MX/A`, IP éphémère vs réservée | [`docs/retour-experience.md`](docs/retour-experience.md) |
| **Reverse proxy & TLS** | Caddy, certificats Let's Encrypt automatiques, HSTS, en-têtes de sécurité, rejet des sondes | [`Caddyfile`](Caddyfile) |
| **Conteneurs** | Dockerfile non-root, healthcheck, conteneur en lecture seule, `cap_drop: ALL`, volumes, UID configurable | [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml) |
| **Cloud** | VM Compute Engine (offre gratuite), clé SSH dédiée, budget, contacts essentiels, organisation Workspace | [`docs/deploiement.md`](docs/deploiement.md) |
| **Sauvegarde** | Copie cohérente à chaud (API backup SQLite), `PRAGMA integrity_check`, rotation, test de restauration | [`app/cli.py`](app/cli.py) |
| **Développement** | API REST FastAPI, authentification par jeton, rôles, requêtes SQL paramétrées, migrations de schéma | [`app/`](app) |
| **Sécurité applicative** | PBKDF2 600 000 itérations, comparaison à temps constant, limitation des tentatives (429), révocation de session | [`app/securite.py`](app/securite.py) |
| **Qualité / CI** | 36 tests pytest, ruff, hadolint, test de fumée du conteneur, gitleaks, Dependabot | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| **Données personnelles** | Données hors dépôt, historique Git nettoyé, contrôle anti-fuite automatisé, durée de conservation | [`docs/rgpd.md`](docs/rgpd.md) |
| **Automatisation** | Scripts Bash (déploiement rsync, contrôle anti-fuite), CLI Python, Makefile | [`scripts/`](scripts) |

## ✨ Fonctionnalités

**Employés**
- connexion individuelle, changement de mot de passe, déconnexion qui révoque le jeton côté serveur ;
- boutons Arrivée / Départ pour les seuls sites attribués ;
- position relevée au clic, jamais en continu ; un refus de localisation n'empêche pas de pointer (statut « non transmise ») ;
- installable sur l'écran d'accueil (manifeste PWA).

**Administration**
- indicateurs : présents sur site, heures du mois, durées anormales, positions à vérifier ;
- personnes actuellement sur site, avec leur statut de position ;
- totaux par employé et par mois, détail des passages avec alertes ;
- correction manuelle d'un pointage oublié, tracée comme « saisie admin » ;
- export CSV compatible Excel (séparateur `;`, virgule décimale, BOM UTF-8).

**Exploitation** : CLI d'administration (comptes, ajout de site avec géocodage IGN, sauvegarde, purge RGPD), sonde `/sante`, documentation API désactivable en production.

## 🚀 Démarrage rapide

```bash
git clone https://github.com/Nonoriix/pointage-geolocalise.git && cd pointage-geolocalise
make install                                   # venv + dépendances
make demo                                      # données fictives dans data/
.venv/bin/python -m app.cli compte Alice       # compte employé (mot de passe demandé)
.venv/bin/python -m app.cli compte Admin --admin
make dev                                       # http://localhost:8000/app/
```

Page employés : `http://localhost:8000/app/` · Administration : `http://localhost:8000/app/admin.html` · API interactive : `http://localhost:8000/docs`

<details>
<summary><b>Avec Docker (appli + Caddy en HTTPS local)</b></summary>

```bash
make demo
docker compose up -d --build
docker compose exec pointage python -m app.cli compte Admin --admin
# https://localhost/app/  (certificat local : avertissement attendu)
```
</details>

<details>
<summary><b>Commandes d'administration</b></summary>

```bash
python -m app.cli compte NOM [--admin]                     # créer / réinitialiser un compte
python -m app.cli comptes                                  # lister les comptes
python -m app.cli ajouter "Alice" "Site Opéra" "Place de l'Opéra, 75009 Paris" --essai
python -m app.cli geocoder                                 # data/adresses.json -> data/sites.json
python -m app.cli sauvegarde                               # copie cohérente + rotation
python -m app.cli purger --mois 12                         # durée de conservation
```
Sur le serveur : préfixer par `docker compose exec pointage`.
</details>

## 🔐 Sécurité en bref

| Menace | Réponse |
|---|---|
| Vol de la base | Mots de passe en PBKDF2-HMAC-SHA256, 600 000 itérations, sel unique |
| Force brute | 5 échecs / 15 min par IP (20 par compte) → HTTP 429 |
| Triche sur l'heure | Heure relevée par le serveur, jamais par le téléphone |
| Pointage pour un collègue | Le nom vient du jeton, pas de la requête |
| Injection SQL / HTML | Requêtes paramétrées, rendu via `textContent` |
| Exposition de l'appli | Seul Caddy est publié ; uvicorn n'écoute que sur le réseau Docker |
| Compromission du conteneur | Non-root, lecture seule, `no-new-privileges`, aucune capability |
| Fuite de données dans Git | `data/` ignoré, contrôle anti-fuite + gitleaks en CI |

Détail et limites assumées : [`docs/securite.md`](docs/securite.md).

## 🗺 Feuille de route

- [x] API, comptes, rôles, pointage avec règles de cohérence
- [x] Vérification de position et page d'administration
- [x] Docker, Caddy, HTTPS, déploiement cloud et durcissement
- [x] Sauvegardes automatiques, limitation des tentatives, CI
- [x] Correction manuelle, révocation de session, purge RGPD
- [ ] Copie des sauvegardes hors de la machine (rclone)
- [ ] Supervision externe de `/sante` et alerte e-mail
- [ ] Infrastructure as code (Terraform / Ansible) pour recréer le serveur
- [ ] PostgreSQL si le nombre d'utilisateurs augmente

## 📁 Structure

```
app/            API FastAPI, règles métier, sécurité, CLI
static/         pages employé et administration (HTML/CSS/JS sans framework)
tests/          tests pytest (logique métier et API)
data.example/   référentiel fictif (employés, sites, adresses)
scripts/        déploiement rsync, contrôle anti-fuite, construction de la démo
docs/           documentation et démo interactive (GitHub Pages)
Dockerfile · docker-compose.yml · Caddyfile · Makefile
```

## ⚖️ Cadre légal

La géolocalisation de salariés est strictement encadrée en France : finalité légitime, proportionnalité, absence de moyen moins intrusif, information préalable des salariés. Ce dépôt est un projet pédagogique, pas un avis juridique : voir [`docs/rgpd.md`](docs/rgpd.md) et [cnil.fr](https://www.cnil.fr).

---

<div align="center"><sub>Projet personnel réalisé en formation administrateur systèmes et réseaux · Licence MIT</sub></div>
