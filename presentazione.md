# Vault-AI — Presentazione del progetto

---

Questo progetto nasce da una domanda semplice: **è possibile costruire un sistema AI utile senza GPU, senza cloud e senza spendere cifre importanti?**

La risposta che ho trovato — almeno parzialmente — è sì. Ma non seguendo la strada principale.

---

## L'idea di fondo

Il mainstream dell'AI punta su modelli sempre più grandi, sempre più pesanti, sempre più costosi. Chi ha più soldi vince. Non è una gara in cui ha senso competere.

Ho scelto una direzione diversa: invece di costruire un modello enorme che sa tutto, costruire un sistema modulare leggero che sa ragionare e accede a conoscenza esterna.

L'ispirazione è venuta da sistemi degli anni '70 e '80 — i **blackboard systems** — architetture dove agenti specializzati collaborano su una memoria condivisa senza che nessuno comandi nessun altro. Furono abbandonati non perché sbagliati, ma perché all'epoca mancavano NVMe veloci, CPU multi-core potenti e modelli già addestrati da usare come punto di partenza. Oggi quelle condizioni ci sono.

---

## Come funziona

Il sistema si chiama Vault-AI, ispirato a Fallout Shelter: un vault con stanze indipendenti, ognuna con la sua funzione, collegate da un corridoio comune.

Le stanze sono **10 agenti specializzati** ("omini"), ognuno con un compito preciso:

- Chi tiene traccia della conversazione
- Chi conosce le parole e le loro categorie semantiche
- Chi analizza la grammatica
- Chi interpreta l'intenzione della frase
- Chi cerca nella knowledge base
- Chi assembla la risposta finale
- Chi impara le parole nuove nel tempo
- Chi blocca i contenuti pericolosi prima che vengano generati

Il corridoio è **Redis** — un database in memoria dove gli agenti scrivono e leggono in linguaggio naturale. Chiunque può aprirlo e capire cosa sta succedendo dentro il sistema.

La conoscenza non vive nel modello — vive in una **wiki esterna** in formato Markdown, aggiornabile in qualsiasi momento senza riaddestrare niente.

---

## Cosa è stato costruito

Un sistema funzionante su CPU comune, ~3.2 GB di RAM, zero GPU, zero cloud. Risponde a domande in italiano, impara parole nuove nel tempo, blocca contenuti problematici prima che vengano generati.

Non è perfetto. La grammatica delle risposte lascia a desiderare. La copertura della wiki di test è limitata. Alcune categorizzazioni semantiche sono imprecise e richiedono correzione manuale.

Ma l'architettura regge. E l'architettura è la cosa più difficile da cambiare.

---

## Cosa manca e dove può migliorare

Molto, onestamente.

- La ricerca semantica funziona ma è ancora basilare — con WordNet italiano più accurato migliorerebbe significativamente
- Il coordinatore (Phi-3 Mini) a volte aggiunge cose non presenti nel tavolo — il prompt va affinato
- Il sistema di sicurezza copre i casi principali ma non è completo — i casi ambigui nel linguaggio naturale sono infiniti
- L'omino Professore impara, ma lentamente — servirebbe una fonte di dati italiani più affidabile di Phi-3
- Non è stato ancora testato con una wiki reale e sostanziosa

**Una nota onesta sulla sicurezza dei contenuti.**

Il sistema blocca i casi espliciti e le injection più comuni. Non blocca i casi ambigui — e il linguaggio naturale è pieno di ambiguità. "Foto di nudo" non viene bloccata, "sono troppo nuda?" nemmeno — e giustamente, perché fuori contesto non sono richieste problematiche. La parola "nudo" da sola non è pericolosa. Lo diventa in certi contesti, e capire quei contesti richiede un'analisi semantica molto più sofisticata di quella attuale.

È un problema aperto nell'intero campo della content moderation, non solo in questo progetto. I sistemi più grandi lo affrontano con modelli dedicati, dataset enormi e revisione umana. Vault-AI lo affronta con regole esplicite e apprendimento graduale — il Professore nel tempo imparerà i contesti problematici, ma partirà lentamente.

Chi usa questo sistema in produzione deve esserne consapevole.

---

## Perché lo rendo pubblico in questo stato

Perché mi sembra più onesto così.

Un progetto che funziona al 70% e lo dice vale più di uno che funziona al 70% e finge il 100%. Se l'idea ha valore, emerge dal ragionamento architetturale, non dalla perfezione dell'implementazione.

Se stai leggendo questo e vedi qualcosa che non va, un approccio migliore, un errore di ragionamento o un'opportunità che mi sono perso — ogni commento è benvenuto.

L'obiettivo finale è che questo sistema possa integrarsi con architetture più grandi e complesse, diventando un componente autonomo all'interno di pipeline AI che richiedono leggerezza, trasparenza e indipendenza da servizi esterni. Vault-AI è il primo passo in quella direzione.

---

*Costruito su: Python, Redis, Docker, Ollama, Phi-3 Mini, WordNet, NLTK*  
*Hardware: Intel i7-1065G7, 32GB RAM, NVMe — niente di speciale*
