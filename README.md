# Vault-AI
Sistema AI modulare senza GPU. 10 omini specializzati su blackboard Redis.

Vedi INSTALL.md per l'installazione e docs/ per la documentazione completa.

## Avvio rapido
ollama pull phi3:mini
python omini/ricerca/indicizza.py
docker compose up -d

## Conversazione
python tests/test_conversazione.py
