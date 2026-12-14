"""Read user-supplied Goodreads Parquet partitions; join exact edition IDs and score review text."""
import argparse, collections, hashlib, json, pathlib, re, sys, os
from .store import connect, insert_review
from .engine import sentiment_backend
from .validate import validate
SOURCE='Goodreads review corpus (user-supplied Parquet mirror)'
COLS=('book_id','review_id','rating','review_text')
def rows(path):
    try: import pyarrow.parquet as pq
    except ImportError:
        from .parquet_fallback import footer,col
        from contextlib import ExitStack
        with ExitStack() as stack:
            handles=[stack.enter_context(open(path,'rb')) for _ in COLS]; m=footer(handles[0]); assert len(m[4])==1
            for vals in zip(*(col(f,m,k) for f,k in zip(handles,COLS)),strict=True):
                yield tuple(v.decode('utf8') if isinstance(v,bytes) else v for v in vals)
    else:
        for batch in pq.ParquetFile(path).iter_batches(columns=list(COLS),batch_size=8192):
            yield from zip(*(batch.column(i).to_pylist() for i in range(len(COLS))),strict=True)

def plausible_english(text):
    # Conservative screening, not language identification; short/non-English reviews may be misclassified.
    words=re.findall(r'[A-Za-z]+',text.lower()); letters=sum(x.isalpha() for x in text)
    return len(words)>=5 and sum(map(len,words))/max(1,letters)>.85 and len(set(words)&{'the','and','was','this','that','with','for','book','read','but','have','not','it','is','of','to','in','i','my','a'})>=2

def attach(db,parts,cap=20):
    with connect(db) as c: ids={r[0][3:] for r in c.execute("SELECT id FROM books WHERE id LIKE 'gr-%'")}
    stats={};matches=collections.defaultdict(list);seen=set()
    for p in parts:
        st=collections.Counter()
        for bid,rid,rating,text in rows(p):
            st['rows']+=1
            if bid not in ids:continue
            st['matched_rows']+=1
            if not rid or rid in seen:st['missing_or_duplicate_id']+=1;continue
            seen.add(rid)
            if rating not in range(1,6) or not text or not text.strip():st['invalid_rating_or_text']+=1;continue
            if not plausible_english(text):st['failed_english_heuristic']+=1;continue
            st['eligible']+=1;key=hashlib.sha256(('42:'+rid).encode()).hexdigest();matches[bid].append((key,rid,rating,text.strip(),pathlib.Path(p).name))
        stats[pathlib.Path(p).name]=dict(st);print(pathlib.Path(p).name,st,flush=True)
    with connect(db) as c:
        c.execute("DELETE FROM reviews WHERE source=?",(SOURCE,))
        c.execute('CREATE TABLE IF NOT EXISTS review_provenance(review_id TEXT PRIMARY KEY REFERENCES reviews(id) ON DELETE CASCADE,partition TEXT NOT NULL)')
        for bid,rs in matches.items():
            texts=set();n=0
            for _,rid,rating,text,part in sorted(rs):
                normalized=' '.join(text.casefold().split())
                if normalized in texts:continue
                texts.add(normalized);insert_review(c,'grr-'+rid,'gr-'+bid,rating,text,SOURCE);c.execute('INSERT INTO review_provenance VALUES (?,?)',('grr-'+rid,part));n+=1
                if n>=cap:break
        c.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('dataset','Authentic Goodreads metadata and user-supplied review partitions; academic use only'))
    return {'partition_filtering':stats,'review_cap':cap,'model':sentiment_backend()[0],'validation':validate(db)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);p.add_argument('--parts',nargs='+',required=True);p.add_argument('--cap',type=int,default=20);a=p.parse_args();result=attach(a.db,a.parts,a.cap);print(json.dumps(result,indent=2))
