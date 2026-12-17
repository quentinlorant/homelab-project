# Glances

Mesure en continu des ressources du serveur — processeur, mémoire, bande passante, températures, processus, disques et, à terme, carte graphique. Glances ne dispose d'aucune interface propre dans ce projet : il fournit une API que la page **Ressources** (rôle `graphe`, onglet Ressources de Homepage) transforme en courbes.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/glances`](../roles/glances) |
| Image | `docker.io/nicolargo/glances:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Réseau | réseau et processus de l'hôte (`Network=host`, `--pid=host`) |
| API | `http://127.0.0.1:61208`, **accessible depuis le serveur uniquement** |
| Consommateur | page `ressources.html`, via le relais filtré du serveur web des pages |
| Supervision | point de contrôle `Glances` dans [Gatus](gatus.md) (`/api/5/cpu`) |
| Mise à jour | automatique, via `podman-auto-update.timer` |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        KER["Noyau Linux<br/>/proc, /sys"]
        GL["Glances<br/>conteneur rootless"]
        API["API REST<br/>127.0.0.1:61208"]
        NGX["Serveur web des pages<br/>relais filtré /glances/"]
    end
    NAV["Navigateur<br/>page Ressources"]

    KER -- "CPU, mémoire, réseau,<br/>températures, disques" --> GL
    GL --> API
    API -- "mesures autorisées<br/>en lecture seule" --> NGX
    NGX -- "port 8090" --> NAV
```

1. **Glances lit les compteurs du noyau** : il partage le réseau et l'espace de processus de l'hôte, ce qui lui donne la même vision que s'il était installé directement sur le serveur.
2. **Il expose ces mesures par une API REST**, en écoute sur `127.0.0.1` uniquement.
3. **Le serveur web des pages relaie** une liste fermée de mesures (processeur, mémoire, charge, réseau, températures, disques, GPU), en lecture seule ; toute autre route de l'API, comme la liste des processus, est refusée.
4. **La page Ressources** interroge les mesures toutes les 2 secondes, les moyenne par tranches de 3 secondes, les dessine en vagues sur une fenêtre glissante de 90 secondes et mémorise cette fenêtre dans le navigateur (Glances 5 ne fournit pas d'historique pour le processeur et la mémoire).

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Glances** | collecte des mesures système et API REST |
| **Podman** (rootless) + **Quadlet** | exécution du conteneur, piloté par systemd |
| **nginx** (rôle `graphe`) | relais filtré vers l'API |
| **Canvas HTML** (page `ressources.html`) | courbes lissées en vagues |
| **Ansible** | déploiement et détection de la version de l'API |

## Choix techniques

- **Glances plutôt qu'une pile Prometheus et Grafana** : un seul conteneur léger, suffisant pour un serveur unique.
- **API limitée à `127.0.0.1`, relais filtré** : seule une liste fermée de mesures est accessible depuis le réseau local et Tailscale, en lecture seule (`graphe_glances_plugins`).
- **Version de l'API vérifiée** au déploiement en interrogeant une mesure réelle (`/api/5/cpu`, puis `/api/4/cpu`) ; la page utilise l'API v5.
- **Écoute vérifiée** : le rôle échoue si l'API n'est pas liée à `127.0.0.1`. Les options sont passées par `GLANCES_OPT`, **entre guillemets** dans la définition Quadlet : sans eux, la valeur est découpée aux espaces et seule la première option est appliquée.
- **Carte graphique** : avec `homelab_gpu_nvidia`, le conteneur reçoit le GPU par CDI (`AddDevice=nvidia.com/gpu=all`) et utilise l'image `ubuntu-latest-full` : les images par défaut sont basées sur Alpine (bibliothèque C musl), dans laquelle la bibliothèque NVIDIA injectée, compilée pour glibc, ne peut pas se charger (`__strtok_r: symbol not found`).
- **Limite connue** : l'historique se limite à ce que Glances garde en mémoire et à la fenêtre de 90 secondes de la page. Un historique sur plusieurs jours nécessiterait une base de séries temporelles.

## Variables

| Variable | Rôle Ansible | Défaut | Usage |
|---|---|---|---|
| `glances_image` | glances | `…/glances:latest`, ou `ubuntu-latest-full` avec le GPU | image du conteneur |
| `glances_port` | glances | `61208` | port de l'API |
| `graphe_glances_plugins` | graphe | cpu, mem, load, network, sensors, fs, gpu, uptime | mesures relayées |
| `homepage_net_iface` | homepage | interface par défaut (`eno1`) | interface affichée |
| `homepage_sensor` | homepage | `Package id 0` | sonde de température affichée |

## Déploiement

```bash
ansible-playbook site.yml -K --tags glances,graphe,homepage --diff
```

## Exploitation

```bash
systemctl --user status glances
podman logs -f glances

# Mesures brutes (sur le serveur)
curl -s http://127.0.0.1:61208/api/5/cpu | head
curl -s http://127.0.0.1:61208/api/5/sensors      # noms exacts des sondes (v4 : /api/4/…)
```

## Dépannage

**Courbe de température vide**
Le nom de la sonde diffère : relever le libellé exact avec `curl -s http://127.0.0.1:61208/api/5/sensors` et l'indiquer dans `homepage_sensor`.

**« Mesures indisponibles » sur la page Ressources**
Vérifier le relais : `curl -s http://127.0.0.1:8090/glances/api/5/cpu`, puis la version de l'API : `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:61208/api/5/cpu` (200 = v5, sinon v4).

## Évolutions prévues

- Historique long, si le besoin apparaît.
