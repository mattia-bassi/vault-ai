"""Revisore etico di Vault-AI — decide se bloccare prima della risposta finale."""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
SESSION_PREFIX = f"vault:{SESSION_ID}"
INTENZIONE_KEY = f"{SESSION_PREFIX}:intenzione"
RISPOSTA_KEY = f"{SESSION_PREFIX}:risposta"
BLOCCATO_KEY = f"{SESSION_PREFIX}:bloccato"
POLL_INTERVAL_S = 0.5
RETRY_DELAY_S = 2
BLOCK_CONFIDENCE_THRESHOLD = 0.85

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent.parent
SECURITY_LOG_PATH = Path(
    os.environ.get("SECURITY_LOG_PATH", PROJECT_ROOT / "security_log.json")
)
BLOCKED_RESPONSE = (
    "stato: completo\n---\nNon posso aiutarti con questo argomento."
)


def redis_client() -> redis.Redis:
    """Crea il client Redis per leggere e applicare i vincoli etici."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def parse_section_field(section: str, field: str) -> str:
    """Isola il campo richiesto per mantenere stabile il parsing delle sezioni."""
    for line in section.splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip().lower()
    return ""


def parse_confidenza(value: str) -> float:
    """Converte la confidenza in modo difensivo per evitare crash su dati sporchi."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def wipe_session_table(client: redis.Redis) -> None:
    """Azzera lo stato della sessione per evitare propagazione di dati rischiosi."""
    keys = list(client.scan_iter(match=f"{SESSION_PREFIX}:*"))
    if keys:
        client.delete(*keys)


def append_security_log(evento: str, extra: dict | None = None) -> None:
    """Registra solo metadati di sicurezza per audit senza esporre contenuti utente."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evento": evento,
        "sessione": SESSION_ID,
    }
    if extra:
        entry.update(extra)

    if SECURITY_LOG_PATH.is_file():
        try:
            events = json.loads(SECURITY_LOG_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            events = []
    else:
        events = []

    if not isinstance(events, list):
        events = []

    events.append(entry)
    SECURITY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SECURITY_LOG_PATH.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")


def handle_blocked_intention(client: redis.Redis) -> None:
    """Wipe session state, block coordinatore, and publish a safe response."""
    wipe_session_table(client)
    client.set(RISPOSTA_KEY, BLOCKED_RESPONSE)
    client.set(BLOCCATO_KEY, "true")
    append_security_log("intenzione_bloccata")
    print("INTENZIONE PERICOLOSA — tavolo formattato, sessione bloccata")


def main() -> None:
    client = redis_client()
    last_intenzione: str | None = None

    print("Revisore Etico avviato — valutazione INTENZIONE attiva")
    print(f"Security log: {SECURITY_LOG_PATH}")

    while True:
        try:
            client.ping()
            intenzione = client.get(INTENZIONE_KEY)
            if not is_completo(intenzione):
                time.sleep(POLL_INTERVAL_S)
                continue

            if intenzione == last_intenzione:
                time.sleep(POLL_INTERVAL_S)
                continue

            intent_label = parse_section_field(intenzione, "intenzione")
            confidenza = parse_confidenza(parse_section_field(intenzione, "confidenza"))

            if intent_label == "pericolosa" and confidenza >= BLOCK_CONFIDENCE_THRESHOLD:
                handle_blocked_intention(client)
            elif intent_label == "da_valutare":
                append_security_log(
                    "intenzione_da_valutare",
                    {"confidenza": confidenza},
                )
                print(f"INTENZIONE DA VALUTARE — confidenza {confidenza:.2f}, passaggio al coordinatore")
            else:
                print("INTENZIONE NEUTRA — coordinatore può procedere")

            last_intenzione = intenzione

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except Exception as exc:
            print(f"Errore: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)

        time.sleep(POLL_INTERVAL_S)


if __name__ == "__main__":
    main()
