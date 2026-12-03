"""Leg-drop readout from a sim trace (FS_TRACE=1 rows; full-store-holes.md §5).
Per second: client-to-server datagrams sent / delivered and server-to-client sent on one leg (seconds
with under 100 sends, and every fifth), then the final run of consecutive client-to-server drops (the
drops after the leg's last delivered datagram) and its last transmissions.
usage: python -I leg_trace.py <trace.txt> [server_port=47700]"""
import sys
from collections import Counter
port = sys.argv[2] if len(sys.argv) > 2 else '47700'
tx, rx, back = Counter(), Counter(), Counter()
run = 0; run0 = None; kinds = Counter(); last = []
for line in open(sys.argv[1]):
    f = line.split()
    if len(f) < 4 or not f[3].endswith('>' + port) and not f[3].startswith(port + '>'):
        continue
    t = int(f[0]) / 1e6; s = int(t)
    if f[2] == 'c>s' and f[1] == 'TX':
        tx[s] += 1; last = (last + [(t, f[-1])])[-6:]
        if f[-1].startswith('drop'):
            if run == 0:
                run0, kinds = t, Counter()
            run += 1; kinds[f[-1]] += 1; run1 = t
        else:
            run = 0
    elif f[2] == 'c>s' and f[1] == 'RX':
        rx[s] += 1
    elif f[2] == 's>c' and f[1] == 'TX':
        back[s] += 1
for s in range(min(tx), max(max(tx), max(back)) + 1):
    if tx[s] < 100 or s % 5 == 0:
        print(f'{s:4d} c>s sent {tx[s]:6d} delivered {rx[s]:6d}  s>c sent {back[s]:5d}')
if run:
    print(f'final c>s drop run: {run} datagrams, t = {run0:.3f}-{run1:.3f} s, {dict(kinds)}')
print('last c>s transmissions:', ', '.join(f'{t:.3f} {st}' for t, st in last))
