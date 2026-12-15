"""GE-on-a-feedback-clocked-stream Monte Carlo (stage L geometry).
netem gemodel p=1.3% r=50% 1-h=100% 1-k=0%: a per-PACKET two-state chain, loss in Bad only.
Client stream: data datagrams; a DELIVERED data datagram makes the server answer (WindowAck), and the client's
quinn then sends one ACK-only packet with probability q before the next data datagram. A lost data datagram makes no answer.
Prints the per-class loss rates and the all-packet rate (= the [TRUTH] population).
Run: python -I ge_mc.py [q] [n_data] [seed]"""
import random, sys
q = float(sys.argv[1]) if len(sys.argv) > 1 else 0.77
n = int(sys.argv[2]) if len(sys.argv) > 2 else 2_000_000
rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
p, r = 0.013, 0.5
bad = False
def step():
    global bad
    bad = (rng.random() < p) if not bad else (rng.random() >= r)
    return bad          # lost iff Bad
dl = al = an = 0
for _ in range(n):
    lost = step(); dl += lost
    if not lost and rng.random() < q:
        an += 1; al += step()
print(f"q={q} data {dl}/{n}={dl/n:.4f}  ack-only {al}/{an}={al/max(an,1):.4f}  all {(dl+al)/(n+an):.4f}  "
      f"pi_B={p/(p+r):.4f}  nondata share {an/(n+an):.3f}  data/all {dl/n/((dl+al)/(n+an)):.3f}")
