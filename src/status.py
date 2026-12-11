"""Report source exceptions and fail when core coverage is unavailable."""
import json
import sys
from pathlib import Path

if __package__:
    from .coverage_rules import coverage
else:
    from coverage_rules import coverage


def main():
    root = Path(__file__).resolve().parents[1]
    folder = root/'exports'
    latest = json.loads((folder/'latest.json').read_bytes())
    sources = json.loads((folder/latest['day']/'status.json').read_bytes())['sources']
    allowed = json.loads((root/'config/sources.json').read_bytes()).get('undated_ok', [])
    for name, item in sources.items():
        state = item['status']
        if state == 'ok' or (state == 'undated' and name in allowed):
            continue
        print(f"::warning::{name} {state} {item['error']}")
    core = ('Apple US', 'MacRumors', '9to5Mac', 'AppleInsider')
    if coverage(sources) == 'failed' or all(sources.get(k, {}).get('status') == 'error' for k in core):
        sys.exit('Core coverage unavailable. Failure record preserved.')


if __name__ == '__main__':
    main()
