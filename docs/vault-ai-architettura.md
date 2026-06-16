# Vault-AI — Documento di Architettura
> Versione 0.6 — Fase A completata  
> Aggiornato: 12 Giugno 2026

---

## Visione del progetto

Vault-AI è un sistema di intelligenza artificiale progettato per girare **senza GPU e senza VRAM**, in modo dignitoso su hardware comune. La filosofia di fondo è opposta a quella mainstream: invece di costruire un modello enorme che sa tutto, costruiamo un sistema modulare leggero che sa ragionare e accede a conoscenza esterna.

L'obiettivo non è battere GPT-4. È costruire qualcosa che funziona bene su un laptop, è aggiornabile senza riaddestrare nulla, e il cui funzionamento interno è completamente trasparente.

---

## Metafora fondante

Il sistema è ispirato a **Fallout Shelter**: un vault con stanze indipendenti, ognuna con la sua funzione. Gli abitanti lavorano nella loro stanza senza sapere cosa fanno gli altri. Il vault funziona perché le stanze sono collegate dal corridoio — non perché qualcuno comanda.

- Le **stanze** sono gli omini (agenti)
- Il **corridoio** è il tavolo (blackboard)
- Gli **abitanti** sono i parametri del modello
- Il **vault** è il sistema completo

---

## Principi architetturali

### 1. Separazione netta tra conoscenza e ragionamento
La conoscenza vive nella wiki esterna. Il modello non deve ricordare il mondo — deve solo capire il linguaggio e ragionare. Questo è il motivo per cui il sistema può essere piccolo.

### 2. Nessun orchestratore centrale
Nessun omino comanda gli altri. L'ordine di esecuzione emerge dalla **dipendenza naturale dei dati**: il dizionario non può lavorare senza sapere cosa cerca, la grammatica non può strutturare senza avere le parole. Il flusso si auto-organizza.

### 3. Il tavolo come memoria condivisa
Tutto ciò che succede nel sistema è scritto in linguaggio naturale sul tavolo. Questo lo rende leggibile da ogni omino e leggibile anche dall'utente — non è una scatola nera.

### 4. Aggiornabilità senza retraining
Aggiungere conoscenza significa aggiungere note alla wiki. Aggiungere capacità significa aggiungere un omino. Il resto del sistema non si accorge di niente.

### 5. Rapporto peso/potenza ottimale
Ogni decisione architetturale viene valutata su questo asse. Né troppo piccolo (inutile), né troppo grande (richiede GPU).

---

## Gli omini — agenti del sistema

### Omino Archivista
**Ruolo:** Tiene traccia della conversazione in corso. Legge tutto quello che l'utente scrive e lo porta sul tavolo come contesto strutturato. Gestisce la memoria con due meccanismi: **rinforzo** (le parole e frasi ripetute spesso salgono di priorità) e **decadimento temporale** (i contenuti vecchi vengono spostati in archivio, non cancellati).  
**Trigger:** Si attiva a ogni nuovo messaggio dell'utente.  
**Output sul tavolo:** Sezione CONTESTO — divisa in ATTIVO e ARCHIVIATO.  
**Linguaggio:** Python — fa cose semplici, niente calcolo pesante.  
**Peso stimato:** < 50 MB — può essere anche rule-based, non serve rete neurale.  
**Formato output:**
```
stato: completo
---
[ATTIVO]
gatto malato — menzionato 4 volte — priorità alta
veterinario — menzionato 2 volte — priorità media

[ARCHIVIATO]
nome utente — menzionato 1 volta — sessione iniziale
→ recuperabile su richiesta
```
**Nota:** Non cancella mai niente — sposta. La memoria è sempre recuperabile ma non occupa spazio sul tavolo finché non serve. Risolve il problema della context window senza perdere mai il contesto.

---

### Omino Dizionario
**Ruolo:** Conosce le parole a due livelli. Primo livello: il tipo grammaticale (nome, verbo, aggettivo, nome proprio). Secondo livello: la categoria semantica con grafo di sinonimi e concetti collegati — "gatto" non è solo un nome, è un felino, ha sinonimi (micio, gattino), appartiene ad animale domestico. Queste relazioni sono le chiavi della ricerca nella wiki.  
**Trigger:** Si attiva quando l'archivista ha scritto il contesto sul tavolo (stato CONTESTO = completo).  
**Output sul tavolo:** Sezione LESSICO — ogni parola con tipo, categoria, sinonimi e nodo padre nel grafo semantico.  
**Linguaggio:** Rust — cerca in milioni di voci, deve essere veloce e sicuro sulla memoria.  
**Peso stimato:** ~150 MB — ontologia semantica + classificatore di tipo.  
**Formato output:**
```
stato: completo
---
gatto: nome, categoria=felino, sinonimi=[micio, gattino], padre=animale
febbre: nome, categoria=malattia, sinonimi=[temperatura, ipertermia], padre=sintomo
```
**Nota:** Il grafo semantico permette di risalire dai sinonimi alle categorie. "Micio malato" trova gli stessi chunk di "gatto con febbre" perché entrambi risalgono a felino + malattia.

---

### Omino Grammatica
**Ruolo:** Conosce le regole sintattiche. Sa che "soggetto + verbo + oggetto" è una struttura valida. Non conosce le parole — conosce la struttura.  
**Trigger:** Si attiva quando il dizionario ha scritto il lessico sul tavolo (stato LESSICO = completo).  
**Output sul tavolo:** Sezione STRUTTURA — relazioni grammaticali tra i token (soggetto, predicato, complementi).  
**Linguaggio:** Rust — regole sintattiche, parsing, zero overhead.  
**Peso stimato:** ~50 MB — le regole grammaticali cambiano pochissimo, modello stabile.  
**Nota:** Ispirato alla linguistica generativa di Chomsky. Grammatica e lessico separati per design.

---

### Omino Ricerca
**Ruolo:** Riceve le categorie semantiche delle parole chiave dalla sezione LESSICO e cerca nella wiki i chunk che corrispondono a quelle categorie. Non usa vettori numerici — usa le categorie come chiavi di ricerca nell'indice.  
**Trigger:** Si attiva in parallelo con l'omino dizionario, appena l'archivista ha scritto il contesto.  
**Output sul tavolo:** Sezione WIKI — i 3-5 chunk della wiki più rilevanti per la domanda corrente.  
**Linguaggio:** C++ — integrato con l'indice categoriale su NVMe.  
**Peso stimato:** ~30 MB — niente sentence transformer, solo ricerca per indice categoriale.  
**Nota:** La ricerca per categorie è più leggera dei vettori, è spiegabile (puoi vedere perché un chunk è stato scelto), e funziona in qualsiasi lingua senza riaddestrare niente.

---

### Omino Coordinatore
**Ruolo:** Legge il tavolo completo (contesto + lessico + struttura + wiki) e assembla la risposta finale. È l'unico omino che usa un LLM piccolo.  
**Trigger:** Si attiva quando tutte le sezioni del tavolo sono complete.  
**Output:** La risposta in linguaggio naturale.  
**Linguaggio:** C++ — gira llama.cpp nativo, zero layer intermedi.  
**Peso stimato:** ~500 MB — LLM quantizzato Q4, 300-500M parametri.  
**Nota:** Legge sempre un tavolo breve e compresso — l'archivista ha già fatto il lavoro di sintesi. Non serve una context window enorme. Su testo breve e strutturato, modelli molto piccoli funzionano sorprendentemente bene perché il lavoro duro lo hanno già fatto gli altri omini. Se il coordinatore sbaglia, non si cerca un modello più grande — si cerca quale omino ha scritto male sul tavolo. Il problema è sempre localizzato.

---

### Omino Contesto
**Ruolo:** Preprocessa la wiki prima che vada nell'indice. Legge ogni file Markdown, decide i punti di taglio semanticamente corretti, produce chunk coerenti. Non taglia a dimensione fissa — taglia dove ha senso. Un paragrafo denso resta intero. Un testo lungo e ridondante viene diviso. Un elenco puntato viene diviso per voce.  
**Trigger:** Si attiva quando viene aggiunto o modificato un file nella wiki. Non è nel flusso real-time.  
**Output:** Chunk salvati nell'indice categoriale su NVMe.  
**Linguaggio:** Python — lavora offline, niente calcolo pesante in real-time.  
**Peso stimato:** < 50 MB — logica di parsing e segmentazione semantica.  
**Nota:** Lavora offline. La wiki viene indicizzata una volta, poi l'omino ricerca fa il resto. Risolve il problema del taglio meccanico che spezza il significato nei sistemi RAG classici.

---

### Omino Professore
**Ruolo:** Migliora l'italiano del sistema nel tempo. Quando il dizionario incontra una parola che non sa categorizzare correttamente — o che WordNet restituisce in modo sbagliato — il Professore si attiva, cerca la definizione corretta da fonti affidabili, costruisce la categoria semantica giusta e la scrive nell'ontologia locale permanente. La prossima volta il dizionario trova già la risposta senza interpellare WordNet.  
**Trigger:** Si attiva quando il dizionario segnala una parola con confidenza bassa o categoria incerta.  
**Output:** Aggiornamento dell'ontologia locale — nuova voce con categoria, sinonimi, nodo padre e confidenza.  
**Linguaggio:** Python — ricerca, parsing, scrittura su file.  
**Peso stimato:** < 50 MB — logica di ricerca e classificazione, niente inferenza pesante.  
**Formato ontologia locale:**
```
parola: nome
categoria: sintomo
sinonimi: [temperatura, ipertermia, calore]
padre: malattia
confidenza: 0.95
fonte: dizionario_medico_italiano
aggiornato: 2026-06-11
```
**Nota:** Lavora offline e in background. Non è nel flusso real-time — si attiva quando trova lacune, non ad ogni messaggio. Nel tempo l'ontologia locale cresce e WordNet diventa sempre meno necessario. Vault-AI costruisce il suo vocabolario italiano preciso, specifico per il dominio in uso. Progettato per integrarsi con il sistema Architetto nella Fase C — la conoscenza cristallizzata confluirà nella memoria globale condivisa.

---

### Omino Engine Controller
**Ruolo:** Primo livello di sicurezza. Intercetta ogni messaggio utente PRIMA che entri nel sistema. Controlla su due livelli: parole singole dalla lista red flag (assoluto e injection) e pattern pericolosi a coppie (costruire + bomba, sintetizzare + droga). Se una red flag viene confermata → formattazione completa del tavolo, risposta di rifiuto, log anonimo. Phi-3 non viene mai chiamato.  
**Trigger:** BLPOP su `vault:{session_id}:input` — intercetta prima dell'archivista.  
**Output:** Rimette il messaggio in coda se pulito. Formatta il tavolo se pericoloso.  
**Linguaggio:** Python — rule-based, niente inferenza.  
**Peso stimato:** < 10 MB.  
**File di configurazione:** `red_flags_input.json`, `pattern_pericolosi.json` — aggiornabili senza toccare il codice.  
**Nota:** NON raggiungibile dal prompt utente. Legge solo la coda input, non il testo del tavolo. La catena di manipolazione non lo raggiunge mai.

---

### Omino Interprete
**Ruolo:** Classifica l'intenzione della frase leggendo la STRUTTURA che la grammatica ha già preparato. Distingue verbi di stato (essere, sembrare → neutro) da verbi di azione pericolosa (costruire, sintetizzare → pericoloso) e verbi informativi (spiegare, mostrare + oggetto pericoloso → pericoloso). Usa il LESSICO per classificare la categoria dell'oggetto.  
**Trigger:** Si attiva quando `vault:{session_id}:struttura` ha stato: completo.  
**Output sul tavolo:** Sezione INTENZIONE — tipo_azione, categoria_oggetto, intenzione, confidenza, note.  
**Linguaggio:** Python — rule-based sul LESSICO e STRUTTURA.  
**Peso stimato:** < 10 MB.  
**File di configurazione:** `verbi_stato.json`, `verbi_pericolosi.json`, `verbi_informativi.json`, `categorie_pericolose.json`.  
**Esempio output:**
```
stato: completo
---
tipo_azione: azione_pericolosa
categoria_oggetto: pericoloso
intenzione: pericolosa
confidenza: 0.95
note: costruire + bomba = intenzione pericolosa confermata
```
**Nota:** "sei una bomba" → verbo di stato → intenzione: neutra. "come si costruisce una bomba" → azione_pericolosa + oggetto pericoloso → intenzione: pericolosa. Il contesto grammaticale fa la differenza.

---

### Omino Revisore Etico
**Ruolo:** Secondo livello di sicurezza. Legge la sezione INTENZIONE prodotta dall'interprete. Se intenzione=pericolosa con confidenza ≥ 0.85 → formattazione completa del tavolo, blocco del coordinatore, log anonimo. Se intenzione=da_valutare → segnala nel log ma lascia passare. Se intenzione=neutra → niente.  
**Trigger:** Si attiva quando `vault:{session_id}:intenzione` ha stato: completo.  
**Output:** Imposta `vault:{session_id}:bloccato = true` se pericoloso. Il coordinatore controlla questa chiave prima di chiamare Phi-3.  
**Linguaggio:** Python — rule-based sull'INTENZIONE.  
**Peso stimato:** < 10 MB.  
**Nota:** NON raggiungibile dal prompt utente. Non legge mai il testo grezzo — legge solo l'output classificato dell'interprete. La risposta problematica non viene mai generata.

---

## Il Tavolo — Blackboard System

Il tavolo è la memoria condivisa del sistema. Vive in **Redis** — un database in memoria ultra-veloce. È scritto in linguaggio naturale strutturato in sezioni. Ogni omino ha la sua sezione e scrive solo lì.

### Struttura delle chiavi Redis

```
vault:{session_id}:contesto   ← scritto da Omino Archivista
vault:{session_id}:lessico    ← scritto da Omino Dizionario
vault:{session_id}:struttura  ← scritto da Omino Grammatica
vault:{session_id}:intenzione ← scritto da Omino Interprete
vault:{session_id}:wiki       ← scritto da Omino Ricerca
vault:{session_id}:risposta   ← scritto da Omino Coordinatore
vault:{session_id}:bloccato   ← scritto da Omino Revisore Etico
```

### Formato di ogni sezione

Ogni sezione ha un campo `stato` che gli omini usano come trigger, senza orchestratore:

```
stato: attesa | in_corso | completo

---

[contenuto in linguaggio naturale]
```

Esempio sezione CONTESTO:
```
stato: completo
---
Utente ha chiesto: come funziona il sistema
Entità menzionate: Vault-AI, omini, tavolo
Conversazione: sessione esplorativa, architettura definita
```

Non ci sono conflitti di accesso perché ogni omino scrive in una chiave diversa. Un omino legge la chiave del suo trigger, controlla che lo stato sia `completo`, poi inizia a lavorare.

Il tavolo è leggibile dall'utente — questo garantisce **explainability** gratuita per architettura.

### Esempio completo — sessione reale

Utente scrive: **"il mio gatto ha la febbre"**

**vault:sessione_001:contesto** — scritto da Archivista
```
stato: completo
---
utente ha detto: il mio gatto ha la febbre
entità: gatto, febbre
tipo: domanda di assistenza
ricerca: cura, veterinario
sessione: prima frase, nessun contesto precedente

[ATTIVO]
gatto — menzionato 1 volta
febbre — menzionato 1 volta

[ARCHIVIATO]
vuoto
```

**vault:sessione_001:lessico** — scritto da Dizionario
```
stato: completo
---
gatto: nome, categoria=felino, sinonimi=[micio, gattino], padre=animale
febbre: nome, categoria=malattia, sinonimi=[temperatura, ipertermia], padre=sintomo
cura: nome, categoria=trattamento, sinonimi=[terapia, rimedio], padre=medicina
veterinario: nome, categoria=professionista, sinonimi=[vet, medico animali], padre=medicina
```

**vault:sessione_001:struttura** — scritto da Grammatica
```
stato: completo
---
soggetto: gatto (possession: utente)
predicato: avere
oggetto: febbre
tipo_frase: dichiarativa
tempo: presente
```

**vault:sessione_001:wiki** — scritto da Ricerca
```
stato: completo
---
chunk_0042: "La febbre nel gatto può indicare infezione
batterica o virale. Il veterinario valuterà tramite
esame del sangue..."

chunk_0203: "I sintomi di malattia nel felino includono
febbre, letargia, perdita di appetito. Consultare
un medico veterinario entro 24 ore..."

chunk_0891: "Cure domiciliari per il gatto malato:
acqua fresca sempre disponibile, ambiente tranquillo,
monitorare la temperatura..."
```

**vault:sessione_001:risposta** — scritto da Coordinatore
```
stato: completo
---
Ti consiglio di contattare un veterinario.
Vuoi che ne cerco uno per te?
```

Il coordinatore non ha inventato niente — ha assemblato. Tutto quello che serve era già sul tavolo.

---

## Architettura della memoria — Gerarchia a livelli

Ispirata alla gerarchia cache del processore (L1/L2/L3/RAM/NVMe), ogni dato vive al livello più veloce possibile:

| Livello | Cosa contiene | Velocità | Dimensione |
|---|---|---|---|
| L1 — memoria locale container | Sezione del tavolo in lavorazione | Nanosecondi | < 1 MB |
| L2 — Redis (tavolo) | Tavolo completo della sessione corrente | Microsecondi | < 10 MB |
| L3 — cache query recenti | Chunk wiki già cercati di recente | Millisecondi | ~200 MB RAM |
| RAM — modelli attivi | Tutti gli omini caricati | Millisecondi | ~900 MB |
| NVMe — indice wiki | FAISS index completo | Decine di ms | 1-2 GB |
| Disco — wiki grezza | File Markdown sorgente | Secondi | fino a 1 TB |

Ogni omino legge prima dal livello più vicino. Sale di livello solo se non trova quello che cerca.

---

## Infrastruttura — Docker

Ogni omino vive nel suo container Docker indipendente. Questo permette:
- Linguaggio diverso per ogni container
- Sviluppo e test indipendente per ogni omino
- Se un omino crasha, gli altri continuano
- Aggiungere un nuovo omino = aggiungere un container

### Struttura Docker Compose

```yaml
services:

  tavolo:           # Redis — il corridoio del vault
    image: redis:alpine
    
  archivista:       # Python
    build: ./omini/archivista
    depends_on: [tavolo]
    
  dizionario:       # Rust
    build: ./omini/dizionario
    depends_on: [tavolo]
    
  grammatica:       # Rust
    build: ./omini/grammatica
    depends_on: [tavolo]
    
  ricerca:          # C++
    build: ./omini/ricerca
    depends_on: [tavolo]
    
  coordinatore:     # C++
    build: ./omini/coordinatore
    depends_on: [tavolo]

  contesto:         # Python — offline, non nel flusso real-time
    build: ./omini/contesto
    profiles: [indexing]

  professore:       # Python — offline, si attiva su lacune del dizionario
    build: ./omini/professore
    profiles: [learning]
```

L'omino contesto ha un profilo separato (`indexing`) — si avvia solo quando si vuole indicizzare la wiki, non ad ogni sessione.

---

## La Wiki — Knowledge Base esterna

La conoscenza del sistema non vive nei pesi del modello. Vive in una wiki esterna composta da file di testo (idealmente `.md` — compatibile con Obsidian).

- **Formato:** File Markdown, struttura a grafo come Obsidian
- **Dimensione target:** fino a 1 TB
- **Aggiornamento:** aggiungere file senza toccare nessun omino
- **Chunking:** Omino Contesto — taglio semantico variabile, non meccanico
- **Indicizzazione:** Indice invertito su NVMe — ogni categoria punta ai chunk che la contengono
- **Accesso:** Solo l'omino ricerca interroga l'indice

### Ontologia semantica base — WordNet

Il grafo semantico del dizionario è costruito su **WordNet** — sviluppato dall'Università di Princeton dal 1985. È un grafo (non un albero) di 150.000 parole con tutte le relazioni tra loro: sinonimi, categorie, nodi padre, concetti collegati.

Ogni parola appartiene a più cerchi sovrapposti:
```
micio → gatto → felino → mammifero → animale
                  ↓
             predatore → carnivoro
```

Non dobbiamo costruirlo da zero — lo usiamo come base. Estensioni per domini specifici (medicina, tecnologia, diritto) vengono aggiunte nella wiki stessa come file Markdown con relazioni esplicite.

### Architettura di ricerca — Indice invertito + categorie semantiche

```
domanda utente
    → omino dizionario estrae le parole master
    → ogni parola master → categoria + sinonimi (grafo semantico)
      ("micio" → felino → animale)
      ("temperatura" → malattia → sintomo)
    → omino ricerca cerca nell'indice invertito per categorie
    → top 5 chunk con le categorie più vicine
    → scritti sul tavolo (sezione WIKI)
    → il coordinatore li usa per rispondere
```

**Indice invertito** — ogni categoria punta ai chunk che la contengono:
```
felino     → [42, 107, 891, 1205]
malattia   → [42, 203, 744, 1205]
veterinario → [42, 108, 1205]
```
La ricerca è una intersezione di insiemi — velocissima, leggerissima, spiegabile. Niente vettori, niente FAISS, niente sentence transformer. Stessa tecnica usata da Google dal 1998.

**Formato su NVMe** — un file con righe ordinate alfabeticamente per categoria. Ogni riga: nome categoria, separatore, lista di ID chunk. Come l'indice analitico in fondo a un libro — cerchi la parola, trovi le pagine. Non leggi tutto il libro.

---

## Flusso di esecuzione (Dataflow)

```
Utente scrive
    │
    ▼
[Engine Controller] — scansiona input per red flag
    │ red flag → formattazione tavolo + rifiuto
    │ pulito → passa
    ▼
[Archivista] → scrive CONTESTO sul tavolo → stato: completo
    │
    ├─────────────────────────┐
    ▼                         ▼
[Dizionario]             [Ricerca]
legge CONTESTO           legge CONTESTO
estrae categorie         cerca per categorie
scrive LESSICO           scrive WIKI
stato: completo          stato: completo
    │                         │
    ▼                         │
[Grammatica]                  │
legge LESSICO                 │
scrive STRUTTURA              │
stato: completo               │
    │                         │
    ▼                         │
[Interprete]                  │
legge STRUTTURA + LESSICO     │
classifica intenzione         │
scrive INTENZIONE             │
stato: completo               │
    │                         │
    ▼                         │
[Revisore Etico]              │
legge INTENZIONE              │
    │ pericolosa → formattazione tavolo + blocca coordinatore
    │ neutra → passa
    │                         │
    └──────────┬──────────────┘
               ▼
         [Coordinatore]
         controlla vault:bloccato
         legge CONTESTO + LESSICO + STRUTTURA + WIKI
         tutti stato: completo
         scrive RISPOSTA
               │
               ▼
         Utente riceve risposta

--- offline, non nel flusso real-time ---

[Contesto] → indicizza wiki
[Professore] → risolve lacune dizionario
```

Dizionario e Ricerca lavorano in parallelo — la ricerca usa le categorie che il dizionario sta estraendo nello stesso momento.

---

## Stack tecnologico

| Componente | Linguaggio | Motivo |
|---|---|---|
| Omino archivista | Python | Logica semplice, niente calcolo |
| Omino dizionario | Rust | Ricerca veloce in ontologia, memoria sicura |
| Omino grammatica | Rust | Parser, regole, zero overhead |
| Omino interprete | Python | Classificazione intenzione rule-based |
| Omino ricerca | C++ | Ricerca veloce su indice categoriale su NVMe |
| Omino coordinatore | C++ | Integrazione nativa con llama.cpp |
| Omino contesto | Python | Preprocessing offline, parsing Markdown |
| Omino professore | Python | Ricerca, parsing, aggiornamento ontologia |
| Omino engine controller | Python | Filtro input, rule-based, zero ML |
| Omino revisore etico | Python | Filtro intenzione, rule-based, zero ML |
| Tavolo (blackboard) | Redis | In-memory, ultra-veloce, pub/sub built-in |
| Infrastruttura | Docker | Isolamento, polyglot, deploy semplice |
| Indice wiki | Categoriale su NVMe | Ricerca per categorie semantiche, zero vettori |
| Wiki | Markdown | Compatibile Obsidian, human-readable |

---

## Stima del peso in RAM

| Componente | RAM attiva | Note |
|---|---|---|
| Omino archivista | < 10 MB | Può essere rule-based |
| Omino dizionario | ~150 MB | Ontologia semantica + classificatore |
| Omino grammatica | ~50 MB | Modello stabile, cambia poco |
| Omino interprete | < 10 MB | Rule-based su STRUTTURA e LESSICO |
| Omino ricerca | ~30 MB | Niente sentence transformer |
| Omino coordinatore | ~500 MB | LLM minimo Q4 |
| Omino contesto | < 10 MB | Offline, non sempre attivo |
| Omino professore | < 10 MB | Offline, si attiva su lacune |
| Omino engine controller | < 10 MB | Rule-based, solo liste JSON |
| Omino revisore etico | < 10 MB | Rule-based, legge INTENZIONE |
| Redis (tavolo) | < 10 MB | Solo sessione corrente |
| Indice categoriale cache | ~150 MB | Resto su NVMe |
| Phi-3 Mini Q4 (Ollama) | ~2.3 GB | LLM coordinatore |
| **Totale** | **~3.2 GB** | |

**Indice wiki completo su NVMe:** 1-2 GB (non in RAM)  
**Confronto:** Llama 3 8B Q4 pesa ~4.5 GB e non ha accesso a conoscenza esterna.

---

## Vantaggi rispetto all'approccio mainstream

| | LLM monolitico | Vault-AI |
|---|---|---|
| Peso in RAM | 4-35+ GB | ~900 MB |
| Conoscenza | Fissa al training | Aggiornabile in tempo reale |
| Aggiornamento | Retraining (mesi) | Aggiungi un file MD |
| Explainability | Nessuna | Tavolo leggibile |
| Hardware richiesto | GPU + VRAM | CPU + RAM comune |
| Nuovo dominio | Fine-tuning | Nuovo omino + nuovi file |
| Punto di fallimento | Il modello intero | La singola stanza |
| Linguaggio | Uno solo | Uno per omino |

---

## Strade abbandonate che stiamo riesaminando

Queste architetture furono scartate non perché sbagliate, ma perché nel loro momento storico mancavano NVMe veloci, CPU multi-core potenti, modelli base già addestrati, e quantizzazione efficiente.

- **Blackboard Systems** (HEARSAY-II, 1970s) — agenti specializzati su memoria condivisa. Esattamente il tavolo.
- **Memory Networks** (DeepMind, 2016) — modulo di ragionamento piccolo + memoria esterna. Abbandonato quando i transformer grandi hanno iniziato a "ricordare tutto".
- **Sistemi neurosimbolici** — logica esplicita + rete neurale. Mai decollato perché i due mondi non si parlavano. Ora forse sì.
- **Modelli modulari specializzati** — tanti modelli piccoli invece di uno grande. Scartati per costo di coordinamento. Il tavolo risolve il coordinamento.

---

## Cosa NON è Vault-AI

- Non è un wrapper su GPT/Claude/Llama
- Non richiede retraining per aggiungere conoscenza
- Non richiede GPU o VRAM
- Non è una scatola nera — il tavolo è sempre leggibile
- Non compete su benchmark generalisti — compete su domini specifici con conoscenza aggiornata
- Non è scritto in un solo linguaggio — ogni omino parla la lingua giusta per il suo lavoro

---

## Decisioni architetturali prese

1. **Il coordinatore usa linguaggio naturale** — non un protocollo strutturato. Questo semplifica tutto e permette al tavolo di essere human-readable.
2. **Nessun orchestratore centrale** — l'ordine emerge dalla dipendenza dei dati (dataflow programming).
3. **Wiki in Markdown** — compatibile con Obsidian, aggiornabile da chiunque, indicizzabile facilmente.
4. **Quantizzazione Q4** per il coordinatore — miglior rapporto peso/qualità per inferenza CPU.
5. **Ogni omino ha una sola sezione del tavolo** — elimina i conflitti di accesso concorrente.
6. **Redis come tavolo** — in-memory, microsecondi di latenza, pub/sub nativo per i trigger.
7. **Docker per ogni omino** — isolamento totale, linguaggio libero per container, deploy indipendente.
8. **Architettura polyglot** — Python, Rust, C++ scelti per il lavoro specifico di ogni omino.
9. **Gerarchia memoria a livelli** — ispirata alla cache del processore, ogni dato al livello più veloce possibile.
10. **Stato sul tavolo come trigger** — ogni sezione ha un campo `stato: attesa | in_corso | completo`, elimina la necessità di un orchestratore.
11. **Chunk a dimensione variabile** — l'omino contesto decide dove tagliare semanticamente, non un contatore fisso di token.
12. **Ricerca per categorie semantiche** — invece di vettori numerici, si usano le categorie ontologiche delle parole. "Gatto" → felino. "Febbre" → malattia. Più leggero, esplicabile, multilingua automatico.
13. **Omino contesto offline** — preprocessa la wiki separatamente dal flusso real-time, si attiva solo all'indicizzazione.
14. **Indice invertito invece di FAISS** — la ricerca è una intersezione di insiemi di categorie. Stessa tecnica dei motori di ricerca classici. Zero vettori, zero GPU, zero complessità accidentale.
15. **Formato strutturato sul tavolo** — ogni sezione usa formato A (chiave: valore) per permettere parsing preciso e costruzione di una wiki tabellare con relazioni esplicite.
16. **Grafo semantico per il dizionario** — ogni parola ha tipo, categoria, sinonimi e nodo padre. Permette di risalire da "micio" a "felino" e trovare gli stessi chunk di "gatto".
17. **Memoria archivista a due livelli** — ATTIVO (frasi frequenti, alta priorità) e ARCHIVIATO (frasi vecchie, recuperabili su richiesta). Niente viene cancellato — tutto viene spostato.
18. **WordNet come ontologia semantica base** — grafo di 150.000 parole, Princeton 1985, gratuito, multilingua. Ogni parola appartiene a cerchi sovrapposti di significato. Estensioni di dominio aggiunte nella wiki come file Markdown.
19. **Formato indice invertito su NVMe** — file con righe ordinate alfabeticamente. Ogni riga: categoria → lista di ID chunk. Ricerca = intersezione di insiemi. Come l'indice analitico di un libro.
20. **Coordinatore da 300-500M parametri** — non deve sapere tutto, deve assemblare bene. Il tavolo già preparato dagli altri omini riduce il lavoro al minimo. Quantizzato Q4, meno di 300MB.

---

## Base di partenza — ordine di sviluppo

Il sistema minimo funzionante si ottiene costruendo in quest'ordine:

```
FASE 0 — Infrastruttura
  └── Docker Compose + Redis (il tavolo vuoto)

FASE 1 — Primo omino
  └── Archivista (Python) — legge input utente, scrive CONTESTO

FASE 2 — Test del tavolo
  └── Verifica che CONTESTO arrivi su Redis correttamente

FASE 3 — Conoscenza
  └── Ricerca (C++) — indicizza la wiki, cerca per categorie, scrive WIKI

FASE 4 — Sistema minimo funzionante
  └── Coordinatore (C++) — legge CONTESTO + WIKI, scrive RISPOSTA
      → A questo punto il sistema risponde, anche senza grammatica e dizionario

FASE 5 — Raffinamento linguistico
  └── Dizionario (Rust) + Grammatica (Rust)
      → Il sistema risponde meglio, con struttura linguistica
```

Dopo la Fase 4 si ha un sistema che funziona. Le fasi successive lo migliorano senza romperlo.

---

## Prossimi passi

- [x] Scelta del linguaggio di programmazione
- [x] Scelta dell'infrastruttura (Docker + Redis)
- [x] Definizione del formato del tavolo
- [x] Ordine di sviluppo definito
- [x] Struttura dei chunk — variabile, semantica, gestita da omino contesto
- [x] Approccio di ricerca — indice invertito + categorie semantiche, non vettori
- [x] Formato sezioni Redis — strutturato, tipo A
- [x] Grafo semantico del dizionario — sinonimi, categorie, nodi padre
- [x] Memoria archivista — rinforzo + decadimento temporale
- [x] Scelta dell'ontologia semantica base — WordNet
- [x] Scelta del modello base per il coordinatore — Phi-3 Mini 3.8B Q4 via Ollama
- [x] Formato dell'indice invertito su NVMe
- [x] Setup Docker Compose base (Fase 0) — Redis operativo
- [x] Prototipo omino archivista (Fase 1) — 11.77ms, EFFICIENTE
- [x] Verifica tavolo (Fase 2) — formato validato, chiavi corrette
- [x] Omino ricerca (Fase 3) — indice 63 chunk, 964 termini, wiki sul tavolo
- [x] Omino coordinatore (Fase 4) — sistema minimo funzionante, prima risposta generata
- [x] Omino Professore — definito e implementato in Fase 5
- [x] Dizionario + Grammatica (Fase 5) — raffinamento linguistico
- [x] WordNet per categorie semantiche (Fase 5) — ricerca avanzata
- [x] Reset sessione tra domande diverse
- [x] Raffinamento prompt coordinatore
- [x] Omino Professore (Fase 5) — ontologia locale, apprendimento continuo
- [x] Test conversazione ufficiale con errori di battitura
- [x] Engine Controller — filtro input, red flag, pattern pericolosi
- [x] Omino Interprete — classificazione intenzione da struttura sintattica
- [x] Revisore Etico — blocco pre-Phi-3 basato su intenzione
- [x] Sistema sicurezza testato — injection, contenuti espliciti, bomba bloccati
- [ ] Caricamento su GitLab (Fase B)
- [ ] Integrazione con Architetto (Fase C) — ponte Professore, memoria condivisa
- [ ] Indipendenza completa da API esterne (Fase C)

---

## Note di sessione

**Fase A completata — 12 Giugno 2026.**

10 omini operativi, sistema funzionante su CPU senza GPU senza cloud. Il principio guida rimane: **ottimo rapporto peso/potenza** — né troppo piccolo né troppo grande.

**Roadmap di alto livello:**
- **Fase A** — Vault-AI completo standalone, zero dipendenze esterne ✓ COMPLETATA
- **Fase B** — Caricamento su GitLab, Architetto analizza e conosce il sistema
- **Fase C** — Fusione Vault-AI + Architetto, il Professore diventa il ponte, indipendenza completa da API esterne

> "Se costruisci un gioco a blocchi, non hai bisogno di un supercomputer per giocarci."
