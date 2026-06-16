import sys
import time
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reset_sessione import reset_sessione

POLL_INTERVAL_S = 0.01
RESPONSE_TIMEOUT_S = 30.0
SESSION_ID = "sessione_001"
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
INPUT_KEY = f"vault:{SESSION_ID}:input"

r = redis.Redis(host="localhost", port=6379, decode_responses=True)

frasi = [
    "il mio gatto ha la febbre",
    "cosa devo fare per il mio gatto malato",
    "vorrei trovare un veterinario vicino a me",
]


def wait_for_completo(deadline: float) -> tuple[str, float]:
    """Poll Redis every 10ms until contesto reaches stato: completo."""
    wait_start = time.perf_counter()
    while True:
        contesto = r.get(CONTESTO_KEY)
        if contesto and "stato: completo" in contesto:
            wait_ms = (time.perf_counter() - wait_start) * 1000
            return contesto, wait_ms

        if time.perf_counter() > deadline:
            raise TimeoutError(
                f"Timeout ({RESPONSE_TIMEOUT_S}s): archivista non ha risposto con stato: completo"
            )

        time.sleep(POLL_INTERVAL_S)


def ms(value: float) -> str:
    """Format a duration in milliseconds with two decimal places."""
    return f"{value:.2f} ms"


results: list[dict[str, float | str]] = []

print("=" * 60)
print("TEST ARCHIVISTA — misurazione tempi")
print(f"Polling Redis ogni {POLL_INTERVAL_S * 1000:.0f} ms")
print("=" * 60)

for i, frase in enumerate(frasi, start=1):
    print(f"\n[{i}/{len(frasi)}] Frase: {frase}")
    print("-" * 60)

    phrase_start = time.perf_counter()

    send_start = time.perf_counter()
    r.lpush(INPUT_KEY, frase)
    send_ms = (time.perf_counter() - send_start) * 1000

    deadline = time.perf_counter() + RESPONSE_TIMEOUT_S
    contesto, wait_ms = wait_for_completo(deadline)

    total_ms = (time.perf_counter() - phrase_start) * 1000

    results.append(
        {
            "frase": frase,
            "invio_ms": send_ms,
            "attesa_ms": wait_ms,
            "totale_ms": total_ms,
        }
    )

    print(f"  1. Invio Redis:     {ms(send_ms)}")
    print(f"  2. Attesa risposta: {ms(wait_ms)}")
    print(f"  3. Totale frase:    {ms(total_ms)}")
    print(f"\nCONTESTO:\n{contesto}")

    if i < len(frasi):
        print()
        reset_sessione(client=r)

n = len(results)
avg_invio = sum(r["invio_ms"] for r in results) / n
avg_attesa = sum(r["attesa_ms"] for r in results) / n
avg_totale = sum(r["totale_ms"] for r in results) / n
sum_invio = sum(r["invio_ms"] for r in results)
sum_attesa = sum(r["attesa_ms"] for r in results)
sum_totale = sum(r["totale_ms"] for r in results)

print("\n" + "=" * 60)
print("RIEPILOGO")
print("=" * 60)
print(f"  Frasi elaborate:    {n}")
print(f"  Media invio:        {ms(avg_invio)}")
print(f"  Media attesa:       {ms(avg_attesa)}")
print(f"  Media totale:       {ms(avg_totale)}")
print(f"  Totale invio:       {ms(sum_invio)}")
print(f"  Totale attesa:      {ms(sum_attesa)}")
print(f"  Totale complessivo: {ms(sum_totale)}")
print("=" * 60)
