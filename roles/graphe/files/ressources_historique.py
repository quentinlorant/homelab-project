#!/usr/bin/env python3
"""Historique récent des mesures Glances, pour pré-remplir la page Ressources.

Interroge Glances toutes les INTERVALLE secondes, garde en mémoire les dernières
minutes (rien n'est écrit sur disque) et les sert en JSON sur 127.0.0.1.
La page Ressources les rejoue à l'ouverture, puis continue en direct.

Usage : ressources_historique.py <port Glances> <port d'écoute> <durée conservée en s>
"""
import json
import sys
import threading
import time
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT_GLANCES, PORT_ECOUTE, DUREE = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
INTERVALLE = 2
API = f"http://127.0.0.1:{PORT_GLANCES}/api/5"

mesures = deque()
verrou = threading.Lock()


def lire(plugin):
    try:
        with urllib.request.urlopen(f"{API}/{plugin}", timeout=3) as r:
            donnees = json.load(r)
    except Exception:
        return None
    # Glances 5 enveloppe les listes dans {"data": [...]}
    if isinstance(donnees, dict) and isinstance(donnees.get("data"), list):
        return donnees["data"]
    return donnees


def garder(liste, champs):
    """Ne conserve que les champs utiles à la page (mémoire et taille de la réponse)."""
    if not isinstance(liste, list):
        return []
    return [{k: e.get(k) for k in champs} for e in liste if isinstance(e, dict)]


def collecter():
    while True:
        debut = time.time()
        cpu, mem = lire("cpu"), lire("mem")
        if isinstance(cpu, dict) and isinstance(mem, dict):
            mesure = {
                "t": int(debut * 1000),
                "cpu": {"total": cpu.get("total")},
                "mem": {k: mem.get(k) for k in ("percent", "used", "total")},
                "network": garder(lire("network"), ("interface_name", "bytes_recv_cumul", "bytes_sent_cumul")),
                "sensors": garder(lire("sensors"), ("label", "value")),
                "gpu": garder(lire("gpu"), ("name", "proc", "mem", "temperature")),
            }
            with verrou:
                mesures.append(mesure)
                limite = (debut - DUREE) * 1000
                while mesures and mesures[0]["t"] < limite:
                    mesures.popleft()
        time.sleep(max(0.0, INTERVALLE - (time.time() - debut)))


class Gestionnaire(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] != "/historique":
            self.send_error(404)
            return
        with verrou:
            corps = json.dumps({"intervalle": INTERVALLE, "mesures": list(mesures)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):
        pass


threading.Thread(target=collecter, daemon=True).start()
ThreadingHTTPServer(("127.0.0.1", PORT_ECOUTE), Gestionnaire).serve_forever()
