# Déploiement sur un serveur Ubuntu

Procédure suivie pour la mise en production, sur une VM Google Cloud (offre gratuite e2-micro). Elle s'applique telle quelle à n'importe quel VPS Ubuntu.

## 1. Créer la machine

| Réglage | Valeur |
|---|---|
| Type | e2-micro (2 vCPU partagés, 1 Go de RAM) |
| Système | Ubuntu 24.04 LTS |
| Disque | **persistant standard**, 20 Go (le disque « équilibré » proposé par défaut n'est pas gratuit) |
| Provisionnement | Standard (pas Spot) |
| Pare-feu | trafic HTTP et HTTPS autorisé |
| Accès | clé SSH publique ajoutée manuellement, OS Login désactivé |

Une clé dédiée au serveur, distincte de celle de GitHub (le commentaire devient le nom d'utilisateur sur la VM) :

```bash
ssh-keygen -t ed25519 -f ~/.ssh/serveur_pointage -C deploy
cat ~/.ssh/serveur_pointage.pub      # à coller dans la console
ssh -i ~/.ssh/serveur_pointage deploy@203.0.113.10
```

> L'estimation de prix de la console ne descend jamais à 0 : la gratuité s'applique sur la facture, pas sur l'estimation. Une alerte de budget prévient, elle ne coupe rien.

## 2. Durcir le système

```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install unattended-upgrades fail2ban cron rsync
sudo systemctl enable --now unattended-upgrades fail2ban cron

# 2 Go de swap : 1 Go de RAM ne suffit pas pour construire l'image
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Root ne se connecte plus du tout
echo "PermitRootLogin no" | sudo tee /etc/ssh/sshd_config.d/00-hardening.conf
sudo sshd -t && sudo systemctl reload ssh
sudo sshd -T | grep -E "^(passwordauthentication|permitrootlogin|pubkeyauthentication)"
# attendu : passwordauthentication no · permitrootlogin no · pubkeyauthentication yes
```

Toujours tester une **seconde** connexion SSH depuis un autre terminal avant de fermer la session en cours.

## 3. Installer Docker

```bash
sudo apt -y install docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker deploy && exit     # se reconnecter pour appliquer le groupe
docker run --rm hello-world
```

Appartenir au groupe `docker` équivaut à des droits root : réservé ici au seul administrateur.

## 4. Envoyer le code (jamais les données)

Depuis le poste de travail :

```bash
SERVER_IP=203.0.113.10 SSH_KEY=~/.ssh/serveur_pointage ./scripts/deploy.sh -n   # essai à blanc
SERVER_IP=203.0.113.10 SSH_KEY=~/.ssh/serveur_pointage ./scripts/deploy.sh      # envoi + build
```

`deploy.sh` exclut `data/`, `backups/` et `.env`, et n'utilise jamais `--delete`.

## 5. Préparer les données sur le serveur

**Avant le premier lancement**, sinon Docker crée `data/` au nom de root et l'application ne peut plus écrire :

```bash
mkdir -p ~/pointage/data && chmod 700 ~/pointage/data
cat > ~/pointage/.env << EOF
APP_UID=$(id -u)
APP_GID=$(id -g)
DOMAINE=pointage.exemple.org
DISABLE_DOCS=1
EOF
chmod 600 ~/pointage/.env
```

Copier ensuite `donnees.json` et `sites.json` dans `data/` (droits `600`), puis :

```bash
cd ~/pointage && docker compose up -d --build
docker compose exec pointage python -m app.cli compte Admin --admin
docker compose ps        # pointage (healthy) et caddy en Up
```

## 6. Nom de domaine et HTTPS

Un seul enregistrement à **ajouter** dans le DNS du domaine, sans modifier les autres (en particulier les MX de la messagerie) :

| Type | Nom | Valeur |
|---|---|---|
| A | `pointage` | adresse IP externe de la VM |

```bash
dig NS exemple.org +short          # où le DNS est géré
dig MX exemple.org +short          # lignes de messagerie à ne pas toucher
dig A pointage.exemple.org +short  # doit renvoyer l'IP de la VM
```

Caddy obtient seul le certificat pour la valeur de `DOMAINE` dès que le nom pointe vers la machine et que le port 80 est ouvert. Pour un essai sans domaine, un service comme sslip.io fabrique un nom à partir de l'adresse IP.

> L'IP externe **éphémère** change si la VM est arrêtée depuis la console (un `sudo reboot` la conserve). Mettre alors à jour la ligne DNS, ou réserver une IP statique après avoir vérifié son coût.

## 7. Sauvegardes

```bash
( crontab -l 2>/dev/null | grep -v "app.cli sauvegarde" ; \
  echo '0 2 * * * cd $HOME/pointage && docker compose exec -T pointage python -m app.cli sauvegarde >> $HOME/pointage/sauvegarde.log 2>&1' ) | crontab -
crontab -l
```

Dans le conteneur, les copies vont dans `data/backups/` (variable `BACKUP_DIR` du Dockerfile), soit sur le disque de l'hôte, hors de l'image. Une sauvegarde qui reste sur la machine qu'elle protège ne survit pas à la perte du disque : la rapatrier régulièrement (`rsync` vers le poste, ou `rclone` vers un stockage externe) et **tester la restauration**.

## 8. Vérifications finales

```bash
curl -s https://pointage.exemple.org/sante                                   # {"statut":"ok",...}
curl -s -o /dev/null -w "%{http_code}\n" https://pointage.exemple.org/docs   # 404 en production
for i in 1 2 3 4 5 6 7; do
  curl -s -o /dev/null -w "%{http_code} " -X POST https://pointage.exemple.org/connexion \
    -H 'Content-Type: application/json' -d '{"nom":"Test","mot_de_passe":"faux"}'
done                                                                          # 401 x5 puis 429
```
