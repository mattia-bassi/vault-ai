# Vault-AI — Fase 0 — Infrastruttura
> Completata: 11 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Creare il tavolo vuoto. Nessun omino, nessun codice di business logic. Solo l'infrastruttura che regge tutto il sistema.

---

## Hardware di sviluppo

| Componente | Dettaglio |
|---|---|
| OS | Windows 11 Pro 64bit — build 10.0.26200 |
| CPU | Intel Core i7-1065G7 @ 1.30GHz — 4 core, 8 thread |
| RAM | 32 GB — 22 GB liberi |
| Disco | WDC WDS500G2B0C NVMe 465 GB — 329 GB liberi |
| Architettura | x86-64 con supporto AVX-512 |

**Nota:** l'i7-1065G7 supporta AVX-512 — llama.cpp lo sfrutterà automaticamente per accelerare l'inferenza del coordinatore senza GPU.

---

## Software installato

| Software | Versione | Note |
|---|---|---|
| Docker Desktop | 4.77.0 | Backend WSL2 |
| Docker Engine | 29.5.3 | Engine attivo |
| Editor | Cursor | Per la scrittura del codice degli omini |

---

## Struttura del progetto

Percorso: `C:\Programmazione\Vault-Ai`

```
Vault-Ai\
├── docker-compose.yml        ← 7 servizi configurati
├── README.md
├── omini\
│   ├── archivista\           ← Python — Dockerfile + main.py placeholder
│   ├── contesto\             ← Python — Dockerfile + main.py placeholder
│   ├── coordinatore\         ← C++   — Dockerfile placeholder
│   ├── dizionario\           ← Rust  — Dockerfile placeholder
│   ├── grammatica\           ← Rust  — Dockerfile placeholder
│   └── ricerca\              ← C++   — Dockerfile placeholder
├── wiki\                     ← Knowledge base Markdown (vuota)
└── indice\                   ← Indice invertito NVMe (vuoto)
```

---

## Il tavolo — Redis

Il tavolo è operativo. Comando per avviarlo:

```powershell
cd C:\Programmazione\Vault-Ai
docker compose up tavolo
```

Output atteso:
```
vault-tavolo | Ready to accept connections tcp
```

### Struttura chiavi Redis (contratto tra omini)

```
vault:{session_id}:contesto   ← Omino Archivista
vault:{session_id}:lessico    ← Omino Dizionario
vault:{session_id}:struttura  ← Omino Grammatica
vault:{session_id}:wiki       ← Omino Ricerca
vault:{session_id}:risposta   ← Omino Coordinatore
```

### Formato di ogni sezione

```
stato: attesa | in_corso | completo
---
[contenuto in linguaggio naturale strutturato]
```

---

## Docker Compose — servizi configurati

| Servizio | Container | Linguaggio | Stato |
|---|---|---|---|
| tavolo | vault-tavolo | Redis alpine | **Operativo** |
| archivista | vault-archivista | Python 3.12 | Placeholder |
| dizionario | vault-dizionario | Rust 1.78 | Placeholder |
| grammatica | vault-grammatica | Rust 1.78 | Placeholder |
| ricerca | vault-ricerca | C++ gcc:13 | Placeholder |
| coordinatore | vault-coordinatore | C++ gcc:13 | Placeholder |
| contesto | vault-contesto | Python 3.12 | Placeholder (profilo indexing) |

L'omino contesto si avvia solo con:
```powershell
docker compose --profile indexing up contesto
```

---

## Workflow di sviluppo

- **Claude** — architettura, decisioni, documenti, prompt per Cursor
- **Cursor** — scrittura del codice degli omini
- **PowerShell** — comandi Docker, verifica, deploy

---

## Verifiche completate

- [x] Docker Desktop installato e operativo
- [x] Docker Engine risponde a `docker --version`
- [x] Struttura cartelle creata in `C:\Programmazione\Vault-Ai`
- [x] `docker-compose.yml` configurato con tutti e 7 i servizi
- [x] Redis avviato — `Ready to accept connections`
- [x] Tavolo vuoto operativo

---

## Fase successiva — Fase 1

**Obiettivo:** Prototipo omino archivista.

L'archivista è il primo omino reale di Vault-AI. Legge l'input dell'utente e scrive la sezione CONTESTO sul tavolo Redis.

**Output atteso al completamento della Fase 1:**
```
vault:sessione_001:contesto
stato: completo
---
utente ha detto: [input utente]
entità: [parole chiave estratte]
tipo: [domanda | affermazione | richiesta]
ricerca: [concetti da cercare]

[ATTIVO]
...

[ARCHIVIATO]
vuoto
```

Quando la Fase 1 è completa — il vault ha i primi segni di vita.
