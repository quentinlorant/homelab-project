# homelab-project

Infrastructure as Code de mon homelab personnel : un mini-PC sous **Ubuntu Server 26.04 LTS**, configuré intégralement avec **Ansible**, qui héberge mes services en conteneurs **Podman** (rootless).

## Matériel

| Composant | Détail |
|---|---|
| Machine | Lenovo |
| Carte graphique | NVIDIA GeForce RTX 4060, 8 Go |
| RAM | 16 Go DDR5 (1 slot libre) |
| Système | NVMe 512 Go — Ubuntu Server 26.04 LTS (LVM) |
| Données | NVMe 1 To — ext4 monté sur `/srv` |
| Accès | SSH par clé uniquement, serveur sans écran |

## Architecture cible

```mermaid
flowchart LR
    subgraph PC["Poste Linux (CachyOS)"]
        ANS["Ansible<br/>dépôt homelab-project"]
        OBS["Obsidian + Syncthing"]
    end
    TEL["Téléphone<br/>Obsidian + Syncthing (prévu)"]

    subgraph SRV["homelab-project · Ubuntu Server 26.04 LTS"]
        subgraph POD["Podman rootless + Quadlet"]
            HP["Homepage<br/>tableau de bord"]
            GA["Gatus<br/>supervision, alertes"]
            N8N["n8n<br/>automatisation, journal de veille"]
            OL["Ollama<br/>modèles de langage (GPU)"]
            ST["Syncthing<br/>synchro des vaults"]
            GR["Graphe 3D<br/>notes et liens"]
            CA["Caddy<br/>HTTPS (à venir)"]
        end
        DATA[("/srv<br/>vaults · containers · backups")]
    end

    USB[("Disque USB externe")]

    ANS -- "SSH" --> SRV
    PC -.->|Tailscale| SRV
    TEL -.->|Tailscale| SRV
    POD --> DATA
    DATA -- "restic" --> USB
```

## Principe

1. **Tout est décrit dans ce dépôt** : chaque brique du serveur correspond à un rôle Ansible, exécuté depuis le poste de contrôle via SSH.
2. **Les services tournent en conteneurs Podman rootless**, déclarés avec des fichiers Quadlet et gérés par systemd : ils démarrent avec la machine et redémarrent seuls en cas d'arrêt.
3. **Deux disques, deux usages** : le système et les images sur le NVMe de 512 Go (reconstructibles), les données sur le NVMe de 1 To monté sur `/srv` (à sauvegarder).
4. **Aucun port exposé sur Internet** : l'accès à distance passe par Tailscale, le pare-feu n'ouvre les services qu'au réseau local.
5. **Les secrets sont chiffrés** avec ansible-vault : le dépôt peut rester public.

## Outils utilisés

| Outil | Rôle |
|---|---|
| **Ubuntu Server 26.04 LTS** | système d'exploitation, support long terme |
| **Ansible** | configuration du serveur en *Infrastructure as Code* |
| **ansible-vault** | chiffrement des secrets dans le dépôt |
| **Podman + Quadlet** | conteneurs rootless pilotés par systemd |
| **Tailscale** | accès distant via un VPN maillé WireGuard |
| **UFW** | pare-feu de l'hôte |
| **unattended-upgrades** | mises à jour de sécurité automatiques |
| **restic** | sauvegardes chiffrées et dédupliquées |
| **Ollama** | modèles de langage exécutés en local sur la carte graphique |
| **Caddy** *(à venir)* | reverse proxy et certificats HTTPS |

## Rôles

| Rôle | Contenu | État |
|---|---|---|
| `base` | hostname, fuseau horaire, cache apt, paquets de base (sans mise à niveau du système), arborescence `/srv` | ✅ |
| `securite` | SSH durci (clé uniquement), pare-feu UFW, mises à jour de sécurité automatiques | ✅ |
| `podman` | Podman rootless, plages UID/GID, linger, dossier Quadlet, socket API, mise à jour automatique des images | ✅ |
| `tailscale` | accès distant via VPN mesh WireGuard, pare-feu ouvert sur l'interface Tailscale | ✅ |
| `syncthing` | synchronisation des vaults Obsidian (un dossier partagé par vault) — [documentation](docs/syncthing.md) | ✅ |
| `homepage` | tableau de bord, configuration générée par Ansible — [documentation](docs/homepage.md) | ✅ |
| `gatus` | supervision et alertes ntfy, configuration déclarative — [documentation](docs/gatus.md) | ✅ |
| `nvidia` | pilote de calcul à modules signés (Secure Boot), NVIDIA Container Toolkit, CDI — [documentation](docs/nvidia.md) | ✅ |
| `n8n` | automatisation (Quadlet rootless, données dans `/srv/containers/n8n`, aucun accès aux vaults), dossier et configuration du journal de veille — [documentation](docs/n8n.md) | ✅ |
| `ollama` | modèles de langage en local sur le GPU (rédaction, embeddings), API réservée au serveur et à Tailscale — [documentation](docs/ollama.md) | ✅ |
| `graphe` | graphe 3D des vaults (titres et liens uniquement), régénéré toutes les 15 min, page du journal de veille — [documentation](docs/graphe.md) | ✅ |
| `glances` | mesure des ressources (CPU, mémoire, réseau, températures), API locale — [documentation](docs/glances.md) | ✅ |
| `versions` | inventaire des versions installées et publiées (système et conteneurs), affiché dans Homepage — [documentation](docs/versions.md) | ✅ |
| `sauvegarde` | restic vers disque externe, rétention, alertes ntfy — [documentation](docs/sauvegarde.md) | 🟡 prêt, en attente du disque |
| `caddy` | reverse proxy + certificats Let's Encrypt (challenge DNS) | 🔜 |

## Documentation des services

| Service | Fiche |
|---|---|
| n8n | [docs/n8n.md](docs/n8n.md) |
| Journal de veille « Le Home-Dino » | [docs/veille.md](docs/veille.md) |
| Syncthing | [docs/syncthing.md](docs/syncthing.md) |
| Homepage | [docs/homepage.md](docs/homepage.md) |
| Graphe des vaults | [docs/graphe.md](docs/graphe.md) |
| Gatus | [docs/gatus.md](docs/gatus.md) |
| Sauvegarde | [docs/sauvegarde.md](docs/sauvegarde.md) |
| Glances | [docs/glances.md](docs/glances.md) |
| Carte graphique NVIDIA | [docs/nvidia.md](docs/nvidia.md) |
| Ollama | [docs/ollama.md](docs/ollama.md) |
| Inventaire des versions | [docs/versions.md](docs/versions.md) |

## Utilisation

Prérequis sur le poste de contrôle : Ansible et un accès SSH par clé au serveur.

```bash
# Collections nécessaires
ansible-galaxy collection install -r requirements.yml

# Test de connexion
ansible homelab -m ping

# Simulation (aucune modification)
ansible-playbook site.yml -K --check --diff

# Application complète
ansible-playbook site.yml -K

# Un seul rôle
ansible-playbook site.yml -K --tags securite
```

`-K` demande le mot de passe `sudo` de l'utilisateur distant.

### Secrets

Les secrets (clé d'authentification Tailscale, etc.) sont chiffrés avec **ansible-vault** dans `group_vars/all/vault.yml`. Le mot de passe du vault est lu depuis le fichier `.vault_pass`, exclu du dépôt.

```bash
# Éditer les secrets
ansible-vault edit group_vars/all/vault.yml
```

## Structure

```
.
├── ansible.cfg
├── site.yml                 # playbook principal
├── requirements.yml         # collections Ansible
├── docs/                    # fiches d'exploitation par service
├── inventory/hosts.yml      # inventaire
├── group_vars/all/
│   ├── vars.yml             # variables globales
│   └── vault.yml            # secrets chiffrés (ansible-vault)
└── roles/
    ├── base/
    ├── securite/
    ├── tailscale/
    ├── podman/
    ├── nvidia/
    ├── n8n/
    ├── ollama/
    ├── syncthing/
    ├── graphe/
    ├── gatus/
    ├── sauvegarde/
    ├── glances/
    ├── versions/
    └── homepage/
```

## Licence

MIT
