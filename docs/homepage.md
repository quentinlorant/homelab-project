# Homepage

Tableau de bord du homelab : point d'entrée unique vers les services, avec leur état, les ressources du serveur et quelques informations pratiques. C'est la seule interface graphique transverse du projet ; les actions d'administration passent par SSH et Ansible.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/homepage`](../roles/homepage) |
| Image | `ghcr.io/gethomepage/homepage:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Réseau | réseau de l'hôte (`Network=host`) |
| Accès | `http://homelab-project:3000` (réseau local et Tailscale) |
| Configuration | `/srv/containers/homepage/config`, **générée par Ansible** |
| Mise à jour | automatique, via `podman-auto-update.timer` |

## Principe

```mermaid
flowchart LR
    subgraph PC["Poste de contrôle"]
        ANS["Ansible<br/>roles/homepage"]
    end

    subgraph SRV["Serveur homelab-project"]
        CFG[("/srv/containers/homepage/config<br/>settings · services · widgets<br/>docker · bookmarks<br/>custom.css · custom.js")]
        HP["Homepage<br/>conteneur rootless"]
        SOCK["Socket API Podman"]
        N8N["n8n :5678"]
        STS["Syncthing :8384"]
        DISK[("/ et /srv")]
    end

    NAV["Navigateur<br/>LAN ou Tailscale"]
    EXT["Open-Meteo · liens externes"]

    ANS -- "génère les fichiers" --> CFG
    CFG -- "rechargement automatique" --> HP
    SOCK -- "état et statistiques<br/>des conteneurs" --> HP
    HP -- "siteMonitor" --> N8N
    HP -- "siteMonitor" --> STS
    DISK -- "occupation" --> HP
    EXT --> HP
    NAV -- "port 3000" --> HP
```

1. **Ansible génère les sept fichiers de configuration** à partir de modèles : apparence (`settings.yaml`), tuiles des services (`services.yaml`), widgets d'en-tête (`widgets.yaml`), source des conteneurs (`docker.yaml`), favoris (`bookmarks.yaml`), styles (`custom.css`) et comportements ajoutés (`custom.js`).
2. **Homepage recharge ces fichiers à chaud** : une modification de la configuration ne nécessite pas de redémarrage.
3. **L'état des conteneurs** (en marche, arrêté, CPU, mémoire) provient du **socket API de Podman**, compatible avec l'API Docker.
4. **La disponibilité de chaque service** est testée par `siteMonitor`, qui interroge directement son point de santé (`/healthz` pour n8n, `/rest/noauth/health` pour Syncthing).
5. **Les widgets d'en-tête** affichent les ressources du serveur, l'occupation des deux disques, la météo, la date et une barre de recherche.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Homepage** | tableau de bord statique, configuré en YAML |
| **Podman** (rootless) + **Quadlet** | exécution du conteneur, piloté par systemd |
| **Socket API Podman** | état et statistiques des conteneurs |
| **Open-Meteo** | météo, sans clé d'API |
| **Dashboard Icons** | logos des services, téléchargés par Ansible et servis localement |
| **Ansible** | génération de la configuration et déploiement |

## Organisation de la page

La page est organisée en **six onglets**. L'en-tête (ressources, météo, date, recherche) reste visible sur chacun.

| Onglet | Contenu |
|---|---|
| Accueil | synthèse Gatus, services, aperçu du graphe et du journal de veille, accès rapides, favoris |
| Supervision | page de supervision maison : état de chaque contrôle Gatus, barres d'historique, temps de réponse |
| Ressources | page maison : vagues du processeur, de la mémoire, de la bande passante et de la température, jauges des disques, GPU dès qu'il est détecté ([Glances](glances.md)) |
| Sauvegardes | état de la dernière sauvegarde, instantanés récents, taille du dépôt, espace libre ([Sauvegarde](sauvegarde.md)) |
| Home-Dino | journal « Le Home-Dino » ([Veille](veille.md)) |
| Graphe | graphe 3D de tous les vaults, avec recherche |

Les onglets sont définis dans `settings.yaml` : chaque groupe de services est rattaché à un onglet (`tab`), et l'ordre des groupes fixe l'ordre des onglets. Les cadres intégrés en plein format (adresse contenant `grand=1`) sont agrandis par `custom.css`, et `custom.js` ajoute une icône Tabler devant chaque onglet (variable `homepage_onglets_icones`).

**Apparence** : thème sombre, cartes en verre dépoli (`cardBlur: lg`) posées sur un fond abstrait (`files/fond.svg`), titres de groupes sans bordure (`headerStyle: clean`), grille de deux colonnes (`maxGroupColumns: 2`).

## Choix techniques

- **Fond déjà assombri dans l'image** : le flou des cartes (`cardBlur`) est incompatible avec les filtres de luminosité et de flou du fond ; l'image SVG intègre donc directement son voile sombre. Format vectoriel : quelques kilo-octets, net à toutes les résolutions.
- **Fond animé « Ondes »** : un nid d'abeilles discret sur fond nuit tirant sur le vert ; toutes les 1,4 à 3,2 secondes, une goutte tombe à un endroit au hasard et un anneau lumineux, suivi d'un second plus faible, s'étend en s'atténuant. Chaque hexagone s'allume en dégradé : la lumière est calculée à chacun de ses sommets, l'arête atteinte en premier s'éclaire d'abord, puis la lumière glisse sur le contour et s'éteint dans le même ordre ; l'hexagone se dilate légèrement au passage. Couleurs vertes et cuivre, trois halos flous qui dérivent, voile et grain. Le dessin se fait sur une toile (canvas) : traits nets, lueur néon calculée sur une copie floutée à demi-résolution. L'animation s'arrête quand l'onglet est caché ou si le système demande de réduire les animations. Réglages : `homepage_fond_couleurs`, `homepage_fond_ondes_intervalle`, `homepage_fond_ondes_vitesse` ; `homepage_fond_anime: false` rétablit l'image fixe.
- **Météo cliquable** : un clic sur la météo ouvre les prévisions de la semaine de Météo-France pour Chambéry (`homepage_weather_lien`).
- **Barre du haut stable** : chaque bloc de mesures garde la plus grande largeur qu'il a atteinte (`custom.js`), si bien qu'un chiffre qui s'allonge ne décale plus le reste ; la mémoire est remise à zéro quand la fenêtre change de taille.
- **Recherche** : champ en verre dépoli avec une loupe grise, comme les autres icônes ; le logo du moteur (DuckDuckGo), inutile avec un seul moteur, est masqué.
- **Menu latéral repliable** : sur un écran de plus de 1 024 pixels, `custom.css` transforme la barre d'onglets de Homepage en colonne fixe à gauche, en verre dépoli. `custom.js` y ajoute le titre et un bouton qui réduit le menu à ses icônes ; l'état est mémorisé dans le navigateur. Survol signalé par un léger décalage, onglet actif en couleur franche avec un repère vertical. Sur un écran moyen (demi-écran, tablette), les onglets restent en haut ; sur un téléphone (640 pixels ou moins), ils forment une barre fixée en bas de l'écran, icône au-dessus du nom. Largeurs réglables par `homepage_menu_largeur` et `homepage_menu_largeur_replie`.
- **Logos hébergés par Homepage** : Ansible télécharge une fois les logos des services dans `images/logos/`. Le navigateur n'a plus besoin de les chercher sur un site externe, ce qui évite les logos manquants sur certains appareils. Homepage ne sert que les images présentes à son démarrage : l'ajout d'un logo le redémarre.
- **Hauteur des pages intégrées adaptée à leur contenu** : chaque page transmet la hauteur de son contenu à Homepage (`postMessage`), et le cadre prend cette hauteur. Sur un téléphone ou une fenêtre réduite, où les cartes passent sur une colonne, tout reste visible et la page défile normalement. Seuls les messages venant du serveur des pages intégrées sont pris en compte. Le graphe 3D garde une hauteur fixe.
- **Pages maison pour la supervision et les ressources** : les widgets natifs (graphiques Glances, cadre Gatus) étaient trop limités visuellement ; les pages dédiées gardent la même apparence que le tableau de bord.
- **Pages intégrées par le widget iFrame** : statut Gatus, graphe, journal de veille, versions et sauvegardes. Quand on tourne une page du journal, celui-ci demande à Homepage de revenir à son début (message `homelab-haut`).
- **Graphe et journal intégrés par le widget iFrame** : les deux pages sont servies par le rôle `graphe`. Le paramètre `transparent=1` rend le fond du graphe transparent pour laisser voir le verre dépoli, `embed=1` masque ses contrôles.

- **Configuration entièrement générée par Ansible** : le tableau de bord est versionné et reproductible. Une modification faite à la main sur le serveur est écrasée au déploiement suivant ; elle se fait dans les modèles du rôle.
- **`Network=host`** : Homepage joint les services locaux sur `127.0.0.1`, sans dépendre de la résolution de noms ni du réseau du conteneur.
- **`HOSTNAME=0.0.0.0`** : force l'écoute sur toutes les interfaces. Avec le réseau de l'hôte, la variable `HOSTNAME` hériterait sinon du nom de la machine, et l'application n'écouterait plus que sur l'adresse locale associée.
- **`HOMEPAGE_ALLOWED_HOSTS`** : liste des adresses autorisées (nom de la machine, IP locale, IP Tailscale), calculée par Ansible à partir des faits de la machine.
- **Socket Podman monté en lecture seule** : le montage `:ro` empêche de modifier le fichier, mais l'API reste pleinement utilisable. Le tableau de bord n'est donc exposé qu'au réseau local et à Tailscale. Un proxy de socket filtrant les appels est envisagé.
- **`/srv` monté en lecture seule** : uniquement pour l'indicateur d'occupation du disque de données.

## Variables

Définies dans [`roles/homepage/defaults/main.yml`](../roles/homepage/defaults/main.yml).

| Variable | Défaut | Rôle |
|---|---|---|
| `homepage_image` | `ghcr.io/gethomepage/homepage:latest` | image du conteneur |
| `homepage_port` | `3000` | port d'écoute |
| `homepage_allowed_hosts` | nom, IP locale, IP Tailscale | adresses autorisées |
| `homepage_title` | `Homelab` | titre de la page |
| `homepage_theme` / `homepage_color` | `dark` / `slate` | apparence |
| `homepage_background` | `/images/fond.svg` | image de fond (dossier `files/` du rôle) |
| `homepage_card_blur` | `lg` | intensité du verre dépoli |
| `homepage_graphe_url` | `http://<hostname>:8090` | pages du graphe et du journal de veille |
| `homepage_obsidian_vault` | `pro` | nom du vault Obsidian sur le poste |
| `homepage_net_iface` | interface par défaut | interface affichée sur la page Ressources |
| `homepage_sensor` | `Package id 0` | sonde de température affichée |
| `homepage_box_url` | passerelle détectée | administration de la box |
| `homepage_weather_label` | `Chambéry` | libellé de la météo |
| `homepage_weather_latitude` / `_longitude` | `45.5646` / `5.9178` | position de la météo |

## Déploiement

```bash
ansible-playbook site.yml -K --tags homepage --diff
```

### Ajouter un service au tableau de bord

1. Ajouter une entrée dans [`services.yaml.j2`](../roles/homepage/templates/config/services.yaml.j2) : nom, icône, lien, description, et si possible `siteMonitor` et `container`.
2. Relancer le rôle : la page se met à jour sans redémarrage.

Pour un logo du projet *Dashboard Icons*, ajouter son nom à `homepage_logos` puis l'utiliser avec `icon: /images/logos/<service>.png`. Les icônes Material Design (`mdi-<nom>`) s'utilisent directement.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
systemctl --user status homepage
podman logs -f homepage
systemctl --user restart homepage
```

## Sauvegarde

Rien d'indispensable : la configuration est entièrement reconstruite par Ansible.

## Dépannage

**« Host validation failed »**
L'adresse utilisée dans le navigateur ne figure pas dans `homepage_allowed_hosts`. L'adresse refusée apparaît dans `podman logs homepage` : l'ajouter à la variable et relancer le rôle.

**Conteneurs affichés comme inconnus**
Vérifier que le socket Podman est actif : `systemctl --user status podman.socket`.

**Une tuile reste rouge**
Tester le point de santé depuis le serveur, par exemple `curl -s http://127.0.0.1:5678/healthz`.

## Évolutions prévues

- Accès en HTTPS avec un nom de domaine, derrière **Caddy**.
