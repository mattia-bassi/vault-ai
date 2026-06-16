"""
Build inverted index from wiki Markdown files into indice/indice.json.
"""

import json
import re
import sys
from pathlib import Path

STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "e", "è", "di", "da",
    "in", "con", "su", "per", "tra", "fra", "a", "al", "del", "della", "dei", "che",
    "ha", "ho", "hai", "mio", "mia", "suo", "sua", "non", "si", "mi", "ti", "ci",
    "vi", "se", "ma", "o", "anche", "come", "più", "questo", "questa", "questi",
    "queste", "loro", "lui", "lei", "noi", "voi",
}

MIN_CHUNK_WORDS = 20
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
WIKI_DIR = PROJECT_ROOT / "wiki"
INDICE_PATH = PROJECT_ROOT / "indice" / "indice.json"


def tokenize(text: str) -> list[str]:
    """Extract indexable words, removing Italian stopwords and short tokens."""
    words: list[str] = []
    for raw in text.lower().split():
        word = re.sub(r"^[^a-zàèéìòùáéíóúäöüñ]+|[^a-zàèéìòùáéíóúäöüñ]+$", "", raw)
        if word and word not in STOPWORDS and len(word) > 2:
            words.append(word)
    return words


def split_paragraphs(text: str) -> list[str]:
    """Split markdown text into paragraphs using blank lines as separators."""
    paragraphs: list[str] = []
    current: list[str] = []

    for line in text.splitlines():
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append("\n".join(current))
            current = []

    if current:
        paragraphs.append("\n".join(current))

    return paragraphs


def merge_short_paragraphs(paragraphs: list[str]) -> list[str]:
    """Merge paragraphs under MIN_CHUNK_WORDS with the following paragraph."""
    if not paragraphs:
        return []

    merged: list[str] = []
    buffer = ""
    i = 0

    while i < len(paragraphs):
        paragraph = paragraphs[i]
        combined = f"{buffer}\n\n{paragraph}".strip() if buffer else paragraph
        word_count = len(combined.split())

        if word_count < MIN_CHUNK_WORDS and i + 1 < len(paragraphs):
            buffer = combined
            i += 1
            continue

        merged.append(combined)
        buffer = ""
        i += 1

    if buffer:
        if merged:
            merged[-1] = f"{merged[-1]}\n\n{buffer}"
        else:
            merged.append(buffer)

    return merged


def build_index(wiki_dir: Path) -> tuple[dict, dict, dict]:
    """Read wiki files and build chunks plus inverted index."""
    chunks: dict[str, dict] = {}
    indice: dict[str, list[str]] = {}
    per_file_counts: dict[str, int] = {}
    chunk_id = 0

    md_files = sorted(wiki_dir.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No Markdown files found in {wiki_dir}")

    for md_file in md_files:
        text = md_file.read_text(encoding="utf-8")
        paragraphs = merge_short_paragraphs(split_paragraphs(text))
        file_chunk_count = 0

        for paragraph in paragraphs:
            words = tokenize(paragraph)
            if not words:
                continue

            chunk_key = str(chunk_id)
            chunks[chunk_key] = {
                "testo": paragraph,
                "file": md_file.name,
                "parole": words,
            }

            for word in set(words):
                indice.setdefault(word, [])
                if chunk_key not in indice[word]:
                    indice[word].append(chunk_key)

            chunk_id += 1
            file_chunk_count += 1

        per_file_counts[md_file.name] = file_chunk_count
        print(f"  {md_file.name}: {file_chunk_count} chunk")

    return chunks, indice, per_file_counts


def main() -> int:
    print("=" * 60)
    print("INDICIZZAZIONE WIKI — Vault-AI")
    print("=" * 60)
    print(f"Wiki:   {WIKI_DIR}")
    print(f"Output: {INDICE_PATH}")
    print()

    if not WIKI_DIR.is_dir():
        print(f"ERRORE: cartella wiki non trovata — {WIKI_DIR}")
        return 1

    try:
        chunks, indice, per_file_counts = build_index(WIKI_DIR)
    except FileNotFoundError as exc:
        print(f"ERRORE: {exc}")
        return 1

    INDICE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"chunks": chunks, "indice": indice}
    INDICE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    total_chunks = len(chunks)
    print()
    print(f"Totale chunk: {total_chunks}")
    print(f"Termini indicizzati: {len(indice)}")
    print(f"Indice salvato in {INDICE_PATH}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
