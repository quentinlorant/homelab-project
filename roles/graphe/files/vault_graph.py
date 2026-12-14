#!/usr/bin/env python3
"""Génère le graphe (notes, liens, tags) de vaults Obsidian au format JSON.

Seuls les titres, dossiers et tags sont exportés : le contenu des notes
n'apparaît jamais dans les fichiers produits.

Usage :
    vault_graph.py --vaults-root /srv/vaults --output /srv/containers/graphe/www/data \
                   --vault "pro:Vault pro" --vault "knight:Vault Knight" \
                   --recent "pro:Veille:8"
"""

import argparse
import json
import os
import posixpath
import re
import sys
import tempfile
from datetime import datetime, timezone
from urllib.parse import unquote

WIKILINK = re.compile(r"!?\[\[([^\]\|#\^]*)(?:[#\^][^\]\|]*)?(?:\|[^\]]*)?\]\]")
MDLINK = re.compile(r"\[[^\]]*\]\(<?([^)\s>]+?)>?(?:\s+\"[^\"]*\")?\)")
INLINE_TAG = re.compile(r"(?<![\w/&#])#([^\s#!\"$%&'()*+,.:;<=>?@\[\]^`{|}~\\]+)")
FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
ROOT_GROUP = "Racine"
MISSING_GROUP = "Non créée"


def split_frontmatter(text):
    """Sépare l'en-tête YAML éventuel du corps de la note."""
    if text.startswith("---\n") or text.startswith("---\r\n"):
        end = re.search(r"^---\s*$", text[3:], re.MULTILINE)
        if end:
            return text[3:3 + end.start()], text[3 + end.end():]
    return "", text


def frontmatter_tags(frontmatter):
    """Lit la clé tags (liste YAML en ligne ou en tirets) sans dépendance externe."""
    tags = []
    lines = frontmatter.splitlines()
    for i, line in enumerate(lines):
        match = re.match(r"^(tags|tag)\s*:\s*(.*)$", line.strip(), re.IGNORECASE)
        if not match:
            continue
        value = match.group(2).strip()
        if value:
            value = value.strip("[]")
            tags += [t.strip().strip("'\"") for t in value.split(",")]
        else:
            for following in lines[i + 1:]:
                item = re.match(r"^\s*-\s*(.+)$", following)
                if not item:
                    break
                tags.append(item.group(1).strip().strip("'\""))
    return [t.lstrip("#") for t in tags if t]


def is_tag(candidate):
    """Obsidian n'accepte pas les tags uniquement numériques."""
    return bool(candidate) and not candidate.replace("/", "").isdigit()


def collect_notes(vault_dir):
    """Retourne {identifiant: chemin absolu} pour chaque note Markdown."""
    notes = {}
    for root, dirs, files in os.walk(vault_dir):
        # Ignore .obsidian, .stversions (versions Syncthing), .trash, .git…
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith(".md") and not name.startswith("."):
                path = os.path.join(root, name)
                rel = os.path.relpath(path, vault_dir).replace(os.sep, "/")
                notes[rel[:-3]] = path
    return notes


class Resolver:
    """Résout une cible de lien vers une note, selon les règles d'Obsidian."""

    def __init__(self, note_ids):
        self.by_path = {i.lower(): i for i in note_ids}
        self.by_name = {}
        for note_id in note_ids:
            self.by_name.setdefault(posixpath.basename(note_id).lower(), []).append(note_id)

    def resolve(self, target, source_id):
        target = unquote(target).strip().replace("\\", "/")
        if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE):
            return None, None
        base, ext = posixpath.splitext(target)
        if ext.lower() == ".md":
            target = base
        elif ext and not re.search(r"\s", ext) and len(ext) <= 6:
            return None, None  # pièce jointe (image, PDF…) : pas une note
        key = target.lower().lstrip("/")
        if "/" in key:
            relative = posixpath.normpath(
                posixpath.join(posixpath.dirname(source_id), key)).lower()
            for candidate in (key, relative):
                if candidate in self.by_path:
                    return self.by_path[candidate], None
        candidates = self.by_name.get(posixpath.basename(key), [])
        if candidates:
            same_dir = [c for c in candidates
                        if posixpath.dirname(c) == posixpath.dirname(source_id)]
            return (same_dir or sorted(candidates, key=lambda c: (c.count("/"), c)))[0], None
        return None, posixpath.basename(target)


def build_graph(vault_dir):
    notes = collect_notes(vault_dir)
    resolver = Resolver(notes.keys())
    nodes, links, missing = {}, set(), {}

    for note_id in notes:
        top = note_id.split("/")[0] if "/" in note_id else ROOT_GROUP
        nodes[note_id] = {"id": note_id, "name": posixpath.basename(note_id),
                          "group": top, "tags": [], "missing": False}

    for note_id, path in notes.items():
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            print(f"Lecture impossible : {path} ({error})", file=sys.stderr)
            continue
        frontmatter, body = split_frontmatter(text)
        body = INLINE_CODE.sub("", FENCE.sub("", body))

        tags = frontmatter_tags(frontmatter)
        tags += [t for t in INLINE_TAG.findall(body) if is_tag(t)]
        nodes[note_id]["tags"] = sorted(set(tags), key=str.lower)

        targets = WIKILINK.findall(body)
        targets += [t for t in MDLINK.findall(body) if not t.startswith("#")]
        for target in targets:
            resolved, unresolved = resolver.resolve(target, note_id)
            if resolved is None and unresolved:
                resolved = "?" + unresolved.lower()
                missing.setdefault(resolved, {"id": resolved, "name": unresolved,
                                              "group": MISSING_GROUP, "tags": [],
                                              "missing": True})
            if resolved and resolved != note_id:
                links.add((note_id, resolved))

    nodes.update(missing)
    degree = {node_id: 0 for node_id in nodes}
    for source, target in links:
        degree[source] += 1
        degree[target] += 1
    for node_id, node in nodes.items():
        node["degree"] = degree[node_id]

    return {
        "nodes": sorted(nodes.values(), key=lambda n: n["id"].lower()),
        "links": [{"source": s, "target": t} for s, t in sorted(links)],
    }


def recent_notes(vault_dir, folder, limit):
    """Dernières notes d'un dossier, par date de modification (titres uniquement)."""
    folder_dir = os.path.join(vault_dir, folder)
    if not os.path.isdir(folder_dir):
        return []
    items = []
    for note_id, path in collect_notes(folder_dir).items():
        modified = os.path.getmtime(path)
        items.append({"title": posixpath.basename(note_id),
                      "path": f"{folder}/{note_id}",
                      "modified": datetime.fromtimestamp(modified, timezone.utc)
                      .isoformat(timespec="seconds"),
                      "_sort": modified})
    items.sort(key=lambda item: item["_sort"], reverse=True)
    for item in items:
        del item["_sort"]
    return items[:limit]


def write_json(data, path):
    """Écriture atomique : la page ne lit jamais un fichier à moitié écrit."""
    directory = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vaults-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--vault", action="append", required=True,
                        help="identifiant:libellé, ex. pro:Vault pro")
    parser.add_argument("--recent", default=None,
                        help="vault:dossier:nombre, ex. pro:Veille:8 (dernières notes)")
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    index = []
    for spec in args.vault:
        vault_id, _, label = spec.partition(":")
        vault_dir = os.path.join(args.vaults_root, vault_id)
        if not os.path.isdir(vault_dir):
            print(f"Vault introuvable, ignoré : {vault_dir}", file=sys.stderr)
            continue
        graph = build_graph(vault_dir)
        graph.update({"vault": vault_id, "label": label or vault_id, "generated": generated})
        write_json(graph, os.path.join(args.output, f"{vault_id}.json"))
        index.append({"id": vault_id, "label": label or vault_id,
                      "notes": sum(1 for n in graph["nodes"] if not n["missing"]),
                      "links": len(graph["links"])})
        print(f"{vault_id} : {index[-1]['notes']} notes, {index[-1]['links']} liens")
    write_json({"generated": generated, "vaults": index},
               os.path.join(args.output, "index.json"))

    if args.recent:
        vault_id, folder, limit = args.recent.split(":")
        items = recent_notes(os.path.join(args.vaults_root, vault_id), folder, int(limit))
        write_json({"generated": generated, "vault": vault_id, "folder": folder, "items": items},
                   os.path.join(args.output, "veille.json"))
        print(f"veille : {len(items)} notes récentes dans {vault_id}/{folder}")


if __name__ == "__main__":
    main()
