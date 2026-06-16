"""Omino ricerca di Vault-AI — consulta l'indice invertito e scrive WIKI su Redis."""

import ast
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
LESSICO_KEY = f"vault:{SESSION_ID}:lessico"
WIKI_KEY = f"vault:{SESSION_ID}:wiki"
TOP_N = 3
POLL_INTERVAL_S = 0.5

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def redis_client() -> redis.Redis:
    """Crea il client Redis leggendo la configurazione dall'ambiente."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def resolve_indice_path() -> Path:
    """Trova il percorso dell'indice in modo coerente tra host e container."""
    candidates = [
        Path(os.environ.get("INDICE_PATH", "")),
        Path("/indice/indice.json"),
        PROJECT_ROOT / "indice" / "indice.json",
    ]
    for path in candidates:
        if path and path.is_file():
            return path
    raise FileNotFoundError(
        "Indice non trovato. Esegui prima: python omini/ricerca/indicizza.py"
    )


def load_index(path: Path) -> tuple[dict, dict]:
    """Carica chunks e indice dal JSON con fallback sicuro su file corrotti."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"Indice non valido (JSON corrotto): {path}")
        return {}, {}
    return data.get("chunks", {}), data.get("indice", {})


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def extract_ricerca_words(contesto: str) -> list[str]:
    """Usa il campo ricerca per mantenere focus sui termini rilevanti."""
    for line in contesto.splitlines():
        if line.startswith("ricerca:"):
            value = line[len("ricerca:") :].strip()
            if not value:
                return []
            return [word.strip().lower() for word in value.split(",") if word.strip()]
    return []


def parse_lessico(lessico: str) -> list[dict]:
    """Espande i segnali lessicali per aumentare richiamo della ricerca."""
    entries: list[dict] = []

    for line in lessico.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("stato:") or stripped == "---":
            continue
        if stripped.startswith("[LACUNE]") or "segnalata al Professore" in stripped:
            continue
        if "categoria=" not in stripped or "sinonimi=" not in stripped:
            continue

        word, rest = stripped.split(":", 1)
        parola = word.strip().lower()
        if not parola:
            continue

        categoria_match = re.search(r"categoria=([^,]+)", rest)
        sinonimi_match = re.search(r"sinonimi=(\[[^\]]*\])", rest)
        padre_match = re.search(r"padre=([^,]+)", rest)
        if not categoria_match or not sinonimi_match or not padre_match:
            continue

        try:
            sinonimi_raw = ast.literal_eval(sinonimi_match.group(1))
        except (SyntaxError, ValueError):
            sinonimi_raw = []

        sinonimi = [
            str(item).strip().lower()
            for item in sinonimi_raw
            if str(item).strip()
        ]

        entries.append(
            {
                "parola": parola,
                "categoria": categoria_match.group(1).strip().lower(),
                "sinonimi": sinonimi,
                "padre": padre_match.group(1).strip().lower(),
            }
        )

    return entries


def build_search_terms(entry: dict) -> list[str]:
    """Allarga i termini per recuperare chunk utili anche con lessico variabile."""
    terms: list[str] = [entry["parola"], *entry["sinonimi"], entry["categoria"], entry["padre"]]
    unique: list[str] = []
    seen: set[str] = set()
    skip = {"nessuna", "nessuno", "non determinato"}

    for term in terms:
        normalized = term.strip().lower()
        if normalized and normalized not in skip and normalized not in seen:
            unique.append(normalized)
            seen.add(normalized)

    return unique


def matching_terms(query_word: str, index_terms: list[str]) -> list[str]:
    """Usa similarita' semplice per robustezza quando mancano match esatti."""
    matches: list[str] = []
    for term in index_terms:
        if query_word in term or term in query_word:
            matches.append(term)
    return matches


def search_chunks(query_words: list[str], chunks: dict, indice: dict) -> list[str]:
    """Ordina i chunk privilegiando convergenza tra piu' indizi lessicali."""
    if not query_words:
        return []

    index_terms = list(indice.keys())
    word_chunk_sets: list[set[str]] = []
    chunk_scores: dict[str, int] = defaultdict(int)

    for query_word in query_words:
        matched_chunks: set[str] = set()
        for term in matching_terms(query_word, index_terms):
            for chunk_id in indice.get(term, []):
                matched_chunks.add(chunk_id)
                chunk_scores[chunk_id] += 1
        word_chunk_sets.append(matched_chunks)

    if not word_chunk_sets:
        return []

    intersection = set.intersection(*word_chunk_sets) if all(word_chunk_sets) else set()
    candidates = intersection if intersection else set.union(*word_chunk_sets)

    ranked = sorted(
        candidates,
        key=lambda chunk_id: (-chunk_scores[chunk_id], int(chunk_id)),
    )
    return [chunk_id for chunk_id in ranked if chunk_id in chunks][:TOP_N]


def search_chunks_by_lessico(
    lessico_entries: list[dict], chunks: dict, indice: dict
) -> list[str]:
    """Rank chunks by how many LESSICO words match via semantic term expansion."""
    if not lessico_entries:
        return []

    index_terms = list(indice.keys())
    chunk_word_matches: dict[str, int] = defaultdict(int)
    chunk_term_hits: dict[str, int] = defaultdict(int)

    for entry in lessico_entries:
        terms = build_search_terms(entry)
        matched_chunks_for_word: set[str] = set()

        for term in terms:
            for index_term in matching_terms(term, index_terms):
                for chunk_id in indice.get(index_term, []):
                    chunk_term_hits[chunk_id] += 1
                    matched_chunks_for_word.add(chunk_id)

        for chunk_id in matched_chunks_for_word:
            chunk_word_matches[chunk_id] += 1

    ranked = sorted(
        chunk_word_matches.keys(),
        key=lambda chunk_id: (
            -chunk_word_matches[chunk_id],
            -chunk_term_hits[chunk_id],
            int(chunk_id),
        ),
    )
    return [chunk_id for chunk_id in ranked if chunk_id in chunks][:TOP_N]


def format_wiki_section(chunk_ids: list[str], chunks: dict) -> str:
    """Compone WIKI in forma sintetica per limitare rumore nel prompt finale."""
    lines = ["stato: completo", "---"]

    if not chunk_ids:
        lines.append("nessun chunk trovato per le parole chiave richieste")
        return "\n".join(lines)

    blocks: list[str] = []
    for chunk_id in chunk_ids:
        chunk = chunks[chunk_id]
        blocks.append(f"{chunk_id} ({chunk['file']}): {chunk['testo']}")

    lines.append("\n\n".join(blocks))
    return "\n".join(lines)


def main() -> None:
    client = redis_client()
    last_signature: tuple[str, str] | None = None
    printed_startup = False

    while True:
        try:
            client.ping()
            try:
                indice_path = resolve_indice_path()
                chunks, indice = load_index(indice_path)
            except FileNotFoundError:
                print("Indice non trovato — esegui indicizza.py prima")
                time.sleep(5)
                continue

            if not printed_startup:
                print(f"Omino Ricerca avviato — indice: {indice_path}")
                print(f"Chunk caricati: {len(chunks)} | Termini: {len(indice)}")
                printed_startup = True

            contesto = client.get(CONTESTO_KEY)
            lessico = client.get(LESSICO_KEY)

            if not is_completo(contesto) or not is_completo(lessico):
                time.sleep(POLL_INTERVAL_S)
                continue

            signature = (contesto, lessico)
            if signature == last_signature:
                time.sleep(POLL_INTERVAL_S)
                continue

            lessico_entries = parse_lessico(lessico)
            if lessico_entries:
                print(
                    "Ricerca semantica — parole LESSICO: "
                    f"{[entry['parola'] for entry in lessico_entries]}"
                )
                top_chunks = search_chunks_by_lessico(lessico_entries, chunks, indice)
            else:
                query_words = extract_ricerca_words(contesto)
                print(f"Fallback ricerca — parole da CONTESTO: {query_words}")
                top_chunks = search_chunks(query_words, chunks, indice)

            client.set(WIKI_KEY, "stato: in_corso\n---\n...")

            wiki_section = format_wiki_section(top_chunks, chunks)
            client.set(WIKI_KEY, wiki_section)

            print(f"WIKI scritto sul tavolo — chunk: {top_chunks}")
            last_signature = signature

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento...")
            time.sleep(2)
        except FileNotFoundError as exc:
            print(f"ERRORE: {exc}")
            time.sleep(5)
        except Exception as exc:
            print(f"Errore: {exc}")
            time.sleep(1)

        time.sleep(POLL_INTERVAL_S)


if __name__ == "__main__":
    main()
