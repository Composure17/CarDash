"""Build a focused fix against the last verified upstream pair, not newer releases."""
import hashlib
import json
import os
from pathlib import Path
import urllib.request

from cardash_sync import candidate_key, validate_candidate

url = ('https://github.com/Composure17/CarDash/releases/download/'
       'cardash-auto-df077988c17d587b/candidate.json')
with urllib.request.urlopen(url, timeout=60) as response:
    body = response.read(65537)
if hashlib.sha256(body).hexdigest() != '6762a1e8d708252724c33b39007a49846edf91756c954254233fafed2a4cbfb7':
    raise ValueError('Verified baseline metadata changed')
candidate = json.loads(body)
candidate['integration_sha'] = os.environ['GITHUB_SHA']
validate_candidate(candidate)
Path('candidate.json').write_text(json.dumps(candidate, indent=2) + '\n')
with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
    stream.write('build=true\nrepair=false\ncandidate_key=' + candidate_key(candidate) + '\n')
print('Pinned verified baseline:', {k: v['tag'] for k, v in candidate['upstreams'].items()})
