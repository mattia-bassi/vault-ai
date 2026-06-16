import os
import redis
import time

r = redis.Redis(
    host=os.environ.get("REDIS_HOST", "tavolo"),
    port=int(os.environ.get("REDIS_PORT", 6379)),
    decode_responses=True,
)

STOPWORDS = {
    'il','lo','la','i','gli','le','un','uno','una','e','è','di','da',
    'in','con','su','per','tra','fra','a','al','del','della','dei','che',
    'ha','ho','hai','mio','mia','suo','sua','non','si','mi','ti','ci',
    'vi','se','ma','o','anche','come','più','questo','questa','questi',
    'queste','loro','lui','lei','noi','voi'
}

QUESTION_WORDS = {'come','cosa','perché','quando','dove','chi','quale','quanto','perche'}
REQUEST_WORDS  = {'voglio','devo','puoi','potresti','aiutami','vorrei','fammi','dimmi'}

def extract_entities(text):
    words = text.lower().split()
    return [w.strip('.,!?;:') for w in words
            if w.strip('.,!?;:') not in STOPWORDS and len(w.strip('.,!?;:')) > 2]

def classify_type(text):
    tl = text.lower()
    if '?' in text or any(w in tl.split() for w in QUESTION_WORDS):
        return 'domanda'
    if any(w in tl.split() for w in REQUEST_WORDS):
        return 'richiesta'
    return 'affermazione di assistenza'

def update_memory(entities, memory):
    attivo    = memory.get('attivo', {})
    archiviato = memory.get('archiviato', {})
    for e in entities:
        attivo[e] = attivo.get(e, 0) + 1
    if len(attivo) > 10:
        min_e = min(attivo, key=attivo.get)
        if attivo[min_e] == 1:
            archiviato[min_e] = attivo.pop(min_e)
    return {'attivo': attivo, 'archiviato': archiviato}

def format_contesto(session_id, text, entities, tipo, memory):
    attivo     = memory['attivo']
    archiviato = memory['archiviato']

    attivo_lines = '\n'.join(
        f"{k} — menzionato {v} {'volta' if v==1 else 'volte'}"
        for k,v in sorted(attivo.items(), key=lambda x: -x[1])
    ) or 'vuoto'

    archiviato_lines = '\n'.join(
        f"{k} — menzionato {v} volta — archiviato"
        for k,v in archiviato.items()
    ) or 'vuoto'

    prev = r.llen(f'vault:{session_id}:storia')
    sessione_note = ('prima frase, nessun contesto precedente'
                     if prev == 0 else f'messaggio {prev+1} della sessione')

    ricerca = entities[:3]

    return f"""stato: completo
---
utente ha detto: {text}
entità: {', '.join(entities[:5])}
tipo: {tipo}
ricerca: {', '.join(ricerca)}
sessione: {sessione_note}

[ATTIVO]
{attivo_lines}

[ARCHIVIATO]
{archiviato_lines}"""

def main():
    session_id = os.environ.get("VAULT_SESSION_ID", "sessione_001")
    memory     = {'attivo': {}, 'archiviato': {}}
    print("Omino Archivista avviato — in ascolto...")

    while True:
        try:
            result = r.blpop(f'vault:{session_id}:input', timeout=1)
            if result:
                _, text = result
                print(f"Input ricevuto ({len(text.split())} parole)")

                r.set(f'vault:{session_id}:contesto', 'stato: in_corso\n---\n...')

                entities = extract_entities(text)
                tipo     = classify_type(text)
                memory   = update_memory(entities, memory)
                contesto = format_contesto(session_id, text, entities, tipo, memory)

                r.set(f'vault:{session_id}:contesto', contesto)
                r.rpush(f'vault:{session_id}:storia', text)

                print("CONTESTO scritto")

        except redis.ConnectionError:
            print("Redis non raggiungibile, ritento...")
            time.sleep(2)
        except Exception as e:
            print(f"Errore: {e}")
            time.sleep(1)

if __name__ == '__main__':
    main()
