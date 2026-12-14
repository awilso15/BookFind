"""Inference from exported TF-IDF and multinomial LR parameters, no dependencies."""
import gzip, json, math, re, unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path
@lru_cache(maxsize=1)
def parameters():
    with gzip.open(Path(__file__).parent/'model_assets'/'weighted_lr.json.gz','rt',encoding='utf8') as f:
        return json.load(f)
def probabilities(text):
    m=parameters()
    text=''.join(c for c in unicodedata.normalize('NFKD',text.lower()) if not unicodedata.combining(c))
    words=re.findall(r'(?u)\b\w\w+\b',text)
    counts=Counter(words+[' '.join(pair) for pair in zip(words,words[1:])])
    weighted=[((1+math.log(n))*m['features'][w][0],m['features'][w][1:]) for w,n in counts.items() if w in m['features']]
    norm=math.sqrt(sum(x*x for x,_ in weighted)) or 1.0
    z=[b+sum(x/norm*coef[i] for x,coef in weighted) for i,b in enumerate(m['intercepts'])]
    peak=max(z); ex=[math.exp(x-peak) for x in z]; total=sum(ex)
    return dict(zip(m['classes'],[x/total for x in ex]))
