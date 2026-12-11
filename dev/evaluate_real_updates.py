"""Read three pinned public skill updates without checking out or executing them."""
import argparse
import json
from pathlib import Path

from scopedelta.core import compare, snapshot_git

BASE = 'ef740771ac901e03fbca3ce4e1c453a96010f30a'
HEAD = '4e6907a33c3c0c9ce7c1836980546aaba78a34b5'


def evaluate(repo):
    results = []
    for skill in ('pdf','docx','xlsx'):
        report=compare(snapshot_git(repo,BASE,f'skills/{skill}'),snapshot_git(repo,HEAD,f'skills/{skill}'))
        results.append({'skill':skill,'before_files':report['before']['files'],'after_files':report['after']['files'],'verdict':report['verdict'],'changed_files':len(report['changes']),'identical_byte_moves':sum(x['status']=='renamed' for x in report['changes']),'added_indicators':len(report['added_signals']),'removed_indicators':len(report['removed_signals']),'namespace_reference_changes':len(report['reference_changes']),'issues':report['issues']})
    return {'repository':'https://github.com/anthropics/skills','before_commit':BASE,'after_commit':HEAD,'source_execution':False,'scope':'All files in each selected skill subtree at the two immutable commits. Counts describe review volume; they are not vulnerability counts, accuracy, or a safety verdict.','results':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',required=True,help='Local clone containing both pinned commits')
    parser.add_argument('--output',help='JSON output path')
    args=parser.parse_args()
    value=evaluate(args.repo)
    text=json.dumps(value,indent=2)+'\n'
    if args.output:
        Path(args.output).write_text(text)
    print(text)
    raise SystemExit(2 if any(x['issues'] for x in value['results']) else 0)
