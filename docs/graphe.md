# Graphe des vaults

Représentation en 3D des vaults Obsidian : chaque note est une sphère, chaque lien entre deux notes un trait. Le graphe est reconstruit à partir des fichiers du serveur et consultable depuis un navigateur, sans ouvrir Obsidian.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/graphe`](../roles/graphe) |
| Générateur | script Python sans dépendance, lancé par un minuteur systemd utilisateur |
| Fréquence | toutes les 15 minutes, et 2 minutes après le démarrage |
| Affichage | page statique utilisant la bibliothèque **3d-force-graph** (WebGL) |
| Serveur web | `nginx:alpine`, Podman **rootless**, service généré par **Quadlet** |
| Accès | `http://homelab-project:8090` (réseau local et Tailscale) |
| Données exportées | titres, dossiers, tags et liens — **jamais le contenu des notes** |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        PRO[("/srv/vaults/pro")]
        KNI[("/srv/vaults/knight")]
        TIM["vault-graph.timer<br/>toutes les 15 min"]
        GEN["vault_graph.py<br/>analyse des notes"]
        DAT[("/srv/containers/graphe/www/data<br/>index.json · pro.json · knight.json")]
        WEB["nginx<br/>conteneur rootless, lecture seule"]
    end

    NAV["Navigateur<br/>page 3D"]
    CDN["unpkg.com<br/>3d-force-graph"]
    HP["Homepage<br/>tuile du graphe"]

    TIM -- "déclenche" --> GEN
    PRO -- "lecture" --> GEN
    KNI -- "lecture" --> GEN
    GEN -- "écriture atomique" --> DAT
    DAT --> WEB
    WEB -- "port 8090" --> NAV
    CDN -- "bibliothèque" --> NAV
    HP -- "lien" --> NAV
```

1. **Le minuteur systemd** lance le générateur toutes les 15 minutes, ainsi que 2 minutes après le démarrage du serveur.
2. **Le générateur parcourt chaque vault** et relève, pour chaque note : son titre, son dossier de premier niveau, ses tags et les liens qu'elle contient.
3. **Les liens sont résolus comme dans Obsidian** : par nom de note, ou par chemin quand il est précisé. Un lien vers une note qui n'existe pas encore crée une sphère grise « note à créer ».
4. **Un fichier JSON par vault** est écrit de façon atomique dans le dossier servi par nginx, ainsi qu'un index des vaults disponibles.
5. **La page web** charge ces fichiers et dessine le graphe : taille des sphères selon le nombre de liens, couleur selon le dossier, particules qui suivent le sens des liens au survol.
6. **Homepage** propose une tuile qui ouvre le graphe.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Python 3** (bibliothèque standard) | analyse des notes et production des fichiers JSON |
| **systemd** (minuteur utilisateur) | régénération périodique |
| **3d-force-graph** (three.js, WebGL) | rendu 3D interactif dans le navigateur |
| **nginx** | service des fichiers statiques |
| **Podman** (rootless) + **Quadlet** | exécution du serveur web, piloté par systemd |
| **Ansible** | déploiement du générateur, de la page et du serveur |

## Ce que le générateur reconnaît

| Syntaxe dans une note | Effet |
|---|---|
| `[[Podman]]` | lien vers la note « Podman » |
| `[[Podman\|texte affiché]]` | lien, le texte affiché est ignoré |
| `[[Podman#Installation]]` | lien vers la note, la section est ignorée |
| `![[Podman]]` | intégration d'une note : compte comme un lien |
| `[texte](Réseau/DNS.md)` | lien Markdown vers une note |
| `![[schema.png]]`, liens `https://…` | ignorés (pièces jointes et pages web) |
| `tags:` dans l'en-tête, `#reseau` dans le texte | tags de la note (affichés au survol) |
| liens dans un bloc de code | ignorés |

Les dossiers cachés (`.obsidian`, `.stversions` de Syncthing, `.trash`, `.git`) ne sont pas parcourus.

## Choix techniques

- **Un graphe par vault** : les vaults ne sont jamais mélangés, conformément à leur séparation dans le reste du projet.
- **Aucun contenu exporté** : seuls les titres, dossiers, tags et liens quittent les vaults. Les fichiers produits sont lisibles par le serveur web, pas les notes.
- **Générateur sur l'hôte, sans dépendance** : la bibliothèque standard de Python suffit, aucune image ni paquet supplémentaire n'est nécessaire.
- **Écriture atomique** : chaque fichier est écrit sous un nom temporaire puis renommé, la page ne lit jamais un fichier incomplet.
- **Serveur web en lecture seule** (`:ro`) : nginx peut servir les fichiers mais pas les modifier.
- **Bibliothèque chargée depuis unpkg** : la page reste un simple fichier statique. Elle nécessite un accès à Internet côté navigateur.

## Variables

Définies dans [`roles/graphe/defaults/main.yml`](../roles/graphe/defaults/main.yml).

| Variable | Défaut | Rôle |
|---|---|---|
| `graphe_image` | `docker.io/library/nginx:alpine` | serveur web |
| `graphe_port` | `8090` | port publié |
| `graphe_www_dir` | `/srv/containers/graphe/www` | page et données servies |
| `graphe_vaults_root` | `/srv/vaults` | dossier parent des vaults |
| `graphe_vaults` | `pro`, `knight` | vaults représentés (identifiant et libellé) |
| `graphe_schedule` | `*:0/15` | fréquence de régénération (`OnCalendar`) |

## Déploiement

```bash
ansible-playbook site.yml -K --tags graphe,homepage --diff
```

Le rôle `homepage` est inclus pour ajouter la tuile du graphe au tableau de bord.

### Utilisation de la page

- **Faire glisser** pour tourner, **molette** pour zoomer, **clic droit** pour déplacer.
- **Survoler** une sphère : titre, dossier, nombre de liens, tags, et mise en évidence de ses voisins.
- **Cliquer** une sphère : la caméra se centre dessus.
- **Rechercher** une note par son titre dans le champ prévu.
- `?vault=knight` dans l'adresse ouvre directement un vault ; `?embed=1` masque le panneau, pour une intégration dans une autre page.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
# Générer immédiatement
systemctl --user start vault-graph.service
journalctl --user -u vault-graph -n 20      # résumé : notes et liens par vault

# Prochaine exécution planifiée
systemctl --user list-timers vault-graph.timer

# Serveur web
systemctl --user status graphe
podman logs -f graphe
```

## Sauvegarde

Rien à sauvegarder : les données sont recalculées à partir des vaults.

## Dépannage

**« Données du graphe introuvables »**
Le générateur n'a pas encore tourné ou a échoué : `journalctl --user -u vault-graph -n 50`.

**Page vide ou noire**
La bibliothèque n'a pas pu être chargée depuis unpkg.com : vérifier l'accès à Internet du navigateur, puis la console de développement (F12).

**Une note n'apparaît pas**
Vérifier qu'elle porte l'extension `.md` et qu'elle n'est pas dans un dossier caché.

## Évolutions prévues

- Intégration directe du graphe dans Homepage (cadre intégré, mode `embed`).
- Coloration par tag au choix, en plus de la coloration par dossier.
- Bibliothèque servie localement, pour un fonctionnement sans Internet.
