# Ollama

Moteur de modèles de langage exécutés en local, sur la carte graphique du serveur. Il fournit une API utilisée par n8n (analyse, notation et résumés du journal de veille). La recherche par le sens dans les notes Obsidian est prévue : le modèle d'embeddings est déjà installé, mais Obsidian n'y est pas encore relié. Aucune donnée ne quitte le serveur.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/ollama`](../roles/ollama) |
| Image | `docker.io/ollama/ollama:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Calcul | NVIDIA GeForce RTX 4060, 8 Go (rôle [`nvidia`](nvidia.md)) |
| Accès | API `http://homelab-project:11434`, depuis le serveur et via Tailscale uniquement |
| Depuis n8n | `http://host.containers.internal:11434` |
| Données | `/srv/containers/ollama` (modèles téléchargés) |
| Modèle de rédaction | `ministral-3:8b` (Mistral AI, 6 Go) |
| Modèle d'embeddings | `qwen3-embedding:0.6b` (multilingue, 639 Mo) |
| Supervision | point de contrôle `Ollama` dans Gatus |
| Mise à jour | automatique, via `podman-auto-update.timer` |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        N8N["n8n<br/>journal de veille"]
        subgraph CTR["Conteneur Ollama"]
            API["API<br/>port 11434"]
            RED["ministral-3:8b<br/>rédaction"]
            EMB["qwen3-embedding:0.6b<br/>embeddings"]
        end
        GPU["RTX 4060<br/>8 Go"]
        DAT[("/srv/containers/ollama<br/>modèles")]
        UFW{"UFW<br/>réseau local refusé"}
    end

    subgraph PC["PC (Tailscale)"]
        OBS["Obsidian<br/>recherche dans les notes (prévu)"]
    end

    LAN["Autres appareils<br/>du réseau local"]

    N8N -- "host.containers.internal" --> API
    OBS -. "tailscale0 (prévu)" .-> API
    LAN -. "bloqué" .-> UFW
    API --> RED
    API --> EMB
    RED --> GPU
    EMB --> GPU
    CTR <--> DAT
```

1. **Ansible** télécharge l'image et dépose le fichier **Quadlet** `ollama.container`, qui donne au conteneur l'accès à la carte graphique par **CDI** (`AddDevice=nvidia.com/gpu=all`).
2. Au premier déploiement, Ansible **télécharge les modèles** absents dans `/srv/containers/ollama`. Les déploiements suivants ne téléchargent que les modèles ajoutés à la liste.
3. **n8n** appelle l'API en interne, par le nom `host.containers.internal` qui désigne le serveur depuis un conteneur.
4. **Obsidian** *(prévu)*, sur le PC, appellera l'API via **Tailscale**, à la maison comme à l'extérieur. L'accès réseau est déjà ouvert ; il reste à installer et à régler l'extension de recherche.
5. Les autres appareils du réseau local sont **bloqués par le pare-feu** : l'API n'a pas d'authentification.
6. À la première requête, le modèle demandé est **chargé dans la mémoire de la carte graphique**. Il y reste 10 minutes après la dernière requête, puis il est libéré.
7. Ansible termine par un **test réel** : une génération de texte, un calcul d'embeddings, la vérification que le modèle tourne bien sur la carte graphique et que n8n joint l'API.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Ollama** | téléchargement, chargement et exécution des modèles, API HTTP |
| **Ministral 3 8B** (Mistral AI) | rédaction en français : résumés, mise en forme de notes |
| **Qwen3 Embedding 0.6B** | conversion d'un texte en vecteur, pour la recherche par le sens *(prévue)* |
| **NVIDIA Container Toolkit / CDI** | accès du conteneur rootless à la carte graphique |
| **Podman** (rootless) + **Quadlet** | exécution du conteneur, piloté par systemd |
| **UFW** | refus de l'API au réseau local, ouverture sur l'interface Tailscale |
| **Gatus** | supervision de l'API et alerte ntfy en cas de panne |
| **Ansible** | déploiement, téléchargement des modèles et tests |

## Choix techniques

- **Modèles dimensionnés pour 8 Go de mémoire graphique** : un modèle de 7 à 9 milliards de paramètres, quantifié sur 4 bits, tient entièrement dans la carte et reste rapide. Au-delà, une partie du modèle passe en mémoire vive et la vitesse chute fortement.
- **Ministral 3 8B pour la rédaction** : modèle de Mistral AI, entraîné sur un corpus riche en français, sous licence Apache 2.0. La priorité retenue est la qualité du français.
- **Un seul modèle de rédaction** : analyse des articles, édito du jour et édito de la semaine utilisent le même modèle ; seules les consignes changent. Un seul téléchargement, une seule empreinte mémoire.
- **Qwen3 Embedding 0.6B pour la recherche** : multilingue, léger (639 Mo) et meilleur que `bge-m3` sur les jeux de test de recherche. Il peut cohabiter avec le modèle de rédaction dans la carte.
- **Pas d'interface de discussion** : Homepage reste la seule interface du homelab. Ollama n'expose qu'une API.
- **Accès restreint au serveur et à Tailscale** : Ollama écoute sur toutes les interfaces (`Network=host`), mais le pare-feu refuse les connexions entrantes par défaut. Seule l'interface Tailscale est ouverte (rôle `tailscale`), et aucune règle n'ouvre le port 11434 au réseau local.
- **Contexte de 8 192 jetons** : suffisant pour résumer un article ou une note de séance. Le cache de contexte est quantifié (`q8_0`) et l'attention optimisée (*flash attention*) est activée, ce qui réduit la mémoire nécessaire.
- **Une requête à la fois** (`OLLAMA_NUM_PARALLEL=1`) : chaque requête parallèle réserve sa propre mémoire de contexte. Les traitements de n8n sont séquentiels, le parallélisme n'apporte rien ici.
- **Image officielle basée sur Ubuntu** : elle peut charger la bibliothèque NVIDIA injectée par CDI, compilée pour glibc (voir [docs/glances.md](glances.md) pour le cas d'une image Alpine).

## Variables

Définies dans [`roles/ollama/defaults/main.yml`](../roles/ollama/defaults/main.yml), surchargeables dans `group_vars`.

| Variable | Défaut | Rôle |
|---|---|---|
| `ollama_image` | `docker.io/ollama/ollama:latest` | image du conteneur |
| `ollama_port` | `11434` | port de l'API |
| `ollama_data_dir` | `/srv/containers/ollama` | modèles téléchargés |
| `ollama_gpu` | valeur de `homelab_gpu_nvidia` | accès à la carte graphique |
| `ollama_modele_redaction` | `ministral-3:8b` | modèle de rédaction |
| `ollama_modele_embeddings` | `qwen3-embedding:0.6b` | modèle d'embeddings |
| `ollama_modeles` | les deux précédents | modèles téléchargés par Ansible |
| `ollama_contexte` | `8192` | taille de contexte par défaut, en jetons |
| `ollama_garder_en_memoire` | `10m` | maintien d'un modèle chargé après la dernière requête |
| `ollama_requetes_paralleles` | `1` | requêtes traitées simultanément |

## Déploiement

```bash
ansible-playbook site.yml -K --tags ollama,gatus --diff
```

Le premier déploiement télécharge l'image puis les modèles, soit environ 10 Go : compter plusieurs minutes. Le rôle `gatus` ajoute le point de contrôle de l'API.

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
# État du service
systemctl --user status ollama
podman logs -f ollama

# Modèles téléchargés, modèles chargés (colonne PROCESSOR : 100% GPU attendu)
podman exec ollama ollama list
podman exec ollama ollama ps

# Essai en ligne de commande
podman exec -it ollama ollama run ministral-3:8b "Résume en une phrase : ..."

# Essai par l'API
curl -s http://127.0.0.1:11434/api/generate \
  -d '{"model":"ministral-3:8b","prompt":"Bonjour","stream":false}'

# Utilisation de la carte graphique
nvidia-smi
```

### Utilisation depuis n8n

Dans n8n, créer un identifiant **Ollama** avec l'adresse `http://host.containers.internal:11434`, puis utiliser les nœuds *Ollama Chat Model* ou *Embeddings Ollama*. Les workflows du journal de veille appellent directement l'API (`/api/chat`, avec un schéma JSON imposé à la réponse), par un nœud *HTTP Request* : aucun identifiant n'est nécessaire.

### Utilisation depuis Obsidian (prévue)

Pas encore en place. Une fois une extension de recherche par le sens installée dans Obsidian, y choisir le fournisseur Ollama avec l'adresse `http://homelab-project:11434` et le modèle `qwen3-embedding:0.6b`. Tailscale devra être actif sur le PC.

### Ajouter ou changer de modèle

Ajouter le modèle à `ollama_modeles` dans `group_vars`, puis relancer le rôle. Un modèle retiré de la liste n'est pas supprimé du disque :

```bash
podman exec ollama ollama rm <modèle>
```

## Sauvegarde

Aucune : les modèles se téléchargent à nouveau en relançant le rôle. Leur dossier, `/srv/containers/ollama/models`, est exclu de la [sauvegarde](sauvegarde.md).

## Dépannage

**Le test « tourne sur la carte graphique » échoue**
Le modèle est chargé en mémoire vive. Vérifier que la carte est visible dans le conteneur (`podman exec ollama nvidia-smi`) et lire les messages de détection : `podman logs ollama 2>&1 | grep -i -E 'cuda|gpu'`.

**Réponses lentes, `ollama ps` indique un partage CPU/GPU**
Le modèle et son contexte ne tiennent pas dans les 8 Go. Réduire `ollama_contexte` ou choisir un modèle plus petit.

**n8n ne joint pas Ollama**
Tester depuis le conteneur n8n :
`podman exec n8n node -e "fetch('http://host.containers.internal:11434/api/version').then(r=>r.text()).then(console.log)"`

**Obsidian ne joint pas Ollama**
Vérifier que Tailscale est actif sur le PC, puis : `curl http://homelab-project:11434/api/version`. Depuis le réseau local sans Tailscale, l'échec est normal.

**Premier appel très long**
Le chargement du modèle dans la carte graphique prend quelques secondes. Les appels suivants sont rapides tant que le modèle reste chargé.

## Évolutions prévues

- Recherche par le sens dans les vaults Obsidian (voir « Utilisation depuis Obsidian »).
- Mise en forme des notes de séance de Knight.
- Tuile dédiée dans Homepage : modèles chargés, mémoire graphique utilisée.
