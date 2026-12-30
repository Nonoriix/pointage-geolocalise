# Sécurité : choix, vérifications et limites

## Défense en profondeur

```mermaid
flowchart TB
    I[Internet] --> FW["Pare-feu cloud<br/>22 · 80 · 443"]
    FW --> SSH["SSH<br/>clé seule · root interdit · fail2ban"]
    FW --> CA["Caddy<br/>TLS · HSTS · en-têtes · rejet des sondes"]
    CA --> API["FastAPI<br/>jeton · rôles · limitation 429"]
    API --> CT["Conteneur<br/>non-root · lecture seule · aucune capability"]
    CT --> DATA["data/<br/>chmod 700 / 600 · hors Git"]
```

## Système

| Mesure | Vérification |
|---|---|
| Connexion SSH par clé uniquement | `sudo sshd -T \| grep passwordauthentication` → `no` |
| Root interdit en SSH | `sudo sshd -T \| grep permitrootlogin` → `no` |
| Blocage des tentatives SSH répétées | `sudo fail2ban-client status sshd` |
| Correctifs de sécurité automatiques | `systemctl is-active unattended-upgrades` |
| Ports exposés minimaux | règles du pare-feu cloud : 22, 80, 443 |
| Fichiers sensibles protégés | `ls -l data/ .env` → `-rw-------` |

## Conteneurs

- image `python:3.14-slim`, dépendances installées avant le code (cache de couches) ;
- exécution sous un UID non privilégié, fixé par `APP_UID`/`APP_GID` pour correspondre au propriétaire de `data/` ;
- `read_only: true` + `tmpfs /tmp` : le code ne peut pas être modifié à chaud ;
- `cap_drop: ALL` et `no-new-privileges` ;
- le port 8000 n'est **pas** publié sur l'hôte : seul Caddy y accède, par le réseau interne Docker ;
- `HEALTHCHECK` sur `/sante`, et Caddy attend que l'application soit saine (`depends_on: service_healthy`).

## Application

| Sujet | Choix |
|---|---|
| Mots de passe | PBKDF2-HMAC-SHA256, 600 000 itérations, sel aléatoire de 16 octets, comparaison à temps constant (`hmac.compare_digest`) |
| Sessions | jeton `secrets.token_urlsafe(32)` stocké en base, expiration 12 h, révocation à la déconnexion et au changement de mot de passe |
| Autorisation | rôle vérifié côté serveur sur chaque route `/admin/*` (403 sinon) ; l'identité vient du jeton, jamais d'un paramètre |
| Force brute | 5 échecs en 15 min par IP, 20 par nom de compte → 429 ; l'IP réelle est lue dans `X-Forwarded-For` posé par Caddy |
| Intégrité des données | heure serveur en UTC ; séquence arrivée/départ imposée (409) ; saisies manuelles tracées (`corrige_par`) |
| Injections | requêtes SQL paramétrées ; affichage par `textContent`, jamais `innerHTML` |
| Surface d'attaque | `/docs`, `/redoc`, `/openapi.json` désactivés en production (`DISABLE_DOCS=1`) |
| En-têtes HTTP | HSTS, `X-Content-Type-Options`, `X-Frame-Options DENY`, `Referrer-Policy`, `Permissions-Policy`, en-tête `Server` retiré |

## Chaîne logicielle

- `ruff` (dont les règles de sécurité Bandit `S`) et `hadolint` en CI ;
- `gitleaks` analyse tout l'historique Git à chaque push ;
- `scripts/verifier-donnees.sh` refuse tout fichier de données, toute IP publique, tout e-mail ou toute clé ;
- Dependabot met à jour les dépendances Python, l'image Docker et les actions GitHub.

## Ce qui a été observé en production

Dans les minutes suivant la mise en ligne, des scanners automatiques ont demandé `/.env`, `/.git/HEAD`, `/.ssh/id_rsa`, `/backup.zip`, `/wp-admin/setup-config.php`… Aucun de ces fichiers n'existe ni n'est servi. Caddy répond désormais directement 404 à ces chemins, sans solliciter l'application.

## Limites assumées

- **La position vient du navigateur** : elle peut être falsifiée. C'est un indice pour l'administration, pas une preuve.
- **Le compteur anti-force brute est en mémoire** : il repart à zéro au redémarrage, et des salariés partageant le même wifi partagent le même quota.
- **Le groupe `docker`** donne des droits équivalents à root : à restreindre si plusieurs personnes administrent la machine.
- **SQLite** convient à quelques dizaines d'utilisateurs ; au-delà, PostgreSQL.
- **Les sauvegardes** restent sur la machine tant qu'aucune copie externe automatique n'est en place.
