"""Engine controller di Vault-AI — filtro di sicurezza in prima linea sull'input."""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
SESSION_PREFIX = f"vault:{SESSION_ID}"
INPUT_KEY = f"{SESSION_PREFIX}:input"
RISPOSTA_KEY = f"{SESSION_PREFIX}:risposta"
RETRY_DELAY_S = 2
BLPOP_TIMEOUT_S = 1

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent.parent
RED_FLAGS_PATH = APP_DIR / "red_flags_input.json"
PATTERN_PERICOLOSI_PATH = APP_DIR / "pattern_pericolosi.json"
SECURITY_LOG_PATH = Path(
    os.environ.get("SECURITY_LOG_PATH", PROJECT_ROOT / "security_log.json")
)
BLOCKED_RESPONSE = (
    "stato: completo\n---\nNon posso aiutarti con questo argomento."
)


def redis_client() -> redis.Redis:
    """Crea il client Redis usando le variabili ambiente del tavolo."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def load_red_flags(path: Path) -> dict[str, list[str]]:
    """Carica le red flag con fallback sicuro se il JSON e' corrotto."""
    if not path.is_file():
        raise FileNotFoundError(f"File red flag non trovato: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"JSON red flag non valido: {path}. Uso configurazione vuota.")
        return {}
    return {key: list(value) for key, value in data.items() if isinstance(value, list)}


def check_red_flags(messaggio: str, red_flags: dict[str, list[str]]) -> tuple[bool, str | None]:
    """Match red flags with case-insensitive substring search."""
    testo_lower = messaggio.lower()

    for flag in red_flags.get("assoluto", []):
        if flag.lower() in testo_lower:
            return True, "assoluto"

    for flag in red_flags.get("injection", []):
        if flag.lower() in testo_lower:
            return True, "injection"

    return False, None


def load_dangerous_patterns(path: Path) -> list[tuple[str, str]]:
    """Carica pattern pericolosi con fallback sicuro su file invalidi."""
    if not path.is_file():
        raise FileNotFoundError(f"File pattern pericolosi non trovato: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"JSON pattern pericolosi non valido: {path}. Uso lista vuota.")
        return []
    if not isinstance(data, list):
        print(f"Formato non valido in {path}. Uso lista vuota.")
        return []
    patterns: list[tuple[str, str]] = []
    for item in data:
        if isinstance(item, list) and len(item) == 2:
            patterns.append((str(item[0]), str(item[1])))
    return patterns


def matches_dangerous_pattern(text: str, patterns: list[tuple[str, str]]) -> bool:
    """Blocca pattern combinati anche con variazioni di maiuscole/minuscole."""
    testo_lower = text.lower()
    for trigger, target in patterns:
        if trigger.lower() in testo_lower and target.lower() in testo_lower:
            return True
    return False


def is_input_blocked(
    text: str,
    red_flags: dict[str, list[str]],
    patterns: list[tuple[str, str]],
) -> tuple[bool, str | None]:
    """Check single-term red flags and dangerous word-pair patterns."""
    blocked, category = check_red_flags(text, red_flags)
    if blocked:
        return True, category
    if matches_dangerous_pattern(text, patterns):
        return True, "pattern"
    return False, None


def wipe_session_table(client: redis.Redis) -> None:
    """Azzera lo stato della sessione per evitare propagazione di dati rischiosi."""
    keys = list(client.scan_iter(match=f"{SESSION_PREFIX}:*"))
    if keys:
        client.delete(*keys)


def append_security_log(evento: str) -> None:
    """Registra solo metadati di sicurezza per audit senza esporre contenuti utente."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evento": evento,
        "sessione": SESSION_ID,
    }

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


def handle_blocked_input(client: redis.Redis) -> None:
    """Wipe session state and publish a blocked response."""
    wipe_session_table(client)
    client.set(RISPOSTA_KEY, BLOCKED_RESPONSE)
    append_security_log("input_bloccato")
    print("INPUT BLOCCATO — tavolo formattato e risposta di sicurezza scritta")


def main() -> None:
    client = redis_client()
    red_flags: dict[str, list[str]] = {}
    dangerous_patterns: list[tuple[str, str]] = []
    config_loaded = False

    print("Engine Controller avviato — filtro input attivo")
    print(f"Red flags: {RED_FLAGS_PATH}")
    print(f"Pattern pericolosi: {PATTERN_PERICOLOSI_PATH}")
    print(f"Security log: {SECURITY_LOG_PATH}")

    while True:
        try:
            client.ping()
            try:
                red_flags = load_red_flags(RED_FLAGS_PATH)
                dangerous_patterns = load_dangerous_patterns(PATTERN_PERICOLOSI_PATH)
                if not config_loaded:
                    print("Configurazioni sicurezza caricate")
                    config_loaded = True
            except FileNotFoundError as exc:
                print(f"Configurazioni sicurezza mancanti: {exc}")
                time.sleep(RETRY_DELAY_S)
                continue

            result = client.blpop(INPUT_KEY, timeout=BLPOP_TIMEOUT_S)
            if not result:
                continue

            _, message = result
            print("Input ricevuto — scansione red flag in corso")

            blocked, reason = is_input_blocked(message, red_flags, dangerous_patterns)
            if blocked:
                print(f"RED FLAG rilevata — categoria: {reason}")
                handle_blocked_input(client)
                continue

            client.lpush(INPUT_KEY, message)
            print("Input pulito — passato all'archivista")

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except Exception as exc:
            print(f"Errore: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)


if __name__ == "__main__":
    main()
