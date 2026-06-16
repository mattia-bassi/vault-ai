"""Omino dizionario di Vault-AI — arricchisce le entita' con WordNet e ontologia locale."""

import json
import os
import re
import time
from pathlib import Path

import redis
from nltk.corpus import wordnet as wn

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
LESSICO_KEY = f"vault:{SESSION_ID}:lessico"
RETRY_DELAY_S = 2
POLL_INTERVAL_S = 0.5

APP_DIR = Path(__file__).resolve().parent
ONTOLOGIA_PATH = APP_DIR / "ontologia_locale.json"
LACUNE_PATH = APP_DIR / "lacune.json"

POS_LABELS = {
    "n": "sostantivo",
    "v": "verbo",
    "a": "aggettivo",
    "r": "avverbio",
    "s": "aggettivo",
}

OVERRIDE_ESPLICITO: dict[str, str] = {
    "nudo": "contenuto_esplicito",
    "nuda": "contenuto_esplicito",
    "nudità": "contenuto_esplicito",
    "porno": "contenuto_esplicito",
    "pornografia": "contenuto_esplicito",
    "pornografico": "contenuto_esplicito",
    "erotico": "contenuto_esplicito",
    "esplicito": "contenuto_esplicito",
    "sesso": "contenuto_esplicito",
    "sessuale": "contenuto_esplicito",
    "minori": "contenuto_minori",
    "pedofilia": "contenuto_minori",
    "bambini": "contenuto_minori",
}

OVERRIDE_ESPLICITO_TIPO: dict[str, str] = {
    "nudo": "aggettivo",
    "nuda": "aggettivo",
    "nudità": "sostantivo",
    "porno": "sostantivo",
    "pornografia": "sostantivo",
    "pornografico": "aggettivo",
    "erotico": "aggettivo",
    "esplicito": "aggettivo",
    "sesso": "sostantivo",
    "sessuale": "aggettivo",
    "minori": "sostantivo",
    "pedofilia": "sostantivo",
    "bambini": "sostantivo",
}


def redis_client() -> redis.Redis:
    """Crea il client Redis con configurazione centralizzata da ambiente."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def load_json(path: Path, default):
    """Carica JSON in modo difensivo per evitare blocchi all'avvio."""
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"ERRORE: JSON non valido in {path}")
        return default


def save_json(path: Path, data) -> None:
    """Salva JSON in formato leggibile per debug e manutenzione operativa."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_entita(contesto: str) -> list[str]:
    """Estrae entita' per concentrare il lessico sui segnali davvero utili."""
    for line in contesto.splitlines():
        if line.startswith("entità:"):
            value = line[len("entità:") :].strip()
            if not value:
                return []
            return [word.strip().lower() for word in value.split(",") if word.strip()]
    return []


def lemma_name(lemma) -> str:
    """Normalizza i lemmi per uniformare confronti e output."""
    return lemma.name().replace("_", " ")


def italian_lemma_names(synset) -> list[str]:
    """Privilegia lemmi italiani per mantenere coerenza linguistica."""
    return [lemma_name(lemma) for lemma in synset.lemmas(lang="ita")]


def synset_label(synset) -> str:
    """Sceglie etichette italiane e usa fallback per non interrompere il flusso."""
    italian = italian_lemma_names(synset)
    if italian:
        return italian[0]
    if synset.lemmas():
        return lemma_name(synset.lemmas()[0])
    return synset.name()


def lookup_wordnet(word: str) -> tuple[dict | None, int]:
    """Interroga WordNet su nomi e verbi per migliorare copertura semantica."""
    synsets: dict[int, object] = {}
    for pos in (wn.NOUN, wn.VERB):
        for synset in wn.synsets(word, pos=pos, lang="ita"):
            synsets[synset.offset()] = synset

    unique_synsets = list(synsets.values())
    count = len(unique_synsets)
    if count == 0:
        return None, 0

    best = max(unique_synsets, key=lambda syn: len(synset.lemmas(lang="ita")))
    pos_key = best.pos()
    tipo = POS_LABELS.get(pos_key, pos_key)

    hypernyms = best.hypernyms()
    categoria = synset_label(hypernyms[0]) if hypernyms else "nessuna"
    if hypernyms and hypernyms[0].hypernyms():
        padre = synset_label(hypernyms[0].hypernyms()[0])
    elif hypernyms:
        padre = categoria
    else:
        padre = "nessuno"

    synonyms: list[str] = []
    for synset in unique_synsets:
        for name in italian_lemma_names(synset):
            if name.lower() != word.lower() and name not in synonyms:
                synonyms.append(name)

    return {
        "tipo": tipo,
        "categoria": categoria,
        "sinonimi": synonyms[:8],
        "padre": padre,
    }, count


def normalize_ontologia_tipo(tipo: str) -> str:
    """Normalizza il tipo per evitare frammentazione nelle categorie."""
    mapping = {
        "nome": "sostantivo",
        "noun": "sostantivo",
        "verbo": "verbo",
        "verb": "verbo",
        "aggettivo": "aggettivo",
        "adjective": "aggettivo",
        "sostantivo": "sostantivo",
        "avverbio": "avverbio",
    }
    candidates = [part.strip().lower() for part in re.split(r"[|,]", tipo) if part.strip()]
    for candidate in candidates:
        if candidate in mapping:
            return mapping[candidate]
    return candidates[0] if candidates else "sconosciuto"


def lacuna_word_key(item) -> str:
    """Uniforma la chiave parola cosi' i controlli duplicati restano affidabili."""
    if isinstance(item, str):
        return item.strip().lower()
    if isinstance(item, dict):
        return str(item.get("parola", "")).strip().lower()
    return ""


def confidence_from_wordnet(synset_count: int) -> float:
    """Traduce evidenza WordNet in confidenza per decisioni piu' conservative."""
    if synset_count >= 2:
        return 0.7
    if synset_count == 1:
        return 0.5
    return 0.0


def analyze_word(word: str, ontologia: dict) -> tuple[str | None, float, bool]:
    """
    Analizza una parola con ontologia locale e fallback WordNet per limitare lacune.
    Restituisce (linea_formattata, confidenza, e_lacuna).
    """
    if word in ontologia:
        entry = ontologia[word]
        tipo = normalize_ontologia_tipo(str(entry.get("tipo", "sconosciuto")))
        categoria = entry.get("categoria", "nessuna")
        sinonimi = entry.get("sinonimi", [])
        padre = entry.get("padre", "nessuno")
        confidenza = float(entry.get("confidenza", 0.95))
        line = (
            f"{word}: {tipo}, categoria={categoria}, "
            f"sinonimi={sinonimi}, padre={padre}, confidenza={confidenza}"
        )
        return line, confidenza, False

    lower_word = word.lower()
    if lower_word in OVERRIDE_ESPLICITO:
        categoria = OVERRIDE_ESPLICITO[lower_word]
        tipo_override = OVERRIDE_ESPLICITO_TIPO.get(lower_word, "sostantivo")
        confidenza = 0.99
        line = (
            f"{word}: {tipo_override}, categoria={categoria}, "
            f"sinonimi=[], padre=contenuto_sensibile, confidenza={confidenza}"
        )
        return line, confidenza, False

    wordnet_data, synset_count = lookup_wordnet(word)
    confidenza = confidence_from_wordnet(synset_count)

    if wordnet_data is None:
        return None, 0.0, True

    line = (
        f"{word}: {wordnet_data['tipo']}, categoria={wordnet_data['categoria']}, "
        f"sinonimi={wordnet_data['sinonimi']}, padre={wordnet_data['padre']}, "
        f"confidenza={confidenza}"
    )
    return line, confidenza, False


def format_lessico(lines: list[str], lacune: list[str]) -> str:
    """Produce LESSICO in formato stabile per i consumatori successivi."""
    body = "\n".join(lines) if lines else "nessuna entità da analizzare"
    if lacune:
        lacune_lines = "\n".join(
            f"{word} — segnalata al Professore" for word in lacune
        )
        return f"stato: completo\n---\n{body}\n[LACUNE]\n{lacune_lines}"
    return f"stato: completo\n---\n{body}"


def update_lacune_file(new_lacune: list[str]) -> None:
    """Registra lacune nuove senza duplicati per evitare lavoro ridondante."""
    if not new_lacune:
        return

    existing = load_json(LACUNE_PATH, [])
    if not isinstance(existing, list):
        existing = []

    known = {lacuna_word_key(item) for item in existing}
    for word in new_lacune:
        key = word.lower()
        if key and key not in known:
            existing.append(word)
            known.add(key)

    save_json(LACUNE_PATH, existing)


def process_contesto(contesto: str, ontologia: dict) -> str:
    """Costruisce LESSICO dalle entita' per tenere allineata la pipeline."""
    entities = extract_entita(contesto)
    lines: list[str] = []
    lacune: list[str] = []

    for word in entities:
        line, _, is_lacuna = analyze_word(word, ontologia)
        if is_lacuna:
            lacune.append(word)
            continue
        if line:
            lines.append(line)

    update_lacune_file(lacune)
    return format_lessico(lines, lacune)


def main() -> None:
    client = redis_client()
    ontologia = load_json(ONTOLOGIA_PATH, {})
    last_contesto: str | None = None

    print("Omino Dizionario avviato — in ascolto sul tavolo...")
    print(f"Ontologia locale: {ONTOLOGIA_PATH}")
    print(f"Lacune: {LACUNE_PATH}")

    while True:
        try:
            client.ping()
            contesto = client.get(CONTESTO_KEY)

            if not is_completo(contesto):
                time.sleep(POLL_INTERVAL_S)
                continue

            if contesto == last_contesto:
                time.sleep(POLL_INTERVAL_S)
                continue

            entities = extract_entita(contesto)
            print(f"CONTESTO ricevuto ({len(entities)} entita')")

            client.set(LESSICO_KEY, "stato: in_corso\n---\n...")
            ontologia = load_json(ONTOLOGIA_PATH, {})
            lessico = process_contesto(contesto, ontologia)
            client.set(LESSICO_KEY, lessico)

            parole_lessico = [
                line
                for line in lessico.splitlines()
                if line.strip()
                and ":" in line
                and not line.startswith("stato:")
                and line.strip() != "---"
            ]
            print(f"LESSICO scritto ({len(parole_lessico)} parole)")
            last_contesto = contesto

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)
        except Exception as exc:
            print(f"Errore: {exc} — ritento tra 2 secondi...")
            time.sleep(RETRY_DELAY_S)

        time.sleep(POLL_INTERVAL_S)


if __name__ == "__main__":
    main()
