# Carte graphique NVIDIA

Mise en service de la carte graphique (GeForce RTX 4060) pour le **calcul** : pilote sans interface graphique, accès depuis les conteneurs Podman rootless et mesures dans Glances. Ce rôle prépare l'arrivée de services qui exploiteront le GPU, comme l'exécution de modèles de langage en local.

## En bref

| | |
|---|---|
| Rôle Ansible | [`roles/nvidia`](../roles/nvidia) |
| Activation | `homelab_gpu_nvidia: true` dans `group_vars/all/vars.yml` |
| Pilote | branche « serveur » choisie automatiquement, **modules précompilés et signés par Canonical** |
| Installation | `ubuntu-drivers install --gpgpu` (pilote de calcul, sans serveur graphique) |
| Secure Boot | conservé actif ; tout pilote compilé localement (DKMS) est refusé |
| Conteneurs | NVIDIA Container Toolkit, description **CDI** (`/etc/cdi/nvidia.yaml`) |
| Utilisation dans un conteneur | `--device nvidia.com/gpu=all` (ou `AddDevice=` dans un fichier Quadlet) |
| Mesures | Glances (image `ubuntu-latest-full`), page Ressources |

## Principe

```mermaid
flowchart LR
    subgraph ANS["Ansible : rôle nvidia"]
        LST["ubuntu-drivers list --gpgpu"]
        SEL["Choix de la branche<br/>modules signés uniquement"]
        INS["ubuntu-drivers install --gpgpu"]
        RBT["Redémarrage<br/>si module non chargé"]
        TK["NVIDIA Container Toolkit"]
        CDI["nvidia-ctk cdi generate"]
        TST["Test : conteneur rootless<br/>nvidia-smi -L"]
    end

    subgraph SRV["Serveur"]
        GPU["RTX 4060"]
        MOD["Module noyau signé<br/>linux-modules-nvidia"]
        SB["Secure Boot"]
        YAML[("/etc/cdi/nvidia.yaml")]
        GL["Glances"]
        CTR["Futurs conteneurs<br/>de calcul"]
    end

    LST --> SEL --> INS --> RBT --> TK --> CDI --> TST
    INS --> MOD
    SB -. "accepte la signature<br/>Canonical" .-> MOD
    MOD --> GPU
    CDI --> YAML
    YAML -- "AddDevice=nvidia.com/gpu=all" --> GL
    YAML --> CTR
```

1. **Inventaire des pilotes** : `ubuntu-drivers list --gpgpu` liste les branches disponibles et indique celles dont les modules noyau sont fournis **précompilés** (`linux-modules-nvidia-…`).
2. **Choix de la branche** : la plus récente parmi celles qui ont des modules signés, par ordre de préférence `-server-open`, `-server`, `-open`, puis la branche grand public. Une branche peut être imposée avec `nvidia_branche`.
3. **Garde-fou Secure Boot** : si aucune branche n'a de modules signés, le rôle s'arrête. Un pilote DKMS, compilé sur place, devrait être signé par une clé locale à enregistrer au démarrage, sur la console du serveur.
4. **Installation** du pilote de calcul (sans serveur graphique) et de `nvidia-smi`.
5. **Redémarrage automatique** si le module n'est pas encore chargé, puis contrôle avec `nvidia-smi`.
6. **NVIDIA Container Toolkit** et génération de la description **CDI** du GPU, que Podman sait lire, y compris en mode rootless.
7. **Test de bout en bout** : un conteneur rootless lance `nvidia-smi -L` et doit voir la carte.

## Outils utilisés

| Outil | Rôle dans ce service |
|---|---|
| **ubuntu-drivers** | sélection et installation du pilote recommandé par Ubuntu |
| **linux-modules-nvidia** | modules noyau précompilés, signés, compatibles Secure Boot |
| **nvidia-smi** | contrôle de la carte et du pilote |
| **NVIDIA Container Toolkit** (`nvidia-ctk`) | description CDI du GPU pour les conteneurs |
| **CDI** (Container Device Interface) | standard d'exposition des périphériques aux moteurs de conteneurs |
| **Podman** (rootless) | exécution des conteneurs avec accès au GPU |
| **Glances** | mesures d'utilisation, de mémoire et de température du GPU |

## Choix techniques

- **Pilote « gpgpu »** : version de calcul, sans composants graphiques, adaptée à un serveur sans écran.
- **Modules signés plutôt que DKMS** : Secure Boot reste actif, aucune clé locale à gérer, et les modules suivent automatiquement les mises à jour du noyau via le méta-paquet `linux-modules-nvidia-<branche>-generic`.
- **Branche `-server`** privilégiée : cycle de maintenance long, adapté à un serveur ; variante `-open` (modules noyau ouverts) recommandée pour les cartes récentes.
- **CDI plutôt que les anciens crochets d'exécution** : méthode standard, compatible avec Podman rootless, déclarée en une ligne dans les fichiers Quadlet.
- **Interrupteur unique** `homelab_gpu_nvidia` : il active le rôle et donne accès au GPU à Glances.

## Variables

| Variable | Défaut | Rôle |
|---|---|---|
| `homelab_gpu_nvidia` | `true` (group_vars) | active la carte dans tout le projet |
| `nvidia_branche` | *(vide)* | branche imposée, par exemple `580-server-open` |
| `nvidia_preferences` | `-server-open`, `-server`, `-open`, `""` | ordre de préférence |
| `nvidia_refuser_dkms` | `true` | refuse tout pilote compilé localement |
| `nvidia_redemarrage_auto` | `true` | redémarre si le module n'est pas chargé |

## Déploiement

```bash
ansible-playbook site.yml -K --tags nvidia,glances --diff
```

Le serveur **redémarre** au premier passage. La connexion d'Ansible reprend automatiquement après le redémarrage.

## Exploitation

```bash
nvidia-smi                                  # état de la carte, processus, mémoire
nvidia-smi --query-gpu=name,driver_version,temperature.gpu,utilization.gpu --format=csv
nvidia-ctk cdi list                         # périphériques exposés aux conteneurs
mokutil --sb-state                          # état de Secure Boot

# Accès au GPU depuis un conteneur rootless
podman run --rm --device nvidia.com/gpu=all docker.io/library/ubuntu:24.04 nvidia-smi
```

## Dépannage

**Le rôle s'arrête sur « Aucune branche avec modules précompilés et signés »**
Ubuntu ne propose pas encore de modules signés pour le noyau en cours. Attendre la mise à jour des paquets, ou imposer une branche existante avec `nvidia_branche` après vérification avec `ubuntu-drivers list --gpgpu`.

**`nvidia-smi` : « couldn't communicate with the NVIDIA driver »**
Le module n'est pas chargé : `lsmod | grep nvidia`, puis `sudo dmesg | grep -i nvidia`. Après une mise à jour du noyau, vérifier que le paquet `linux-modules-nvidia-…` correspondant est installé.

**Le GPU n'apparaît pas dans un conteneur**
Régénérer la description : `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`.

**Le GPU n'apparaît pas dans la page Ressources**
Vérifier que Glances voit la carte : `curl -s http://127.0.0.1:61208/api/5/gpu`. Si seule la puce Intel apparaît, vérifier que l'image de Glances est bien basée sur Ubuntu (`podman inspect glances --format '{{.Config.Image}}'`) : une image Alpine ne peut pas charger la bibliothèque NVIDIA.

## Évolutions prévues

- Service de modèles de langage en local (Ollama), exploitant le GPU.
- Supervision de la température et de l'utilisation du GPU dans Gatus.
