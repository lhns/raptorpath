"""Research 25: the proactive-slot debt as the engine runs it (emit_source.rs: debt += r per source emission, a slot per unit
while debt >= 1; sender_phases.rs: debt -= r per newly acked or nacked source symbol, floored at 0). Emissions at a steady rate,
acks for each symbol one RTT later in batches of k symbols. Prints slots per source symbol against the given r.
usage: python debt_model.py"""
def run(r, inflight, k, n=200000):
    debt, slots, acked_upto = 0.0, 0, 0
    for i in range(1, n + 1):
        debt += r
        while debt >= 1.0:
            debt -= 1.0; slots += 1
        # acks: symbol i - inflight is acked now; deliver in batches of k
        ready = i - inflight
        if ready - acked_upto >= k:
            debt = max(0.0, debt - (ready - acked_upto) * r); acked_upto = ready
    return slots / n

if __name__ == "__main__":
    for inflight in (600,):
        for k in (1, 2, 4, 8, 16, 32):
            print(f"inflight={inflight} ack batch k={k}: " + " ".join(f"r={r}:{run(r, inflight, k) / r:.3f}" for r in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30)))
