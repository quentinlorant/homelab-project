# Gatus

Supervision des services du homelab : Gatus vérifie chaque minute que les services répondent correctement, conserve l'historique de disponibilité et envoie une notification **ntfy** sur le téléphone en cas de panne, puis au retour à la normale.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/gatus`](../roles/gatus) |
| Image | `ghcr.io/twin/gatus:latest` |
| Exécution | Podman **rootless** (utilisateur `ninetol`), service systemd généré par **Quadlet** |
| Réseau | réseau de l'hôte (`Network=host`) |
| Interface | `http://homelab-project:8080` (réseau local et Tailscale) |
| Configuration | `/srv/containers/gatus/config/config.yaml`, **générée par Ansible** |
| Historique | base SQLite dans `/srv/containers/gatus/data` |
| Alertes | **ntfy** (`ntfy.sh`), sujet secret stocké dans ansible-vault |

## Principe

```mermaid
flowchart LR
    subgraph SRV["Serveur homelab-project"]
        GAT["Gatus<br/>conteneur rootless"]
        N8N["n8n"]
        STS["Syncthing"]
        OLL["Ollama"]
        HP["Homepage"]
        GR["Graphe des vaults"]
        GL["Glances"]
        DB[("Historique<br/>SQLite")]
    end

    BOX["Box Internet"]
    DNS["Résolveur 1.1.1.1"]
    NTFY["ntfy.sh"]
    TEL["Téléphone<br/>application ntfy"]

    GAT -- "contrôle chaque minute" --> N8N
    GAT --> STS
    GAT --> OLL
    GAT --> HP
    GAT --> GR
    GAT --> GL
    GAT -- "port 80" --> BOX
    GAT -- "requête DNS" --> DNS
    GAT --> DB
    GAT -- "3 échecs consécutifs<br/>ou retour à la normale" --> NTFY
    NTFY -- "notification push" --> TEL
    HP -. "widget de synthèse" .-> GAT
```

1. **Chaque point de contrôle** est interrogé à intervalle régulier (1 minute par défaut) : requête HTTP, connexion TCP ou requête DNS.
2. **Des conditions** décident si la réponse est correcte : code HTTP, temps de réponse, contenu de la réponse, connexion établie, code DNS.
3. **Les résultats sont enregistrés** dans une base SQLite, ce qui alimente l'historique et le taux de disponibilité affichés dans l'interface.
4. **Après 3 échecs consécutifs**, Gatus publie une alerte sur le sujet ntfy. **Après 2 succès consécutifs**, il envoie une notification de résolution.
5. **L'application ntfy** abonnée au sujet affiche la notification sur le téléphone.
6. **Homepage** affiche une synthèse (services en ligne, en panne, disponibilité) grâce à son widget Gatus.

## Points de contrôle

| Nom | Groupe | Cible | Conditions |
|---|---|---|---|
| n8n | Services | `http://127.0.0.1:5678/healthz` | code 200, réponse en moins de 2 s |
| Ollama | Services | `http://127.0.0.1:11434/api/version` | code 200 |
| Syncthing | Services | `http://127.0.0.1:8384/rest/noauth/health` | code 200, `status` égal à `OK` |
| Homepage | Services | `http://127.0.0.1:3000/` | code 200 |
| Graphe des vaults | Services | `http://127.0.0.1:8090/data/index.json` | code 200 |
| Glances | Services | `http://127.0.0.1:61208/api/5/cpu` | code 200 |
| Box Internet | Réseau | `tcp://<passerelle>:80` | connexion établie |
| Accès Internet (DNS) | Réseau | `1.1.1.1`, requête `example.org` | réponse `NOERROR`, toutes les 5 minutes |

La passerelle est déterminée automatiquement par Ansible à partir des faits de la machine.

Glances n'écoute que sur `127.0.0.1` : Gatus peut le joindre parce qu'il partage le réseau de l'hôte. Le contrôle vise l'API v5, celle qu'utilise la page Ressources ; si une future version de Glances change d'API, l'alerte le signalera.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **Gatus** | contrôles, historique, page de statut et alertes |
| **SQLite** | stockage de l'historique |
| **ntfy** | acheminement des notifications push vers le téléphone |
| **Podman** (rootless) + **Quadlet** | exécution du conteneur, piloté par systemd |
| **ansible-vault** | protection du sujet ntfy |
| **Ansible** | génération de la configuration et déploiement |

## Choix techniques

- **Configuration déclarative** : la liste des contrôles est une variable Ansible (`gatus_endpoints`) ; ajouter un service à surveiller revient à ajouter une entrée.
- **Sujet ntfy secret** : sur `ntfy.sh`, quiconque connaît le nom d'un sujet peut le lire et y publier. Le sujet est donc long, aléatoire, chiffré dans ansible-vault, et le fichier de configuration généré n'est lisible que par `ninetol` (`0600`, diff masqué).
- **Seuils d'alerte** (3 échecs, 2 succès) : évitent les notifications pour un redémarrage ou une micro-coupure.
- **`Network=host`** : les services sont contrôlés sur `127.0.0.1`, exactement comme ils répondent sur l'hôte.
- **Configuration en lecture seule** dans le conteneur ; seule la base d'historique est accessible en écriture.
- **Limite connue** : si l'accès Internet tombe, l'alerte ne peut pas être envoyée. L'incident reste visible dans l'historique de Gatus.

## Variables

Définies dans [`roles/gatus/defaults/main.yml`](../roles/gatus/defaults/main.yml).

| Variable | Défaut | Rôle |
|---|---|---|
| `gatus_image` | `ghcr.io/twin/gatus:latest` | image du conteneur |
| `gatus_port` | `8080` | interface web |
| `gatus_ntfy_url` | `https://ntfy.sh` | serveur ntfy |
| `gatus_ntfy_priority` | `4` | priorité des notifications (1 à 5) |
| `gatus_failure_threshold` | `3` | échecs consécutifs avant alerte |
| `gatus_success_threshold` | `2` | succès consécutifs avant résolution |
| `gatus_endpoints` | voir tableau | points de contrôle |
| `vault_ntfy_topic` | *(vault)* | sujet ntfy, au moins 12 caractères |

## Déploiement

1. Générer un sujet aléatoire :

```bash
echo "homelab-$(openssl rand -hex 12)"
```

2. L'ajouter au vault (`ansible-vault edit group_vars/all/vault.yml`) :

```yaml
vault_ntfy_topic: "homelab-xxxxxxxxxxxxxxxxxxxxxxxx"
```

3. Sur le téléphone : installer **ntfy**, puis **s'abonner** à ce sujet sur le serveur `ntfy.sh`.

4. Déployer :

```bash
ansible-playbook site.yml -K --tags gatus,homepage --diff
```

### Ajouter un point de contrôle

Ajouter une entrée à `gatus_endpoints` (dans les valeurs par défaut du rôle ou dans `group_vars`), puis relancer le rôle :

```yaml
  - name: Mon service
    group: Services
    url: http://127.0.0.1:1234/
    conditions:
      - "[STATUS] == 200"
```

## Exploitation

À exécuter sur le serveur, en tant que `ninetol`.

```bash
systemctl --user status gatus
podman logs -f gatus
systemctl --user restart gatus

# Tester la chaîne d'alerte : arrêter un service, attendre ~3 minutes, le relancer
systemctl --user stop n8n
systemctl --user start n8n
```

## Sauvegarde

- `/srv/containers/gatus/data` : historique de disponibilité. Utile mais non indispensable.
- La configuration est reconstruite par Ansible.

## Dépannage

**Aucune notification reçue**
Vérifier l'abonnement dans l'application (sujet exact, serveur `ntfy.sh`), puis les journaux : `podman logs gatus | grep -i ntfy`.

**Un contrôle échoue alors que le service fonctionne**
Ouvrir l'interface de Gatus : le détail du contrôle indique quelle condition n'est pas remplie.

**Le widget Homepage est vide**
Vérifier que Gatus répond : `curl -s http://127.0.0.1:8080/api/v1/endpoints/statuses | head`.

## Évolutions prévues

- Contrôle de l'expiration des certificats (`[CERTIFICATE_EXPIRATION]`) une fois Caddy en place.
- Contrôle de la fraîcheur des sauvegardes restic.
- Serveur ntfy auto-hébergé.
