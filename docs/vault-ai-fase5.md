# Vault-AI — Fase 5 — Raffinamento Linguistico
> Completata: 12 Giugno 2026  
> Stato: **DONE**

---

## Obiettivo

Aggiungere intelligenza linguistica al sistema. L'omino dizionario categorizza le parole con WordNet italiano. Il Professore impara le parole che WordNet non conosce. L'ontologia locale cresce nel tempo.

---

## File implementati

| File | Ruolo |
|---|---|
| `omini/dizionario/main.py` | Legge CONTESTO, categorizza con WordNet + ontologia locale, scrive LESSICO |
| `omini/dizionario/ontologia_locale.json` | Override manuali — popolata dal Professore |
| `omini/dizionario/lacune.json` | Parole non categorizzate — input per il Professore |
| `omini/dizionario/requirements.txt` | `nltk==3.8.1`, `redis==5.0.1` |
| `omini/dizionario/Dockerfile` | Python 3.12 + download WordNet in build |
| `omini/professore/main.py` | Risolve lacune via WordNet esteso + Phi-3 Mini |
| `omini/professore/requirements.txt` | `nltk==3.8.1` |
| `omini/grammatica/main.py` | Legge LESSICO + CONTESTO, analisi sintattica rule-based, scrive STRUTTURA |
| `omini/grammatica/requirements.txt` | `redis==5.0.1` |
| `omini/grammatica/Dockerfile` | Python 3.12 |
| `omini/ricerca/main.py` | Aggiornato — ricerca per categorie semantiche dal LESSICO |
| `reset_sessione.py` | Pulisce il tavolo Redis tra una domanda e l'altra |

---

## Omino Grammatica

### Logica di analisi sintattica

Nessuna dipendenza NLP — solo regole esplicite basate sul LESSICO che il dizionario ha già preparato.

| Regola | Logica |
|---|---|
| Predicato | tipo=verbo nel LESSICO, altrimenti è/ha/fa/va/sta |
| Soggetto | Sostantivo/pronome prima del verbo + possessivi |
| Oggetto | Sostantivo/aggettivo dopo il verbo |
| Tipo frase | ? → interrogativa, vorrei/potrei → richiesta, resto → dichiarativa |
| Tempo | -erei/-rebbe → condizionale, ha + participio → passato, resto → presente |

### Formato STRUTTURA su Redis

```
stato: completo
---
soggetto: implicito
predicato: vorrei
oggetto: veterinario vicino
tipo_frase: richiesta
tempo: condizionale
```

---

## Ricerca per categorie semantiche

L'omino ricerca è stato aggiornato per usare il LESSICO invece del substring match diretto.

### Logica aggiornata

```
LESSICO completo
    │
    ▼
Per ogni parola → espande con sinonimi + categoria + padre
    │
    "gatto" → [gatto, micio, gattino, felino, animale]
    "febbre" → [febbre, temperatura, ipertermia, sintomo, malattia]
    │
    ▼
Substring match su lista espansa nell'indice invertito
    │
    ▼
Ranking: chunk che coprono più parole del LESSICO vincono
    │
    ▼
Top 3 chunk → sezione WIKI
```

Fallback automatico a substring match diretto se LESSICO non disponibile.

---

## Reset sessione

`reset_sessione.py` pulisce il tavolo tra una domanda e l'altra.

Cancella: contesto, lessico, struttura, wiki, risposta.
Mantiene: storia (memoria dell'archivista persiste).

```powershell
python reset_sessione.py
```

---

### Logica di categorizzazione

```
parola arriva
    │
    ▼
cerca in ontologia_locale.json
    │
    ├── trovata → confidenza 0.95, usa quella
    │
    └── non trovata → WordNet (lang='ita')
            │
            ├── 2+ synset → confidenza 0.7
            ├── 1 synset  → confidenza 0.5
            └── 0 synset  → confidenza 0.0 → lacuna.json
```

### Formato LESSICO su Redis

```
stato: completo
---
gatto: sostantivo, categoria=felino, sinonimi=[micio, gattino], padre=animale, confidenza=0.7
febbre: sostantivo, categoria=sintomo, sinonimi=[temperatura], padre=malattia, confidenza=0.5
vorrei: verbo, categoria=volere, sinonimi=[voglio, desidererei], padre=esprimere un'intenzione, confidenza=0.8

[LACUNE]
parola_sconosciuta — segnalata al Professore
```

### Volume Docker condiviso

```yaml
dizionario:
  volumes:
    - ./omini/dizionario:/app
```

Questo permette a `lacune.json` e `ontologia_locale.json` di essere
condivisi tra il container dizionario e il Professore che gira su Windows.

---

## Omino Professore

### Ciclo di apprendimento

```
1. dizionario non sa "vorrei"
        ↓ scrive in lacune.json
2. Professore si attiva
        ↓ prova WordNet con varianti e desinenze
3. Se WordNet fallisce → chiama Phi-3 Mini via Ollama
        ↓ POST http://localhost:11434/api/generate
4. Parsa la risposta JSON di Phi-3
        ↓
5. Scrive in ontologia_locale.json con confidenza 0.8
        ↓ rimuove parola da lacune.json
6. Prossima volta dizionario trova la parola direttamente
```

### Avvio manuale

```powershell
python omini\professore\main.py
```

Il Professore non è nel flusso real-time — va lanciato quando `lacune.json` ha voci. Nella versione finale si attiverà automaticamente su confidenza < 0.6.

---

## Risultati test

### Prima esecuzione — "vorrei" era lacuna

```
LESSICO:
vorrei → [LACUNA] — segnalata al Professore

lacune.json: ["vorrei"]
```

### Dopo il Professore

```
ontologia_locale.json:
"vorrei": {
  "tipo": "verbo",
  "categoria": "volere",
  "sinonimi": ["voglio", "desidererei"],
  "padre": "esprimere un'intenzione",
  "confidenza": 0.8,
  "fonte": "professore",
  "aggiornato": "2026-06-12"
}
```

### Seconda esecuzione — "vorrei" nell'ontologia

```
LESSICO:
vorrei: verbo, categoria=volere, sinonimi=['voglio', 'desidererei'],
        padre=esprimere un'intenzione, confidenza=0.8

lacune.json: []
```

Il ciclo di apprendimento funziona. La parola non viene più cercata in WordNet.

---

## Confidenze attuali del sistema

| Parola | Categoria | Confidenza | Fonte | Note |
|---|---|---|---|---|
| vorrei | volere | 0.8 | professore | ✓ corretto |
| trovare | cambiare | 0.7 | WordNet | approssimativo |
| veterinario | Dott. | 0.5 | WordNet | sbagliato — candidato Professore |
| vicino | anima | 0.5 | WordNet | sbagliato — candidato Professore |

Le parole con confidenza < 0.6 sono candidati per il Professore nella prossima run.

---

## Test di conversazione ufficiale

Conversazione reale con errori di battitura — 6 messaggi.

| Messaggio utente | Risposta Vault-AI | Note |
|---|---|---|
| "il mio gatoo ha la febre" | Chiede dettagli sui sintomi | Riconosce "gatoo" come gatto |
| "ha quasi 40 gradi" | Non ho informazioni sufficienti | Corretto — "40 gradi" non matcha wiki |
| "cosa gli posso dare?" | Cure domiciliari, aspetta veterinario | Risposta pertinente ✓ |
| "ho paura che stia male davero" | Non ho informazioni sufficienti | Corretto — niente su emozioni |
| "c'è un vetrinario aperto domenica?" | Serve località e orari | Riconosce "vetrinario" come veterinario ✓ |
| "grazie mille" | Espressione di gratitudine | Risposta blanda ma corretta |

### Risultati Professore dopo il test

| Metrica | Valore |
|---|---|
| Parole processate | 21 |
| Riuscite | 20 |
| Fallite (timeout poi risolte) | 1 |
| Lacune residue | 0 |
| Ontologia locale prima | 1 voce |
| Ontologia locale dopo | 22 voci |

### Caso notevole — "gatoo"

Phi-3 ha categorizzato "gatoo" come categoria=Gatto, padre=Animali nonostante l'errore di battitura. La ricerca semantica funziona correttamente anche per parole scritte male.

```powershell
cd C:\Programmazione\Vault-Ai

# 1. Avvia tavolo + archivista + dizionario
docker compose up tavolo archivista dizionario -d

# 2. Invia messaggi
python omini\archivista\test_archivista.py

# 3. Leggi LESSICO
docker exec vault-tavolo redis-cli get vault:sessione_001:lessico

# 4. Se ci sono lacune, lancia il Professore
type omini\dizionario\lacune.json
python omini\professore\main.py
```

---

## Problemi noti

- Alcune categorie WordNet per l'italiano sono imprecise (veterinario, vicino) — confidenza bassa segnala queste parole come candidate per il Professore.
- Il Professore non si attiva automaticamente — va lanciato manualmente. Nella versione finale si attiverà su confidenza < 0.6.
- Gli errori di battitura vengono categorizzati come parole vere — il Professore non riconosce ancora il pattern errore. Migliorerà con il tempo.
- Phi-3 a volte va in timeout su parole ambigue — il retry risolve.
- Il coordinatore risponde "Non ho informazioni sufficienti" su argomenti non coperti dalla wiki — comportamento corretto ma la wiki di test è limitata.

---

## Verifiche completate

- [x] Container dizionario si avvia e connette a Redis
- [x] Legge CONTESTO e aspetta stato: completo
- [x] Categorizza parole con WordNet italiano (omw-1.4)
- [x] Legge ontologia_locale.json come override
- [x] Scrive LESSICO su Redis con stato: completo
- [x] Lacune scritte in lacune.json
- [x] Volume Docker condiviso con filesystem Windows
- [x] Professore legge lacune.json da Windows
- [x] Professore prova WordNet con varianti
- [x] Professore chiama Phi-3 Mini via Ollama per parole sconosciute
- [x] Professore aggiorna ontologia_locale.json
- [x] Ciclo completo verificato: lacuna → Professore → ontologia → dizionario sa la parola
- [x] Grammatica analizza LESSICO + CONTESTO con regole rule-based
- [x] Grammatica scrive STRUTTURA corretta (soggetto, predicato, oggetto, tipo, tempo)
- [x] Ricerca aggiornata a categorie semantiche — espansione via sinonimi e padre
- [x] Reset sessione funzionante — tavolo pulito tra domande diverse
- [x] Sistema completo end-to-end con tutti gli omini attivi

---

## Fase successiva — Fase B

**Obiettivo:** Caricamento su GitLab.

La Fase A di Vault-AI è completata. Il sistema è funzionante, testato, documentato.

**Da fare prima del caricamento:**
- Test di conversazione ufficiale con errori di battitura
- Raffinamento prompt coordinatore (risponde solo dal tavolo)
- Attivazione automatica Professore su confidenza < 0.6
- Pulizia codice e documentazione finale

**Dopo il caricamento su GitLab:**
- Architetto analizza e conosce il sistema
- Integrazione Vault-AI + Architetto (Fase C)
- Il Professore diventa il ponte tra i due sistemi
- Indipendenza completa da API esterne
