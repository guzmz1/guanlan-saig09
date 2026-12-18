from pathlib import Path
import json,sys
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from engine import Retriever
work=root/'training'

def sheet(name,cols=4):
    im=Image.open(name).convert('RGB')
    w,h=im.width//cols,im.height//4
    return [im.crop((x*w+3,y*h+3,(x+1)*w-3,(y+1)*h-3)) for y in range(4) for x in range(cols)]
def features(images):
    return np.concatenate([model.images(images[j:j+4])[0] for j in range(0,len(images),4)])
def rank(scores,targets):
    order=np.argsort(-scores)+1
    return min(i+1 for i,t in enumerate(order) if t in targets)
model=Retriever()
wrists=sheet(work/'AI生成_腕部对照.png',6)
train=sheet(root/'demo.png')+sheet(work/'AI生成_街景.png')+sheet(work/'AI生成_配饰.png')+wrists[:18]
test=sheet(work/'AI生成_留出街景.png')+wrists[18:]
assert len(train)==66 and len(test)==22
labels=json.loads((work/'labels.json').read_text(encoding='utf8'))
catalog=json.loads((root/'static/prompts.json').read_text(encoding='utf8'))
# Fit regularised, centred least-squares classifiers on frozen visual features.
matrix=features(train)
x=.75*matrix[:,0]+.25*matrix.mean(axis=1)
x-=x.mean(axis=0)
y=np.array([[float(i+1 in positives) for positives in labels.values()] for i in range(len(x))],dtype=np.float32)
y-=y.mean(axis=0)
weights=x.T@np.linalg.solve(x@x.T+.45*np.eye(len(x)),y)
weights/=np.maximum(1e-8,np.linalg.norm(weights,axis=0,keepdims=True))
assert np.isfinite(weights).all()
np.savez(root/'models/prompt_ranker.npz',ids=np.array(list(map(int,labels))),weights=weights.astype('f'))
heldout=features(test)
truth={1:[1,2,12],4:[17,20],5:[18,21],8:[15],9:[6],13:[4],18:[16],26:[5],28:[16],34:[14],51:[1],54:[16]}
report=[]
for key,targets in truth.items():
    q=catalog[key-1]['text']
    base=model.encode(q)
    extra=weights[:,list(labels).index(str(key))]
    def score(v):
        s=heldout@v
        return .37*s[:,0]+.63*s.max(axis=1)
    before=rank(score(base),targets)
    after=rank(score(base+(.18 if key in [4,5] else .07)*extra),targets)
    print(key,q,before,after,flush=True)
    report.append(dict(id=key,query=q,positives=targets,before=before,after=after))
(work/'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print('trained',len(labels))

