#!/usr/bin/env python3
"""tools/soak/seat_map.py on a synthetic row with known seats: the table, the RTT residual, the fates, and the
key mirror of raptorpath/src/net/seat.rs. Exit code = failures."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'soak'))
import seat_map  # noqa: E402

FAIL = 0


def check(cond, msg):
    global FAIL
    if not cond:
        FAIL += 1
        print('FAIL', msg)


C_APP, S_APP = bytes([10, 60, 1, 2]), bytes([10, 61, 1, 2])


def ip4(src, dst, proto, l4, ttl=64, ipid=1):
    h = bytearray(20)
    h[0] = 0x45
    h[2:4] = struct.pack('>H', 20 + len(l4))
    h[4:6] = struct.pack('>H', ipid)
    h[8], h[9] = ttl, proto
    h[10:12] = b'\x12\x34'
    h[12:16], h[16:20] = src, dst
    return bytes(h) + l4


def icmp(src, dst, typ, seq, ttl=64):
    return ip4(src, dst, 1, bytes([typ, 0, 0, 0]) + struct.pack('>HH', 77, seq) + bytes(range(56)), ttl, ipid=seq)


def udp(src, dst, sport, dport, seq, ttl=64):
    pay = struct.pack('!Id', seq, 1.5) + b'x' * 52
    return ip4(src, dst, 17, struct.pack('>HHHH', sport, dport, 8 + len(pay), 0) + pay, ttl, ipid=100 + seq)


def pcap(path, link, pkts):
    with open(path, 'wb') as f:
        f.write(struct.pack('<IHHiIII', 0xa1b2c3d4, 2, 4, 0, 0, 65535, link))
        for ts, ip in sorted(pkts):
            d = (b'\x00' * 12 + b'\x08\x00' + ip) if link == 1 else ip
            f.write(struct.pack('<IIII', ts // 1_000_000, ts % 1_000_000, len(d), len(d)) + d)


# Wall-clock stamps of one packet's chain, µs after its ingress, and the expected seats (ms).
CH = dict(cap_in=0, cap_tun=100, rd=300, enq=400, deq=2400, emit=2500, qh=2600, arr=22600, dlv=23600, wq=23700,
          cap_far_tun=23800, cap_out=23850)
EXP = {'a.fwd': 0.1, 'a.ring': 0.2, 'b.chan': 0.1, 'b.stage': 2.0, 'c.pack': 0.1, 'c.hand': 0.1, 'd.wire': 20.0,
       'e.hold': 1.0, 'f.chan': 0.1, 'f.write': 0.1, 'g.out': 0.05}
OFF = {'c': 1234, 's': -567}   # wall - engine clock, per process
T0 = 1_760_000_100_000_000


def eng(side, t):
    return t - OFF[side]


def main():
    check(seat_map.key(udp(C_APP, S_APP, 40000, 5300, 0)) != '', 'key')
    # The mirror of seat.rs's pinned test packet.
    p = bytearray(92)
    p[0] = 0x45; p[2:4] = (92).to_bytes(2, 'big'); p[8] = 64; p[9] = 17; p[10] = 0xab; p[11] = 0xcd
    p[12:16] = bytes([10, 60, 1, 2]); p[16:20] = bytes([10, 61, 1, 2])
    p[20:22] = (40000).to_bytes(2, 'big'); p[22:24] = (5300).to_bytes(2, 'big')
    for i in range(28, 92):
        p[i] = (i - 28) & 0xff
    check(seat_map.key(bytes(p)) == '1d81bb29f41f7d18', 'key mirrors net/seat.rs')
    p[9] = 6
    check(seat_map.key(bytes(p)) == 'dd43a66b1a315dea', 'tcp key mirrors net/seat.rs')
    p[9] = 1
    check(seat_map.key(bytes(p)) == '4422c930afb71dd0', 'icmp key mirrors net/seat.rs')
    q = bytearray(udp(C_APP, S_APP, 40000, 5300, 9))
    k0 = seat_map.key(bytes(q))
    q[26:28] = b'\x99\x88'
    check(seat_map.key(bytes(q)) == k0, 'the udp checksum is not in the key')

    d = tempfile.mkdtemp()
    logs = {'c': ['[SEAT] ev=arm sel=icmp,udp:5300 eng_us=%d wall_us=%d' % (eng('c', T0), T0)],
            's': ['[SEAT] ev=arm sel=icmp,udp:5300 eng_us=%d wall_us=%d' % (eng('s', T0), T0)]}
    caps = {n: [] for n in ('c-cvt', 'c-rpath0', 's-rpath0', 's-svt')}
    pings = []
    seq_ctr = [0]

    def send(pkt, fwd, t, drop_at=None, recover=False):
        """One packet through the chain from wall time t; the ttl drops by one at each tunnel-ns forward."""
        tx, rx = ('c', 's') if fwd else ('s', 'c')
        cin, ctun, cftun, cout = ('c-cvt', 'c-rpath0', 's-rpath0', 's-svt') if fwd else ('s-svt', 's-rpath0', 'c-rpath0', 'c-cvt')
        k = seat_map.key(pkt)
        lower = pkt[:8] + bytes([pkt[8] - 1]) + pkt[9:10] + b'\x00\x00' + pkt[12:]
        caps[cin].append((t + CH['cap_in'], pkt))
        caps[ctun].append((t + CH['cap_tun'], lower))
        if drop_at == 'ring':
            return
        seq_ctr[0] += 1
        sq, ps = seq_ctr[0], 10 + seq_ctr[0]
        h = lower[:64].hex()
        logs[tx].append('[SEAT] ev=enq key=%s len=%d t_read=%d t=%d hdr=%s' % (k, len(pkt), eng(tx, t + CH['rd']), eng(tx, t + CH['enq']), h))
        logs[tx].append('[SEAT] ev=deq key=%s t_read=%d t=%d hdr=%s' % (k, eng(tx, t + CH['rd']), eng(tx, t + CH['deq']), h))
        logs[tx].append('[SEAT] ev=emit key=%s seq=%d path=0 pseq=%d t=%d' % (k, sq, ps, eng(tx, t + CH['emit'])))
        logs[tx].append('[SEAT] ev=qh path=0 pseq=%d t=%d' % (ps, eng(tx, t + CH['qh'])))
        if not recover:
            logs[rx].append('[SEAT] ev=arr key=%s seq=%d path=0 send_ts=%d t=%d' % (k, sq, eng(tx, t + CH['emit']), eng(rx, t + CH['arr'])))
            # A later copy on path 1 must not win.
            logs[rx].append('[SEAT] ev=arr key=%s seq=%d path=1 send_ts=%d t=%d' % (k, sq, eng(tx, t + CH['emit']), eng(rx, t + CH['arr'] + 5000)))
        logs[rx].append('[SEAT] ev=dlv key=%s seq=%d t=%d hdr=%s f=7' % (k, sq, eng(rx, t + CH['dlv']), h))
        logs[rx].append('[SEAT] ev=wr key=%s t_q=%d t=%d' % (k, eng(rx, t + CH['wq']), eng(rx, t + CH['wq'] + 400)))
        caps[cftun].append((t + CH['cap_far_tun'], lower))
        caps[cout].append((t + CH['cap_out'], lower[:8] + bytes([lower[8] - 1]) + lower[9:]))

    n = 20
    for i in range(n):
        t = T0 + 10_000_000 + i * 200_000
        send(icmp(C_APP, S_APP, 8, i + 1), True, t)
        t_rep = t + CH['cap_out'] + 300            # turnaround 0.3 ms
        send(icmp(S_APP, C_APP, 0, i + 1, ttl=64), False, t_rep)
        rtt_cap = (t_rep + CH['cap_out'] - t) / 1000.0
        pings.append('[%.6f] 64 bytes from 10.61.1.2: icmp_seq=%d ttl=62 time=%.3f ms' % (t / 1e6, i + 1, rtt_cap + 0.25))
        logs['c'].append('[SEAT] ev=clk eng_us=%d wall_us=%d' % (eng('c', t), t))
        logs['s'].append('[SEAT] ev=clk eng_us=%d wall_us=%d' % (eng('s', t), t))
    # One echo pair, one ring drop, one recovered packet, and one outside the loaded window.
    t = T0 + 15_000_000
    send(udp(C_APP, S_APP, 40000, 5300, 3), True, t)
    send(udp(S_APP, C_APP, 5300, 40000, 3), False, t + CH['cap_out'] + 500)
    send(udp(C_APP, S_APP, 40000, 5300, 4), True, t + 50_000, drop_at='ring')
    send(udp(C_APP, S_APP, 40000, 5300, 5), True, t + 100_000, recover=True)
    send(udp(C_APP, S_APP, 40000, 5300, 6), True, T0 + 1_000_000)
    rtt_udp = (CH['cap_out'] + 500 + CH['cap_out']) / 1000.0
    # The receiver's per-window one-way gap (raw engine clocks): 20 ms of wire plus the bases' offset.
    for i in range(5):
        t = T0 + 10_000_000 + i * 1_000_000
        raw = 20_000 + (OFF['c'] - OFF['s'])   # arr_eng - send_eng = (arr - off_s) - (send - off_c)
        logs['s'].append('[SEAT] ev=owd path=0 n=10 min=%d p50=%d p95=%d max=%d t=%d' % (raw, raw + 100, raw + 900, raw + 2000, eng('s', t)))
    for side, name in (('c', 'client.log'), ('s', 'server.log')):
        open(os.path.join(d, name), 'w').write('\n'.join(logs[side]) + '\n')
    for name, pk in caps.items():
        pcap(os.path.join(d, 'cap-%s.pcap' % name), 101 if 'rpath0' in name else 1, pk)
    open(os.path.join(d, 'ping.txt'), 'w').write('\n'.join(pings) + '\n')
    open(os.path.join(d, 'probe-udp.txt'), 'w').write('3 %.3f\n4 lost\n' % (rtt_udp + 0.5))
    json.dump({'start': {'timestamp': {'timesecs': T0 / 1e6}}, 'end': {'sum_received': {'seconds': 30}}}, open(os.path.join(d, 'iperf.json'), 'w'))

    res = seat_map.analyse(d)
    agg, fates = seat_map.table(res)
    for dirn in ('fwd', 'rev'):
        g = agg[(dirn, 'icmp')]
        for s, v in EXP.items():
            st = seat_map.stats(g[s])
            check(st['n'] == n and abs(st['mean'] - v) < 1e-6, '%s icmp %s: %s, want %s' % (dirn, s, st, v))
        check(abs(seat_map.stats(g['transit'])['mean'] - CH['cap_out'] / 1000.0) < 1e-6, dirn + ' transit')
        check(seat_map.stats(g['d.wire[p0]'])['n'] == n and not g.get('d.wire[p1]'), dirn + ' first arrival wins (path 0)')
    r = res['rtt']['icmp']
    check(len(r) == n, 'icmp pairs %d' % len(r))
    check(all(abs(x['resid'] - 0.25) < 0.0011 and abs(x['turn'] - 0.3) < 1e-6 for x in r), 'icmp residual/turnaround %s' % r[:1])
    ru = res['rtt'].get('udp', [])
    check(len(ru) == 1 and abs(ru[0]['resid'] - 0.5) < 0.0011 and abs(ru[0]['turn'] - 0.5) < 1e-6, 'udp pair %s' % ru)
    fu = fates[('fwd', 'udp')]
    check(fu == {'complete': 1, 'ring_drop': 1, 'recovered': 1}, 'udp fates (the out-of-window packet excluded) %s' % dict(fu))
    o = res['owd'][('fwd', '0')]
    check(o['windows'] == 5 and abs(o['min']['p50'] - 20.0) < 1e-6 and abs(o['p50']['p50'] - 20.1) < 1e-6, 'owd on one clock %s' % o)
    # The no-capture reading: the transit is t_read -> the write's return.
    for name in caps:
        os.remove(os.path.join(d, 'cap-%s.pcap' % name))
    res = seat_map.analyse(d)
    agg, _ = seat_map.table(res)
    g = agg[('fwd', 'icmp')]
    check(abs(seat_map.stats(g['transit'])['mean'] - (CH['wq'] + 400 - CH['rd']) / 1000.0) < 1e-6, 'no-capture transit')
    check(abs(seat_map.stats(g['f.write'])['mean'] - 0.4) < 1e-6, 'no-capture write seat')
    lines = seat_map.report(d, res, out=open(os.devnull, 'w'))
    check(any(l.startswith('fwd\ticmp\tb.stage\t') for l in lines), 'report lines')
    print('test_seat_map: %d failures' % FAIL)
    return FAIL


if __name__ == '__main__':
    sys.exit(main())
