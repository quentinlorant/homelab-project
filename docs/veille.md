# Journal de veille « Le Home-Dino »

Journal de veille informatique publié chaque matin dans Homepage. n8n collecte les articles d'IT-Connect, Ollama les résume et les note sur la carte graphique du serveur, et une page web les met en page comme un quotidien. Aucune donnée ne quitte le serveur, et les vaults Obsidian ne sont jamais touchés.

## En bref

| | |
|---|---|
| Rôles Ansible | [`roles/n8n`](../roles/n8n) (dossier, configuration, purge), [`roles/graphe`](../roles/graphe) (page), [`roles/homepage`](../roles/homepage) (onglet Home-Dino) |
| Workflows | dépôt séparé `n8n-workflow` : édition quotidienne, édition du week-end, notification de midi |
| Sources | les 7 rubriques « Actualités » d'IT-Connect (flux RSS) |
| Analyse | Ollama, modèle `ministral-3:8b`, sur le GPU |
| Données | `/srv/containers/veille` : `config/` (privé), `public/editions/` et `public/images/` |
| Lecture | onglet Home-Dino de Homepage, `http://homelab-project:8090/journal.html` (réseau local et Tailscale, téléphone compris) |
| Rythme | édition du lundi au vendredi à 7 h, édition du week-end le samedi à 7 h, notification à midi |
| Conservation | 14 jours, éditions et images |

## Principe

```mermaid
flowchart LR
    subgraph WEB["Internet"]
        ITC["IT-Connect<br/>7 flux RSS + pages"]
        NTFY["ntfy.sh"]
    end

    subgraph SRV["Serveur homelab-project"]
        subgraph N8N["n8n"]
            QUO["Édition quotidienne<br/>lun.–ven. 7 h"]
            WE["Édition du week-end<br/>sam. 7 h"]
            MIDI["Notification<br/>lun.–sam. 12 h"]
        end
        OLL["Ollama<br/>ministral-3:8b (GPU)"]
        CFG[("veille/config<br/>veille.json (Ansible)")]
        PUB[("veille/public<br/>éditions JSON + images")]
        PURGE["veille-purge.timer<br/>plus de 14 jours"]
        NGX["Serveur web graphe<br/>journal.html"]
        HP["Homepage<br/>onglet Home-Dino"]
    end

    TEL["Téléphone<br/>Tailscale"]

    CFG --> QUO & WE & MIDI
    ITC -- "articles" --> QUO
    QUO <-- "résumé, catégorie, note" --> OLL
    WE <-- "édito de la semaine" --> OLL
    QUO -- "écrit" --> PUB
    WE -- "écrit" --> PUB
    PUB -- "lu par" --> MIDI
    MIDI -- "1 message" --> NTFY --> TEL
    PURGE -- "supprime" --> PUB
    PUB -- "lecture seule" --> NGX --> HP
```

1. **Ansible** dépose la configuration (`veille.json` : flux, poids des catégories, environnement de référence, modèle, sujet ntfy). Les workflows la lisent à chaque lancement : ils ne contiennent aucun secret.
2. **Chaque jour ouvré à 7 h**, n8n lit les 7 flux RSS, supprime les doublons (un même article peut paraître dans plusieurs rubriques) et écarte les articles déjà traités lors des éditions précédentes. L'édition du lundi reprend donc tout ce qui a été publié depuis le vendredi 7 h.
3. Pour chaque article, n8n télécharge la **page complète**, en retire les menus, encarts, publicités et invitations à s'abonner, et récupère l'**image de couverture** (`og:image`), copiée dans `public/images/`.
4. **Ollama** reçoit le texte et renvoie, dans un JSON au format imposé, un **résumé** de 4 à 6 phrases, la **catégorie** et l'**intérêt** de l'article (1 à 5) avec une phrase de justification.
5. n8n calcule le **score** (poids de la catégorie × intérêt), classe les articles, fait rédiger l'**édito du jour**, puis écrit l'édition (`AAAA-MM-JJ.json`) et l'index des éditions.
6. **Le samedi à 7 h**, l'édition du week-end rassemble les éditions de la semaine : édito de la semaine, failles critiques, top 5 et chiffres par catégorie.
7. **À midi**, une seule notification ntfy, à priorité normale, annonce l'édition du jour et son nombre de failles critiques.
8. La page **`journal.html`**, servie par le rôle `graphe` et intégrée dans Homepage, met l'édition en page : la une, puis environ trois articles par page, les articles peu intéressants en brèves à la fin.

## Notation

| Catégorie | Poids |
|---|---|
| Sécurité | 5 |
| Réseau | 4 |
| Linux & auto-hébergement | 4 |
| Cloud & sauvegarde | 3 |
| IA & outils | 3 |
| Actu IT générale | 2 |

| Intérêt | Définition |
|---|---|
| 5 : action requise | faille exploitée ou critique, ou mise à jour urgente, sur un produit de l'environnement de référence |
| 4 : majeur | nouveauté importante sur un outil de l'environnement (nouvelle version, changement cassant) |
| 3 : utile | information ou méthode directement applicable au travail ou au homelab |
| 2 : bon à savoir | actualité du domaine sans impact direct |
| 1 : marginal | intérêt faible pour un ingénieur système et réseau |

Le score va de 1 à 25. Un article **Sécurité noté 5** est une **faille critique** : il apparaît dans l'encart de la une et dans le compteur de la notification. Un article dont le score est inférieur ou égal à 4 passe en **brève**.

## Mise en page

| Page | Disposition |
|---|---|
| 1 : la une | édito, encart des failles critiques, article principal en pleine largeur, deux articles côte à côte |
| 2 | grand article image à gauche, puis deux articles (7/12 et 5/12) |
| 3 | miroir de la page 2 : image à droite, articles du bas inversés |
| 4 | format de la une, sans édito ni encart |
| suivantes | le cycle reprend |
| dernières | brèves (score ≤ 4), jusqu'à 8 par page |

Chaque article indique sa rubrique d'origine, sa catégorie et son score avec son calcul (`Score 25 · 5 × 5`). Un clic sur l'image ou le titre ouvre l'article. Sur téléphone, tout passe sur une colonne et l'on tourne les pages en glissant le doigt. Le sélecteur **Archives** rouvre les éditions des 14 derniers jours. Avec `?apercu=1`, la page affiche la liste compacte utilisée par la tuile de l'accueil de Homepage.

## Outils utilisés

| Outil | Rôle |
|---|---|
| **n8n** | planification, collecte des flux et des pages, enchaînement des traitements, écriture des fichiers |
| **Ollama** (`ministral-3:8b`) | résumés, classement, notation et éditos, en local sur le GPU |
| **IT-Connect** | source des articles (flux RSS des rubriques « Actualités ») |
| **nginx** (rôle `graphe`) | service de la page et des données, en lecture seule |
| **Homepage** | intégration dans l'onglet Home-Dino et tuile Veille de l'accueil |
| **ntfy** | notification de midi sur le téléphone |
| **systemd** | purge quotidienne des éditions de plus de 14 jours |
| **Ansible** | dossiers, configuration, purge et pages |

## Choix techniques

- **Les vaults Obsidian restent hors de portée** : le journal vit dans un dossier dédié, seul dossier visible par n8n (`N8N_RESTRICT_FILE_ACCESS_TO=/veille`).
- **Données en JSON, mise en page dans le navigateur** : n8n produit des fichiers simples (une édition par jour, un index) ; toute la présentation est dans `journal.html`. Changer l'apparence ne demande pas de toucher aux workflows.
- **Réponse d'Ollama au format imposé** : la demande contient un schéma JSON (catégorie limitée à la liste, intérêt entier de 1 à 5). Si l'analyse échoue, l'article est publié avec l'extrait du flux et une note minimale, sans bloquer l'édition.
- **Page complète plutôt qu'extrait RSS** : les flux d'IT-Connect ne contiennent qu'une phrase ; le résumé s'appuie sur l'article entier, nettoyé avant l'envoi à Ollama.
- **Images copiées sur le serveur** : affichage rapide via Tailscale, aucun appel à des sites tiers à l'ouverture du journal, images toujours disponibles pendant 14 jours.
- **Dédoublonnage persistant** (nœud *Remove Duplicates*, historique conservé par n8n) : un article n'est traité qu'une fois, même s'il reste plusieurs jours dans les flux.
- **Index écrit en dernier** : la page ne pointe jamais vers une édition pas encore écrite.
- **Texte affiché sans `innerHTML`** : titres et résumés viennent du web et d'un modèle de langage ; la page les insère uniquement comme texte.
- **Une seule notification, à midi** : pas d'alerte à 7 h ni de rafale de messages.

## Variables

Définies dans [`roles/n8n/defaults/main.yml`](../roles/n8n/defaults/main.yml), déposées dans `/srv/containers/veille/config/veille.json`.

| Variable | Défaut | Rôle |
|---|---|---|
| `n8n_veille_flux` | 7 rubriques d'IT-Connect | flux suivis (source, rubrique, adresse) |
| `n8n_veille_categories` | voir « Notation » | poids de chaque catégorie |
| `n8n_veille_environnement` | Fortinet, Veeam, Ubuntu, Debian, Arch Linux, Podman, Ansible, Tailscale, n8n, Ollama, AWS, Linux | produits de référence pour la note d'intérêt |
| `n8n_veille_seuil_breve` | `4` | score maximal d'une brève |
| `n8n_veille_retention_jours` | `14` | conservation des éditions et images |
| `n8n_veille_ollama_url` | `http://host.containers.internal:11434` | API Ollama vue depuis n8n |
| `n8n_veille_modele` | `ministral-3:8b` | modèle de rédaction |
| `n8n_veille_contexte` | `8192` | taille de contexte demandée |
| `n8n_veille_journal_url` | `http://<hostname>:8090/journal.html` | lien ouvert par la notification |
| `n8n_veille_ntfy_url` | `https://ntfy.sh` | serveur ntfy ; sujet : `vault_ntfy_topic` |
| `graphe_journal_dir` | `/srv/containers/veille/public` | dossier servi sous `/journal-data/` |

## Déploiement

```bash
# Dossier, configuration, purge, page et intégration Homepage
ansible-playbook site.yml -K --tags n8n,graphe,homepage --diff
```

Puis importer les trois workflows du dépôt `n8n-workflow` et les publier (bouton **Publish**) (voir [docs/n8n.md](n8n.md), « Import et export des workflows »). Pour une première édition sans attendre 7 h, ouvrir le workflow « édition quotidienne » et cliquer sur **Execute workflow**.

## Exploitation

```bash
# Éditions produites et index
ls -lt /srv/containers/veille/public/editions | head
python3 -m json.tool /srv/containers/veille/public/editions/index.json

# Purge
systemctl --user list-timers veille-purge.timer
systemctl --user start veille-purge.service
```

Les exécutions et leurs éventuelles erreurs se consultent dans n8n, menu **Executions** de chaque workflow.

## Sauvegarde

Tout est sous `/srv`, donc dans la sauvegarde restic. La configuration se recrée avec Ansible ; les éditions ne valent que 14 jours. L'historique de dédoublonnage est dans la base de n8n (`/srv/containers/n8n`).

## Dépannage

**Aucune édition ce matin**
Ouvrir n8n, workflow « édition quotidienne », onglet **Executions**. Sans nouvel article depuis la veille, le workflow s'arrête normalement après le dédoublonnage, et aucune édition n'est publiée.

**Les résumés reprennent l'extrait du flux**
Ollama n'a pas répondu : `systemctl --user status ollama`, puis le test de [docs/ollama.md](ollama.md), « n8n ne joint pas Ollama ».

**`The file "/veille/…" is not writable`**
Le rôle n8n n'a pas été redéployé : la variable `N8N_RESTRICT_FILE_ACCESS_TO` manque (`systemctl --user cat n8n | grep RESTRICT`).

**La page affiche « Aucune édition pour le moment »**
Vérifier que le serveur web voit les fichiers : `curl -s http://127.0.0.1:8090/journal-data/editions/index.json`. Sinon, redéployer le rôle `graphe` (montage `journal-data`).

**Pas de notification à midi**
L'édition du jour n'existe pas, ou le sujet ntfy est faux : vérifier `ntfy.sujet` dans `veille.json` et l'exécution du workflow « notification de midi ».

## Évolutions prévues

- Nouvelles sources : CERT-FR, avis des éditeurs (Fortinet, Ubuntu, AWS, Veeam), LinuxFr, selfh.st.
- Rubrique « Le tuto du jour » à partir des tutoriels d'IT-Connect.
- Adresse en HTTPS avec Caddy et le futur nom de domaine.
