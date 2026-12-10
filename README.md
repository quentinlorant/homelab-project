# homelab-project

Infrastructure as Code de mon homelab personnel : un mini-PC sous **Ubuntu Server 26.04 LTS**, configuré intégralement avec **Ansible**, qui héberge mes services en conteneurs **Podman** (rootless).

## Matériel

| Composant | Détail |
|---|---|
| Machine | Lenovo ThinkCentre neo Ultra |
| RAM | 16 Go DDR5 (1 slot libre) |
| Système | NVMe 512 Go — Ubuntu Server 26.04 LTS (LVM) |
| Données | NVMe 1 To — ext4 monté sur `/srv` |
| Accès | SSH par clé uniquement, serveur sans écran |

## Architecture cible

```
                    ┌──────────────── homelab-project ────────────────┐
  Poste Linux ──SSH─┤  Ubuntu Server 26.04 LTS                        │
  (Ansible)         │                                                 │
                    │  Podman rootless + Quadlets (systemd)           │
  Téléphone  ──┐    │   ├─ Homepage      tableau de bord              │
               │    │   ├─ Gatus         supervision + alertes        │
  Tailscale ───┴────┤   ├─ n8n           automatisation / veille      │
  (VPN mesh)        │   ├─ Syncthing     synchronisation des notes    │
                    │   └─ Caddy         reverse proxy HTTPS (à venir)│
                    │                                                 │
                    │  /srv  ── vaults / containers / backups         │
                    │        └─ restic ──► disque USB externe         │
                    └─────────────────────────────────────────────────┘
```

## Rôles

| Rôle | Contenu | État |
|---|---|---|
| `base` | hostname, fuseau horaire, mises à jour, paquets, arborescence `/srv` | ✅ |
| `securite` | SSH durci (clé uniquement), pare-feu UFW, mises à jour de sécurité automatiques | ✅ |
| `podman` | Podman rootless, plages UID/GID, linger, dossier Quadlet, socket API, mise à jour automatique des images | ✅ |
| `tailscale` | accès distant via VPN mesh WireGuard, pare-feu ouvert sur l'interface Tailscale | ✅ |
| `syncthing` | synchronisation des vaults Obsidian | 🔜 |
| `homepage` | tableau de bord | 🔜 |
| `gatus` | supervision et alertes | 🔜 |
| `n8n` | automatisation (Quadlet rootless, données dans `/srv/containers/n8n`, accès au seul vault pro) — [documentation](docs/n8n.md) | ✅ |
| `sauvegarde` | restic vers disque externe, rétention | 🔜 |
| `caddy` | reverse proxy + certificats Let's Encrypt (challenge DNS) | 🔜 |

## Documentation des services

| Service | Fiche |
|---|---|
| n8n | [docs/n8n.md](docs/n8n.md) |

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
    └── n8n/
```

## Licence

MIT
