"""Compare ordinary cascades, temporal cascades and cached static depth.

Use a fresh Runtime per variant. Without --csv this needs a Windows Runtime
with temporal shadow statistics enabled. Replaying CSVs only uses the stdlib.
"""
import argparse
from collections import defaultdict
import csv
import io
import json
import math
from pathlib import Path
import re
from statistics import mean

LEGACY_HEADER = 'mode,track,view,pass,frame,wall_ms,main_ms,batches,primitives,atlas_bytes,atlases,scheduled,reused,hard,queries,bands,copies,source_batches,live_batches,invalid,coverage,distance,light,cell'
HEADER = LEGACY_HEADER + ',visibility_hash,pose_hash'
MODES = ('plain', 'temporal', 'combo')
SEQUENCE = MODES + MODES[::-1]


def parse_log(path, mode):
    lines = {}
    for log in (path, path.with_suffix('.lua.txt')):
        if not log.is_file():
            continue
        for line in log.read_text('utf8', errors='replace').splitlines():
            match = re.search(r'SUNCSM DATA ([a-z]+,(?:views|walk),[-.0-9,]+,\d{10},\d{10}) END', line)
            if not match:
                continue
            row = match[1].split(',')
            if len(row) != len(HEADER.split(',')) or row[0] != mode:
                continue
            key = tuple(row[:5])
            if lines.setdefault(key, match[1]) != match[1]:
                raise ValueError(f'Conflicting results for {key}')
    return HEADER+'\n'+'\n'.join(lines.values())+'\n'


def validate(text, *, allow_legacy=False):
    rows = list(csv.DictReader(io.StringIO(text)))
    fields = list(rows[0]) if rows else []
    if fields == LEGACY_HEADER.split(',') and not allow_legacy:
        raise ValueError('Legacy CSV cannot verify visibility masks or camera poses. '
                         'Use --allow-legacy-csv only for trusted, matching archived runs.')
    if fields != HEADER.split(',') and fields != LEGACY_HEADER.split(','):
        raise ValueError('Missing or mismatched benchmark header')
    mode = rows[0]['mode']
    expected = [('views', v, 1, f) for v in range(7) for f in range(50, 200)]
    expected += [('walk', -1, n, f) for n in (1, 2) for f in range(50, 1019)]
    if len(rows) != len(expected) or mode not in MODES:
        raise ValueError(f'{mode}: expected {len(expected)} timed frames, found {len(rows)}')
    for row, ident in zip(rows, expected):
        if row['mode'] != mode or (row['track'], int(row['view']), int(row['pass']), int(row['frame'])) != ident:
            raise ValueError(f'Missing or unpaired frame {ident}')
        if None in row or any(not value for value in row.values()):
            raise ValueError(f'Incomplete or extra fields at {ident}')
        for key in fields[2:]:
            row[key] = float(row[key]) if key == 'main_ms' else int(row[key])
        if row['wall_ms'] < 0 or row['primitives'] <= 0:
            raise ValueError(f'Invalid time or blank frame at {ident}')
        if mode == 'plain' and (row['scheduled'] or row['reused'] or row['copies']):
            raise ValueError('The ordinary CSM baseline unexpectedly used the temporal path')
        if mode == 'temporal' and (row['copies'] or row['bands']):
            raise ValueError('Static depth was active in the temporal-only test')
        if mode != 'plain' and row['scheduled'] + row['reused'] != 4:
            raise ValueError(f'Temporal cascade fallback at {ident}')
    if mode == 'combo' and not any(r['copies'] for r in rows if r['track'] == 'walk'):
        raise ValueError('No static depth copies in the route, check the atlas budget')
    return mode, rows


def stats(rows):
    wall = sorted(r['wall_ms'] for r in rows)
    n, total = len(wall), sum(wall)
    def sums(key):
        return sum(r[key] for r in rows)
    scheduled, reused, copies = map(sums, ('scheduled', 'reused', 'copies'))
    return dict(frames=n, total_ms=total, mean_ms=round(total/n, 4), fps=round(n*1000/total, 3),
                p95_ms=wall[math.ceil(.95*n)-1], p99_ms=wall[math.ceil(.99*n)-1], max_ms=wall[-1],
                over_33ms=sum(v>1000/30 for v in wall), over_50ms=sum(v>50 for v in wall),
                batches=round(mean(r['batches'] for r in rows)), primitives=round(sums('primitives')/n),
                atlas_peak_mib=round(max(r['atlas_bytes'] for r in rows)/1048576, 2),
                temporal_scheduled=scheduled, temporal_reused=reused,
                reuse_pct=round(100*reused/(scheduled+reused), 2) if scheduled+reused else None,
                hard_updates=sums('hard'), coverage_misses=sums('coverage'),
                caster_queries=sums('queries'), static_build_bands=sums('bands'), static_copies=copies,
                copy_frames=sum(r['copies']>0 for r in rows),
                source_batches=sums('source_batches'), live_batches=sums('live_batches'))


def metrics(rows):
    sections = {f'view{n}': [r for r in rows if r['view']==n] for n in range(7)}
    sections['street'] = [r for r in rows if r['track']=='views' and r['view']>0]
    sections['all_views'] = [r for r in rows if r['track']=='views']
    walk = sections['walk'] = [r for r in rows if r['track']=='walk']
    sections['end'] = [r for r in walk if r['frame']>=950]
    for n in (1, 2):
        sections[f'pass{n}'] = [r for r in walk if r['pass']==n]
    return {k: stats(data) for k, data in sections.items()}


def compare(inputs, *, allow_legacy=False):
    grouped = defaultdict(list)
    individual = []
    reference = None
    for name, text in inputs:
        mode, rows = validate(text, allow_legacy=allow_legacy)
        path = [(row['cell'], row.get('visibility_hash'), row.get('pose_hash')) for row in rows]
        if reference is None:
            reference = path
        elif path != reference:
            raise ValueError(f'{name}: mismatched visibility masks, scene or camera path')
        grouped[mode].extend(rows)
        individual.append(dict(name=name, mode=mode, metrics=metrics(rows)))
    if set(grouped) != set(MODES) or len({len(row) for row in grouped.values()}) != 1:
        raise ValueError('Supply an equal number of captures from each of the three modes')
    pooled = {m: metrics(grouped[m]) for m in MODES}
    for k in pooled['plain']:
        static = pooled['combo'][k]
        if k.startswith('view') and not static['static_copies']:
            raise ValueError(f'No static depth copies for {k}: verify whether this view fell back')
    deltas = {}
    for first, second in (('plain','temporal'), ('temporal','combo'), ('plain','combo')):
        delta = deltas[first+'_to_'+second] = {}
        for section, entry in pooled[first].items():
            new = pooled[second][section]
            delta[section] = dict(fps_change_pct=round(100*(entry['total_ms']/new['total_ms']-1),2),
                                  ms_saved=round((entry['total_ms']-new['total_ms'])/entry['frames'],4))
    return dict(variants=pooled, changes=deltas, runs=individual)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, nargs='+', help='use previously recorded frame CSVs')
    parser.add_argument('--allow-legacy-csv', action='store_true',
                        help='allow trusted pre-checksum CSVs, with only the cell flag to compare')
    parser.add_argument('--output', type=Path, help='optional destination for the complete JSON report')
    args = parser.parse_args()
    if args.allow_legacy_csv and not args.csv:
        parser.error('--allow-legacy-csv requires --csv')
    if args.csv:
        inputs = [(p.name, p.read_text('ascii')) for p in args.csv]
    else:
        import runtime
        inputs = []
        for mode in SEQUENCE:
            path = runtime.run('_proc/sun_shadows.lua', 1920, 1080, timeout=720,
                               extra=['-sunmode='+mode], label='sun-'+mode)
            text = parse_log(path, mode)
            validate(text)
            target = path.with_suffix('.csv')
            target.write_text(text, encoding='ascii', newline='\n')
            inputs.append((target.name, text))
    if args.allow_legacy_csv:
        print('Legacy CSV support enabled. Older captures only record the visibility flag.')
    result = compare(inputs, allow_legacy=args.allow_legacy_csv)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    for mode in MODES:
        print(mode, *(f'{k} {result["variants"][mode][k]["fps"]:.2f} fps'
                      for k in ('street', 'walk', 'end')))
    print(json.dumps(result['changes'], indent=2))
