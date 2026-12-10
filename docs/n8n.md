# n8n

Plateforme d'automatisation auto-hébergée (édition Community), utilisée notamment pour la veille technique. Ce document décrit **le déploiement et l'exploitation** du service ; les workflows eux-mêmes sont versionnés dans un dépôt séparé, `n8n-workflow`.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/n8n`](../roles/n8n) |
| Image | `docker.io/n8nio/n8n:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Accès | `http://homelab-project:5678` (réseau local et Tailscale) |
| Données | `/srv/containers/n8n` (disque de données) |
| Vault monté | `/srv/vaults/pro` → `/vaults/pro` dans le conteneur |
| Mise à jour | automatique, via `podman-auto-update.timer` |

## Principe

```mermaid
flowchart LR
    subgraph PC["Poste de contrôle"]
        ANS["Ansible<br/>roles/podman + roles/n8n"]
    end

    subgraph SRV["Serveur homelab-project"]
        QUA["Quadlet<br/>n8n.container"]
        SYS["n8n.service<br/>systemd utilisateur"]
        CTR["Conteneur n8n<br/>Podman rootless"]
        AUP["podman-auto-update.timer"]
        DAT[("/srv/containers/n8n<br/>base, clé, réglages")]
        VLT[("/srv/vaults/pro<br/>notes produites")]
    end

    HUB["Docker Hub<br/>n8nio/n8n"]
    NAV["Navigateur<br/>LAN ou Tailscale"]

    ANS -- "SSH : dépose la définition,<br/>télécharge l'image" --> QUA
    QUA -- "génère" --> SYS
    SYS -- "lance et surveille" --> CTR
    HUB -- "image" --> CTR
    AUP -- "nouvelle image ?<br/>redémarrage" --> CTR
    CTR <--> DAT
    CTR <--> VLT
    NAV -- "port 5678" --> CTR
```

1. **Ansible** se connecte au serveur en SSH, s'authentifie auprès de Docker Hub, télécharge l'image et dépose le fichier **Quadlet** `n8n.container` dans `~/.config/containers/systemd/`.
2. **systemd** (session utilisateur de `ninetol`) transforme ce fichier en service `n8n.service`.
3. Le service lance le **conteneur rootless** et le relance en cas d'arrêt. Grâce au *lingering*, il démarre avec la machine, sans session ouverte.
4. Le conteneur lit et écrit uniquement dans ses deux volumes : **ses données** (`/srv/containers/n8n`) et **le vault pro** (`/srv/vaults/pro`).
5. Chaque jour, **`podman-auto-update`** vérifie si une nouvelle image est publiée et redémarre le conteneur si besoin.
6. L'interface est accessible depuis un **navigateur**, sur le réseau local ou via Tailscale.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **n8n** (édition Community) | moteur d'automatisation et interface web d'édition des workflows |
| **Podman** (rootless) | exécution du conteneur sans privilège root |
| **Quadlet** | définition déclarative du conteneur, convertie en unité systemd |
| **systemd** (utilisateur) | démarrage, redémarrage et journalisation du service |
| **podman-auto-update** | mise à jour automatique de l'image |
| **Docker Hub** | registre d'où provient l'image officielle |
| **UFW** | ouverture du port 5678 au seul réseau local |
| **Ansible** | déploiement reproductible de l'ensemble |

## Choix techniques

- **Rootless** : le conteneur ne dispose d'aucun privilège root sur l'hôte.
- **Quadlet plutôt que `podman run` ou compose** : la définition du conteneur est un fichier déclaratif transformé en unité systemd native (redémarrage, dépendances, journalisation via journald).
- **`UserNS=keep-id:uid=1000,gid=1000`** : l'utilisateur interne `node` (UID 1000) est projeté sur `ninetol`. Les fichiers créés dans les volumes appartiennent à l'utilisateur de l'hôte, ce qui simplifie les permissions et les sauvegardes.
- **Accès limité au vault pro** : seul ce dossier est monté. Le second vault n'est pas visible depuis le conteneur.
- **Image téléchargée par Ansible avant le démarrage** : un échec de téléchargement remonte clairement dans le playbook au lieu de provoquer une boucle de redémarrages.
- **Authentification Docker Hub** (rôle `podman`, identifiants dans ansible-vault) : évite la limite de téléchargements anonymes.
- **`N8N_SECURE_COOKIE=false`** : nécessaire tant que l'accès se fait en HTTP. À retirer lors de la mise en place du reverse proxy HTTPS.
- **Télémétrie désactivée** (`N8N_DIAGNOSTICS_ENABLED=false`).

## Variables

Définies dans [`roles/n8n/defaults/main.yml`](../roles/n8n/defaults/main.yml), surchargeables dans `group_vars`.

| Variable | Défaut | Rôle |
|---|---|---|
| `n8n_image` | `docker.io/n8nio/n8n:latest` | image du conteneur |
| `n8n_port` | `5678` | port publié sur l'hôte |
| `n8n_url` | `http://<hostname>:5678` | URL publique (webhooks) |
| `n8n_data_dir` | `/srv/containers/n8n` | données persistantes |
| `n8n_vault_dir` | `/srv/vaults/pro` | vault accessible par n8n |

## Déploiement

```bash
ansible-playbook site.yml -K --tags podman,n8n --diff
```

Le rôle `podman` est inclus pour garantir l'authentification au registre avant le téléchargement de l'image.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
# État du service et du conteneur
systemctl --user status n8n
podman ps

# Journaux
journalctl --user -u n8n -f        # journaux systemd (démarrage, téléchargement d'image…)
podman logs -f n8n                 # journaux applicatifs de n8n

# Redémarrage
systemctl --user restart n8n

# Définition générée par Quadlet
systemctl --user cat n8n

# Mises à jour
podman auto-update --dry-run       # vérifier si une nouvelle image est disponible
podman auto-update                 # appliquer immédiatement
systemctl --user list-timers podman-auto-update.timer

# Shell dans le conteneur
podman exec -it n8n sh
```

## Sauvegarde et restauration

Tout l'état de n8n est dans `/srv/containers/n8n` :

- `database.sqlite` : workflows, identifiants (chiffrés), historique d'exécution ;
- `config` : contient la **clé de chiffrement** des identifiants. Sans elle, les identifiants sauvegardés sont inutilisables.

Pour une copie cohérente de la base SQLite, arrêter le service le temps de la sauvegarde :

```bash
systemctl --user stop n8n
# sauvegarde de /srv/containers/n8n
systemctl --user start n8n
```

Restauration : redéployer avec Ansible, arrêter le service, restaurer le dossier, redémarrer.

## Export des workflows

Les workflows sont exportés au format JSON pour être versionnés dans le dépôt `n8n-workflow` :

```bash
podman exec n8n n8n export:workflow --backup --output=/home/node/.n8n/exports/
# fichiers disponibles dans /srv/containers/n8n/exports/
```

Les identifiants (*credentials*) ne sont jamais exportés vers un dépôt public. Avant publication, vérifier qu'aucun workflow ne contient de secret en clair (URL avec jeton, clé d'API dans un nœud…).

## Dépannage

**`toomanyrequests: You have reached your unauthenticated pull rate limit`**
Docker Hub limite les téléchargements anonymes par adresse IP. Renseigner `vault_dockerhub_user` et `vault_dockerhub_token` (jeton en lecture seule) dans `group_vars/all/vault.yml`, puis relancer les rôles `podman` et `n8n`.

**Le service ne démarre pas**
`journalctl --user -u n8n -n 50` affiche la cause (téléchargement, permissions, option invalide).

**Page inaccessible depuis le réseau local**
Vérifier la règle de pare-feu : `sudo ufw status | grep 5678`.

## Évolutions prévues

- Reverse proxy **Caddy** avec certificat HTTPS et nom de domaine, puis suppression de `N8N_SECURE_COOKIE=false`.
- Sauvegarde automatique avec **restic** vers un disque externe.
- Tuile et supervision dans **Homepage** et **Gatus**.
