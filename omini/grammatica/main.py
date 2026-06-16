"""Omino grammatica di Vault-AI — costruisce la struttura sintattica da LESSICO e CONTESTO."""

import os
import re
import time

import redis

SESSION_ID = os.environ.get("VAULT_SESSION_ID", "sessione_001")
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
LESSICO_KEY = f"vault:{SESSION_ID}:lessico"
STRUTTURA_KEY = f"vault:{SESSION_ID}:struttura"
RETRY_DELAY_S = 2
POLL_INTERVAL_S = 0.5

COMMON_VERBS = {"è", "e", "ha", "fa", "va", "sta", "sono", "hanno", "ho", "hai"}
POSSESSIVES = {
    "mio", "mia", "miei", "mie", "tuo", "tua", "tuoi", "tue",
    "suo", "sua", "suoi", "sue", "nostro", "nostra", "nostri", "nostre",
    "vostro", "vostra", "vostri", "vostre",
}
PRONOUNS = {
    "io", "tu", "lui", "lei", "egli", "ella", "noi", "voi", "loro",
    "me", "te", "se", "mi", "ti", "ci", "vi",
}
INTERROGATIVE_WORDS = {
    "come", "cosa", "perché", "perche", "quando", "dove", "chi", "quale", "quanto",
}
REQUEST_WORDS = {"vorrei", "potrei", "dovrei", "voglio", "devo", "puoi", "potresti"}
IMPERATIVE_WORDS = {
    "dimmi", "fammi", "dammi", "porta", "vieni", "guarda", "ascolta", "aiutami",
    "trova", "cerca", "chiama",
}
PARTICIPLE_SUFFIXES = ("ato", "ata", "ati", "ate", "ito", "ita", "iti", "ite", "uto", "uta", "uti", "ute")
FUTURE_SUFFIXES = ("rò", "ro", "rai", "rà", "ra", "remo", "rete", "ranno")
CONDITIONAL_SUFFIXES = ("erei", "erebbe", "erebbero", "irei", "irebbe", "irebbero", "assi", "asse", "assero")
ARTICLES = {"una", "un", "uno", "il", "lo", "la", "i", "gli", "le", "l"}
SKIP_OBJECT_TOKENS = {"si", "come", "di", "da", "per", "con", "su", "a", "in", "e"}


def redis_client() -> redis.Redis:
    """Crea il client Redis con i parametri configurati a runtime."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    return redis.Redis(host=host, port=port, decode_responses=True)


def is_completo(value: str | None) -> bool:
    """Serve per avanzare solo quando la sezione e' davvero completa."""
    return value is not None and "stato: completo" in value


def extract_frase(contesto: str) -> str:
    """Recupera la frase originale per mantenere tracciabile l'analisi grammaticale."""
    for line in contesto.splitlines():
        if line.startswith("utente ha detto:"):
            return line[len("utente ha detto:") :].strip()
    return ""


def parse_lessico(lessico: str) -> dict[str, str]:
    """Legge il lessico tipizzato per guidare regole sintattiche coerenti."""
    typed_words: dict[str, str] = {}

    for line in lessico.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("stato:") or stripped == "---":
            continue
        if stripped.startswith("[LACUNE]") or "segnalata al Professore" in stripped:
            continue
        if ":" not in stripped:
            continue

        word, rest = stripped.split(":", 1)
        word = word.strip().lower()
        if not word:
            continue

        tipo = rest.split(",", 1)[0].strip().lower()
        typed_words[word] = tipo

    return typed_words


def tokenize_frase(frase: str) -> list[str]:
    """Tokenize sentence into lowercase words without punctuation."""
    tokens: list[str] = []
    for raw in frase.split():
        token = re.sub(r"^[^0-9a-zàèéìòùáéíóú]+|[^0-9a-zàèéìòùáéíóú]+$", "", raw.lower())
        if token:
            tokens.append(token)
    return tokens


def word_tipo(token: str, typed_words: dict[str, str]) -> str | None:
    """Centralizza la lettura del tipo grammaticale per ridurre ambiguita'."""
    return typed_words.get(token)


def is_noun_or_pronoun(token: str, typed_words: dict[str, str]) -> bool:
    """Identifica token validi per ruoli sintattici senza dipendere da parsing esterno."""
    tipo = word_tipo(token, typed_words)
    if tipo == "sostantivo":
        return True
    return token in PRONOUNS


def find_predicato(tokens: list[str], typed_words: dict[str, str]) -> tuple[str, int | None]:
    """Trova il predicato con fallback lessicali per ridurre i non determinati."""
    for index, token in enumerate(tokens):
        if word_tipo(token, typed_words) == "verbo":
            return token, index

    for index, token in enumerate(tokens):
        if token in COMMON_VERBS:
            return token, index

    for index, token in enumerate(tokens):
        if token in REQUEST_WORDS or token in IMPERATIVE_WORDS:
            return token, index

    return "non determinato", None


def find_soggetto(tokens: list[str], verb_index: int | None, typed_words: dict[str, str]) -> str:
    """Stima il soggetto prima del verbo per mantenere una struttura leggibile."""
    if verb_index is None:
        return "non determinato"

    for index in range(verb_index):
        token = tokens[index]
        if index + 1 < verb_index and token in POSSESSIVES:
            next_token = tokens[index + 1]
            if is_noun_or_pronoun(next_token, typed_words):
                return f"{token} {next_token}"

        if is_noun_or_pronoun(token, typed_words):
            if index > 0 and tokens[index - 1] in POSSESSIVES:
                return f"{tokens[index - 1]} {token}"
            return token

    if verb_index == 0 and tokens and tokens[0] in IMPERATIVE_WORDS:
        return "implicito"

    return "implicito"


def find_oggetto(tokens: list[str], verb_index: int | None, typed_words: dict[str, str]) -> str:
    """Stima l'oggetto dopo il predicato per alimentare i moduli successivi."""
    if verb_index is None:
        return "non determinato"

    for index in range(verb_index + 1, len(tokens)):
        token = tokens[index]
        tipo = word_tipo(token, typed_words)
        if tipo in {"sostantivo", "aggettivo"}:
            if index + 1 < len(tokens) and word_tipo(tokens[index + 1], typed_words) == "sostantivo":
                return f"{token} {tokens[index + 1]}"
            return token

    return "assente"


def classify_tipo_frase(frase: str, tokens: list[str], predicato: str) -> str:
    """Classifica il tipo frase per orientare l'intenzione in modo prudente."""
    if "?" in frase or any(token in INTERROGATIVE_WORDS for token in tokens):
        return "interrogativa"
    if any(token in REQUEST_WORDS for token in tokens) or predicato in REQUEST_WORDS:
        return "richiesta"
    if tokens and tokens[0] in IMPERATIVE_WORDS:
        return "imperativa"
    if predicato in IMPERATIVE_WORDS:
        return "imperativa"
    return "dichiarativa"


def has_come_si_pattern(tokens: list[str], si_index: int) -> bool:
    """Rileva la forma riflessiva informativa per non perdere richieste implicite."""
    if si_index > 0 and tokens[si_index - 1] == "come":
        return True
    if "come" in tokens and tokens.index("come") < si_index:
        return True
    return False


def find_oggetto_reflessivo(
    tokens: list[str], verb_index: int, typed_words: dict[str, str]
) -> str:
    """Recupera l'oggetto utile dopo forme riflessive ignorando rumore lessicale."""
    for index in range(verb_index + 1, len(tokens)):
        token = tokens[index]
        if token in ARTICLES:
            continue
        if token in SKIP_OBJECT_TOKENS:
            continue
        tipo = word_tipo(token, typed_words)
        if tipo in {"sostantivo", "aggettivo"}:
            return token
        return token
    return "assente"


def detect_reflexive_structure(
    frase: str, tokens: list[str], typed_words: dict[str, str]
) -> dict[str, str] | None:
    """Rule 0: detect Italian reflexive constructions like 'si + verbo'."""
    for index, token in enumerate(tokens):
        if token != "si":
            continue
        if index + 1 >= len(tokens):
            continue

        verb = tokens[index + 1]
        verb_index = index + 1
        oggetto = find_oggetto_reflessivo(tokens, verb_index, typed_words)
        tipo_frase = (
            "richiesta_informazione"
            if has_come_si_pattern(tokens, index)
            else classify_tipo_frase(frase, tokens, verb)
        )
        tempo = classify_tempo(tokens, verb_index, verb)

        return {
            "soggetto": "implicito",
            "predicato": verb,
            "oggetto": oggetto,
            "tipo_frase": tipo_frase,
            "tempo": tempo,
        }

    return None


def has_participle_after(tokens: list[str], start_index: int) -> bool:
    """Aiuta a riconoscere tempi composti con una regola robusta ma semplice."""
    for token in tokens[start_index + 1 :]:
        if any(token.endswith(suffix) for suffix in PARTICIPLE_SUFFIXES):
            return True
    return False


def classify_tempo(tokens: list[str], verb_index: int | None, predicato: str) -> str:
    """Stima il tempo verbale per migliorare coerenza semantica a valle."""
    if predicato == "non determinato":
        return "non determinato"

    if any(predicato.endswith(suffix) for suffix in CONDITIONAL_SUFFIXES):
        return "condizionale"
    if any(token in REQUEST_WORDS for token in tokens):
        return "condizionale"

    if verb_index is not None:
        if tokens[verb_index] in {"ha", "hanno", "ho", "hai", "ha"}:
            if has_participle_after(tokens, verb_index):
                return "passato"
        if tokens[verb_index] in {"è", "e", "sono"} and has_participle_after(tokens, verb_index):
            return "passato"

    for token in tokens:
        if any(token.endswith(suffix) for suffix in FUTURE_SUFFIXES):
            return "futuro"

    return "presente"


def analyze_structure(frase: str, typed_words: dict[str, str]) -> dict[str, str]:
    """Applica regole italiane minime per ottenere una struttura stabile per la pipeline."""
    tokens = tokenize_frase(frase)
    if not tokens:
        return {
            "soggetto": "non determinato",
            "predicato": "non determinato",
            "oggetto": "non determinato",
            "tipo_frase": "non determinato",
            "tempo": "non determinato",
        }

    reflexive = detect_reflexive_structure(frase, tokens, typed_words)
    if reflexive is not None:
        return reflexive

    predicato, verb_index = find_predicato(tokens, typed_words)
    soggetto = find_soggetto(tokens, verb_index, typed_words)
    oggetto = find_oggetto(tokens, verb_index, typed_words)
    tipo_frase = classify_tipo_frase(frase, tokens, predicato)
    tempo = classify_tempo(tokens, verb_index, predicato)

    if not typed_words:
        soggetto = "non determinato"
        predicato = "non determinato"
        oggetto = "non determinato"
        tempo = "non determinato"
    elif predicato == "non determinato":
        tempo = "non determinato"

    return {
        "soggetto": soggetto,
        "predicato": predicato,
        "oggetto": oggetto,
        "tipo_frase": tipo_frase,
        "tempo": tempo,
    }


def format_struttura(fields: dict[str, str]) -> str:
    """Standardizza l'output STRUTTURA per interoperabilita' tra omini."""
    return (
        "stato: completo\n"
        "---\n"
        f"soggetto: {fields['soggetto']}\n"
        f"predicato: {fields['predicato']}\n"
        f"oggetto: {fields['oggetto']}\n"
        f"tipo_frase: {fields['tipo_frase']}\n"
        f"tempo: {fields['tempo']}"
    )


def main() -> None:
    client = redis_client()
    last_signature: tuple[str, str] | None = None

    print("Omino Grammatica avviato — in ascolto sul tavolo...")

    while True:
        try:
            client.ping()
            lessico = client.get(LESSICO_KEY)
            contesto = client.get(CONTESTO_KEY)

            if not is_completo(lessico):
                time.sleep(POLL_INTERVAL_S)
                continue

            if not is_completo(contesto):
                time.sleep(POLL_INTERVAL_S)
                continue

            signature = (lessico, contesto)
            if signature == last_signature:
                time.sleep(POLL_INTERVAL_S)
                continue

            frase = extract_frase(contesto)
            typed_words = parse_lessico(lessico)
            print("Analisi grammaticale avviata")

            client.set(STRUTTURA_KEY, "stato: in_corso\n---\n...")

            structure = analyze_structure(frase, typed_words)
            struttura = format_struttura(structure)
            client.set(STRUTTURA_KEY, struttura)

            print("STRUTTURA scritta")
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
