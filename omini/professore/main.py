"""
Vault-AI professore omino — resolves dizionario lacune via WordNet and Phi-3 Mini.
"""

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from nltk.corpus import wordnet as wn

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DIZIONARIO_DIR = PROJECT_ROOT / "omini" / "dizionario"
LACUNE_PATH = DIZIONARIO_DIR / "lacune.json"
ONTOLOGIA_PATH = DIZIONARIO_DIR / "ontologia_locale.json"
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "phi3:mini"
OLLAMA_TIMEOUT_S = 120

POS_LABELS = {
    "n": "sostantivo",
    "v": "verbo",
    "a": "aggettivo",
    "r": "avverbio",
    "s": "aggettivo",
}

LEMMA_SUFFIXES = ("erei", "ando", "endo", "ato", "ata", "iti", "ite", "are", "ere", "ire")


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


def extract_lacuna_word(item) -> str:
    """Normalizza la lacuna per confronti consistenti tra run diversi."""
    if isinstance(item, str):
        return item.strip().lower()
    if isinstance(item, dict):
        return str(item.get("parola", "")).strip().lower()
    return ""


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


def generate_word_variants(word: str) -> list[str]:
    """Genera varianti per aumentare la copertura lessicale di WordNet."""
    variants: list[str] = [word]

    for suffix in LEMMA_SUFFIXES:
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            variants.append(word[: -len(suffix)])

    for ending, infinitive_endings in (
        ("o", ("are", "ere", "ire")),
        ("i", ("are", "ere", "ire")),
        ("a", ("are", "ere")),
    ):
        if word.endswith(ending) and len(word) > len(ending) + 2:
            stem = word[: -len(ending)]
            for inf in infinitive_endings:
                variants.append(f"{stem}{inf}")

    unique: list[str] = []
    seen: set[str] = set()
    for variant in variants:
        if variant and variant not in seen:
            unique.append(variant)
            seen.add(variant)
    return unique


def lookup_wordnet_for_pos(word: str, pos) -> list:
    """Isola la query WordNet per facilitare fallback e test."""
    return list(wn.synsets(word, pos=pos, lang="ita"))


def build_wordnet_entry(word: str, synsets: list) -> dict:
    """Costruisce un record ontologico completo da evidenze WordNet."""
    best = max(synsets, key=lambda syn: len(syn.lemmas(lang="ita")))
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
    for synset in synsets:
        for name in italian_lemma_names(synset):
            if name.lower() != word.lower() and name not in synonyms:
                synonyms.append(name)

    confidenza = 0.7 if len(synsets) >= 2 else 0.5
    return {
        "tipo": tipo,
        "categoria": categoria,
        "sinonimi": synonyms[:8],
        "padre": padre,
        "confidenza": confidenza,
        "fonte": "wordnet",
        "aggiornato": date.today().isoformat(),
    }


def lookup_wordnet_extended(word: str) -> dict | None:
    """Prova strategie progressive per risolvere parole difficili prima di Phi-3."""
    variants = generate_word_variants(word)
    noun_synsets: dict[int, object] = {}
    verb_synsets: dict[int, object] = {}

    for variant in variants:
        for synset in lookup_wordnet_for_pos(variant, wn.NOUN):
            noun_synsets[synset.offset()] = synset

    if noun_synsets:
        return build_wordnet_entry(word, list(noun_synsets.values()))

    for variant in variants:
        for synset in lookup_wordnet_for_pos(variant, wn.VERB):
            verb_synsets[synset.offset()] = synset

    if verb_synsets:
        return build_wordnet_entry(word, list(verb_synsets.values()))

    return None


def build_phi_prompt(word: str) -> str:
    """Imposta un prompt rigido per ottenere output JSON piu' affidabile."""
    return (
        f"Sei un linguista italiano. Per la parola italiana '{word}' rispondi SOLO "
        "con questo JSON senza altri testi:\n"
        '{"tipo": "nome|verbo|aggettivo", "categoria": "categoria semantica principale", '
        '"sinonimi": ["sin1", "sin2"], "padre": "categoria più ampia"}\n'
        "La categoria deve essere una parola singola in italiano."
    )


def call_ollama(prompt: str) -> str:
    """Incapsula la chiamata modello per centralizzare timeout e gestione errori."""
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


def normalize_tipo(tipo: str) -> str:
    """Riduce varianti etichetta per mantenere un'ontologia consistente."""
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
    if candidates:
        return candidates[0]
    return "sconosciuto"


def parse_phi_json_manual(text: str) -> dict:
    """Recupera campi anche da output sporchi per evitare perdita totale del risultato."""
    cleaned = re.sub(r"\s+", " ", text.strip())

    def extract_quoted_field(field: str) -> str | None:
        pattern = rf'["\']{field}["\']\s*:\s*["\']([^"\']+)["\']'
        match = re.search(pattern, cleaned, re.IGNORECASE)
        return match.group(1).strip() if match else None

    tipo = extract_quoted_field("tipo")
    categoria = extract_quoted_field("categoria")
    padre = extract_quoted_field("padre")

    sinonimi: list[str] = []
    sinonimi_block = re.search(
        r'["\']sinonimi["\']\s*:\s*\[(.*?)\]',
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if sinonimi_block:
        sinonimi = [
            item.strip()
            for item in re.findall(r'["\']([^"\']+)["\']', sinonimi_block.group(1))
            if item.strip()
        ]

    result: dict = {}
    if tipo:
        result["tipo"] = tipo
    if categoria:
        result["categoria"] = categoria
    if sinonimi_block is not None:
        result["sinonimi"] = sinonimi
    if padre:
        result["padre"] = padre
    return result


def parse_phi_json(text: str) -> dict:
    """Effettua parsing tollerante per massimizzare robustezza con modelli locali."""
    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end <= start:
        return parse_phi_json_manual(text)

    json_str = text[start : end + 1]
    data: dict | None = None

    try:
        parsed = json.loads(json_str)
        if isinstance(parsed, dict):
            data = parsed
    except json.JSONDecodeError:
        compact = re.sub(r"\s+", " ", json_str.strip())
        try:
            parsed = json.loads(compact)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            data = None

    if data is None:
        data = parse_phi_json_manual(text)

    return data if isinstance(data, dict) else {}


def build_professore_entry(phi_data: dict) -> dict:
    """Compila i campi mancanti con default espliciti per non interrompere il flusso."""
    partial = False

    if "tipo" not in phi_data or not str(phi_data.get("tipo", "")).strip():
        partial = True
        tipo = "non_determinato"
    else:
        tipo = normalize_tipo(str(phi_data["tipo"]))

    if "categoria" not in phi_data or not str(phi_data.get("categoria", "")).strip():
        partial = True
        categoria = "non_determinato"
    else:
        categoria = str(phi_data["categoria"]).strip()

    if "sinonimi" not in phi_data:
        partial = True
        sinonimi: list[str] = []
    elif not isinstance(phi_data["sinonimi"], list):
        partial = True
        sinonimi = []
    else:
        sinonimi = [
            str(item).strip() for item in phi_data["sinonimi"] if str(item).strip()
        ]

    if "padre" not in phi_data or not str(phi_data.get("padre", "")).strip():
        partial = True
        padre = "non_determinato"
    else:
        padre = str(phi_data["padre"]).strip()

    return {
        "tipo": tipo,
        "categoria": categoria,
        "sinonimi": sinonimi,
        "padre": padre,
        "confidenza": 0.4 if partial else 0.8,
        "fonte": "professore_parziale" if partial else "professore",
        "aggiornato": date.today().isoformat(),
    }


def process_word(word: str) -> tuple[dict | None, bool]:
    """
    Risolve una lacuna prima con WordNet e poi con Phi-3 per massimizzare successo.
    Restituisce (entry_ontologia, successo).
    """
    wordnet_entry = lookup_wordnet_extended(word)
    if wordnet_entry:
        print(f"  {word}: risolta via WordNet")
        return wordnet_entry, True

    try:
        prompt = build_phi_prompt(word)
        raw_response = call_ollama(prompt)
        phi_data = parse_phi_json(raw_response)
        entry = build_professore_entry(phi_data)
        if entry["fonte"] == "professore_parziale":
            print(f"  {word}: risolta via Professore (Phi-3 parziale)")
        else:
            print(f"  {word}: risolta via Professore (Phi-3)")
        return entry, True
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"  {word}: fallita — {exc}")
        return None, False


def main() -> int:
    print("=" * 60)
    print("OMINO PROFESSORE — risoluzione lacune dizionario")
    print("=" * 60)
    print(f"Lacune:    {LACUNE_PATH}")
    print(f"Ontologia: {ONTOLOGIA_PATH}")
    print()

    lacune = load_json(LACUNE_PATH, [])
    if not isinstance(lacune, list):
        print("ERRORE: lacune.json deve contenere una lista")
        return 1

    words = [extract_lacuna_word(item) for item in lacune]
    words = [word for word in words if word]

    if not words:
        print("Nessuna lacuna da processare")
        return 0

    ontologia = load_json(ONTOLOGIA_PATH, {})
    if not isinstance(ontologia, dict):
        ontologia = {}

    remaining_lacune: list = []
    processed = 0
    succeeded = 0
    failed = 0

    seen: set[str] = set()
    for item in lacune:
        word = extract_lacuna_word(item)
        if not word or word in seen:
            continue
        seen.add(word)
        processed += 1

        entry, success = process_word(word)
        if success and entry:
            ontologia[word] = entry
            succeeded += 1
        else:
            remaining_lacune.append({"parola": word, "nota": "fallito"})
            failed += 1

    save_json(ONTOLOGIA_PATH, ontologia)
    save_json(LACUNE_PATH, remaining_lacune)

    print()
    print("=" * 60)
    print("REPORT")
    print("=" * 60)
    print(f"  Parole processate: {processed}")
    print(f"  Riuscite:          {succeeded}")
    print(f"  Fallite:           {failed}")
    print(f"  Lacune residue:    {len(remaining_lacune)}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
