# Vault-AI — Guida all'installazione

---

## Prerequisiti

### Docker Desktop
Scarica e installa Docker Desktop da [docker.com](https://www.docker.com/products/docker-desktop/).

Verifica l'installazione:
```powershell
docker --version
docker compose version
```

### Ollama
Scarica Ollama da [ollama.ai](https://ollama.ai/) e installa il modello coordinatore:

```powershell
ollama pull phi3:mini
```

Verifica:
```powershell
ollama list
```

### Python 3.12+
Necessario per gli script locali (Professore, test, indicizzazione).

```powershell
python --version
```

---

## Installazione

### 1. Clona il repository

```bash
git clone https://gitlab.com/[utente]/vault-ai.git
cd vault-ai
```

### 2. Installa dipendenze Python locali

```powershell
pip install redis==5.0.1 nltk==3.8.1
python -c "import nltk; nltk.download('wordnet'); nltk.download('omw-1.4')"
```

### 3. Indicizza la wiki

```powershell
python omini\ricerca\indicizza.py
```

Output atteso:
```
gatto-alimentazione.md:     18 chunk
gatto-cure-domiciliari.md:  14 chunk
gatto-malattie.md:          13 chunk
veterinario-guida.md:       18 chunk
Totale chunk: 63 — Termini: 964
```

### 4. Avvia il sistema

```powershell
docker compose up -d tavolo engine_controller archivista dizionario grammatica interprete ricerca revisore_etico coordinatore
```

Verifica che tutti i container siano attivi:
```powershell
docker ps
```

---

## Avvio e utilizzo

### Conversazione interattiva

```powershell
python tests\test_conversazione.py
```

Scrivi un messaggio e premi Invio. Digita `exit` per uscire.

### Reset tra sessioni

```powershell
python reset_sessione.py
```

### Aggiornare la wiki

```powershell
# Aggiungi file .md in wiki/
# Poi reindicizza
python omini\ricerca\indicizza.py
docker compose restart ricerca
```

### Lanciare il Professore (apprendimento)

```powershell
# Controlla se ci sono lacune
type omini\dizionario\lacune.json

# Lancia il Professore
python omini\professore\main.py
```

### Stop

```powershell
docker compose down
```

---

## Profili Docker

Il sistema ha due profili per omini offline:

```powershell
# Indicizzazione wiki (omino contesto)
docker compose --profile indexing up contesto

# Sistema completo standard
docker compose up -d tavolo engine_controller archivista dizionario grammatica interprete ricerca revisore_etico coordinatore
```

---

## Test

```powershell
# Test archivista con benchmark
python tests\benchmark.py

# Verifica stato del tavolo
python tests\test_tavolo.py

# Conversazione interattiva
python tests\test_conversazione.py
```

---

## Configurazione sicurezza

Le liste di red flag sono in file JSON aggiornabili senza rebuild:

```
omini/engine_controller/red_flags_input.json    ← parole singole
omini/engine_controller/pattern_pericolosi.json ← coppie di pattern
omini/revisore_etico/red_flags_contenuto.json   ← contenuto post-ricerca
omini/interprete/verbi_pericolosi.json          ← verbi di azione pericolosa
omini/interprete/categorie_pericolose.json      ← categorie oggetto pericolose
```

Dopo aver modificato i file JSON, rebuilda il container interessato:
```powershell
docker compose up -d --build engine_controller
```

---

## Troubleshooting

### Docker non si avvia
Assicurati che Docker Desktop sia aperto e il motore sia verde in basso a sinistra.

### Ollama non risponde
Verifica che Ollama sia in esecuzione:
```powershell
ollama list
```

### Timeout nel coordinatore
Phi-3 Mini su CPU può impiegare 5-30 secondi per risposta. È normale.

### Lacune.json cresce troppo
Lancia il Professore periodicamente:
```powershell
python omini\professore\main.py
```

---

## Hardware testato

| Componente | Dettaglio |
|---|---|
| OS | Windows 11 Pro 64bit |
| CPU | Intel Core i7-1065G7 @ 1.30GHz — 4 core, 8 thread |
| RAM | 32 GB |
| Disco | NVMe 465 GB |
| Architettura | x86-64 con AVX-512 |
