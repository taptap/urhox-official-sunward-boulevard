"""Re-run Sunward's full-quality paired benchmark, or summarize an existing CSV."""
import argparse
import collections
import csv
import io
import json
import math
from pathlib import Path
import re

FIELDS = 'order,track,view,variant,round,frame,wall_ms,main_ms,batches,primitives,mirror,cell'


def from_log(path):
    rows = {}
    for log in (path, path.with_suffix('.lua.txt')):
        if not log.exists():
            continue
        for row in re.findall(r'EFFIC FRAME (\d+,(?:views|walk),-?\d+,[AB],\d+,\d+,\d+,[0-9.-]+,\d+,\d+,\d+,\d+)', log.read_text('utf8', errors='replace')):
            fields = row.split(',')
            key = int(fields[0]), int(fields[5])
            if rows.setdefault(key, row) != row:
                raise ValueError(f'Conflicting frame {key}')
    return FIELDS + '\n' + ''.join(rows[k] + '\n' for k in sorted(rows))


def stats(rows):
    times = sorted(int(r['wall_ms']) for r in rows)
    total, n = sum(times), len(times)
    return dict(frames=n, total_ms=total, mean_ms=round(total/n, 3), fps=round(n*1000/total, 2),
                p95_ms=times[math.ceil(.95*n)-1], p99_ms=times[math.ceil(.99*n)-1],
                over_33ms=sum(t > 1000/30 for t in times), over_50ms=sum(t > 50 for t in times),
                max_ms=times[-1], mean_primitives=round(sum(int(r['primitives']) for r in rows)/n),
                mean_batches=round(sum(int(r['batches']) for r in rows)/n),
                mirror_frames=sum(int(r['mirror']) for r in rows),
                active_frames=sum(int(r['cell']) for r in rows))


def summarize(csv_text):
    groups = collections.defaultdict(list)
    for row in csv.DictReader(io.StringIO(csv_text)):
        groups[row['variant'], int(row['view']), int(row['round'])].append(row)
    # The order is reversed in round two. Pair by view, round and pose.
    if len(groups) != 32:
        raise ValueError('Missing or unexpected A/B blocks')
    for v in range(-1, 7):
        for r in (1, 2):
            a, b = (groups[k, v, r] for k in 'AB')
            expected = list(range(50, 1019 if v == -1 else 200))
            for rows in (a, b):
                if [int(x['frame']) for x in rows] != expected:
                    raise ValueError(f'Incomplete run for {v}, round {r}')
            if any(x['mirror'] != y['mirror'] or x['cell'] != '0' for x, y in zip(a, b)):
                raise ValueError('Unpaired reflection updates or baseline visibility enabled')
            if not any(int(y['cell']) for y in b) and v != 0:
                raise ValueError(f'No visibility data in view {v}')

    def pair(views, rounds=(1, 2), mirror=None):
        out = {}
        for k in 'AB':
            data = [item for v in views for r in rounds for item in groups[k, v, r]
                    if mirror is None or int(item['mirror']) == mirror]
            # Historical CSVs can include the old planar pass. New captures have no such samples.
            if not data:
                return None
            out[k] = stats(data)
        out['fps_gain_pct'] = round(100*(out['A']['total_ms']/out['B']['total_ms']-1), 2)
        return out

    return dict(street=pair(range(1, 7)), views=[pair([v]) for v in range(7)],
                walk=pair([-1]), walk_rounds=[pair([-1], [i]) for i in (1, 2)],
                reflected=pair([-1], mirror=1), ordinary=pair([-1], mirror=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, help='read exported frame timings without starting the engine')
    args = parser.parse_args()
    if args.csv:
        raw = args.csv.read_text('ascii')
    else:
        import runtime
        log = runtime.run('_proc/visibility.lua', 1920, 1080, timeout=720, label='visibility')
        raw = from_log(log)
    report = summarize(raw)
    if not args.csv:
        log.with_suffix('.csv').write_text(raw, encoding='ascii', newline='\n')
        log.with_suffix('.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(json.dumps(report, indent=2))
