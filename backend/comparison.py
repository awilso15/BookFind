"""Live dual-model comparison; archived scores are cross-fitted, new reviews use deployment fit."""
import csv, html, re, hashlib
from functools import lru_cache
from .store import ROOT, connect
OUT=ROOT/'research/v04/outputs'
NAME='Class-weighted LR'
SCHEMA='CREATE TABLE IF NOT EXISTS lr_scores(review_id TEXT PRIMARY KEY REFERENCES reviews(id) ON DELETE CASCADE,compound REAL NOT NULL CHECK(compound BETWEEN -1 AND 1),label TEXT NOT NULL CHECK(label IN (\'positive\',\'neutral\',\'negative\')),provenance TEXT NOT NULL)'
def clean(t):
 t=re.sub(r'<[^>]{1,200}>',' ',html.unescape(t));t=re.sub(r'\b(?:[0-5](?:\.\d+)?|one|two|three|four|five|zero|half)\s*(?:out of\s*(?:5|five)|/\s*5|(?:and a half\s*)?stars?\b)',' RATINGTOKEN ',t,flags=re.I);return re.sub(r'\s+',' ',t).strip()
def score(text):
 from .portable_lr import probabilities
 p=probabilities(clean(text));return dict(compound=p['positive']-p['negative'],label=max(p,key=p.get),model=NAME,provenance='deployment fit',probabilities=p)
def textblob(text):
 from .portable_textblob import analyzer
 s=analyzer().polarity(text);return dict(compound=s,label='positive' if s>=.05 else 'negative' if s<=-.05 else 'neutral',model='TextBlob',provenance='lexicon')
def install(path):
 # Only copy frozen crossfit scores to the matching writable application corpus.
 with connect(path) as c:
  c.execute(SCHEMA)
  if c.execute('SELECT count(*) FROM lr_scores').fetchone()[0]:return
  rows={r['id']:(r['book_id'],r['model'],r['compound'],r['label']) for r in c.execute('SELECT id,book_id,model,compound,label FROM reviews')}
  if not rows or not (OUT/'review_crossfit_scores.csv').exists():return
  snapshot=ROOT/'data/research_snapshot.db'
  if not snapshot.exists():return
  with connect(snapshot) as s: original={r['id']:r['review_text'] for r in s.execute('SELECT id,review_text FROM reviews')}
  current={r['id']:r['review_text'] for r in c.execute('SELECT id,review_text FROM reviews')}
  matches=[]
  with (OUT/'review_crossfit_scores.csv').open() as f:
   for r in csv.DictReader(f):
    a=rows.get(r['id'])
    if a and a[0]==r['book_id'] and a[1]=='TextBlob' and abs(a[2]-float(r['compound']))<1e-9 and a[3]==r['label'] and current[r['id']]==original.get(r['id']):matches.append((r['id'],float(r['oof_polarity']),r['oof_label'],'book-disjoint cross-fit'))
  c.executemany('INSERT INTO lr_scores VALUES (?,?,?,?)',matches)
def available(c):
 n=c.execute('SELECT count(*) FROM reviews').fetchone()[0];return n>0 and c.execute('SELECT count(*) FROM lr_scores').fetchone()[0]==n and not c.execute("SELECT 1 FROM reviews WHERE model!='TextBlob' LIMIT 1").fetchone()
def select(c,requested):
 ok=available(c)
 if requested not in ('','textblob','weighted'):raise ValueError('Unknown sentiment comparison model')
 if requested=='weighted' and not ok:raise ValueError('Weighted sentiment scores unavailable for this database')
 return requested or ('weighted' if ok else 'textblob')
def enrich(c,books,mode):
 if mode!='weighted':return books
 stats={r['book_id']:dict(r) for r in c.execute("SELECT r.book_id,AVG(s.compound) sentiment,SUM(s.label='positive') positive_count,SUM(s.label='neutral') neutral_count,SUM(s.label='negative') negative_count FROM reviews r JOIN lr_scores s ON r.id=s.review_id GROUP BY r.book_id")}
 return [{**b,**{k:v for k,v in stats.get(b['id'],{}).items() if k!='book_id'},'sentiment_model':NAME} for b in books]
def reviews(c,bid,mode):
 result=[]
 for r in c.execute('SELECT r.*,s.compound lr_compound,s.label lr_label,s.provenance lr_provenance FROM reviews r LEFT JOIN lr_scores s ON s.review_id=r.id WHERE r.book_id=? ORDER BY r.created_at DESC,r.id',(bid,)):
  d=dict(r);d['textblob_compound']=d['compound'];d['textblob_label']=d['label']
  if mode=='weighted' and d['lr_label'] is not None:d.update(compound=d['lr_compound'],label=d['lr_label'],model=NAME,provenance=d['lr_provenance'])
  result.append(d)
 return result
def insert(c,rid,bid,rating,text,mode):
 tb=textblob(text);lr=score(text)
 c.execute('INSERT INTO reviews(id,book_id,rating,review_text,compound,label,model,source) VALUES(?,?,?,?,?,?,?,?)',(rid,bid,rating,text,tb['compound'],tb['label'],'TextBlob','local user'))
 c.execute('INSERT INTO lr_scores VALUES (?,?,?,?)',(rid,lr['compound'],lr['label'],lr['provenance']))
 return {**(lr if mode=='weighted' else tb),'comparison':{'textblob':tb,'weighted':lr}}
