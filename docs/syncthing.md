# Syncthing

Synchronisation pair à pair des vaults Obsidian entre le serveur, le poste Linux et le téléphone. Le serveur, toujours allumé, sert de point de rendez-vous : chaque appareil s'y synchronise, même quand les autres sont éteints.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/syncthing`](../roles/syncthing) |
| Image | `docker.io/syncthing/syncthing:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Réseau | réseau de l'hôte (`Network=host`) |
| Interface | `http://homelab-project:8384` (réseau local et Tailscale) |
| Configuration | `/srv/containers/syncthing` |
| Vaults | `/srv/vaults/pro` et `/srv/vaults/knight` → `/vaults/...` dans le conteneur |
| Mise à jour | automatique, via `podman-auto-update.timer` |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        STS["Syncthing<br/>conteneur rootless"]
        PRO[("/srv/vaults/pro")]
        KNI[("/srv/vaults/knight")]
        CFG[("/srv/containers/syncthing<br/>identité, configuration")]
        N8N["n8n"]
    end

    subgraph PC["Poste Linux"]
        STP["Syncthing"]
        OBP["Obsidian"]
    end

    subgraph TEL["Téléphone"]
        STT["Syncthing"]
        OBT["Obsidian"]
    end

    STS <--> PRO
    STS <--> KNI
    STS <--> CFG
    N8N -- "écrit la veille" --> PRO

    STS <-->|"LAN ou Tailscale<br/>chiffré (TLS)"| STP
    STS <-->|"LAN ou Tailscale<br/>chiffré (TLS)"| STT
    STP <--> OBP
    STT <--> OBT
```

1. **Chaque vault est un dossier partagé distinct** dans Syncthing (`vault-pro`, `vault-knight`). Leur séparation est garantie par la configuration : un appareil ne reçoit que les dossiers qui lui sont explicitement partagés.
2. **Le serveur est le point central** : allumé en permanence, il reçoit les modifications de chaque appareil et les redistribue aux autres dès qu'ils se reconnectent.
3. **Obsidian lit et écrit des fichiers locaux** sur chaque appareil. Syncthing se charge de propager les changements, sans qu'Obsidian ait connaissance du serveur.
4. **n8n écrit directement dans le vault pro** côté serveur. Ses notes arrivent sur les autres appareils comme n'importe quelle modification.
5. **Les échanges sont chiffrés** (TLS) et authentifiés par l'identifiant unique de chaque appareil. Hors du domicile, ils transitent par Tailscale.
6. **Le versionnage de fichiers**, activé côté serveur, conserve les anciennes versions des notes modifiées ou supprimées.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Syncthing** | synchronisation continue, pair à pair et chiffrée des dossiers |
| **Podman** (rootless) + **Quadlet** | exécution du conteneur, piloté par systemd |
| **Tailscale** | liaison entre appareils hors du réseau local |
| **UFW** | ouverture des ports Syncthing au seul réseau local |
| **Obsidian** | édition des notes sur le poste et le téléphone |
| **Ansible** | déploiement reproductible côté serveur |

## Choix techniques

- **Un seul conteneur, un dossier partagé par vault** : la séparation des projets se fait par les partages, sans dupliquer le service.
- **`Network=host`** : la découverte locale de Syncthing repose sur la diffusion UDP, qui ne traverse pas le réseau isolé d'un conteneur rootless. Le conteneur utilise donc directement le réseau de l'hôte, et le pare-feu limite l'exposition au réseau local.
- **`UserNS=keep-id:uid=1000,gid=1000`** : les fichiers synchronisés appartiennent à `ninetol` sur l'hôte, comme ceux écrits par n8n. Les deux services partagent le vault pro sans conflit de droits.
- **Le dossier parent `/srv/vaults` est monté entier** : l'ajout d'un futur vault ne nécessite pas de modifier le conteneur, seulement la variable `syncthing_vaults`.
- **Interface protégée par mot de passe** : à définir au premier accès (voir Déploiement).

## Variables

Définies dans [`roles/syncthing/defaults/main.yml`](../roles/syncthing/defaults/main.yml).

| Variable | Défaut | Rôle |
|---|---|---|
| `syncthing_image` | `docker.io/syncthing/syncthing:latest` | image du conteneur |
| `syncthing_gui_port` | `8384` | interface web |
| `syncthing_sync_port` | `22000` | synchronisation (TCP et QUIC/UDP) |
| `syncthing_discovery_port` | `21027` | découverte locale (UDP) |
| `syncthing_data_dir` | `/srv/containers/syncthing` | identité et configuration |
| `syncthing_vaults_root` | `/srv/vaults` | dossier parent des vaults |
| `syncthing_vaults` | `[pro, knight]` | vaults créés sur le serveur |

## Déploiement

```bash
ansible-playbook site.yml -K --tags podman,syncthing --diff
```

Puis, une seule fois, dans l'interface `http://homelab-project:8384` :

1. **Actions → Configuration → Interface graphique** : définir un nom d'utilisateur et un mot de passe.
2. **Supprimer le dossier « Default Folder »** créé automatiquement.
3. **Ajouter les dossiers** :

| Libellé | Identifiant | Chemin dans le conteneur |
|---|---|---|
| Vault pro | `vault-pro` | `/vaults/pro` |
| Vault Knight | `vault-knight` | `/vaults/knight` |

4. Pour chaque dossier, onglet **Gestion des versions** : *Versionnage échelonné*.
5. Pour chaque dossier, onglet **Ignorer** : ajouter les fichiers d'état d'Obsidian, propres à chaque appareil :

```
.obsidian/workspace.json
.obsidian/workspace-mobile.json
```

### Ajout d'un appareil

1. Sur l'appareil : installer Syncthing, puis récupérer son identifiant (**Actions → Afficher l'ID**).
2. Sur le serveur : **Ajouter un appareil** avec cet identifiant.
3. Partager uniquement les vaults voulus (onglet **Partage** de l'appareil).
4. Sur l'appareil : accepter les dossiers proposés, en choisissant leur emplacement local.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
systemctl --user status syncthing
journalctl --user -u syncthing -f
podman logs -f syncthing
systemctl --user restart syncthing
curl -s http://127.0.0.1:8384/rest/noauth/health   # {"status": "OK"}
```

## Sauvegarde

- `/srv/vaults` : **les données** à sauvegarder en priorité.
- `/srv/containers/syncthing` : identité du serveur (certificat et clé) et configuration. Sa sauvegarde évite de devoir réappairer tous les appareils après une restauration.

Syncthing n'est **pas** une sauvegarde : une suppression ou une corruption se propage à tous les appareils. Le versionnage limite le risque, la sauvegarde restic reste indispensable.

## Dépannage

**Un appareil ne se connecte pas**
Vérifier qu'il est sur le réseau local ou connecté à Tailscale, puis les règles du pare-feu : `sudo ufw status | grep -E "8384|22000|21027"`.

**Fichiers en conflit (`.sync-conflict-…`)**
Une même note a été modifiée sur deux appareils hors ligne. Comparer les deux versions, conserver la bonne, supprimer le fichier de conflit.

**Droits refusés sur un vault**
Vérifier que les dossiers appartiennent à `ninetol` : `ls -la /srv/vaults`.

## Évolutions prévues

- Tuile et supervision dans **Homepage** et **Gatus**.
- Interface accessible en HTTPS derrière **Caddy**.
- Sauvegarde automatique des vaults avec **restic**.
