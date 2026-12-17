# Inventaire des versions

Contrôle régulier de tout ce qui est installé sur le serveur : version en service, dernière version publiée, mise à jour disponible ou non. Le résultat s'affiche dans l'onglet **Supervision** de Homepage.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/versions`](../roles/versions) |
| Script | `/usr/local/bin/homelab-versions` (Python, bibliothèque standard) |
| Composants suivis | `/etc/homelab/versions.json`, généré depuis la variable `versions_composants` |
| Exécution | service `homelab-versions` de l'utilisateur `ninetol`, toutes les 6 heures |
| Résultat | `/srv/containers/graphe/www/data/versions.json` |
| Affichage | page `versions.html` dans l'onglet Supervision, résumé dans le groupe Supervision de l'Accueil |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        TIM["homelab-versions.timer<br/>toutes les 6 h"]
        SCR["homelab-versions<br/>script Python"]
        APT["apt-cache policy<br/>paquets système"]
        POD["Conteneurs Podman<br/>commande de version, étiquette"]
        AUP["podman auto-update<br/>--dry-run"]
        JSON[("data/versions.json")]
        PAGE["versions.html<br/>conteneur graphe"]
    end

    GH["API GitHub<br/>dernières releases"]
    HP["Homepage<br/>onglet Supervision"]

    TIM --> SCR
    SCR --> APT
    SCR --> POD
    SCR --> AUP
    SCR -- "HTTPS" --> GH
    SCR --> JSON
    JSON --> PAGE
    PAGE --> HP
    JSON -- "résumé" --> HP
```

1. Toutes les 6 heures, le **minuteur** lance le script d'inventaire, avec l'utilisateur `ninetol` qui fait tourner les conteneurs.
2. Pour le **système** (Ubuntu, noyau, Podman, Tailscale, restic, pilote NVIDIA…), le script compare la version installée à la version disponible dans les dépôts APT. Il compte les paquets en attente de mise à jour et repère un noyau installé mais pas encore actif.
3. Pour les **conteneurs**, il lit la version en service : par une commande exécutée dans le conteneur (`n8n --version`…), ou à défaut par l'étiquette de l'image.
4. Il récupère la **dernière version publiée** de chaque projet sur GitHub. Si l'API ne répond pas, il conserve la dernière valeur connue.
5. Il demande à **podman auto-update** si une nouvelle image est disponible dans le registre, sans l'appliquer.
6. Le résultat est écrit dans `versions.json`, avec un résumé (nombre de composants à jour, à mettre à jour, inconnus). La page `versions.html` affiche le détail par catégorie dans l'onglet Supervision ; la carte « Versions » de l'Accueil affiche le résumé.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Python** (bibliothèque standard) | collecte, comparaison et écriture du résultat |
| **APT** (`apt-cache policy`, `apt list --upgradable`) | versions installées et disponibles des paquets système |
| **Podman** (`exec`, `inspect`, `auto-update --dry-run`) | versions des conteneurs et images en attente |
| **API GitHub** | dernière version publiée de chaque projet |
| **systemd** (minuteur utilisateur) | exécution toutes les 6 heures |
| **nginx** (conteneur graphe) | service de la page et du fichier de résultat |
| **Homepage** | affichage dans l'onglet Supervision |
| **Ansible** | déploiement du script, de la liste des composants et de la page |

## Choix techniques

- **Un état par composant, pas d'action** : l'inventaire informe, il n'installe rien. Chaque nuit, `unattended-upgrades` applique les correctifs de sécurité d'Ubuntu et `podman-auto-update` met à jour les conteneurs. Les autres mises à jour du système se font à la main : aucun rôle Ansible ne les applique.
- **Deux signaux pour les conteneurs** : la release GitHub dit qu'une version existe, `podman auto-update` dit que l'image correspondante est disponible. Une version publiée dont l'image n'existe pas encore est signalée comme telle.
- **Version déduite pour les images minimales** : certaines images (Gatus) ne contiennent ni commande de version ni étiquette. Si `podman auto-update` confirme que l'image en service est la plus récente, sa version est celle de la dernière release ; la page l'indique.
- **Mises à jour système distinguées** : seuls les correctifs de sécurité d'Ubuntu sont appliqués automatiquement. La page indique combien de paquets en attente en relèvent, et ce qui demande un `sudo apt upgrade` (dépôts Tailscale et NVIDIA, mises à jour non liées à la sécurité).
- **Liste des composants dans Ansible** : ajouter un service se fait en ajoutant une entrée à `versions_composants`, sans toucher au script.
- **Composant absent ignoré** : un paquet non installé ou un conteneur inexistant n'apparaît pas dans la page.
- **Toutes les 6 heures** : l'API GitHub sans authentification autorise 60 requêtes par heure, l'inventaire en fait moins de dix par passage.
- **Exécution sous `ninetol`** : les conteneurs sont rootless, seul leur utilisateur peut les interroger. Aucune commande de l'inventaire n'a besoin des droits root.

## Variables

Définies dans [`roles/versions/defaults/main.yml`](../roles/versions/defaults/main.yml), surchargeables dans `group_vars`.

| Variable | Défaut | Rôle |
|---|---|---|
| `versions_frequence` | `6h` | intervalle entre deux inventaires |
| `versions_sortie` | `/srv/containers/graphe/www/data/versions.json` | fichier de résultat |
| `versions_composants` | système + conteneurs du homelab | composants suivis |

Une entrée de `versions_composants` :

| Clé | Utilisation |
|---|---|
| `nom`, `categorie` | affichage |
| `type` | `ubuntu`, `noyau`, `apt` ou `conteneur` |
| `paquet` / `paquet_motif` | type `apt` : nom exact, ou motif(s) pour un nom variable, essayés dans l'ordre (`nvidia-utils-*`) |
| `conteneur` | type `conteneur` : nom du conteneur |
| `commande`, `motif` | commande affichant la version dans le conteneur, expression pour l'extraire (facultatives) |
| `depot` | dépôt GitHub du projet (`organisation/projet`) |

## Déploiement

```bash
ansible-playbook site.yml -K --tags versions,homepage --diff
```

Le rôle lance un premier inventaire et affiche le résultat, composant par composant.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
# Relancer l'inventaire immédiatement
systemctl --user start homelab-versions

# Prochain passage
systemctl --user list-timers homelab-versions.timer

# Journaux
journalctl --user -u homelab-versions -n 30

# Résultat brut
python3 -m json.tool /srv/containers/graphe/www/data/versions.json
```

## Dépannage

**Un conteneur affiche « version non détectée »**
Sa commande de version ne fonctionne pas dans l'image, l'image ne porte pas d'étiquette de version, et sa version ne peut pas être déduite (nouvelle image en attente, ou conteneur sans mise à jour automatique). Tester la commande à la main (`podman exec <conteneur> <commande>`) et l'ajuster dans `versions_composants`. L'état de l'image (« nouvelle image disponible ») reste fiable dans tous les cas.

**« Dernière version inconnue »**
L'API GitHub n'a pas répondu ou la limite de requêtes est atteinte. Le passage suivant réessaie.

**La page reste vide**
Vérifier que le fichier existe et que le service s'est bien exécuté : `journalctl --user -u homelab-versions -n 30`.

## Évolutions prévues

- Alerte ntfy quand une mise à jour reste en attente plusieurs jours.
- Ajout de Caddy à la liste lors de sa mise en place.
