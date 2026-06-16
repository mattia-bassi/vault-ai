# Vault-AI — Fase 2 — Verifica del Tavolo
> Completata: 11 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Verificare che il formato CONTESTO scritto dall'archivista sia leggibile e utilizzabile dagli omini successivi. Validare la struttura delle chiavi Redis prima di costruire nuovi omini.

---

## File implementati

| File | Ruolo |
|---|---|
| `test_tavolo.py` | Script di verifica salute Redis e formato sezioni |

---

## Funzionalità test_tavolo.py

Lo script verifica in sequenza:

1. **Connessione Redis** — ping su localhost:6379, errore chiaro se non raggiungibile
2. **Chiavi esistenti** — scansione `vault:sessione_001:*` con tipo Redis
3. **Formato CONTESTO** — verifica presenza di tutti i campi obbligatori
4. **Chiavi omini futuri** — stato PRONTA / IN ATTESA per ogni sezione
5. **Estrazione dati** — parole chiave dal campo `ricerca:` pronte per l'omino ricerca
6. **Report finale** — giudizio OPERATIVO / PROBLEMI

---

## Output del test

```
============================================================
TEST TAVOLO — verifica salute Redis e formato sezioni
============================================================

[1] CONNESSIONE
  Redis localhost:6379 — CONNESSO

[2] CHIAVI ESISTENTI (vault:sessione_001:*)
  vault:sessione_001:contesto  [string]
  vault:sessione_001:storia    [list]

[3] FORMATO CONTESTO
  vault:sessione_001:contesto — presente (545 bytes)
  riga "stato: completo":     OK
  separatore "---":           OK
  campo "utente ha detto:":   OK
  campo "entità:":            OK
  campo "tipo:":              OK
  campo "ricerca:":           OK
  sezione "[ATTIVO]":         OK
  sezione "[ARCHIVIATO]":     OK

[4] CHIAVI OMINI SUCCESSIVI
  lessico:   IN ATTESA
  struttura: IN ATTESA
  wiki:      IN ATTESA
  risposta:  IN ATTESA

[5] ESTRAZIONE DATI
  Parole chiave pronte per omino ricerca: ['vorrei', 'trovare', 'veterinario']

============================================================
REPORT FINALE
============================================================
  Tavolo:                   OPERATIVO
  Archivista:               COMPLETATO
  Pronto per omino ricerca: SI
============================================================
```

---

## Avvio test

```powershell
cd C:\Programmazione\Vault-Ai
docker compose up tavolo archivista -d
python omini\archivista\test_archivista.py
python test_tavolo.py
```

---

## Verifiche completate

- [x] Redis raggiungibile su localhost:6379
- [x] Chiavi `vault:sessione_001:contesto` e `vault:sessione_001:storia` presenti
- [x] Tutti i campi del formato CONTESTO validati — tutti OK
- [x] Parole chiave estratte correttamente dal campo `ricerca:`
- [x] Report finale — Tavolo OPERATIVO, Pronto per omino ricerca: SI

---

## Fase successiva — Fase 3

**Obiettivo:** Omino ricerca.

Indicizzare la wiki e implementare la ricerca per indice invertito. L'omino ricerca legge il CONTESTO, estrae le parole chiave, cerca nell'indice e scrive i chunk più rilevanti nella sezione WIKI del tavolo.
