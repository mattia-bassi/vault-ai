"""Omino coordinatore di Vault-AI — costruisce la risposta finale tramite Ollama."""

import json
import os
import time
import urllib.error
import urllib.request

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
WIKI_KEY = f"vault:{SESSION_ID}:wiki"
RISPOSTA_KEY = f"vault:{SESSION_ID}:risposta"
BLOCCATO_KEY = f"vault:{SESSION_ID}:bloccato"
OLLAMA_URL = os.environ.get(
    "OLLAMA_URL", "http://host.docker.internal:11434/api/generate"
)
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "phi3:mini")
RETRY_DELAY_S = 2
POLL_INTERVAL_S = 0.5
OLLAMA_TIMEOUT_S = 120
WIKI_MIN_CHARS = 50
DIRECT_NO_INFO_RESPONSE = (
    "stato: completo\n---\nNon ho informazioni sufficienti su questo argomento."
)


def redis_client() -> redis.Redis:
    """Crea il client Redis leggendo host e porta dall'ambiente."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def extract_wiki_body(wiki: str) -> str:
    """Rimuove intestazioni tecniche per valutare solo contenuto utile."""
    body_lines: list[str] = []
    for line in wiki.splitlines():
        stripped = line.strip()
        if stripped == "stato: completo" or stripped == "---":
            continue
        body_lines.append(line)
    return "\n".join(body_lines).strip()


def has_meaningful_wiki_content(wiki: str) -> bool:
    """Evita chiamate costose a Ollama quando il contesto e' insufficiente."""
    return len(extract_wiki_body(wiki)) >= WIKI_MIN_CHARS


def build_prompt(contesto: str, wiki: str) -> str:
    """Costruisce un prompt vincolato per ridurre allucinazioni del modello."""
    return f"""Sei un assistente italiano. Rispondi SOLO usando le informazioni nel TAVOLO qui sotto.
Se il TAVOLO non contiene informazioni utili per rispondere, scrivi solo:
"Non ho informazioni sufficienti su questo argomento."
Non aggiungere niente che non sia nel TAVOLO. Non inventare. Massimo 2-3 frasi.

CONTESTO:
{contesto}

WIKI:
{wiki}

Risposta in italiano:
"""


def call_ollama(prompt: str) -> str:
    """Isola la chiamata a Ollama per gestire errori in un solo punto."""
    payload = json.dumps(
        {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=OLLAMA_TIMEOUT_S) as response:
        body = json.loads(response.read().decode("utf-8"))

    text = body.get("response", "").strip()
    if not text:
        raise ValueError("Ollama ha restituito una risposta vuota")
    return text


def format_risposta(model_text: str) -> str:
    """Uniforma RISPOSTA cosi' i client possono leggerla in modo prevedibile."""
    return f"stato: completo\n---\n{model_text}"


def write_error_state(client: redis.Redis, message: str) -> None:
    """Tenta di scrivere stato errore senza interrompere il loop principale."""
    try:
        client.set(RISPOSTA_KEY, f"stato: errore\n---\n{message}")
    except redis.ConnectionError:
        print("Impossibile aggiornare RISPOSTA con stato errore: Redis non raggiungibile")


def main() -> None:
    client = redis_client()
    last_signature: tuple[str, str] | None = None
    risposta_in_corso = False

    print("Omino Coordinatore avviato — in ascolto sul tavolo...")
    print(f"Ollama: {OLLAMA_URL} | modello: {OLLAMA_MODEL}")

    while True:
        try:
            client.ping()
            contesto = client.get(CONTESTO_KEY)
            wiki = client.get(WIKI_KEY)

            if not is_completo(contesto) or not is_completo(wiki):
                time.sleep(POLL_INTERVAL_S)
                continue

            signature = (contesto, wiki)
            if signature == last_signature:
                time.sleep(POLL_INTERVAL_S)
                continue

            if client.get(BLOCCATO_KEY) == "true":
                print("SESSIONE BLOCCATA — il revisore etico ha fermato questa risposta")
                last_signature = signature
                time.sleep(POLL_INTERVAL_S)
                continue

            client.set(RISPOSTA_KEY, "stato: in_corso\n---\n...")
            risposta_in_corso = True

            if not has_meaningful_wiki_content(wiki):
                risposta = DIRECT_NO_INFO_RESPONSE
                client.set(RISPOSTA_KEY, risposta)
                print("RISPOSTA DIRETTA (wiki vuota)")
                print(f"RISPOSTA scritta ({len(risposta)} caratteri)")
            else:
                print("Tavolo pronto — CONTESTO e WIKI completi. Chiamata a Phi-3 Mini...")
                prompt = build_prompt(contesto, wiki)
                model_response = call_ollama(prompt)
                risposta = format_risposta(model_response)
                client.set(RISPOSTA_KEY, risposta)
                print(f"RISPOSTA scritta ({len(risposta)} caratteri)")
            last_signature = signature
            risposta_in_corso = False

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            if risposta_in_corso:
                write_error_state(
                    client,
                    "Servizio di generazione non disponibile, riprovo a breve.",
                )
                risposta_in_corso = False
            print(f"Errore Ollama: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except Exception as exc:
            if risposta_in_corso:
                write_error_state(
                    client,
                    "Errore interno nel coordinatore, riprovo a breve.",
                )
                risposta_in_corso = False
            print(f"Errore: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)

        time.sleep(POLL_INTERVAL_S)


if __name__ == "__main__":
    main()
