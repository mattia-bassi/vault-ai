# Vault-AI — Fase 1 — Omino Archivista
> Completata: 11 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Implementare il primo omino reale di Vault-AI. L'archivista legge l'input dell'utente e scrive la sezione CONTESTO sul tavolo Redis in formato strutturato.

---

## File implementati

| File | Ruolo |
|---|---|
| `omini/archivista/main.py` | Loop principale — ascolta input, processa, scrive CONTESTO |
| `omini/archivista/requirements.txt` | Dipendenza `redis==5.0.1` |
| `omini/archivista/test_archivista.py` | Test funzionale con 3 frasi |
| `omini/archivista/Dockerfile` | Aggiornato con `requirements.txt` |
| `benchmark.py` | Benchmark completo di latenza, throughput e memoria |

---

## Funzionalità implementate

### Estrazione entità
Rimuove stopword italiane, estrae le parole significative dalla frase. Identifica nomi, verbi e concetti rilevanti.

### Classificazione tipo
Riconosce automaticamente il tipo di messaggio:
- **domanda** — presenza di parole interrogative (cosa, come, perché, quando, dove...)
- **richiesta** — presenza di parole di richiesta (voglio, devo, puoi, vorrei...)
- **affermazione di assistenza** — tutti gli altri casi

### Memoria a due livelli
- **ATTIVO** — entità con conteggio menzioni, ordinate per frequenza
- **ARCHIVIATO** — entità meno usate, spostate quando il buffer supera 10 elementi
- Niente viene cancellato — tutto viene spostato

### Formato CONTESTO su Redis
```
stato: completo
---
utente ha detto: [frase originale]
entità: [parole chiave estratte]
tipo: [domanda | richiesta | affermazione di assistenza]
ricerca: [prime 3 entità — chiavi per l'omino ricerca]
sessione: [prima frase | messaggio N della sessione]

[ATTIVO]
parola — menzionato N volte

[ARCHIVIATO]
parola — menzionato N volta — archiviato
```

### Flusso Redis
```
vault:sessione_001:input    ← BLPOP (archivista in ascolto)
vault:sessione_001:contesto ← SET (in_corso → completo)
vault:sessione_001:storia   ← RPUSH (cronologia frasi)
```

---

## Risultati benchmark

Misurato su: Intel Core i7-1065G7, 32GB RAM, Windows 11, Docker WSL2

### Latenze

| Operazione | Min | Max | Media |
|---|---|---|---|
| Redis SET (scrittura) | 0.35 ms | 1.32 ms | 0.63 ms |
| Redis GET (lettura) | 0.34 ms | 0.49 ms | 0.36 ms |
| Archivista (frase → contesto completo) | 11.34 ms | 12.29 ms | **11.77 ms** |

### Throughput
- **80.97 frasi/secondo**
- Tempo totale per 10 frasi in sequenza: 123.51 ms

### Memoria contesto
- Dimensione iniziale: 1627 bytes
- Dimensione finale: 1672 bytes
- Crescita su 10 frasi: +45 bytes
- Media per sessione: 1664 bytes (~1.6 KB)

### Confronto con LLM classico
| Sistema | Latenza per risposta |
|---|---|
| LLM 7B su CPU | 3000–8000 ms |
| Archivista Vault-AI | 11.77 ms |
| **Vantaggio** | **255x–680x più veloce** |

### Giudizio automatico
```
EFFICIENTE — latenza media archivista: 11.77 ms
Soglia EFFICIENTE: < 50 ms
```

---

## Note tecniche

**Avvio sistema:**
```powershell
cd C:\Programmazione\Vault-Ai
docker compose up tavolo archivista
```

**Test funzionale:**
```powershell
cd C:\Programmazione\Vault-Ai\omini\archivista
python test_archivista.py
```

**Benchmark:**
```powershell
cd C:\Programmazione\Vault-Ai
python benchmark.py
```

**Stop sistema:**
```powershell
docker compose down
```

---

## Problemi noti

- Le stopword non filtrano completamente verbi funzionali ("cosa", "devo", "fare", "vorrei"). Alcune parole non significative entrano nelle entità e nella ricerca. Da correggere nella Fase 5 (raffinamento linguistico) con l'omino dizionario.
- La memoria archivista non viene resettata tra sessioni diverse — la storia persiste finché Redis non viene riavviato. Comportamento atteso per ora.

---

## Verifiche completate

- [x] Container archivista si avvia e connette a Redis
- [x] Legge input dalla coda `vault:sessione_001:input`
- [x] Scrive CONTESTO in formato corretto con stato: completo
- [x] Memoria ATTIVO/ARCHIVIATO funziona correttamente
- [x] Rinforzo frequenza — parole ripetute salgono di priorità
- [x] Decadimento — parole poco usate vengono archiviate
- [x] Benchmark eseguito — giudizio EFFICIENTE
- [x] 11.77ms latenza media — 255x-680x più veloce di LLM 7B su CPU

---

## Fase successiva — Fase 2

**Obiettivo:** Verifica completa del tavolo.

Prima di costruire nuovi omini, verificare che il formato CONTESTO sia leggibile e utilizzabile dagli omini successivi. Test di integrazione tra archivista e il futuro omino ricerca.

**Output atteso:**
- Script di verifica che legge il tavolo e valida il formato
- Conferma che le chiavi Redis hanno la struttura corretta
- Base pronta per l'omino ricerca (Fase 3)
