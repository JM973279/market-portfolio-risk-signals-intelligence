"""Reserve email allowance in GitHub before SNS publish; fail closed on ledger errors.

This budget covers this report only, not account-wide SNS usage. No AWS counting
service is created. Failed publishes consume their reservation conservatively.
"""
from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

MONTHLY_CAP = 30
STATE_PATH = 'data/notifications/email-budget.json'


def reserve(state, now, deployment_id, recipients):
    if isinstance(recipients, bool) or not isinstance(recipients, int) or recipients < 1:
        raise ValueError('A positive recipient count is required')
    if now.tzinfo is None:
        raise ValueError('Timezone-aware time required')
    if not state:
        state = {'schema_version': 1, 'months': {}, 'last_day_kst': None}
    if state.get('schema_version') != 1 or not isinstance(state.get('months'), dict):
        raise ValueError('Invalid email allowance ledger; no email sent')
    for item in state['months'].values():
        used = item.get('used')
        if (isinstance(used, bool) or not isinstance(used, int) or used < 0
                or not isinstance(item.get('reservations'), list)
                or sum(entry['recipients'] for entry in item['reservations']) != used):
            raise ValueError('Invalid email allowance accounting; no email sent')
        if any(entry['deployment_id'] == deployment_id for entry in item['reservations']):
            return None, 'deployment_already_reserved'
    month = now.astimezone(timezone.utc).strftime('%Y-%m')  # AWS billing month
    day = now.astimezone(timezone(timedelta(hours=9))).date().isoformat()
    if state.get('last_day_kst') == day:
        return None, 'daily_limit'
    new = copy.deepcopy(state)
    item = new['months'].setdefault(month, {'used': 0, 'reservations': []})
    if item['used'] + recipients > MONTHLY_CAP:
        return None, 'monthly_limit'
    item['used'] += recipients
    item['reservations'].append({'deployment_id': deployment_id, 'day_kst': day, 'recipients': recipients})
    new['last_day_kst'] = day
    return new, 'reserved'


def request_json(method, url, token, body=None):
    request = urllib.request.Request(url, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                 'User-Agent': 'mpri-report-budget'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def reserve_on_github(repo, token, deployment_id, recipients):
    url = f'https://api.github.com/repos/{repo}/contents/{STATE_PATH}'
    for _ in range(3):
        try:
            old = request_json('GET', url + '?ref=main', token)
            state = json.loads(base64.b64decode(old['content']))
            sha = old['sha']
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            state, sha = {}, None
        now = datetime.now(timezone.utc)
        new, reason = reserve(state, now, deployment_id, recipients)
        if new is None:
            return False, reason
        body = {'branch': 'main', 'message': 'chore: reserve completion email allowance',
                'content': base64.b64encode((json.dumps(new, indent=2) + '\n').encode()).decode()}
        if sha is not None:
            body['sha'] = sha
        try:
            request_json('PUT', url, token, body)
            # Refuse to send across an AWS billing-month boundary after reservation.
            if now.strftime('%Y-%m') != datetime.now(timezone.utc).strftime('%Y-%m'):
                return False, 'billing_month_changed'
            return True, reason
        except urllib.error.HTTPError as exc:
            if exc.code not in (409, 422):
                raise
    raise RuntimeError('Could not reserve email allowance; no email sent')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment-id', required=True)
    parser.add_argument('--recipients', required=True, type=int)
    args = parser.parse_args(argv)
    allowed, reason = reserve_on_github(os.environ['GITHUB_REPOSITORY'], os.environ['GH_TOKEN'],
                                        args.deployment_id, args.recipients)
    result = {'send': allowed, 'reason': reason, 'monthly_cap': MONTHLY_CAP}
    print(json.dumps(result))
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a') as stream:
            stream.write(f'Email allowance: {reason}; monthly cap {MONTHLY_CAP}.\n')


if __name__ == '__main__':
    main()
