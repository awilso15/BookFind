"""Explicitly rescore a database using the chosen model; keep snapshots separate."""
import argparse,os
from .engine import sentiment,sentiment_backend
from .store import connect
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('db');p.add_argument('--model',choices=['textblob','vader'],required=True);a=p.parse_args();os.environ['BOOKFIND_SENTIMENT']=a.model;sentiment_backend.cache_clear();name=sentiment_backend()[0]
 with connect(a.db) as c:
  rows=c.execute('SELECT id,review_text FROM reviews').fetchall()
  for row in rows:
   s=sentiment(row['review_text']);c.execute('UPDATE reviews SET compound=?,label=?,model=? WHERE id=?',(s['compound'],s['label'],s['model'],row['id']))
 print(f'Rescored {len(rows)} reviews with {name}')
