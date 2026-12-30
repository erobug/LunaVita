"""Run the same blind rendering mode on known offline fixtures."""
from pathlib import Path
import argparse
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CASES = {
    '696': ('PCSG00696','hook','--builtin --to story --check-dialogue'),
    '829': ('PCSG00829','overlay','--builtin --no-media --to third --check-hooks --check-overlay'),
    'pages': ('PCSG00648','page','--builtin --to yes --tsuki-test pages'),
    'rapid': ('PCSG00648','page','--builtin --to yes --tsuki-test rapid'),
    '459': ('PCSG00459','overlay','--builtin --no-media --to third --check-hooks --check-overlay'),
    'chapter': ('PCSG00648','dialogue','--builtin --to third --tsuki-test chapter'),
}
# The original fixtures require only built-ins. Additional games may need a
# locally verified Hook profile, so include them only on explicit request.
DEFAULT_CASES = tuple(CASES)
CASES['611'] = ('PCSG00611','overlay','--no-media --to fourth --check-hooks --check-overlay')


def command(case):
    title,fixture,route=CASES[case]
    database=ROOT/'local/universal'/title/(fixture+'-test.sqlite')
    return [sys.executable,'-B','-X','utf8',str(ROOT/'pilot_run.py'),title,
            '--hook','--auto-layout','--db',str(database),*route.split()]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cases',nargs='*',help=', '.join(CASES))
    args=parser.parse_args()
    cases=args.cases or DEFAULT_CASES
    if set(cases)-CASES.keys():
        parser.error('Unknown case')
    results={}
    for case in cases:
        print('Testing',case,flush=True)
        results[case]=subprocess.call(command(case),cwd=ROOT)
    for case,code in results.items():
        print(case,'FAIL' if code else 'PASS')
    return int(any(results.values()))


if __name__=='__main__':
    sys.exit(main())
