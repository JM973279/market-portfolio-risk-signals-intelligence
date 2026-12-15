"""Build a completion email for an actually verified deployment; no mail credentials here."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUBJECT = '[M/PRI] 자동 검증·배포 완료'


def render(root, validation, *, site_url, run_url, commit, version, now=None):
    root = Path(root)
    sections = validation.get('sections', {})
    expected = {'scores_and_events', 'scenarios_and_preopen', 'portfolios'}
    if (validation.get('passed') is not True or set(sections) != expected
            or any(s.get('checked') is None or s.get('mismatches') != [] for s in sections.values())):
        raise ValueError('Independent calculation checks did not all pass; no success email')
    receipts = validation.get('inputs', {})
    if not receipts:
        raise ValueError('Validation report has no input receipts')
    for path, expected_hash in receipts.items():
        target = (root / path).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            raise ValueError(f'Invalid or missing validation input: {path}')
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f'Validation no longer matches deployed inputs: {path}')
    status = json.loads((root / 'data/input/collection_status.json').read_text())
    checked = datetime.fromisoformat(status['checkedAt']).astimezone(timezone(timedelta(hours=9)))
    now = (now or datetime.now(timezone.utc)).astimezone(timezone(timedelta(hours=9)))
    lines = ['M/PRI 자동 검증·배포 완료 보고', '',
             f'보고 시각: {now:%Y-%m-%d %H:%M KST}',
             f'최근 원천 확인: {checked:%Y-%m-%d %H:%M KST}', '',
             '독립 계산 대조와 실제 사이트 검증을 통과해 배포를 완료했습니다.',
             '아래 날짜는 수집 시각이 아닌 실제 관측일입니다. 지연 상태는 별도로 표시합니다.', '',
             '[위험점수]']
    for market, name in [('korea', '한국'), ('us', '미국')]:
        item = status['markets'][market]
        lines.append(f"- {name}: {item['lastValidDate']} / {item['status']} / 기대일 {item['expectedDate']}")
        if item.get('lateSources'):
            lines.append('  지연 원천: ' + ', '.join(item['lateSources']))
    lines.extend(['', '[포트폴리오 입력]'])
    for folder, name in [('data/portfolio-kr', '한국'), ('data/portfolio', '미국')]:
        current = json.loads((root / folder / 'current.json').read_text())
        lines.append(f"- {name}: 가격 {current['price_as_of']} / 위험 추정 {current['collection']['risk_as_of']}")
    lines.extend(['', '[계산 검증]', '- 점수·이벤트 진단: 통과',
                  '- 시나리오·개장 전 참고 자료: 통과', '- 대표 포트폴리오 독립 계산: 통과',
                  '- 불일치: 0건', '',
                  '검증 범위는 저장된 입력의 산술과 대표 포트폴리오입니다. 모든 비중 조합이나 외부 원천의 진위까지 보장하지는 않습니다.',
                  '', f'사이트: {site_url}', f'실행·검증 기록: {run_url}',
                  f'배포 버전: {version}', f'배포 커밋: {commit}'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validation', type=Path, required=True)
    parser.add_argument('--site-url', required=True)
    parser.add_argument('--run-url', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    message = render(ROOT, json.loads(args.validation.read_text()), site_url=args.site_url,
                     run_url=args.run_url, commit=args.commit, version=args.version)
    args.out.write_text(message, encoding='utf-8')
    print('Prepared completion report for verified deployment')


if __name__ == '__main__':
    main()
