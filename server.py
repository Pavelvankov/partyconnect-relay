#!/usr/bin/env python3
"""
PartyConnect Relay Server
=========================
Lightweight Flask HTTP API that acts as the matchmaking backbone.

Endpoints
---------
GET  /api/presence               -> list of all currently online players
POST /api/presence               -> register / refresh presence (nick, server)
DELETE /api/presence/<nick>      -> remove presence on disconnect

GET  /api/party-request/<nick>   -> consume (pop) pending party-requests for nick
POST /api/party-request          -> send a party-request (from -> to)

Run
---
    pip install flask
    python server.py

For production use a proper WSGI server (gunicorn, waitress) and HTTPS.
"""

import time
import threading
from flask import Flask, request, jsonify

app = Flask(__name__)
lock = threading.Lock()

# { nick: {"server": str, "last_seen": float} }
presence: dict = {}

# { to_nick: [from_nick, ...] }
party_requests: dict = {}

PRESENCE_TTL = 90  # seconds — players must refresh within this window


# ─── helpers ──────────────────────────────────────────────────────────────────

def _cleanup():
    """Evict players whose presence has expired."""
    cutoff = time.time() - PRESENCE_TTL
    stale = [n for n, d in presence.items() if d["last_seen"] < cutoff]
    for n in stale:
        del presence[n]


# ─── presence ─────────────────────────────────────────────────────────────────

@app.route("/api/presence", methods=["GET"])
def get_presence():
    with lock:
        _cleanup()
        result = [{"nick": n, "server": d["server"]} for n, d in presence.items()]
    return jsonify(result)


@app.route("/api/presence", methods=["POST"])
def set_presence():
    data = request.get_json(force=True, silent=True) or {}
    nick   = str(data.get("nick",   "")).strip()
    server = str(data.get("server", "")).strip()
    if not nick or not server:
        return jsonify({"ok": False, "error": "nick and server are required"}), 400
    with lock:
        presence[nick] = {"server": server, "last_seen": time.time()}
    return jsonify({"ok": True})


@app.route("/api/presence/<nick>", methods=["DELETE"])
def del_presence(nick):
    with lock:
        presence.pop(nick, None)
    return jsonify({"ok": True})


# ─── party requests ───────────────────────────────────────────────────────────

@app.route("/api/party-request", methods=["POST"])
def send_party_request():
    data      = request.get_json(force=True, silent=True) or {}
    from_nick = str(data.get("from", "")).strip()
    to_nick   = str(data.get("to",   "")).strip()
    if not from_nick or not to_nick:
        return jsonify({"ok": False, "error": "from and to are required"}), 400
    with lock:
        party_requests.setdefault(to_nick, [])
        if from_nick not in party_requests[to_nick]:
            party_requests[to_nick].append(from_nick)
    return jsonify({"ok": True})


@app.route("/api/party-request/<nick>", methods=["GET"])
def get_party_requests(nick):
    """Consume (pop) all pending requests for nick. Returns a list of sender nicks."""
    with lock:
        senders = party_requests.pop(nick, [])
    return jsonify(senders)


# ─── entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="PartyConnect Relay Server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5000)
    args = p.parse_args()
    print(f"[PartyConnect Relay] Starting on {args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=False)
