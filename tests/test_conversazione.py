"""
Interactive Vault-AI conversation test — one message at a time with full pipeline response.
"""

import sys
import time
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reset_sessione import KEYS_TO_DELETE

SESSION_ID = "sessione_001"
INPUT_KEY = f"vault:{SESSION_ID}:input"
RISPOSTA_KEY = f"vault:{SESSION_ID}:risposta"
POLL_INTERVAL_S = 0.1
RESPONSE_TIMEOUT_S = 60.0


def reset_tavolo(client: redis.Redis) -> None:
    """Clear session keys except storia before a new question."""
    for key in KEYS_TO_DELETE:
        client.delete(key)


def extract_risposta_text(risposta: str) -> str:
    """Extract model answer text from the RISPOSTA section."""
    if "---" in risposta:
        return risposta.split("---", 1)[1].strip()
    return risposta.strip()


def wait_for_risposta(client: redis.Redis, deadline: float) -> str:
    """Poll Redis until RISPOSTA reaches stato: completo."""
    while True:
        risposta = client.get(RISPOSTA_KEY)
        if risposta and "stato: completo" in risposta:
            return risposta

        if time.perf_counter() > deadline:
            raise TimeoutError(
                f"Timeout ({RESPONSE_TIMEOUT_S:.0f}s): il coordinatore non ha prodotto una risposta completa. "
                "Verifica che tavolo, archivista, dizionario, grammatica, ricerca e coordinatore siano attivi."
            )

        time.sleep(POLL_INTERVAL_S)


def main() -> int:
    print("=" * 60)
    print("VAULT-AI — test conversazione interattivo")
    print("Scrivi 'exit' o 'quit' per uscire")
    print("=" * 60)

    try:
        client = redis.Redis(host="localhost", port=6379, decode_responses=True)
        client.ping()
    except redis.ConnectionError as exc:
        print(f"ERRORE: Redis non raggiungibile su localhost:6379 — {exc}")
        return 1

    try:
        while True:
            try:
                message = input("Tu: ").strip()
            except EOFError:
                print("\nUscita.")
                break

            if not message:
                continue

            if message.lower() in {"exit", "quit"}:
                print("Uscita.")
                break

            reset_tavolo(client)
            client.lpush(INPUT_KEY, message)

            try:
                deadline = time.perf_counter() + RESPONSE_TIMEOUT_S
                risposta = wait_for_risposta(client, deadline)
                answer = extract_risposta_text(risposta)
                print(f"Vault-AI: {answer}")
            except TimeoutError as exc:
                print(f"ERRORE: {exc}")

            print()

    except KeyboardInterrupt:
        print("\nUscita.")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
