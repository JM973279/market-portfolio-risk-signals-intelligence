"""Independent arithmetic checks against stored source rows (no provider calls).

Reference formulas deliberately do not call the production metric helpers.
Portfolio analysis is sampled; model inference and source-provider truth are out of scope.
"""
from __future__ import annotations
import argparse
import bisect
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
REPORT = 'reports/calculation_validation.json'

class CalculationMismatch(ValueError):
    pass

def read_csv(path):
    with path.open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))

def equal(errors, label, expected, actual):
    if isinstance(expected, (int, float)) and (not isinstance(expected, bool)):
        ok = isinstance(actual, (int, float)) and (not isinstance(actual, bool)) and math.isfinite(expected) and math.isfinite(actual) and math.isclose(expected, actual, rel_tol=1e-10, abs_tol=1e-10)
    else:
        ok = expected == actual
    if not ok:
        errors.append({'label': label, 'expected': expected, 'actual': actual})

def check_scenarios_and_preopen(root):
    R = Path(root)
    load = lambda p: json.loads((R / p).read_text())
    errors, counts = ([], {})

    def eq(label, expected, actual):
        equal(errors, label, expected, actual)
    frozen = load('frontend/public/data/global-markets.json')
    op = load('frontend/public/data/operational-markets.json')
    for market in ['korea', 'us']:
        export = load(f'frontend/public/data/{market}-scenarios.json')
        curated = load(f'market_engine/scenarios/{market}_episodes.json')
        eq(market + ':episode_ids', [e['id'] for e in curated['episodes']], [e['id'] for e in export['episodes']])
        eq(market + ':not_forecast', False, export['is_forecast'])
        for actual, original in zip(export['episodes'], curated['episodes']):
            for key, value in original.items():
                eq(market + ':' + original['id'] + ':' + key, value, actual.get(key))
        prices = {p['date']: p['price'] for p in frozen[market] if p.get('price') is not None}
        days = sorted(prices)
        models = {p['date']: p for p in frozen[market]}
        for p in op['markets'][market]['history']:
            old = models.get(p['date'])
            if old is None or all((old.get(k) is None for k in ['risk', 'msi', 'threshold'])):
                models[p['date']] = p
        sessions = sorted(set(models) | set(prices))
        npriced = 0
        for e in export['episodes']:
            label = market + ':' + e['id']
            on = e['onset']
            m = e['metrics']
            if on not in prices or days.index(on) == 0:
                eq(label + ':missing', None, m)
            else:
                npriced += 1
                i = days.index(on)
                ref = prices[days[i - 1]]
                win = days[i:i + 60]
                vals = [prices[x] for x in win]
                lowest = min(vals)
                trough = win[vals.index(lowest)]
                ti = days.index(trough)
                recovery = next((x for x in days[ti + 1:] if prices[x] >= ref), None)
                expected = {'reference_date': days[i - 1], 'onset_return': round(prices[on] / ref - 1, 6), 'max_drawdown': round(lowest / ref - 1, 6), 'trough_date': trough, 'sessions_to_trough': ti - i + 1, 'recovery_date': recovery, 'sessions_to_recover': None if recovery is None else days.index(recovery) - ti, 'window_sessions': len(win), 'window_end_date': win[-1], 'window_complete': len(win) == 60, 'trough_at_window_end': trough == win[-1] and len(win) == 60, 'price_last_date': days[-1]}
                eq(label + ':price_metrics', expected, m)
            if on in sessions:
                ix = sessions.index(on)
                prior = sessions[max(0, ix - 10):ix]
                rp = [models.get(x, {}).get('risk') for x in prior]
                risk = models.get(prior[-1], {}).get('risk') if prior else None
                expected_verdict = 'no_data' if risk is None else 'warned' if risk >= 0.5 else 'borderline' if risk >= 0.4 else 'missed'
                eq(label + ':verdict', expected_verdict, e['model']['verdict'])
                eq(label + ':prior_date', prior[-1] if prior else None, e['model']['prior_date'])
                eq(label + ':observed_sessions', sum((x is not None for x in rp)), e['model']['prior_observed_sessions'])
                eq(label + ':prior_risk', risk, e['model']['prior_risk'])
                eq(label + ':warning_count', sum((x is not None and x >= 0.5 for x in rp)), e['model']['prior_warning_sessions'])
        eq(market + ':summary_categories', sorted({e['category'] for e in curated['episodes']}), sorted((s['category'] for s in export['summary'])))
        for s in export['summary']:
            group = [e for e in export['episodes'] if e['category'] == s['category']]
            draw = [e['metrics']['max_drawdown'] for e in group if e['metrics']]
            judged = [e for e in group if e['model']['verdict'] != 'no_data']
            expected = {'category': s['category'], 'episodes': len(group), 'with_prices': len(draw), 'median_max_drawdown': round(statistics.median(draw), 6) if draw else None, 'worst_max_drawdown': round(min(draw), 6) if draw else None, 'warned': sum((e['model']['verdict'] == 'warned' for e in judged)), 'judged': len(judged)}
            eq(market + ':summary:' + s['category'], expected, s)
        eq(market + ':asOf', max(prices), export['asOf'])
        counts[market] = {'episodes': len(export['episodes']), 'priced_episodes': npriced, 'summary_groups': len(export['summary']), 'price_as_of': max(prices)}
    pre = load('frontend/public/data/korea-preopen.json')
    rows = read_csv(R / 'data/input/overnight_us.csv')
    usd = [r['date'] for r in rows]
    meta = load('data/input/overnight_provenance.json')
    eq('overnight:source_hash', meta['sha256'], hashlib.sha256((R / 'data/input/overnight_us.csv').read_bytes()).hexdigest())
    eligible = [d for d in [r['date'] for r in read_csv(R / 'data/calendar/xkrx_sessions.csv')] if bisect.bisect_left(usd, d) >= 2 and (date.fromisoformat(d) - date.fromisoformat(usd[bisect.bisect_left(usd, d) - 1])).days <= 5 and (usd[-1] >= d or meta['next_us_session'] >= d)]
    eq('preopen:history_dates', list(reversed(eligible[-20:])), [p['krxDate'] for p in pre['history']])
    eq('preopen:latest', pre['history'][0], pre['latest'])
    eq('preopen:tickers', meta['tickers'], pre['tickers'])
    for p in pre['history']:
        ix = usd.index(p['usDate'])
        eq('preopen:' + p['krxDate'] + ':date', usd[bisect.bisect_left(usd, p['krxDate']) - 1], p['usDate'])
        eq('preopen:' + p['krxDate'] + ':tickers', sorted(meta['tickers']), sorted(p['returns']))
        for ticker in meta['tickers']:
            a, b = (rows[ix - 1][ticker], rows[ix][ticker])
            value = round(float(b) / float(a) - 1, 6) if a and b else None
            eq('preopen:' + p['krxDate'] + ':' + ticker, value, p['returns'][ticker])
    score = read_csv(R / 'data/input/korea_scores.csv')
    close = {x['date']: float(x['kospi200_close']) for x in score if x['kospi200_close']}
    kr = [x['date'] for x in read_csv(R / 'data/calendar/xkrx_sessions.csv')]
    rets = {d: close[d] / close[p] - 1 for p, d in zip(kr, kr[1:]) if d in close and p in close}
    buckets = [[] for _ in range(5)]
    alls = []
    valid = []
    for d in kr:
        ix = bisect.bisect_left(usd, d) - 1
        if d > '2025-12-31' or d not in rets or ix < 1 or ((date.fromisoformat(d) - date.fromisoformat(usd[ix])).days > 5) or (not (usd[-1] >= d or meta['next_us_session'] >= d)):
            continue
        if not rows[ix]['EWY'] or not rows[ix - 1]['EWY']:
            continue
        ewy = float(rows[ix]['EWY']) / float(rows[ix - 1]['EWY']) - 1
        b = 0 if ewy <= -0.03 else 1 if ewy <= -0.01 else 2 if ewy <= 0.01 else 3 if ewy <= 0.03 else 4
        buckets[b].append(rets[d])
        alls.append(rets[d])
        valid.append(d)

    def stats(xs):
        return {'sessions': len(xs), 'drop_share': round(sum((x <= -0.02 for x in xs)) / len(xs), 6) if xs else None, 'median_return': round(statistics.median(xs), 6) if xs else None}
    eq('preopen:all', stats(alls), pre['context']['all'])
    eq('preopen:period', {'first': valid[0], 'last': valid[-1]}, pre['context']['period'])
    eq('preopen:bucket_count', 5, len(pre['context']['buckets']))
    eq('preopen:drop_threshold', -0.02, pre['context']['drop_threshold'])
    for i, b in enumerate(pre['context']['buckets']):
        eq('preopen:bucket:' + b['key'], stats(buckets[i]), {k: b[k] for k in ['sessions', 'drop_share', 'median_return']})
    counts['preopen'] = {'return_points': len(pre['history']), 'context_sessions': len(alls), 'buckets': 5, 'latest': pre['latest']}
    return {'checked': counts, 'mismatches': errors}

def check_portfolios(root):
    from qsignals.portfolio_data import load_dataset
    from qsignals.portfolio import analyze, describe
    root = Path(root)
    mismatches = []
    results = []
    for market, folder in [('us', 'data/portfolio'), ('korea', 'data/portfolio-kr')]:
        p = root / folder
        m = json.loads((p / 'current.json').read_text())
        with (p / m['files']['prices.csv']['path']).open() as f:
            raw = list(csv.DictReader(f))
            factor_path = p / m['files']['factors.csv']['path']
            factors = {r.pop('Date'): {k: float(v) if v else None for k, v in r.items()} for r in read_csv(factor_path)}
        prices = {r.pop('Date'): {k: float(v) if v else None for k, v in r.items()} for r in raw}
        raw_meta = json.loads((p / m['files']['snapshot_meta.json']['path']).read_text())
        dataset = load_dataset(p)
        examples = [describe(dataset)['example']]
        universe = dataset.universe
        groups = {}
        for t, v in universe.items():
            groups.setdefault(v['asset_class'], t)
        if len(groups) > 1:
            examples.append([{'ticker': t, 'weight': 100 / len(groups)} for t in groups.values()])
        for hs in examples:
            api = analyze(dataset, {'holdings': hs, 'initial_value_usd': 100000})
            w = {h['ticker']: h['weight'] / 100 for h in hs}
            start, end = (api['effective_period']['start'], api['effective_period']['end'])
            request_start = max(min(prices), (date.fromisoformat(max(prices)) - timedelta(days=365)).isoformat())
            expected_days = [d for d in prices if request_start <= d <= max(prices)]
            equal(mismatches, market + ':performance_start', expected_days[0], start)
            equal(mismatches, market + ':performance_end', max(prices), end)
            days = [d for d in prices if start <= d <= end]
            vals = [sum((w[t] * prices[d][t] / prices[start][t] for t in w)) for d in days]
            ret = vals[-1] - 1
            peak = vals[0]
            dd = 0
            for v in vals:
                peak = max(peak, v)
                dd = min(dd, v / peak - 1)
            riskdays = [d for d in prices if raw_meta['window_start'] <= d <= raw_meta['window_end']]
            equal(mismatches, market + ':risk_window', {'start': riskdays[0], 'end': riskdays[-1], 'observations': len(riskdays)}, api['risk']['window'])
            prior = max((d for d in prices if d < riskdays[0]))
            sour = [prior] + riskdays
            ars = {t: [prices[d][t] / prices[b][t] - 1 for b, d in zip(sour, sour[1:])] for t in w}
            rs = [sum((w[t] * ars[t][i] for t in w)) for i in range(len(riskdays))]
            vol = statistics.stdev(rs) * math.sqrt(252)

            def cov(x, y):
                mx, my = (statistics.mean(x), statistics.mean(y))
                return sum(((a - mx) * (b - my) for a, b in zip(x, y))) / (len(x) - 1)
            for asset in api['by_asset']:
                ticker = asset['ticker']
                expected_contribution = w[ticker] * (prices[end][ticker] / prices[start][ticker] - 1)
                equal(mismatches, market + ':' + ticker + ':contribution', expected_contribution, asset['contribution'])
            tickers = api['risk']['correlation']['tickers']
            for i, a in enumerate(tickers):
                for j, b in enumerate(tickers):
                    denominator = math.sqrt(statistics.variance(ars[a]) * statistics.variance(ars[b]))
                    expected_correlation = cov(ars[a], ars[b]) / denominator if denominator else None
                    equal(mismatches, market + ':' + a + ':' + b + ':correlation', expected_correlation, api['risk']['correlation']['matrix'][i][j])
            variance = statistics.variance(rs)
            shares = {t: w[t] * cov(ars[t], rs) / variance for t in w}
            errors = {'total_return': abs(ret - api['summary']['return']), 'max_drawdown': abs(dd - api['summary']['max_drawdown']), 'annualized_volatility': abs(vol - api['risk']['volatility']), 'pnl': abs(100000 * ret - api['summary']['pnl_usd']), 'contribution_sum': abs(sum((a['contribution'] for a in api['by_asset'])) - ret), 'risk_share_sum': abs(sum(shares.values()) - 1), 'risk_shares': max((abs(v['share'] - shares[v['ticker']]) for v in api['risk']['risk_contribution']))}
            stresserr = max([abs(sum((a['pnl_usd'] for a in s['by_asset'])) - s['pnl_usd']) for s in api['risk']['stress']] or [0])
            errors['stress_pnl_sum'] = stresserr
            anchor = 'SPY' if market == 'us' else '069500'
            cols = {'rate': 'DGS10', 'volatility': 'VIX'} if market == 'us' else {'rate': 'KTB10Y', 'volatility': 'VKOSPI'}
            betas = {}
            for factor in ['market', 'rate', 'volatility']:
                x = []
                y = []
                for i, (a, b) in enumerate(zip(sour, sour[1:])):
                    if factor == 'market':
                        change = prices[b][anchor] / prices[a][anchor] - 1
                    else:
                        before = factors.get(a, {}).get(cols[factor])
                        after = factors.get(b, {}).get(cols[factor])
                        if before is None or after is None:
                            continue
                        change = (after - before) * (100 if factor == 'rate' else 1)
                    x.append(change)
                    y.append(rs[i])
                beta = cov(x, y) / statistics.variance(x)
                betas[factor] = beta
                errors['factor_beta_' + factor] = abs(beta - api['risk']['factor_exposure'][factor]['beta'])
            errors['stress_prediction'] = max([abs(100000 * betas[s['factor']] * s['shock'] - s['pnl_usd']) for s in api['risk']['stress']] or [0])
            for metric, delta in errors.items():
                if not math.isfinite(delta) or delta > (1e-06 if metric in ('pnl', 'stress_prediction', 'stress_pnl_sum') else 1e-10):
                    mismatches.append({'label': market + ':' + metric, 'difference': delta})
            results.append({'market': market, 'holdings': hs, 'price_period': [start, end], 'risk_window': api['risk']['window'], 'price_as_of': m['price_as_of'], 'risk_as_of': m['collection']['risk_as_of'], 'return': ret, 'max_drawdown': dd, 'volatility': vol, 'errors': errors})
    return {'checked': results, 'mismatches': mismatches}

def check_scores_and_events(root):
    R = Path(root)
    rows = lambda p: read_csv(R / p)
    errors, stats = ([], {})

    def same(a, b, label, tol=5.1e-07):
        if a is None or a == '':
            if b not in ('', None):
                errors.append(label)
        elif b in ('', None) or not math.isfinite(float(a)) or (not math.isfinite(float(b))) or (abs(float(a) - float(b)) > tol):
            errors.append(label)
    for market in ['korea', 'us']:
        path = f'data/input/{market}_scores.csv'
        rs = rows(path)
        dates = [r['date'] for r in rs]
        if dates != sorted(set(dates)):
            errors.append(market + ' duplicate/out of order dates')
        by = {r['date']: r for r in rs}
        for r in rs:
            if r['risk_v1'] and (not (math.isfinite(float(r['risk_v1'])) and 0 <= float(r['risk_v1']) <= 1)):
                errors.append(market + ' invalid risk ' + r['date'])
        op = json.loads((R / f'data/input/operational/{market}.json').read_text())['block']
        for p in op['history']:
            if by.get(p['date'], {}).get('record_type') == 'OOS_WALK_FORWARD':
                continue
            for source, target in [('risk', 'risk_v1'), ('msi', 'msi'), ('threshold', 'stress_threshold')]:
                same(p.get(source), by.get(p['date'], {}).get(target), market + ':' + p['date'] + ':' + source, 1e-12)
        prov = json.loads((R / ('data/input/provenance.json' if market == 'korea' else 'data/input/us_provenance.json')).read_text())
        if hashlib.sha256((R / path).read_bytes()).hexdigest() != prov['scores_sha256']:
            errors.append(market + ' score provenance hash')
        stats[market + '_scores'] = {'rows': len(rs), 'operational_points_compared': len(op['history'])}
    rs = rows('data/input/korea_scores.csv')
    by = {r['date']: r for r in rs}
    sessions = [r['date'] for r in rows('data/calendar/xkrx_sessions.csv')]
    diags = rows('reports/event_diagnostics.csv')
    counts = Counter()
    expected_events = rows('data/events/kospi_2026_events.csv')
    equal(errors, 'diagnostic event IDs', [e['event_id'] for e in expected_events], [e['event_id'] for e in diags])
    original_events = {event['event_id']: event for event in expected_events}
    for d in diags:
        equal(errors, d['event_id'] + ':date', original_events[d['event_id']]['date'], d['date'])
        day = d['date']
        if day not in by:
            equal(errors, day + ':verdict', 'NO_DATA', d['verdict'])
            counts['NO_DATA'] += 1
            continue
        i = sessions.index(day)
        window = sessions[i - 10:i]
        prior = [by.get(day) for day in window]
        if len(prior) != 10 or any((r is None or not r['risk_v1'] for r in prior)) or any((not r.get('msi') or not r.get('stress_threshold') for r in prior[-5:])):
            verdict = 'INCOMPLETE'
        else:
            risks = [float(r['risk_v1']) for r in prior]
            stress = sum((float(r['msi']) >= float(r['stress_threshold']) for r in prior[-5:]))
            warnings = sum((x >= 0.5 for x in risks))
            verdict = 'IN_STRESS' if stress else 'WARNED' if warnings else 'MISSED'
            same(warnings, d['warning_days_pre'], day + ' warnings')
            same(stress, d['stress_days_pre'], day + ' stress')
            same(max(risks), d['max_risk_pre'], day + ' max risk')
        if d['verdict'] != verdict:
            errors.append(day + ' verdict')
        counts[verdict] += 1
        if sessions[i - 1] in by and by[day]['kospi200_close'] and by[sessions[i - 1]]['kospi200_close']:
            ret = (float(by[day]['kospi200_close']) / float(by[sessions[i - 1]]['kospi200_close']) - 1) * 100
            same(ret, d['kospi200_return_pct'], day + ' return')
    stats['event_diagnostics'] = {'events': len(diags), 'verdicts': dict(counts)}
    for folder in ['data/portfolio', 'data/portfolio-kr']:
        current = json.loads((R / folder / 'current.json').read_text())
        checked = 0
        for name, spec in current['files'].items():
            p = R / folder / spec['path']
            if hashlib.sha256(p.read_bytes()).hexdigest() != spec['sha256']:
                errors.append(folder + ':' + name + ' hash')
            checked += 1
        stats[folder] = {'snapshot_files_verified': checked}
    return {'checked': stats, 'mismatches': errors}

def validate(root=ROOT, out=None):
    root = Path(root)
    sections = {}
    for name, check in [('scores_and_events', check_scores_and_events), ('scenarios_and_preopen', check_scenarios_and_preopen), ('portfolios', check_portfolios)]:
        try:
            sections[name] = check(root)
        except Exception as exc:
            sections[name] = {'checked': None, 'mismatches': [f'{type(exc).__name__}: {exc}']}
    passed = all((not section['mismatches'] for section in sections.values()))
    source_paths = ['data/input/korea_scores.csv', 'data/input/us_scores.csv',
                    'data/input/provenance.json', 'data/input/us_provenance.json',
                    'data/input/operational/korea.json', 'data/input/operational/us.json',
                    'data/input/overnight_us.csv', 'data/input/overnight_provenance.json',
                    'data/calendar/xkrx_sessions.csv', 'data/events/kospi_2026_events.csv',
                    'reports/event_diagnostics.csv',
                    'frontend/public/data/global-markets.json',
                    'frontend/public/data/operational-markets.json',
                    'frontend/public/data/korea-scenarios.json',
                    'frontend/public/data/us-scenarios.json',
                    'frontend/public/data/korea-preopen.json',
                    'market_engine/scenarios/korea_episodes.json',
                    'market_engine/scenarios/us_episodes.json']
    for folder in ('data/portfolio', 'data/portfolio-kr'):
        source_paths.append(folder + '/current.json')
        try:
            current = json.loads((root / folder / 'current.json').read_text())
            source_paths.extend(folder + '/' + item['path'] for item in current['files'].values())
        except (OSError, ValueError, KeyError):
            pass  # the portfolio section already reports the missing/invalid snapshot
    receipts = {path: hashlib.sha256((root / path).read_bytes()).hexdigest()
                if (root / path).exists() else None for path in source_paths}
    result = {'schema_version': 1, 'inputs': receipts, 'passed': passed, 'scope': 'Stored-input arithmetic; portfolio samples; no model inference rerun or provider verification', 'sections': sections}

    def safe(value):
        if isinstance(value, float) and (not math.isfinite(value)):
            return str(value)
        if isinstance(value, dict):
            return {k: safe(v) for k, v in value.items()}
        if isinstance(value, list):
            return [safe(v) for v in value]
        return value
    result = safe(result)
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if out is not None:
        target = Path(out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
    if not passed:
        raise CalculationMismatch(text)
    return result

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(argv)
    try:
        result = validate(out=args.out)
    except CalculationMismatch as exc:
        print(str(exc))
        return 1
    print(json.dumps({'passed': result['passed'], 'sections': list(result['sections'])}))
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
