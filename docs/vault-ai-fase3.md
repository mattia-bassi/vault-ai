# Vault-AI — Fase 3 — Omino Ricerca
> Completata: 11 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Implementare l'omino ricerca e la pipeline di indicizzazione della wiki. L'omino legge il CONTESTO dal tavolo, cerca nell'indice invertito e scrive i chunk più rilevanti nella sezione WIKI.

---

## File implementati

| File | Ruolo |
|---|---|
| `omini/ricerca/indicizza.py` | Legge wiki/*.md, crea chunk, costruisce indice invertito |
| `omini/ricerca/main.py` | Legge CONTESTO, cerca per substring, scrive WIKI |
| `omini/ricerca/requirements.txt` | Dipendenza `redis==5.0.1` |
| `omini/ricerca/Dockerfile` | Python 3.12 |
| `wiki/gatto-malattie.md` | Malattie comuni del gatto (~575 parole) |
| `wiki/gatto-cure-domiciliari.md` | Cure domiciliari (~608 parole) |
| `wiki/veterinario-guida.md` | Guida al veterinario (~665 parole) |
| `wiki/gatto-alimentazione.md` | Alimentazione del gatto (~646 parole) |
| `indice/indice.json` | Indice invertito — 63 chunk, 964 termini |

---

## Logica indicizzazione

`indicizza.py` divide ogni file Markdown in chunk semantici:
- Taglia ai paragrafi — ogni riga vuota è un punto di taglio
- Paragrafi sotto 20 parole vengono uniti al successivo
- Rimuove stopword italiane prima di indicizzare
- Salva chunk e indice invertito in `indice/indice.json`

### Struttura indice.json

```json
{
  "chunks": {
    "0": {"testo": "...", "file": "gatto-malattie.md", "parole": ["febbre", "gatto"]},
    "1": {...}
  },
  "indice": {
    "febbre": ["0", "2", "7"],
    "gatto":  ["0", "1", "2", "3"],
    "veterinario": ["42", "57", "58"]
  }
}
```

### Risultati indicizzazione

| File | Chunk |
|---|---|
| `gatto-alimentazione.md` | 18 |
| `gatto-cure-domiciliari.md` | 14 |
| `gatto-malattie.md` | 13 |
| `veterinario-guida.md` | 18 |
| **Totale** | **63 chunk, 964 termini** |

---

## Logica ricerca

`main.py` — flusso Redis:

```
vault:sessione_001:contesto (stato: completo)
    │
    ▼
Estrae parole da campo "ricerca:"
    │
    ▼
Substring match sui termini dell'indice
    │
    ▼
Intersezione liste chunk per parola trovata
    │
    ▼
Top 3 chunk per numero di parole trovate
    │
    ▼
vault:sessione_001:wiki (stato: completo)
```

### Formato sezione WIKI su Redis

```
stato: completo
---
57 (veterinario-guida.md): Chiedi sempre un preventivo prima di
accertamenti non urgenti...

58 (veterinario-guida.md): Per reperire un servizio fuori orario:
- Cerca online "veterinario di guardia"...

3 (gatto-alimentazione.md): I cibi casalinghi preparati in casa
senza supervisione veterinaria...
```

---

## Avvio sistema

```powershell
cd C:\Programmazione\Vault-Ai

# 1. Indicizza la wiki
python omini\ricerca\indicizza.py

# 2. Avvia tavolo + archivista + ricerca
docker compose up tavolo archivista ricerca -d

# 3. Invia un messaggio
python omini\archivista\test_archivista.py

# 4. Verifica il tavolo
python test_tavolo.py
```

---

## Problemi noti

- La ricerca usa substring match — parole funzionali ("cosa", "devo", "fare") non trovano chunk pertinenti. La ricerca per categorie semantiche con WordNet risolverà questo nella Fase 5.
- I chunk restituiti non sono sempre i più rilevanti per la domanda — dipende dalla qualità del match substring. Migliorerà con le categorie semantiche.

---

## Verifiche completate

- [x] `indicizza.py` crea 63 chunk da 4 file Markdown
- [x] Indice invertito con 964 termini salvato in `indice/indice.json`
- [x] Container ricerca si avvia e connette a Redis
- [x] Legge CONTESTO e aspetta stato: completo
- [x] Cerca nell'indice e trova chunk pertinenti
- [x] Scrive WIKI su Redis con stato: completo
- [x] `test_tavolo.py` — wiki: PRONTA ✓
- [x] Sistema Archivista + Ricerca funzionante end-to-end

---

## Fase successiva — Fase 4

**Obiettivo:** Omino coordinatore — sistema minimo funzionante.

Implementare il coordinatore con Phi-3 Mini via Ollama. Leggere CONTESTO + WIKI dal tavolo e assemblare una risposta in linguaggio naturale.
