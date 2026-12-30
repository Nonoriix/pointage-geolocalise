# Retour d'expérience : problèmes rencontrés et solutions

Les incidents réels du projet, du poste de développement à la production. Chacun m'a appris quelque chose sur l'administration système.

| # | Symptôme | Cause | Solution | Ce que j'en retiens |
|---|---|---|---|---|
| 1 | `EACCES: permission denied` en enregistrant un fichier | VS Code ouvert sur `/mnt/c/Windows/System32` depuis WSL | ouvrir le projet depuis Linux (`cd ~/projet && code .`) | toujours vérifier `pwd` : le système de fichiers Windows et celui de WSL sont distincts |
| 2 | `python3 -m venv` échoue | paquet `python3-venv` absent | `apt install python3-venv`, puis recréer le venv | un environnement isolé par projet dès le départ |
| 3 | `400 Site non attribué` alors que le site est correct | espaces invisibles copiés-collés (`%20%20` en fin de paramètre dans l'URL) | `.strip()` côté serveur | lire l'URL réellement envoyée, pas ce qu'on croit avoir tapé |
| 4 | `422` sur les coordonnées | virgule décimale française (`48,9`) | le front envoie des nombres, jamais de saisie manuelle | valider les entrées et lire le message d'erreur exact |
| 5 | Une durée de 17 h | départ oublié la veille | alerte au-delà de 12 h, puis correction manuelle par l'admin | les erreurs humaines sont des cas d'usage, pas des bugs |
| 6 | Heures décalées d'1 h dans le conteneur | conteneur en UTC, France en UTC+1 | stocker en UTC, convertir à l'affichage (`zoneinfo`) ; test du passage à l'heure d'été | jamais d'heure locale « nue » en base |
| 7 | Une page modifiée ne change pas | `static/` est copié dans l'image | `docker compose up -d --build` | comprendre ce qui est dans l'image et ce qui est dans un volume |
| 8 | Logo et nom de l'entreprise dans l'historique Git | fichier versionné avant l'ajout au `.gitignore` | réécriture de l'historique (`git filter-branch`), purge du reflog, `gc` | `.gitignore` n'agit pas sur un fichier déjà suivi ; vérifier avant le premier `git add` |
| 9 | `unable to open database file` (prévu) | UID du conteneur (1000) ≠ propriétaire de `data/` sur le serveur (1001) | UID/GID passés par `.env` à Compose ; créer `data/` avant le premier lancement | les droits d'un volume suivent les UID numériques, pas les noms |
| 10 | `rsync: command not found` | `rsync` absent **côté serveur** | `apt install rsync` sur la VM | rsync s'exécute des deux côtés |
| 11 | `crontab: command not found` | `cron` absent de l'image cloud | `apt install cron` | ne pas supposer qu'une image cloud est complète |
| 12 | Le test Docker affiche « Hello from Docker » mais sur le mauvais hôte | `ADRESSE_IP` tapé littéralement, SSH échoue, la suite s'exécute en local | IP dans une variable `IP=…` | vérifier l'invite (`deploy@vm` ou `user@pc`) avant chaque commande |
| 13 | Le site ne répond plus après un arrêt de la VM | IP externe éphémère réattribuée | mise à jour du DNS / nom sslip.io ; IP statique à étudier | une IP éphémère n'est pas une adresse de service |
| 14 | `502` dans Caddy au démarrage | l'application n'était pas prête sur une machine à 1 Go | swap de 2 Go ; healthcheck et `depends_on: service_healthy` | ordonner le démarrage sur l'état réel, pas sur l'ordre de lancement |
| 15 | Requêtes vers `/.env`, `/.git/HEAD`, `/.ssh/id_rsa` dans les journaux | scanners automatiques, quelques minutes après la mise en ligne | rien n'était exposé ; ajout d'un rejet direct dans Caddy, limitation des connexions, `/docs` fermé | toute IP publique est sondée immédiatement |
| 16 | Contact de sécurité refusé dans Google Cloud | règle d'organisation : seuls les e-mails du domaine de l'entreprise sont autorisés | utiliser une adresse du domaine | une politique d'organisation est une protection, pas un obstacle à contourner |
| 17 | `[200~ssh: command not found` | « bracketed paste » du terminal | `bind 'set enable-bracketed-paste off'` | lire le message d'erreur caractère par caractère |
