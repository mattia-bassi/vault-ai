"""
Reset Vault-AI session keys on Redis between questions.
Preserves vault:sessione_001:storia for archivista memory.
"""

import sys

import redis

SESSION_ID = "sessione_001"
KEYS_TO_DELETE = [
    f"vault:{SESSION_ID}:contesto",
    f"vault:{SESSION_ID}:lessico",
    f"vault:{SESSION_ID}:struttura",
    f"vault:{SESSION_ID}:wiki",
    f"vault:{SESSION_ID}:risposta",
    f"vault:{SESSION_ID}:bloccato",
    f"vault:{SESSION_ID}:intenzione",
]


def reset_sessione(
    host: str = "localhost",
    port: int = 6379,
    client: redis.Redis | None = None,
) -> int:
    """Delete current session keys except storia. Returns 0 on success, 1 on error."""
    r = client or redis.Redis(host=host, port=port, decode_responses=True)

    try:
        r.ping()
    except redis.ConnectionError as exc:
        print(f"ERRORE: Redis non raggiungibile su {host}:{port} — {exc}")
        return 1

    for key in KEYS_TO_DELETE:
        deleted = r.delete(key)
        if deleted:
            print(f"Cancellata: {key}")
        else:
            print(f"Già assente: {key}")

    print("Tavolo pronto per nuova domanda")
    return 0


def main() -> int:
    return reset_sessione()


if __name__ == "__main__":
    sys.exit(main())
