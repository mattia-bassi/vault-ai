# Vault-AI — Fase 4 — Sistema Minimo Funzionante
> Completata: 11 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Implementare l'omino coordinatore e ottenere il primo sistema completo funzionante. Vault-AI risponde in linguaggio naturale a partire dal tavolo Redis.

---

## File implementati

| File | Ruolo |
|---|---|
| `omini/coordinatore/main.py` | Legge tavolo, chiama Phi-3 Mini via Ollama, scrive RISPOSTA |
| `omini/coordinatore/requirements.txt` | Dipendenza `redis==5.0.1` |
| `omini/coordinatore/Dockerfile` | Python 3.12 (sostituisce placeholder C++) |
| `omini/ricerca/main.py` | Legge CONTESTO, cerca nell'indice, scrive WIKI |
| `omini/ricerca/indicizza.py` | Indicizza la wiki in chunk su NVMe |
| `omini/ricerca/requirements.txt` | Dipendenza `redis==5.0.1` |
| `wiki/*.md` | 4 file Markdown di test (~2500 parole totali) |
| `indice/indice.json` | Indice invertito — 63 chunk, 964 termini |
| `test_tavolo.py` | Verifica salute Redis e formato sezioni |

---

## Modello coordinatore

| Proprietà | Valore |
|---|---|
| Modello | Phi-3 Mini 3.8B |
| Quantizzazione | Q4 |
| RAM attiva | ~2.3 GB |
| Runtime | Ollama su host (`host.docker.internal:11434`) |
| Comando Ollama | `ollama run phi3:mini` |
| Lingua | Italiano nativo |
| Architettura | CPU-first — progettato per inferenza senza GPU |

---

## Flusso completo end-to-end

```
Utente scrive
    │
    ▼
[Archivista] → vault:sessione_001:contesto → stato: completo
    │
    ├─────────────────────────┐
    ▼                         ▼
[Dizionario]             [Ricerca]
(Fase 5)                 legge CONTESTO
                         cerca indice invertito
                         scrive WIKI → stato: completo
                              │
    └──────────┬──────────────┘
               ▼
         [Coordinatore]
         legge CONTESTO + WIKI
         chiama Phi-3 Mini via Ollama
         scrive RISPOSTA → stato: completo
               │
               ▼
         vault:sessione_001:risposta
```

---

## Prima risposta di Vault-AI

Input utente: **"vorrei trovare un veterinario vicino a me"**

```
stato: completo
---
Se il tuo gatto è malato e ha bisogno d'aiuto inaspettatamente domenica,
puoi cercare un veterinario di guardia online o contattarne uno per
assicurarti che riceva le cure necessarie.
```

Il sistema ha letto il tavolo, trovato i chunk pertinenti nella wiki, e assemblato una risposta in italiano senza GPU, senza cloud, su CPU comune.

---

## Stato del tavolo dopo una sessione completa

```
vault:sessione_001:contesto   → stato: completo ✓
vault:sessione_001:storia     → lista frasi ✓
vault:sessione_001:wiki       → stato: completo ✓
vault:sessione_001:risposta   → stato: completo ✓

vault:sessione_001:lessico    → IN ATTESA (Fase 5)
vault:sessione_001:struttura  → IN ATTESA (Fase 5)
```

---

## Wiki di test indicizzata

| File | Argomento | Chunk |
|---|---|---|
| `gatto-malattie.md` | Malattie comuni del gatto | 13 |
| `gatto-cure-domiciliari.md` | Cure domiciliari | 14 |
| `veterinario-guida.md` | Guida al veterinario | 18 |
| `gatto-alimentazione.md` | Alimentazione del gatto | 18 |
| **Totale** | | **63 chunk, 964 termini** |

---

## Avvio sistema completo

```powershell
cd C:\Programmazione\Vault-Ai

# 1. Indicizza la wiki
python omini\ricerca\indicizza.py

# 2. Avvia tutti gli omini
docker compose up tavolo archivista ricerca coordinatore -d

# 3. Invia un messaggio
python omini\archivista\test_archivista.py

# 4. Leggi la risposta
docker exec vault-tavolo redis-cli get vault:sessione_001:risposta

# 5. Stop
docker compose down
```

---

## Problemi noti

- Il coordinatore risponde sempre all'ultima frase del test — manca ancora una logica di sessione che resetti il tavolo tra una domanda e l'altra. Da risolvere nella Fase 5.
- La ricerca usa substring match senza categorie semantiche — "cosa devo fare" non trova chunk pertinenti perché le parole funzionali non matchano bene. WordNet risolverà questo nella Fase 5.
- Il coordinatore a volte aggiunge informazioni non presenti nel tavolo. Il prompt va raffinato per essere più restrittivo.
- L'omino dizionario e l'omino grammatica non sono ancora implementati — il tavolo funziona con CONTESTO e WIKI, le sezioni LESSICO e STRUTTURA sono vuote.

---

## Verifiche completate

- [x] Container coordinatore si avvia e connette a Redis e Ollama
- [x] Legge CONTESTO e WIKI dal tavolo
- [x] Chiama Phi-3 Mini via Ollama HTTP API
- [x] Riceve risposta in italiano
- [x] Scrive RISPOSTA su Redis con stato: completo
- [x] Sistema end-to-end funzionante: Archivista → Ricerca → Coordinatore
- [x] Prima risposta generata senza GPU su CPU i7-1065G7

---

## Peso RAM sistema attivo

| Componente | RAM |
|---|---|
| Omino archivista | < 10 MB |
| Omino ricerca | < 30 MB |
| Omino coordinatore | < 10 MB |
| Phi-3 Mini Q4 (Ollama) | ~2.3 GB |
| Redis (tavolo) | < 10 MB |
| **Totale** | **~2.4 GB** |

Sistema completo in meno di 2.5GB su CPU. Nessuna GPU. Nessun cloud.

---

## Fase successiva — Fase 5

**Obiettivo:** Raffinamento linguistico.

- Omino dizionario (Rust) — categorie semantiche WordNet
- Omino grammatica (Rust) — analisi sintattica
- Miglioramento ricerca — da substring a categorie semantiche
- Reset sessione tra domande diverse
- Raffinamento prompt coordinatore

Dopo la Fase 5 il sistema sarà completo e robusto. Le risposte miglioreranno significativamente grazie alle categorie semantiche che collegano sinonimi e concetti correlati.
