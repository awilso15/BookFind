"""Shared, deterministic retrieval and sentiment engine. No network calls."""
import math, re, collections, os
from functools import lru_cache
STOP=set('a an the and or of in on to for with from by is are was were be been that this it as at about into through books book novels novel stories story find me please'.split())
def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+",text.lower()) if w not in STOP]
@lru_cache(maxsize=1)
def sentiment_backend():
    mode=os.environ.get('BOOKFIND_SENTIMENT','auto').lower()
    if mode == 'vader':
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            return 'VADER', SentimentIntensityAnalyzer().polarity_scores
        except ImportError:
            if mode=='vader': raise RuntimeError('Install vaderSentiment before selecting VADER')
    if mode in ('auto','textblob'):
        from .portable_textblob import analyzer
        return 'TextBlob', lambda t: {'compound':analyzer().polarity(t)}
    if mode not in ('auto','lexicon'): raise ValueError('Unknown sentiment backend')
    pos=set('love loved excellent wonderful brilliant beautiful great good enjoyable engaging compelling amazing moving recommend clever memorable fascinating delightful strong'.split())
    neg=set('hate hated awful terrible bad boring dull weak disappointing frustrating slow confusing poor flat tedious predictable'.split())
    def simple(t):
        ws=re.findall(r"[a-z]+",t.lower()); n=0
        for i,w in enumerate(ws):
            v=int(w in pos)-int(w in neg)
            if i and ws[i-1] in ('not','never','no'): v=-v
            n+=v
        return {'compound':n/math.sqrt(n*n+4) if n else 0.0}
    return 'Demo lexicon (not VADER)',simple

def sentiment(text):
    name,fn=sentiment_backend(); d=fn(text); c=float(d['compound']); return {'compound':c,'label':'positive' if c>=.05 else 'negative' if c<=-.05 else 'neutral','model':name}

class Index:
    def __init__(self,books):
        self.books=list(books); self.docs=[collections.Counter(tokens(' '.join(str(b.get(k) or '') for k in ('title','author','genre','description','tags') if not (k=='author' and b.get(k)=='Author name unavailable')))) for b in self.books]
        self.n=len(self.docs); self.avg=sum(map(lambda x:sum(x.values()),self.docs))/max(1,self.n) or 1
        df=collections.Counter(w for d in self.docs for w in d)
        self.idf={w:math.log((1+self.n)/(1+c))+1 for w,c in df.items()}; self.bidf={w:math.log(1+(self.n-c+.5)/(c+.5)) for w,c in df.items()}
        self.vectors=[{w:(1+math.log(c))*self.idf[w] for w,c in d.items()} for d in self.docs]; self.norms=[math.sqrt(sum(v*v for v in d.values())) or 1 for d in self.vectors]
    def rank(self,q='',method='bm25',weight=.3,genre='',min_rating=0,limit=50):
        if method not in ('keyword','tfidf','bm25','hybrid','rating'): raise ValueError('Invalid ranking method')
        if not 0<=weight<=1 or not 0<=min_rating<=5 or not 1<=limit<=1000: raise ValueError('Invalid ranking parameters')
        qt=collections.Counter(tokens(q)); qv={w:(1+math.log(c))*self.idf.get(w,0) for w,c in qt.items()}; qnorm=math.sqrt(sum(v*v for v in qv.values())) or 1
        rows=[]
        for i,(b,d) in enumerate(zip(self.books,self.docs)):
            if genre and genre!=b['genre']: continue
            if min_rating and (b.get('avg_rating') is None or b['avg_rating']<min_rating): continue
            if q.strip() and (not qt or not any(w in d for w in qt)): continue
            if not qt: raw=0.
            elif method=='keyword': raw=sum(w in d for w in qt)/len(qt)
            elif method=='tfidf': raw=sum(v*self.vectors[i].get(w,0) for w,v in qv.items())/(qnorm*self.norms[i])
            else:
                length=sum(d.values()); raw=sum(self.bidf.get(w,0)*d[w]*2.5/(d[w]+1.5*(.25+.75*length/self.avg)) for w in qt if d[w])
            rows.append((b,raw))
        maximum=max((x[1] for x in rows),default=0) or 1
        out=[]
        has_sentiment=any(b.get('sentiment') is not None for b,_ in rows)
        for b,raw in rows:
            relevance=raw/maximum if method in ('bm25','hybrid','rating') else raw
            s=b.get('sentiment'); s=None if s is None else (s+1)/2
            rating=b.get('catalog_rating'); rating=None if rating is None else (rating-1)/4
            score=relevance
            if method=='hybrid' and qt and has_sentiment:score=(1-weight)*relevance+weight*(s if s is not None else .5)
            if method=='rating' and qt:score=(1-weight)*relevance+weight*(rating if rating is not None else .5)
            out.append({**b,'raw_score':raw,'relevance':relevance,'rank_score':score,'sentiment_normalized':s,'rating_normalized':rating})
        return sorted(out,key=lambda b:(-b['rank_score'],-b['relevance'],b['title'].casefold(),str(b['id'])))[:limit]
