"""Small supervised query adapter; no changes to the shared CLIP weights or index."""
from pathlib import Path
import json,re
import numpy as np
BASE=Path(__file__).resolve().parent
def norm(s):return re.sub(r'[\s，,、。！？?!]','',s)
catalog=json.loads((BASE/'static/prompts.json').read_text(encoding='utf8'))
weights={}
if (BASE/'models/prompt_ranker.npz').is_file():
  with np.load(BASE/'models/prompt_ranker.npz',allow_pickle=False) as data:
    weights={int(k):w for k,w in zip(data['ids'],data['weights'].T)}
phrases={norm(q):entry for entry in catalog for q in [entry['text'],*entry['aliases']]}
def adapt(q,v):
    entry=phrases.get(norm(q))
    if not entry:return v,None
    i=entry['id']
    if i not in weights:return v,None
    amount=.18 if i in (4,5) else .07
    return v+amount*weights[i],i
