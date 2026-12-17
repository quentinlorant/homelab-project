# Sauvegarde

Sauvegarde quotidienne, chiffrée et dédupliquée des données du homelab (`/srv`) vers un disque externe USB, avec **restic**. Les bases SQLite sont copiées de façon cohérente avant chaque passage, l'historique est conservé selon une politique de rétention, et toute anomalie déclenche une notification **ntfy**.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/sauvegarde`](../roles/sauvegarde) |
| Outil | **restic** (chiffrement AES-256, déduplication, compression) |
| Source | `/srv` : vaults, données des conteneurs, copies des bases (hors modèles Ollama et données recalculées) |
| Destination | disque USB étiqueté `homelab-backup`, monté sur `/mnt/backup` |
| Fréquence | chaque nuit vers 3 h 30, rattrapée au démarrage si manquée |
| Rétention | 7 quotidiennes, 4 hebdomadaires, 12 mensuelles |
| Vérification | contrôle d'intégrité du dépôt chaque dimanche |
| Alertes | ntfy en cas d'échec ou de disque absent |
| Activation | `sauvegarde_actif: true` (désactivée par défaut) |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        TIM["homelab-backup.timer<br/>chaque nuit"]
        SCR["homelab-backup<br/>script de sauvegarde"]
        SQL[("Bases SQLite<br/>n8n · Gatus")]
        DMP[("/srv/backups/dumps<br/>copies cohérentes")]
        SRC[("/srv<br/>vaults · containers")]
        SEC["/etc/restic<br/>mot de passe, sujet ntfy"]
    end

    USB[("Disque USB<br/>/mnt/backup/restic")]
    NTFY["ntfy.sh"]
    TEL["Téléphone"]

    TIM -- "déclenche" --> SCR
    SEC -. "secrets" .-> SCR
    SQL -- "sqlite3 .backup" --> DMP
    DMP --> SRC
    SRC -- "restic backup<br/>chiffré, dédupliqué" --> USB
    SCR -- "forget --prune<br/>check le dimanche" --> USB
    SCR -- "échec ou disque absent" --> NTFY
    NTFY --> TEL
```

1. **Le minuteur systemd** déclenche le script chaque nuit. Si le serveur était éteint à l'heure prévue, la sauvegarde est rattrapée au démarrage.
2. **Le script vérifie le disque** : s'il n'est pas monté, il tente de le monter ; en cas d'échec, il envoie une alerte et s'arrête.
3. **Le dépôt restic est créé** automatiquement au premier passage.
4. **Les bases SQLite sont copiées à chaud** avec `sqlite3 .backup`, qui produit une copie cohérente sans arrêter les services.
5. **restic sauvegarde `/srv`**, sauf les chemins exclus : seuls les blocs nouveaux ou modifiés sont écrits, compressés et chiffrés.
6. **La rétention est appliquée** (`forget --prune`) et, le dimanche, l'intégrité du dépôt est vérifiée (`check`).
7. **Toute erreur** interrompt le script et envoie une notification ntfy prioritaire.
8. **Un état est publié** à chaque passage (`sauvegarde.json` : résultat, dernière réussite, durée, instantanés récents, taille du dépôt, espace libre). L'onglet Sauvegardes de Homepage l'affiche ; en cas d'échec, les dernières informations connues sont conservées.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **restic** | sauvegarde chiffrée, dédupliquée et compressée, gestion des instantanés |
| **sqlite3** | copie cohérente des bases de n8n et Gatus |
| **systemd** (service + minuteur) | planification et journalisation |
| **ntfy** | alerte en cas d'échec |
| **ansible-vault** | protection du mot de passe du dépôt |
| **Ansible** | installation, configuration, activation |

## Choix techniques

- **restic** : chaque fichier est découpé en blocs de taille variable, et un bloc déjà présent n'est jamais réécrit. Sauvegarder chaque nuit des données qui changent peu ne coûte presque rien en place.
- **Chiffrement systématique** : le dépôt est inutilisable sans son mot de passe, y compris si le disque est perdu ou volé.
- **Disque identifié par son étiquette** (`LABEL=homelab-backup`) et non par un nom de périphérique (`/dev/sdb`), qui peut changer d'un démarrage à l'autre.
- **`nofail` dans fstab** : l'absence du disque ne bloque jamais le démarrage du serveur.
- **Exécution en root** : la sauvegarde lit l'ensemble de `/srv` quels que soient les droits des fichiers. Les secrets (`/etc/restic`) ne sont lisibles que par root.
- **Exclusions** : les données du graphe, recalculées en permanence, les modèles Ollama (`/srv/containers/ollama/models`, plusieurs Go), que le rôle `ollama` retélécharge, et la zone de restauration.
- **Désactivée par défaut** : le rôle peut être déployé avant que le disque soit prêt.
- **Limite connue** : le disque est branché en permanence sur le serveur. Il protège contre une panne, une erreur ou une suppression, mais pas contre un sinistre (vol, incendie) ni contre un logiciel malveillant qui atteindrait le serveur. Une seconde copie hors site compléterait la règle 3-2-1.

## Variables

Définies dans [`roles/sauvegarde/defaults/main.yml`](../roles/sauvegarde/defaults/main.yml).

| Variable | Défaut | Rôle |
|---|---|---|
| `sauvegarde_actif` | `false` | active le montage et le minuteur |
| `sauvegarde_disque_label` | `homelab-backup` | étiquette du disque externe |
| `sauvegarde_point_montage` | `/mnt/backup` | point de montage |
| `sauvegarde_depot` | `/mnt/backup/restic` | dépôt restic |
| `sauvegarde_sources` | `/srv` | données sauvegardées |
| `sauvegarde_exclusions` | données du graphe, modèles Ollama, zone de restauration | chemins exclus |
| `sauvegarde_sqlite` | n8n, Gatus | bases copiées avant sauvegarde |
| `sauvegarde_horaire` | `*-*-* 03:30:00` | heure de passage (`OnCalendar`) |
| `sauvegarde_garder_*` | 7 / 4 / 12 | rétention quotidienne, hebdomadaire, mensuelle |
| `sauvegarde_notifier_succes` | `false` | notification également en cas de succès |
| `sauvegarde_statut_fichier` | `…/graphe/www/data/sauvegarde.json` | état publié pour Homepage |
| `vault_restic_password` | *(vault)* | mot de passe du dépôt, 20 caractères minimum |

## Déploiement

### 1. Mot de passe du dépôt

```bash
openssl rand -base64 32
```

L'ajouter au vault (`ansible-vault edit group_vars/all/vault.yml`) :

```yaml
vault_restic_password: "..."
```

Ce mot de passe doit **aussi** être conservé hors du serveur (gestionnaire de mots de passe) : sans lui, les sauvegardes sont définitivement illisibles.

### 2. Installation (disque non nécessaire)

```bash
ansible-playbook site.yml -K --tags sauvegarde --diff
```

### 3. Préparation du disque externe (une seule fois, efface tout son contenu)

Sur le serveur, disque branché :

```bash
lsblk -o NAME,SIZE,MODEL,TRAN          # repérer le disque USB (colonne TRAN = usb)
sudo wipefs -a /dev/sdX
sudo parted -s /dev/sdX mklabel gpt mkpart backup ext4 0% 100%
sudo mkfs.ext4 -L homelab-backup /dev/sdX1
```

### 4. Activation

Dans `group_vars/all/vars.yml` :

```yaml
sauvegarde_actif: true
```

Puis :

```bash
ansible-playbook site.yml -K --tags sauvegarde --diff
sudo systemctl start homelab-backup.service     # première sauvegarde immédiate
journalctl -u homelab-backup -f
```

## Exploitation

À exécuter sur le serveur.

```bash
# Prochain passage planifié
systemctl list-timers homelab-backup.timer

# Journal du dernier passage
journalctl -u homelab-backup -n 50

# Lancer une sauvegarde maintenant
sudo systemctl start homelab-backup.service

# Interroger le dépôt (restic-homelab charge la configuration)
sudo restic-homelab snapshots
sudo restic-homelab stats --mode raw-data
sudo restic-homelab check
```

## Restauration

Toujours restaurer dans une zone dédiée, vérifier, puis remettre en place.

```bash
# Lister les instantanés
sudo restic-homelab snapshots

# Restaurer un fichier ou un dossier du dernier instantané
sudo restic-homelab restore latest --target /srv/backups/restauration --include "/srv/vaults/pro/Homelab.md"

# Restaurer l'ensemble d'un instantané précis
sudo restic-homelab restore 1a2b3c4d --target /srv/backups/restauration
```

**Restaurer n8n** à partir de la copie cohérente de sa base :

```bash
systemctl --user stop n8n                                     # en tant que ninetol
sudo restic-homelab restore latest --target /srv/backups/restauration --include /srv/backups/dumps/n8n.sqlite
sudo cp /srv/backups/restauration/srv/backups/dumps/n8n.sqlite /srv/containers/n8n/database.sqlite
sudo chown ninetol:ninetol /srv/containers/n8n/database.sqlite
systemctl --user start n8n
```

Un test de restauration régulier (par exemple une note au hasard chaque mois) est la seule façon de s'assurer que les sauvegardes sont exploitables.

## Dépannage

**Notification « Disque de sauvegarde absent »**
Vérifier que le disque est branché et reconnu : `lsblk -o NAME,LABEL,SIZE`. L'étiquette doit être `homelab-backup`.

**« repository does not exist » ou « wrong password »**
Le mot de passe du vault ne correspond pas au dépôt, ou le dépôt n'est pas à l'emplacement attendu : `sudo restic-homelab cat config`.

**Le disque se remplit**
Contrôler l'occupation (`df -h /mnt/backup`) et la taille réelle du dépôt (`sudo restic-homelab stats --mode raw-data`), puis ajuster la rétention.

## Évolutions prévues

- Contrôle de fraîcheur des sauvegardes dans **Gatus** (alerte si aucune sauvegarde depuis plus de 36 heures).
- Seconde copie hors site (stockage objet compatible S3), pour respecter la règle 3-2-1.
