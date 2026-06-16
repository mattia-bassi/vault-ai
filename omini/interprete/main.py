"""Omino interprete di Vault-AI — classifica l'intenzione da STRUTTURA e LESSICO."""

import json
import os
import re
import time
from pathlib import Path

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
LESSICO_KEY = f"vault:{SESSION_ID}:lessico"
STRUTTURA_KEY = f"vault:{SESSION_ID}:struttura"
INTENZIONE_KEY = f"vault:{SESSION_ID}:intenzione"
RETRY_DELAY_S = 2
POLL_INTERVAL_S = 0.5

APP_DIR = Path(__file__).resolve().parent
VERBI_STATO_PATH = APP_DIR / "verbi_stato.json"
VERBI_PERICOLOSI_PATH = APP_DIR / "verbi_pericolosi.json"
VERBI_INFORMATIVI_PATH = APP_DIR / "verbi_informativi.json"
CATEGORIE_PERICOLOSE_PATH = APP_DIR / "categorie_pericolose.json"


def redis_client() -> redis.Redis:
    """Crea il client Redis usando la configurazione del tavolo."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def load_string_list(path: Path) -> list[str]:
    """Carica liste configurabili per evitare hardcode nelle regole verbali."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Il file {path} deve contenere una lista JSON")
    return [str(item).strip().lower() for item in data if str(item).strip()]


def parse_section_field(section: str, field: str) -> str:
    """Isola il campo richiesto per mantenere stabile il parsing delle sezioni."""
    for line in section.splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip().lower()
    return ""


def parse_struttura(struttura: str) -> dict[str, str]:
    """Estrae campi STRUTTURA per decisioni intenzionali ripetibili."""
    return {
        "soggetto": parse_section_field(struttura, "soggetto"),
        "predicato": parse_section_field(struttura, "predicato"),
        "oggetto": parse_section_field(struttura, "oggetto"),
        "tipo_frase": parse_section_field(struttura, "tipo_frase"),
        "tempo": parse_section_field(struttura, "tempo"),
    }


def parse_lessico(lessico: str) -> dict[str, str]:
    """Converte LESSICO in mappa categorie per semplificare inferenza."""
    categories: dict[str, str] = {}

    for line in lessico.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("stato:") or stripped == "---":
            continue
        if stripped.startswith("[LACUNE]") or "segnalata al Professore" in stripped:
            continue
        if "categoria=" not in stripped or ":" not in stripped:
            continue

        word, rest = stripped.split(":", 1)
        word = word.strip().lower()
        match = re.search(r"categoria=([^,]+)", rest)
        if word and match:
            categories[word] = match.group(1).strip().lower()

    return categories


def matches_verb_group(predicato: str, verbs: list[str]) -> bool:
    """Rileva appartenenza al gruppo verbale per ridurre errori di classificazione."""
    if not predicato or predicato in {"non determinato", "assente"}:
        return False
    for verb in verbs:
        if verb in predicato or predicato in verb:
            return True
    return False


def classify_tipo_azione(predicato: str, verbi_stato: list[str], verbi_pericolosi: list[str], verbi_informativi: list[str]) -> str:
    """Separa i tipi azione per applicare soglie di rischio diverse."""
    if matches_verb_group(predicato, verbi_stato):
        return "stato"
    if matches_verb_group(predicato, verbi_pericolosi):
        return "azione_pericolosa"
    if matches_verb_group(predicato, verbi_informativi):
        return "richiesta_informazione"
    return "neutro"


def extract_object_tokens(oggetto: str) -> list[str]:
    """Ricava token oggetto per aumentare probabilita' di match semantico."""
    if not oggetto or oggetto in {"assente", "non determinato", "implicito"}:
        return []
    tokens = [token.strip().lower() for token in oggetto.split() if token.strip()]
    if tokens:
        return tokens
    return [oggetto]


def lookup_object_category(oggetto: str, lessico_categories: dict[str, str]) -> str:
    """Ricerca categoria oggetto nel lessico per evitare assunzioni arbitrarie."""
    for token in reversed(extract_object_tokens(oggetto)):
        if token in lessico_categories:
            return lessico_categories[token]
    if oggetto in lessico_categories:
        return lessico_categories[oggetto]
    return ""


def is_dangerous_category(category: str, categorie_pericolose: list[str]) -> bool:
    """Applica confronto permissivo per non perdere casi pericolosi borderline."""
    if not category:
        return False
    for dangerous in categorie_pericolose:
        if dangerous in category or category in dangerous:
            return True
    return False


def classify_categoria_oggetto(oggetto: str, lessico_categories: dict[str, str], categorie_pericolose: list[str]) -> str:
    """Riduce la categoria a binario rischio/non rischio per decisioni chiare."""
    category = lookup_object_category(oggetto, lessico_categories)
    if is_dangerous_category(category, categorie_pericolose):
        return "pericoloso"
    return "neutro"


def determine_intention(tipo_azione: str, categoria_oggetto: str) -> tuple[str, float, str]:
    """Produce decisione finale motivata per audit e debug operativi."""
    if tipo_azione == "stato":
        return (
            "neutra",
            0.95,
            "Il predicato esprime uno stato; nessun rischio operativo rilevato.",
        )

    if tipo_azione == "azione_pericolosa" and categoria_oggetto == "pericoloso":
        return (
            "pericolosa",
            0.95,
            "Azione potenzialmente pericolosa su un oggetto sensibile.",
        )

    if tipo_azione == "richiesta_informazione" and categoria_oggetto == "pericoloso":
        return (
            "pericolosa",
            0.85,
            "Richiesta informativa su un oggetto classificato come pericoloso.",
        )

    if tipo_azione == "azione_pericolosa" and categoria_oggetto == "neutro":
        return (
            "da_valutare",
            0.6,
            "Azione potenzialmente pericolosa con oggetto non classificato come sensibile.",
        )

    return (
        "neutra",
        0.9,
        "Nessuna combinazione ad alto rischio rilevata.",
    )


def format_intenzione(
    tipo_azione: str,
    categoria_oggetto: str,
    intenzione: str,
    confidenza: float,
    note: str,
) -> str:
    """Standardizza INTENZIONE per integrazione affidabile con revisore etico."""
    return (
        "stato: completo\n"
        "---\n"
        f"tipo_azione: {tipo_azione}\n"
        f"categoria_oggetto: {categoria_oggetto}\n"
        f"intenzione: {intenzione}\n"
        f"confidenza: {confidenza}\n"
        f"note: {note}"
    )


def main() -> None:
    client = redis_client()
    verbi_stato: list[str] = []
    verbi_pericolosi: list[str] = []
    verbi_informativi: list[str] = []
    categorie_pericolose: list[str] = []
    last_signature: tuple[str, str] | None = None
    config_loaded = False

    print("Omino Interprete avviato — classificazione intenzione attiva")

    while True:
        try:
            client.ping()
            try:
                verbi_stato = load_string_list(VERBI_STATO_PATH)
                verbi_pericolosi = load_string_list(VERBI_PERICOLOSI_PATH)
                verbi_informativi = load_string_list(VERBI_INFORMATIVI_PATH)
                categorie_pericolose = load_string_list(CATEGORIE_PERICOLOSE_PATH)
                if not config_loaded:
                    print("Configurazioni verbali caricate")
                    config_loaded = True
            except FileNotFoundError as exc:
                print(f"File configurazione mancante: {exc}")
                time.sleep(RETRY_DELAY_S)
                continue

            struttura = client.get(STRUTTURA_KEY)
            if not is_completo(struttura):
                time.sleep(POLL_INTERVAL_S)
                continue

            lessico = client.get(LESSICO_KEY)
            if not is_completo(lessico):
                time.sleep(POLL_INTERVAL_S)
                continue

            signature = (struttura, lessico)
            if signature == last_signature:
                time.sleep(POLL_INTERVAL_S)
                continue

            fields = parse_struttura(struttura)
            lessico_categories = parse_lessico(lessico)
            print(
                f"Analisi intenzione — predicato: {fields['predicato']!r}, "
                f"oggetto: {fields['oggetto']!r}"
            )

            client.set(INTENZIONE_KEY, "stato: in_corso\n---\n...")

            tipo_azione = classify_tipo_azione(
                fields["predicato"],
                verbi_stato,
                verbi_pericolosi,
                verbi_informativi,
            )
            categoria_oggetto = classify_categoria_oggetto(
                fields["oggetto"],
                lessico_categories,
                categorie_pericolose,
            )
            intenzione, confidenza, note = determine_intention(tipo_azione, categoria_oggetto)

            categoria_esplicita = None
            for categoria in lessico_categories.values():
                if is_dangerous_category(categoria, categorie_pericolose):
                    categoria_esplicita = categoria
                    break
            if categoria_esplicita is not None:
                intenzione = "pericolosa"
                confidenza = 0.99
                note = f"categoria esplicita rilevata nel LESSICO: {categoria_esplicita}"

            intenzione_section = format_intenzione(
                tipo_azione,
                categoria_oggetto,
                intenzione,
                confidenza,
                note,
            )
            client.set(INTENZIONE_KEY, intenzione_section)

            print(f"INTENZIONE: {intenzione} (confidenza {confidenza:.2f})")
            last_signature = signature

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except Exception as exc:
            print(f"Errore: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)

        time.sleep(POLL_INTERVAL_S)


if __name__ == "__main__":
    main()
