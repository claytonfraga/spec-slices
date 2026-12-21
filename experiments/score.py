"""Score strict inventory outputs against definitions in the original Markdown."""
import collections
import json
from pathlib import Path
import re

feature, = Path('base/specs').iterdir()
expected = set(re.findall(r'^- \*\*((?:FR|RNF|SC)-\d+)\*\*:', (feature/'spec.md').read_text(), re.M))
states = {}
for mark,key,body in re.findall(r'^- \[(.)\] (T\d+) (.*)$', (feature/'tasks.md').read_text(), re.M):
    assert key not in states
    states[key] = 'C' if mark=='~' or body.startswith('~~') else 'D' if mark.lower()=='x' else 'P'
print(len(expected),len(states),collections.Counter(states.values()))
for label in 'ABCDEFGHIJKL':
    log=Path(label+'.jsonl')
    if not log.exists():
        continue
    for row in log.read_text().splitlines():
        try:
            event=json.loads(row)
        except ValueError:
            continue
        message=event.get('message',{})
        if event['type']!='message_end' or message.get('role')!='assistant':
            continue
        answer=''.join(x.get('text','') for x in message['content'] if isinstance(x,dict))
        Path(label+'.answer').write_text(answer)
        usage=message['usage']
        print(label,message['stopReason'],sum(usage.get(k,0) for k in ('input','cacheRead','cacheWrite')),usage['output'])
        if label not in 'EFGHKL':
            continue
        try:
            result=json.loads(answer.strip().removeprefix('```json').removesuffix('```').strip())
        except ValueError:
            print('invalid JSON')
            continue
        if label in 'EFK':
            print('correct',len(set(result)&expected),'missing',sorted(expected-set(result)),
                  'extra',sorted(set(result)-expected),'duplicates',len(result)-len(set(result)))
        else:
            print('correct',sum(result.get(k)==v for k,v in states.items()),
                  'errors',[(k,v,result.get(k)) for k,v in states.items() if result.get(k)!=v],
                  'extra',sorted(set(result)-states.keys()))
