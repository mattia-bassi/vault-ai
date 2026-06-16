"""
Vault-AI system benchmark — measures Redis, archivista latency, throughput, and memory.
Requires: Redis on localhost:6379 and archivista container running.
"""

import statistics
import sys
import time

import redis

POLL_INTERVAL_S = 0.01
RESPONSE_TIMEOUT_S = 60.0
REDIS_SAMPLES = 50
SESSION_ID = "sessione_001"
CONTESTO_KEY = f"vault:{SESSION_ID}:contesto"
INPUT_KEY = f"vault:{SESSION_ID}:input"
BENCH_PREFIX = "vault:benchmark"

LLM_7B_CPU_MIN_MS = 3000
LLM_7B_CPU_MAX_MS = 8000

frasi = [
    "il mio gatto ha la febbre",
    "cosa devo fare per il mio gatto malato",
    "vorrei trovare un veterinario vicino a me",
    "il gatto non mangia da due giorni",
    "quali sono i sintomi del cimurro nel gatto",
    "quanto costa una visita veterinaria",
    "il mio gatto ha vomitato tre volte",
    "devo portare il gatto al pronto soccorso",
    "quali medicine posso dare al gatto",
    "il veterinario è aperto la domenica",
]


def ms(value: float) -> str:
    """Format milliseconds with two decimal places."""
    return f"{value:.2f}"


def stats(values: list[float]) -> dict[str, float]:
    """Return min, max, and average for a list of millisecond samples."""
    if not values:
        return {"min": 0.0, "max": 0.0, "avg": 0.0}
    return {
        "min": min(values),
        "max": max(values),
        "avg": statistics.mean(values),
    }


def print_table(title: str, headers: list[str], rows: list[list[str]]) -> None:
    """Print a fixed-width table using only the standard library."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    header_line = "|" + "|".join(f" {headers[i]:<{widths[i]}} " for i in range(len(headers))) + "|"
    print(f"\n{title}")
    print(sep)
    print(header_line)
    print(sep)
    for row in rows:
        print("|" + "|".join(f" {row[i]:<{widths[i]}} " for i in range(len(row))) + "|")
    print(sep)


def judge(avg_latency_ms: float) -> str:
    """Rate system efficiency based on average archivista latency."""
    if avg_latency_ms < 50:
        return "EFFICIENTE"
    if avg_latency_ms < 200:
        return "ACCETTABILE"
    return "LENTO"


def contesto_size_bytes(client: redis.Redis) -> int:
    """Return UTF-8 byte size of the contesto value on Redis."""
    value = client.get(CONTESTO_KEY)
    if value is None:
        return 0
    return len(value.encode("utf-8"))


def wait_for_completo(client: redis.Redis, deadline: float) -> tuple[str, float]:
    """Poll Redis every 10ms until contesto reaches stato: completo."""
    wait_start = time.perf_counter()
    while True:
        contesto = client.get(CONTESTO_KEY)
        if contesto and "stato: completo" in contesto:
            wait_ms = (time.perf_counter() - wait_start) * 1000
            return contesto, wait_ms

        if time.perf_counter() > deadline:
            raise TimeoutError(
                f"Timeout ({RESPONSE_TIMEOUT_S}s): archivista non ha risposto con stato: completo"
            )

        time.sleep(POLL_INTERVAL_S)


def benchmark_redis_write(client: redis.Redis) -> list[float]:
    """Measure Redis SET latency over multiple samples."""
    times: list[float] = []
    for i in range(REDIS_SAMPLES):
        key = f"{BENCH_PREFIX}:write:{i}"
        start = time.perf_counter()
        client.set(key, "benchmark-payload")
        times.append((time.perf_counter() - start) * 1000)
    client.delete(*[f"{BENCH_PREFIX}:write:{i}" for i in range(REDIS_SAMPLES)])
    return times


def benchmark_redis_read(client: redis.Redis) -> list[float]:
    """Measure Redis GET latency over multiple samples."""
    keys = [f"{BENCH_PREFIX}:read:{i}" for i in range(REDIS_SAMPLES)]
    for key in keys:
        client.set(key, "benchmark-payload")

    times: list[float] = []
    for key in keys:
        start = time.perf_counter()
        client.get(key)
        times.append((time.perf_counter() - start) * 1000)

    client.delete(*keys)
    return times


def benchmark_archivista_latency(client: redis.Redis) -> tuple[list[float], list[int]]:
    """Measure end-to-end archivista latency and contesto size per phrase."""
    latencies: list[float] = []
    memory_sizes: list[int] = []

    for frase in frasi:
        client.lpush(INPUT_KEY, frase)

        deadline = time.perf_counter() + RESPONSE_TIMEOUT_S
        _, wait_ms = wait_for_completo(client, deadline)

        latencies.append(wait_ms)
        memory_sizes.append(contesto_size_bytes(client))

    return latencies, memory_sizes


def benchmark_throughput(client: redis.Redis) -> tuple[float, float]:
    """Send phrases sequentially and measure throughput as phrases per second."""
    total_start = time.perf_counter()
    for frase in frasi:
        client.lpush(INPUT_KEY, frase)
        deadline = time.perf_counter() + RESPONSE_TIMEOUT_S
        wait_for_completo(client, deadline)

    elapsed_s = time.perf_counter() - total_start
    if elapsed_s <= 0:
        return 0.0, 0.0
    return len(frasi) / elapsed_s, elapsed_s


def main() -> int:
    print("=" * 70)
    print("VAULT-AI BENCHMARK")
    print(f"Polling archivista ogni {POLL_INTERVAL_S * 1000:.0f} ms")
    print("=" * 70)

    try:
        client = redis.Redis(host="localhost", port=6379, decode_responses=True)
        client.ping()
    except redis.ConnectionError as exc:
        print(f"ERRORE: Redis non raggiungibile su localhost:6379 — {exc}")
        return 1

    print("\n[1/3] Latenza Redis SET/GET...")
    write_times = benchmark_redis_write(client)
    read_times = benchmark_redis_read(client)
    write_s = stats(write_times)
    read_s = stats(read_times)
    print(
        f"  SET  — min: {ms(write_s['min'])} ms  "
        f"max: {ms(write_s['max'])} ms  media: {ms(write_s['avg'])} ms"
    )
    print(
        f"  GET  — min: {ms(read_s['min'])} ms  "
        f"max: {ms(read_s['max'])} ms  media: {ms(read_s['avg'])} ms"
    )

    print("\n[2/3] Latenza Archivista (frase → contesto completo)...")
    try:
        archivista_times, memory_sizes = benchmark_archivista_latency(client)
    except TimeoutError as exc:
        print(f"ERRORE: {exc}")
        print("Assicurati che l'omino archivista sia in esecuzione (docker compose up archivista).")
        return 1

    arch_s = stats(archivista_times)
    for i, (frase, latency_ms) in enumerate(zip(frasi, archivista_times), start=1):
        print(f'  Frase {i}: {ms(latency_ms)} ms — "{frase}"')
    print(
        f"  Media: {ms(arch_s['avg'])} ms  "
        f"Min: {ms(arch_s['min'])} ms  Max: {ms(arch_s['max'])} ms"
    )

    print("\n[3/3] Throughput e memoria...")
    client.delete(CONTESTO_KEY)
    print("  Sessione resettata (contesto cancellato).")
    try:
        throughput, throughput_total_s = benchmark_throughput(client)
    except TimeoutError as exc:
        print(f"ERRORE throughput: {exc}")
        return 1

    print(f"  Tempo totale (10 frasi): {ms(throughput_total_s * 1000)} ms ({throughput_total_s:.2f} s)")
    print(f"  Throughput: {throughput:.2f} frasi/secondo")

    memory_stats = stats([float(s) for s in memory_sizes])
    memory_growth = memory_sizes[-1] - memory_sizes[0] if memory_sizes else 0

    avg_context_bytes = memory_stats["avg"]

    rows = [
        ["Redis SET (scrittura)", ms(write_s["min"]), ms(write_s["max"]), ms(write_s["avg"])],
        ["Redis GET (lettura)", ms(read_s["min"]), ms(read_s["max"]), ms(read_s["avg"])],
        [
            "Archivista (frase → completo)",
            ms(arch_s["min"]),
            ms(arch_s["max"]),
            ms(arch_s["avg"]),
        ],
    ]

    print_table(
        "TABELLA LATENZE (ms)",
        ["Operazione", "Min", "Max", "Media"],
        rows,
    )

    print("\nTHROUGHPUT")
    print(f"  Frasi elaborate:     {len(frasi)}")
    print(f"  Throughput:          {throughput:.2f} frasi/secondo")

    print("\nMEMORIA CONTESTO (bytes)")
    print(f"  Dimensione iniziale: {memory_sizes[0]}")
    print(f"  Dimensione finale:   {memory_sizes[-1]}")
    print(f"  Crescita totale:     {memory_growth:+d}")
    print(f"  Media:               {avg_context_bytes:.0f}")
    print(f"  Min:                 {int(memory_stats['min'])}")
    print(f"  Max:                 {int(memory_stats['max'])}")

    print("\nCONFRONTO DI RIFERIMENTO")
    print(f"  LLM 7B su CPU:       {LLM_7B_CPU_MIN_MS}-{LLM_7B_CPU_MAX_MS} ms per risposta")
    print(f"  Archivista (media):  {ms(arch_s['avg'])} ms")
    speedup_min = LLM_7B_CPU_MIN_MS / arch_s["avg"] if arch_s["avg"] > 0 else 0
    speedup_max = LLM_7B_CPU_MAX_MS / arch_s["avg"] if arch_s["avg"] > 0 else 0
    print(
        f"  Vault-AI è ~{speedup_min:.0f}x–{speedup_max:.0f}x più veloce "
        f"di un LLM 7B su CPU (solo fase contesto)"
    )

    verdict = judge(arch_s["avg"])
    print("\n" + "=" * 70)
    print(f"GIUDIZIO: {verdict}  (latenza media archivista: {ms(arch_s['avg'])} ms)")
    print("  Soglie: EFFICIENTE < 50 ms | ACCETTABILE < 200 ms | LENTO >= 200 ms")
    print("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(main())
