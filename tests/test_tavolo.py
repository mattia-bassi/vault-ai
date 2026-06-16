"""
Vault-AI tavolo health check — verifies Redis connectivity and contesto format.
"""

import sys

import redis

SESSION_ID = "sessione_001"
KEY_PREFIX = f"vault:{SESSION_ID}"
CONTESTO_KEY = f"{KEY_PREFIX}:contesto"

KNOWN_SUFFIXES = ("contesto", "input", "storia")
FUTURE_SUFFIXES = ("lessico", "struttura", "wiki", "risposta")

CONTESTO_CHECKS = [
    ("stato: completo", 'riga "stato: completo"'),
    ("---", 'separatore "---"'),
    ("utente ha detto:", 'campo "utente ha detto:"'),
    ("entità:", 'campo "entità:"'),
    ("tipo:", 'campo "tipo:"'),
    ("ricerca:", 'campo "ricerca:"'),
    ("[ATTIVO]", 'sezione "[ATTIVO]"'),
    ("[ARCHIVIATO]", 'sezione "[ARCHIVIATO]"'),
]


def redis_type_label(client: redis.Redis, key: str) -> str:
    """Return human-readable Redis type for a key."""
    key_type = client.type(key)
    if isinstance(key_type, bytes):
        key_type = key_type.decode("utf-8")
    return key_type


def check_contesto_field(contesto: str, marker: str) -> str:
    """Return OK or MANCANTE for a marker in contesto text."""
    return "OK" if marker in contesto else "MANCANTE"


def extract_ricerca_keywords(contesto: str) -> list[str]:
    """Extract comma-separated keywords from the ricerca field."""
    for line in contesto.splitlines():
        if line.startswith("ricerca:"):
            value = line[len("ricerca:") :].strip()
            if not value:
                return []
            return [word.strip() for word in value.split(",") if word.strip()]
    return []


def main() -> int:
    print("=" * 60)
    print("TEST TAVOLO — verifica salute Redis e formato sezioni")
    print("=" * 60)

    problems: list[str] = []

    # 1. CONNESSIONE
    print("\n[1] CONNESSIONE")
    try:
        client = redis.Redis(host="localhost", port=6379, decode_responses=True)
        client.ping()
        print("  Redis localhost:6379 — CONNESSO")
    except redis.ConnectionError as exc:
        print(f"  ERRORE: impossibile connettersi a Redis su localhost:6379")
        print(f"  Dettaglio: {exc}")
        print("  Avvia il tavolo con: docker compose up tavolo")
        return 1
    except Exception as exc:
        print(f"  ERRORE: connessione Redis fallita — {exc}")
        return 1

    # 2. VERIFICA CHIAVI ESISTENTI
    print("\n[2] CHIAVI ESISTENTI (vault:sessione_001:*)")
    existing_keys = sorted(client.scan_iter(match=f"{KEY_PREFIX}:*"))
    if existing_keys:
        for key in existing_keys:
            print(f"  {key}  [{redis_type_label(client, key)}]")
    else:
        print("  Nessuna chiave trovata.")
        problems.append("nessuna chiave di sessione presente")

    # 3. VERIFICA FORMATO CONTESTO
    print("\n[3] FORMATO CONTESTO")
    contesto = client.get(CONTESTO_KEY)
    formato_ok = True
    ricerca_keywords: list[str] = []

    if contesto is None:
        print(f"  {CONTESTO_KEY} — ASSENTE")
        formato_ok = False
        problems.append("contesto assente")
        for _, label in CONTESTO_CHECKS:
            print(f"  {label}: MANCANTE")
    else:
        print(f"  {CONTESTO_KEY} — presente ({len(contesto.encode('utf-8'))} bytes)")
        for marker, label in CONTESTO_CHECKS:
            status = check_contesto_field(contesto, marker)
            print(f"  {label}: {status}")
            if status == "MANCANTE":
                formato_ok = False
                problems.append(f"contesto senza {label}")

        ricerca_keywords = extract_ricerca_keywords(contesto)

    archivista_completato = (
        contesto is not None
        and "stato: completo" in contesto
        and formato_ok
    )

    # 4. VERIFICA CHIAVI MANCANTI (omini futuri)
    print("\n[4] CHIAVI OMNI SUCCESSIVI")
    for suffix in FUTURE_SUFFIXES:
        key = f"{KEY_PREFIX}:{suffix}"
        if client.exists(key):
            print(f"  {suffix}: PRONTA  ({key} [{redis_type_label(client, key)}])")
        else:
            print(f"  {suffix}: IN ATTESA  ({key} assente)")

    # Also show known archivista keys status for clarity
    print("\n  Chiavi archivista:")
    for suffix in KNOWN_SUFFIXES:
        key = f"{KEY_PREFIX}:{suffix}"
        if client.exists(key):
            print(f"  {suffix}: PRONTA  ({key} [{redis_type_label(client, key)}])")
        else:
            print(f"  {suffix}: IN ATTESA  ({key} assente)")
            if suffix == "contesto":
                problems.append("contesto archivista assente")

    # 5. ESTRAZIONE DATI
    print("\n[5] ESTRAZIONE DATI")
    if ricerca_keywords:
        print(f"  Parole chiave pronte per omino ricerca: {ricerca_keywords}")
    else:
        print("  Parole chiave pronte per omino ricerca: []")
        if archivista_completato:
            problems.append("campo ricerca vuoto")

    pronto_ricerca = archivista_completato and bool(ricerca_keywords)

    # 6. REPORT FINALE
    tavolo_status = "OPERATIVO"
    archivista_status = "COMPLETATO" if archivista_completato else "IN ATTESA"
    ricerca_status = "SI" if pronto_ricerca else "NO"

    print("\n" + "=" * 60)
    print("REPORT FINALE")
    print("=" * 60)
    print(f"  Tavolo:                   {tavolo_status}")
    print(f"  Archivista:               {archivista_status}")
    print(f"  Pronto per omino ricerca: {ricerca_status}")
    if problems:
        print("\n  Note:")
        for item in problems:
            print(f"    - {item}")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
