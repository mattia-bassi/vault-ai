"""Agente contesto di Vault-AI — entrypoint placeholder per l'indicizzazione wiki."""

import os
import time

import redis


def main() -> None:
    """Mantiene vivo il processo in attesa che Redis e i volumi siano pronti."""
    host = os.environ.get("REDIS_HOST", "tavolo")
    port = int(os.environ.get("REDIS_PORT", "6379"))
    wiki = "/wiki"
    indice = "/indice"
    while True:
        client = redis.Redis(host=host, port=port, decode_responses=True)
        try:
            client.ping()
            print(f"contesto ready (redis://{host}:{port}, wiki={wiki}, indice={indice})")
            time.sleep(60)
        except redis.ConnectionError:
            print("Redis non raggiungibile, attendo...")
            time.sleep(2)
            continue


if __name__ == "__main__":
    main()
