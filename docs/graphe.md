# Graphe des vaults

Représentation en 3D des vaults Obsidian : chaque note est une sphère, chaque lien entre deux notes un trait. Le graphe est reconstruit à partir des fichiers du serveur et consultable depuis un navigateur, sans ouvrir Obsidian.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/graphe`](../roles/graphe) |
| Générateur | script Python sans dépendance, lancé par un minuteur systemd utilisateur |
| Fréquence | toutes les 15 minutes, et 2 minutes après le démarrage |
| Affichage | page statique utilisant la bibliothèque **3d-force-graph** (WebGL) |
| Serveur web | `nginx:alpine`, Podman **rootless**, réseau de l'hôte, service généré par **Quadlet** ; sert aussi le journal de veille et les pages supervision, sauvegardes et ressources |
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
5. **La page web** charge ces fichiers et dessine le graphe : taille des sphères selon le nombre de liens, couleur selon le dossier, particules qui suivent le sens des liens au survol et sur la note sélectionnée, rotation lente au repos.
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
| `graphe_historique_port` | `61209` | port local du collecteur d'historique des ressources |
| `graphe_historique_duree` | `300` | durée d'historique gardée en mémoire, en secondes |

## Déploiement

```bash
ansible-playbook site.yml -K --tags graphe,homepage --diff
```

Le rôle `homepage` est inclus pour ajouter la tuile du graphe au tableau de bord.

### Utilisation de la page

- **Faire glisser** pour tourner, **molette** pour zoomer, **clic droit** pour déplacer.
- **Survoler** une sphère : titre, dossier, nombre de liens, tags, et mise en évidence de ses voisins.
- **Cliquer** une sphère : la caméra zoome dessus, une fiche reste affichée (titre, dossier, liens, tags et liste des notes liées, cliquables) et ses liens restent mis en évidence. **Clic sur le fond**, **Échap** ou la croix de la fiche : retour à la vue d'ensemble.
- **Au repos**, le graphe tourne lentement sur lui-même (un tour en 90 secondes). La rotation s'arrête dès qu'une sphère est survolée ou sélectionnée, ou qu'on manipule le graphe, et reprend après 6 secondes sans action.
- **Rechercher** une note par son titre dans le champ prévu.
- `?vault=knight` dans l'adresse ouvre directement un vault ; `?embed=1` masque le panneau et `?transparent=1` rend le fond transparent, pour une intégration dans une autre page (Homepage).

### Page Ressources

La page `ressources.html` dessine en vagues (courbes lissées, aires en dégradé) le processeur, la mémoire, la bande passante entrante et sortante, la température et l'occupation des disques, sur une fenêtre de 90 secondes (paramètre `fenetre` de l'adresse) qui glisse en continu, à environ 8 pixels par seconde, pré-remplie à l'ouverture par l'historique des 5 dernières minutes que garde en mémoire le service `ressources-historique` (collecteur Python, aucune écriture sur disque, servi par le relais `/ressources/historique`) ; les vagues s'estompent en fondu sur le bord gauche ; les mesures, relevées toutes les 2 secondes, sont moyennées par tranches de 3 secondes, lissées (moyenne pondérée sur 5 tranches) puis tracées en splines de Catmull-Rom, ce qui donne des vagues même avec des valeurs par paliers ; les courbes défilent en continu (redessinées à chaque image), les échelles s'adaptent progressivement aux valeurs et le débit réseau est calculé à partir des compteurs cumulés de l'interface. Le GPU apparaît automatiquement dès que Glances le détecte. La page lit les listes au format de Glances 5 (`{"data": [...]}`) comme de Glances 4. Les mesures passent par un **relais filtré** du serveur web (`/glances/…`, configuration `nginx.conf`) : seules les routes listées dans `graphe_glances_plugins` sont transmises, en lecture seule. Le serveur web utilise pour cela le réseau de l'hôte (`Network=host`).

### Page de supervision

Un second minuteur (`supervision-export.timer`) exporte chaque minute l'état de Gatus (`/api/v1/endpoints/statuses`) vers `data/supervision.json`. La page `supervision.html` l'affiche dans le style du tableau de bord : synthèse, barres d'historique par contrôle, temps de réponse, conditions en échec. Homepage l'intègre dans l'onglet Supervision.

### Journal de veille

La page `journal.html` affiche « Le Home-Dino », le journal produit par n8n. Le serveur web monte en lecture seule le dossier public de la veille (`graphe_journal_dir`, `/srv/containers/veille/public`) sous `/journal-data/` : éditions toujours relues (`no-store`), images gardées une semaine par le navigateur. Détails : [docs/veille.md](veille.md).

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

**Une mise à jour de page n'apparaît pas**
Les pages sont servies avec `Cache-Control: no-cache` pour forcer leur revérification. Après un changement de configuration du serveur web, ouvrir une fois la page directement (`http://homelab-project:8090/<page>.html`) et forcer le rechargement (Ctrl+Maj+R).

**Page vide ou noire**
La bibliothèque n'a pas pu être chargée depuis unpkg.com : vérifier l'accès à Internet du navigateur, puis la console de développement (F12).

**Une note n'apparaît pas**
Vérifier qu'elle porte l'extension `.md` et qu'elle n'est pas dans un dossier caché.

## Évolutions prévues

- Coloration par tag au choix, en plus de la coloration par dossier.
- Bibliothèque servie localement, pour un fonctionnement sans Internet.
