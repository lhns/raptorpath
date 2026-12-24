#!/usr/bin/env python3
"""Seat map of the probe flows of one intake row (docs/direction.md step 2; engine side: raptorpath/src/net/seat.rs).

    seat_map.py ROW_DIR [--all] [--tsv]

ROW_DIR is one row of `tools/soak/intake_rows.sh --seat 1` (client.log, server.log with the [SEAT] lines; the
captures cap-c-cvt.pcap, cap-c-rpath0.pcap, cap-s-rpath0.pcap, cap-s-svt.pcap; ping.txt, probe-udp.txt,
probe-tcp.txt; iperf.json for the loaded window). Writes ROW_DIR/seat.tsv (per direction, probe kind and seat:
n, mean, p50, p95 ms) and ROW_DIR/seat-pkts.tsv (one line per probe packet), and prints the table.

Every stamp is put on CLOCK_REALTIME, the captures' clock: an engine stamp t (its process's now_us) maps to
t + (wall_us - eng_us) of the nearest `[SEAT] ev=clk` pair of that process. Nothing is min-subtracted.

A packet crossing from the client app towards the server app ("fwd"; "rev" the other way) passes:

    a.fwd    tunnel-ns ingress capture (cvt / svt) -> the TUN device's xmit capture (rpath0): forwarding + qdisc
    a.ring   rpath0 xmit -> t_read (the reader took it): the kernel TUN ring and the reader's wake-up
    b.chan   t_read -> enq: the reader channel
    b.stage  enq -> deq: the flow stage
    c.pack   deq -> emit: packer hold and placement, up to the symbol's send stamp
    c.hand   emit -> qh: staging and the I/O owner, up to quinn's send_datagram
    d.wire   qh -> arr: quinn's queue and pacer, the kernel, netem (delay + queue), the receive path; per path
    e.hold   arr -> dlv: the receiver's in-order hold of the probe's own symbol
    f.chan   dlv -> wr.t_q: the TUN inject channel (and a hold on a full channel)
    f.write  wr.t_q -> far rpath0 capture (the kernel's receive of the written packet, inside the write)
    g.out    far rpath0 -> far tunnel-ns egress capture (cvt / svt): forwarding to the app veth

The seats are differences of consecutive stamps of the same packet, so per packet they sum to its tunnel transit
(ingress capture -> egress capture, both kernel stamps) exactly; statistics are taken over the packets that
carry every stamp, so the means also sum. A missing stamp merges its two seats (named "x+y"). The independent
check is the probe's own RTT (ping, echo_probe.py):

    RTT_probe = transit_fwd + turnaround + transit_rev + residual

turnaround = server tunnel-ns egress of the request -> ingress of the reply (svt capture: the far veth, the app
and its socket); the residual is the client side outside the tunnel ns (its veth, socket and the probe's own
timing). Without captures the transit is t_read -> wr.t and the residual also holds the kernel seats.

Packets that do not complete are classified, not dropped: ring_drop (captured at rpath0, never read),
stage_drop (enqueued, never dequeued), lost (emitted, never delivered), recovered (delivered without an
arrival of its own symbol: repair or a retransmit on another seq), and undelivered at the end of the row.
"""
import json
import os
import re
import struct
import sys
from collections import defaultdict

KEY_BYTES = 64


def key(p):
    """net/seat.rs `key`: FNV-1a 64 over the first 64 bytes, rewritable fields (and the L4 checksum) zeroed."""
    n = min(len(p), KEY_BYTES)
    v6 = len(p) > 0 and p[0] >> 4 == 6
    if v6 and len(p) >= 40:
        proto, l4 = p[6], 40
    elif not v6 and len(p) >= 20:
        proto, l4 = p[9], (p[0] & 15) * 4
    else:
        proto, l4 = 0, None
    skip = {0, 1, 7} if v6 else {1, 8, 10, 11}
    off = {17: 6, 6: 16, 1: 2, 58: 2}.get(proto)
    if l4 is not None and off is not None:
        skip |= {l4 + off, l4 + off + 1}
    h = 0xcbf29ce484222325
    for i in range(n):
        h ^= 0 if i in skip else p[i]
        h = (h * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return '%016x' % h


# ---------------------------------------------------------------- pcap (stdlib only)
LINK_OFF = {1: 14, 101: 0, 12: 0, 228: 0, 229: 0, 113: 16, 276: 20}


def read_pcap(path):
    """[(ts_us, ip_bytes)] of a classic pcap (µs or ns)."""
    out = []
    with open(path, 'rb') as f:
        hdr = f.read(24)
        if len(hdr) < 24:
            return out
        magic = struct.unpack('<I', hdr[:4])[0]
        if magic in (0xa1b2c3d4, 0xa1b23c4d):
            e = '<'
        elif magic in (0xd4c3b2a1, 0x4d3cb2a1):
            e = '>'
            magic = struct.unpack('>I', hdr[:4])[0]
        else:
            raise ValueError('%s: not a classic pcap (magic %08x)' % (path, magic))
        ns = magic == 0xa1b23c4d
        link = struct.unpack(e + 'I', hdr[20:24])[0] & 0x0FFFFFFF
        if link not in LINK_OFF:
            raise ValueError('%s: link type %d not handled' % (path, link))
        off = LINK_OFF[link]
        while True:
            r = f.read(16)
            if len(r) < 16:
                break
            s, frac, incl, _orig = struct.unpack(e + 'IIII', r)
            d = f.read(incl)
            if len(d) < incl:
                break
            ip = d[off:]
            if link == 1 and len(d) >= 14 and d[12:14] not in (b'\x08\x00', b'\x86\xdd'):
                continue
            if len(ip) >= 20 and ip[0] >> 4 == 4:
                ip = ip[:struct.unpack('>H', ip[2:4])[0]]
            elif len(ip) >= 40 and ip[0] >> 4 == 6:
                ip = ip[:40 + struct.unpack('>H', ip[4:6])[0]]
            else:
                continue
            out.append((s * 1_000_000 + (frac // 1000 if ns else frac), ip))
    return out


def classify(ip):
    """(kind, pairing id) of a probe packet: icmp (id, seq, type), udp/tcp (first 12 payload bytes); tcpack."""
    if ip[0] >> 4 == 4:
        proto, l4 = ip[9], (ip[0] & 15) * 4
    else:
        proto, l4 = ip[6], 40
    if proto in (1, 58):
        typ = ip[l4]
        return 'icmp', ('icmp', struct.unpack('>H', ip[l4 + 4:l4 + 6])[0], struct.unpack('>H', ip[l4 + 6:l4 + 8])[0]), typ
    if proto == 17:
        return 'udp', ('udp', bytes(ip[l4 + 8:l4 + 20])), None
    if proto == 6:
        doff = (ip[l4 + 12] >> 4) * 4
        pay = ip[l4 + doff:]
        if not pay:
            return 'tcpack', None, None
        return 'tcp', ('tcp', bytes(pay[:12])), None
    return 'other', None, None


# ---------------------------------------------------------------- engine lines
EV = re.compile(r'^\[SEAT\] ev=(\w+) (.*)$')


def seat_lines(path):
    ev = defaultdict(list)
    clk = []
    if not os.path.exists(path):
        return ev, clk
    for line in open(path, errors='replace'):
        m = EV.match(line.rstrip('\n'))
        if not m:
            continue
        kv = dict(x.split('=', 1) for x in m.group(2).split() if '=' in x)
        if m.group(1) in ('clk', 'arm'):
            clk.append((int(kv['eng_us']), int(kv['wall_us']) - int(kv['eng_us'])))
        else:
            ev[m.group(1)].append(kv)
    clk.sort()
    return ev, clk


class Clock:
    """Engine µs -> CLOCK_REALTIME µs, from the nearest clk pair (the offsets drift by ppm, printed)."""

    def __init__(self, clk):
        self.clk = clk

    def __call__(self, t):
        if not self.clk:
            return None
        import bisect
        i = bisect.bisect_left(self.clk, (t, -1 << 62))
        c = [self.clk[j] for j in (i - 1, i) if 0 <= j < len(self.clk)]
        e, off = min(c, key=lambda x: abs(x[0] - t))
        return t + off

    def drift_us(self):
        return (max(o for _, o in self.clk) - min(o for _, o in self.clk)) if self.clk else float('nan')


def first(d, k, v):
    if k not in d or v < d[k]:
        d[k] = v


def engine_side(ev, conv):
    """Per key: the sender stamps (rd, enq, deq, emit, qh) and receiver stamps (arr, dlv, wq, wr), wall µs."""
    tx = defaultdict(dict)
    rx = defaultdict(dict)
    qh = {}
    for kv in ev['qh']:
        first(qh, (kv['path'], kv['pseq']), conv(int(kv['t'])))
    for kv in ev['enq']:
        k = kv['key']
        first(tx[k], 'rd', conv(int(kv['t_read'])))
        first(tx[k], 'enq', conv(int(kv['t'])))
    for kv in ev['deq']:
        k = kv['key']
        first(tx[k], 'rd', conv(int(kv['t_read'])))
        first(tx[k], 'deq', conv(int(kv['t'])))
    for kv in ev['emit']:
        k = kv['key']
        t = conv(int(kv['t']))
        if 'emit' not in tx[k] or t < tx[k]['emit']:
            tx[k]['emit'] = t
            tx[k]['path_tx'] = kv['path']
            tx[k]['seq'] = kv['seq']
            if (kv['path'], kv['pseq']) in qh:
                tx[k]['qh'] = qh[(kv['path'], kv['pseq'])]
    for kv in ev['arr']:
        k = kv['key']
        t = conv(int(kv['t']))
        if 'arr' not in rx[k] or t < rx[k]['arr']:
            rx[k]['arr'] = t
            rx[k]['path'] = kv['path']
    for kv in ev['dlv']:
        first(rx[kv['key']], 'dlv', conv(int(kv['t'])))
    for kv in ev['wr']:
        k = kv['key']
        first(rx[k], 'wq', conv(int(kv['t_q'])))
        first(rx[k], 'wr', conv(int(kv['t'])))
    return tx, rx


# ---------------------------------------------------------------- the chain
CHAIN = [('cap_in', 'a.fwd'), ('cap_tun', 'a.ring'), ('rd', 'b.chan'), ('enq', 'b.stage'), ('deq', 'c.pack'),
         ('emit', 'c.hand'), ('qh', 'd.wire'), ('arr', 'e.hold'), ('dlv', 'f.chan'), ('wq', 'f.write'),
         ('cap_far_tun', 'g.out'), ('cap_out', None)]
SEATS = [s for _, s in CHAIN if s]


def seats_of(st):
    """Seats of one packet from its stamps: consecutive present stamps; a gap merges the seats it spans."""
    pts = [(name, st[name]) for name, _ in CHAIN if st.get(name) is not None]
    seat_after = dict(CHAIN)
    names = [n for n, _ in CHAIN]
    out = {}
    for (n0, t0), (n1, t1) in zip(pts, pts[1:]):
        span = [seat_after[n] for n in names[names.index(n0):names.index(n1)]]
        out['+'.join(span)] = (t1 - t0) / 1000.0
    return out, (pts[-1][1] - pts[0][1]) / 1000.0 if len(pts) > 1 else None, pts[0][0] if pts else None, pts[-1][0] if pts else None


def expected(has_caps):
    """The stamps a complete packet carries: every one with captures; without, t_read .. the write's return."""
    names = [n for n, _ in CHAIN]
    return names if has_caps else names[names.index('rd'):names.index('cap_far_tun') + 1]


def fate(st, has_caps):
    if all(st.get(n) is not None for n in expected(has_caps)):
        return 'complete'
    if st.get('dlv') is not None and st.get('arr') is None:
        return 'recovered'
    if has_caps and st.get('cap_tun') is not None and st.get('rd') is None:
        return 'ring_drop'
    if st.get('enq') is not None and st.get('deq') is None:
        return 'stage_drop'
    if st.get('emit') is not None and st.get('dlv') is None:
        return 'lost'
    return 'partial'   # a stamp is missing on an otherwise delivered packet (its seats merge; see seat-pkts.tsv)


def stats(v):
    v = sorted(v)
    if not v:
        return dict(n=0, mean=float('nan'), p50=float('nan'), p95=float('nan'))
    q = lambda p: v[min(len(v) - 1, int(p * len(v)))]
    return dict(n=len(v), mean=sum(v) / len(v), p50=q(0.5), p95=q(0.95))


def probe_rtts(d):
    """{pair id: rtt ms} from ping.txt (icmp_seq) and probe-{udp,tcp}.txt (seq); the pairing id is filled later."""
    ping = {}
    p = os.path.join(d, 'ping.txt')
    if os.path.exists(p):
        for m in re.finditer(r'icmp_seq=(\d+) .*?time=([\d.]+) ms', open(p, errors='replace').read()):
            ping[int(m.group(1))] = float(m.group(2))
    echo = {}
    for kind in ('udp', 'tcp'):
        p = os.path.join(d, 'probe-%s.txt' % kind)
        if os.path.exists(p):
            for line in open(p):
                a = line.split()
                if len(a) == 2 and a[1] != 'lost':
                    echo[(kind, int(a[0]))] = float(a[1])
    return ping, echo


def loaded_window(d):
    try:
        j = json.load(open(os.path.join(d, 'iperf.json')))
        t0 = j['start']['timestamp']['timesecs']
        t1 = t0 + j['end']['sum_received']['seconds']
        return (t0 + 8) * 1e6, (t1 - 2) * 1e6   # cell.py's window: drop the ramp and the tail
    except (OSError, KeyError, ValueError):
        return None


def analyse(d, loaded_only=True):
    evc, clkc = seat_lines(os.path.join(d, 'client.log'))
    evs, clks = seat_lines(os.path.join(d, 'server.log'))
    cc, cs = Clock(clkc), Clock(clks)
    txc, rxc = engine_side(evc, cc)
    txs, rxs = engine_side(evs, cs)
    caps = {}
    for name in ('c-cvt', 'c-rpath0', 's-rpath0', 's-svt'):
        p = os.path.join(d, 'cap-%s.pcap' % name)
        caps[name] = read_pcap(p) if os.path.exists(p) else []
    has_caps = all(caps.values())
    seen = {name: {} for name in caps}
    info = {}
    for name, pk in caps.items():
        for ts, ip in pk:
            k = key(ip)
            first(seen[name], k, ts)
            info.setdefault(k, ip)
    for ev in (evc, evs):
        for e in ('enq', 'deq', 'dlv'):
            for kv in ev[e]:
                if 'hdr' in kv:
                    info.setdefault(kv['key'], bytes.fromhex(kv['hdr']))
    pkts = []
    keys = set(txc) | set(txs) | set(k for s in seen.values() for k in s)
    for k in keys:
        sc, ss = seen['c-cvt'], seen['s-svt']
        if k in txc or k in rxs:
            fwd = True
        elif k in txs or k in rxc:
            fwd = False
        elif k in sc and k in seen['c-rpath0']:
            fwd = sc[k] <= seen['c-rpath0'][k]
        elif k in ss and k in seen['s-rpath0']:
            fwd = ss[k] > seen['s-rpath0'][k]
        else:
            fwd = k in sc
        if fwd:
            dirn, tx, rx, cin, ctun, cftun, cout = 'fwd', txc.get(k, {}), rxs.get(k, {}), 'c-cvt', 'c-rpath0', 's-rpath0', 's-svt'
        else:
            dirn, tx, rx, cin, ctun, cftun, cout = 'rev', txs.get(k, {}), rxc.get(k, {}), 's-svt', 's-rpath0', 'c-rpath0', 'c-cvt'
        st = dict(tx)
        st.update(rx)
        if has_caps:
            st['cap_in'], st['cap_tun'] = seen[cin].get(k), seen[ctun].get(k)
            st['cap_far_tun'], st['cap_out'] = seen[cftun].get(k), seen[cout].get(k)
        else:
            st['cap_far_tun'] = st.get('wr')   # no captures: the transit ends when the write returns
        ip = info.get(k)
        kind, pid, typ = classify(ip) if ip else ('?', None, None)
        pkts.append(dict(key=k, dir=dirn, kind=kind, pid=pid, typ=typ, st=st))
    win = loaded_window(d) if loaded_only else None
    rows = []
    for p in pkts:
        st = p['st']
        t_ref = next((st[n] for n, _ in CHAIN if st.get(n) is not None), None)
        if win and (t_ref is None or not win[0] <= t_ref <= win[1]):
            continue
        s, tr, a, b = seats_of(st)
        p.update(seats=s, transit=tr, fate=fate(st, has_caps), t_ref=t_ref, path=st.get('path'), path_tx=st.get('path_tx'), st=st)
        rows.append(p)
    return dict(rows=rows, has_caps=has_caps, drift=(cc.drift_us(), cs.drift_us()), owd=owd_windows(evs, evc, cs, cc, win),
                rtt=pair_rtts(d, rows, has_caps))


def owd_windows(ev_rx_s, ev_rx_c, conv_s, conv_c, win):
    """Per direction and path, the windows' one-way delay (ms) on one clock: raw gap + (off_rx - off_tx)."""
    out = {}
    for dirn, ev, conv_rx, conv_tx in (('fwd', ev_rx_s, conv_s, conv_c), ('rev', ev_rx_c, conv_c, conv_s)):
        if not conv_rx.clk or not conv_tx.clk:
            continue
        rows = defaultdict(list)
        for kv in ev['owd']:
            if win and not win[0] <= conv_rx(int(kv['t'])) <= win[1]:
                continue
            rows[kv['path']].append({k: int(kv[k]) for k in ('n', 'min', 'p50', 'p95', 'max')})
        t_mid = conv_rx.clk[len(conv_rx.clk) // 2][0]
        corr = (conv_rx(t_mid) - t_mid) - (conv_tx(t_mid) - t_mid)
        for path, w in rows.items():
            out[(dirn, path)] = dict(windows=len(w), corr_us=corr,
                                     min=stats([(x['min'] + corr) / 1000 for x in w]),
                                     p50=stats([(x['p50'] + corr) / 1000 for x in w]),
                                     p95=stats([(x['p95'] + corr) / 1000 for x in w]))
    return out


def pair_rtts(d, rows, has_caps):
    """Per request/reply pair: transit_fwd + turnaround + transit_rev against the probe's own RTT."""
    ping, echo = probe_rtts(d)
    by = defaultdict(dict)
    for r in rows:
        if r['pid'] is None or r['fate'] != 'complete':
            continue   # e.g. the rig's tunnel-up pings to the far TUN address, which never reach the far app veth
        pid = r['pid']
        if pid[0] == 'icmp':
            role = 'req' if r['typ'] in (8, 128) else 'rep'
        else:
            role = 'req' if r['dir'] == 'fwd' else 'rep'
        by[pid][role] = r
    out = defaultdict(list)
    for pid, pr in by.items():
        q, a = pr.get('req'), pr.get('rep')
        if not q or not a or q['dir'] != 'fwd' or a['dir'] != 'rev':
            continue
        if pid[0] == 'icmp':
            rtt = ping.get(pid[2])
        else:
            rtt = echo.get((pid[0], struct.unpack('!I', pid[1][:4])[0])) if len(pid[1]) >= 4 else None
        if rtt is None:
            continue
        if has_caps and q['st'].get('cap_out') is not None and a['st'].get('cap_in') is not None:
            turn = (a['st']['cap_in'] - q['st']['cap_out']) / 1000.0
        else:
            turn = 0.0   # without captures the turnaround is inside the residual
        out[pid[0]].append(dict(rtt=rtt, fwd=q['transit'], turn=turn, rev=a['transit'], resid=rtt - (q['transit'] + turn + a['transit'])))
    return out


def table(res):
    agg = defaultdict(lambda: defaultdict(list))
    fates = defaultdict(lambda: defaultdict(int))
    for r in res['rows']:
        if r['kind'] not in ('icmp', 'udp', 'tcp'):
            continue
        fates[(r['dir'], r['kind'])][r['fate']] += 1
        g = agg[(r['dir'], r['kind'])]
        if r['fate'] != 'complete':
            continue
        for s, v in r['seats'].items():
            g[s].append(v)
            if s == 'd.wire':
                g['d.wire[p%s]' % r['path']].append(v)
        g['transit'].append(r['transit'])
    return agg, fates


def order(names):
    def rank(s):
        base = s.split('+')[0].split('[')[0]
        return (SEATS.index(base) if base in SEATS else len(SEATS), s)
    return sorted(names, key=rank)


def report(d, res, out=sys.stdout):
    agg, fates = table(res)
    lines = ['dir\tkind\tseat\tn\tmean_ms\tp50_ms\tp95_ms']
    w = out.write
    w('seat map of %s  (captures: %s; clk offset drift client/server us: %.0f/%.0f)\n' % (
        d, 'yes' if res['has_caps'] else 'no', res['drift'][0], res['drift'][1]))
    for (dirn, kind) in sorted(agg):
        g = agg[(dirn, kind)]
        w('\n%s %s  fates: %s\n' % (dirn, kind, ' '.join('%s=%d' % kv for kv in sorted(fates[(dirn, kind)].items()))))
        w('  %-22s %6s %8s %8s %8s\n' % ('seat', 'n', 'mean', 'p50', 'p95'))
        seat_sum = 0.0
        for s in order([x for x in g if x != 'transit']) + ['transit']:
            st = stats(g[s])
            if not s.startswith('d.wire[') and s != 'transit':
                seat_sum += st['mean'] * st['n']
            w('  %-22s %6d %8.3f %8.3f %8.3f\n' % (s, st['n'], st['mean'], st['p50'], st['p95']))
            lines.append('%s\t%s\t%s\t%d\t%.4f\t%.4f\t%.4f' % (dirn, kind, s, st['n'], st['mean'], st['p50'], st['p95']))
        tr = stats(g['transit'])
        if tr['n']:
            w('  sum of seat means %.3f ms vs mean transit %.3f ms (residual %.2g ms)\n' % (
                seat_sum / tr['n'], tr['mean'], tr['mean'] - seat_sum / tr['n']))
    for kind, v in sorted(res['rtt'].items()):
        r = {k: stats([x[k] for x in v]) for k in ('rtt', 'fwd', 'turn', 'rev', 'resid')}
        w('\nRTT check %s (n=%d pairs): probe rtt %.3f = fwd %.3f + turnaround %.3f + rev %.3f + residual %.3f ms (mean);'
          ' residual p50 %.3f p95 %.3f\n' % (kind, r['rtt']['n'], r['rtt']['mean'], r['fwd']['mean'], r['turn']['mean'],
                                             r['rev']['mean'], r['resid']['mean'], r['resid']['p50'], r['resid']['p95']))
        for k in ('rtt', 'fwd', 'turn', 'rev', 'resid'):
            lines.append('rtt\t%s\t%s\t%d\t%.4f\t%.4f\t%.4f' % (kind, k, r[k]['n'], r[k]['mean'], r[k]['p50'], r[k]['p95']))
    for (dirn, path), o in sorted(res['owd'].items()):
        w('\nowd %s path %s: %d windows (offset correction %.0f us); window min %.3f / p50 %.3f / p95 %.3f ms (median over windows)\n' % (
            dirn, path, o['windows'], o['corr_us'], o['min']['p50'], o['p50']['p50'], o['p95']['p50']))
        lines.append('owd\t%s\tp%s\t%d\t%.4f\t%.4f\t%.4f' % (dirn, path, o['windows'], o['min']['p50'], o['p50']['p50'], o['p95']['p50']))
    for (dirn, kind), f in sorted(fates.items()):
        for k, n in sorted(f.items()):
            lines.append('fate\t%s/%s\t%s\t%d\t\t\t' % (dirn, kind, k, n))
    return lines


def write_pkts(d, res):
    with open(os.path.join(d, 'seat-pkts.tsv'), 'w') as f:
        f.write('key\tdir\tkind\tfate\tpath\tt_wall_us\ttransit_ms\t' + '\t'.join(SEATS) + '\n')
        for r in sorted(res['rows'], key=lambda r: r['t_ref'] or 0):
            f.write('%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' % (
                r['key'], r['dir'], r['kind'], r['fate'], r['path'], r['t_ref'],
                '%.4f' % r['transit'] if r['transit'] is not None else 'na',
                '\t'.join('%.4f' % r['seats'][s] if s in r['seats'] else 'na' for s in SEATS)))


def summary(d, kind='icmp'):
    """Flat fields for the per-cell extractors (cell2.py): S_<dir>_<seat>_{mean,p95}, rtt check, fates."""
    res = analyse(d)
    agg, fates = table(res)
    o = {}
    for dirn in ('fwd', 'rev'):
        g = agg.get((dirn, kind), {})
        for s in SEATS + ['transit']:
            st = stats(g.get(s, []))
            o['S_%s_%s_mean' % (dirn, s)] = st['mean']
            o['S_%s_%s_p95' % (dirn, s)] = st['p95']
        for p in ('0', '1'):
            o['S_%s_d.wire[p%s]_mean' % (dirn, p)] = stats(g.get('d.wire[p%s]' % p, []))['mean']
        f = fates.get((dirn, kind), {})
        o['S_%s_complete' % dirn] = f.get('complete', 0)
        o['S_%s_incomplete' % dirn] = sum(n for k, n in f.items() if k != 'complete')
    v = res['rtt'].get(kind, [])
    o['S_rtt_n'] = len(v)
    o['S_rtt_mean'] = stats([x['rtt'] for x in v])['mean']
    o['S_resid_mean'] = stats([x['resid'] for x in v])['mean']
    o['S_resid_p95'] = stats([x['resid'] for x in v])['p95']
    o['S_turn_mean'] = stats([x['turn'] for x in v])['mean']
    return o


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    d = argv[1]
    res = analyse(d, loaded_only='--all' not in argv)
    lines = report(d, res)
    with open(os.path.join(d, 'seat.tsv'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    write_pkts(d, res)
    if '--tsv' in argv:
        print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
