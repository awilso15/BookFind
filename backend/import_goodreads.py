"""Import authorized local UCSD JSONL gzip files. Never redistributes raw data."""
import argparse, gzip, json, random, pathlib, collections, hashlib, re, html, sqlite3, os, tempfile
from .store import init,connect,insert_book,insert_review,list_books,ROOT
from .engine import sentiment_backend
BASE='https://mcauleylab.ucsd.edu/public_datasets/gdrive/goodreads/'
FILES={'books':'byGenre/goodreads_books_mystery_thriller_crime.json.gz','reviews':'byGenre/goodreads_reviews_mystery_thriller_crime.json.gz','authors':'goodreads_book_authors.json.gz'}
def records(path,stats,key):
    with gzip.open(path,'rt',encoding='utf8') as f:
        for line in f:
            stats[key+'_rows']+=1
            try:
                obj=json.loads(line)
                if not isinstance(obj,dict):raise ValueError()
                yield obj
            except (ValueError,TypeError):stats[key+'_malformed']+=1

def clean(x):return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',str(x or ''))).split())
def integer(x):
    try:return int(x)
    except (ValueError,TypeError):return None

def import_data(books,reviews,authors,out,limit=1000,per_book=20,min_reviews=5,genre='Mystery',seed=42):
    if not 1<=min_reviews<=per_book or limit<1:raise ValueError('Invalid sample sizes')
    out=pathlib.Path(out); out.parent.mkdir(parents=True,exist_ok=True)
    stats=collections.Counter(); rng=random.Random(seed); author_map={}
    for a in records(authors,stats,'authors'):
        if a.get('author_id') and clean(a.get('name')):author_map[str(a['author_id'])]=clean(a['name'])
    # Reservoir of eligible unique works, oversampled to allow review availability filtering.
    candidates=[]; seen=set(); n=0; capacity=limit*5
    for b in records(books,stats,'books'):
        bid=str(b.get('book_id') or ''); wid=str(b.get('work_id') or bid); title=clean(b.get('title')); desc=clean(b.get('description')); lang=b.get('language_code')
        if lang not in ('eng','en','en-US','en-GB','en-CA','en-AU') or not bid or not title or len(desc)<40:stats['books_ineligible']+=1;continue
        names=[author_map.get(str(a.get('author_id'))) for a in (b.get('authors') or []) if isinstance(a,dict)]; names=[x for x in names if x]
        if not names:stats['books_missing_author']+=1;continue
        if wid in seen:stats['duplicate_works']+=1;continue
        seen.add(wid); n+=1
        item=dict(id='gr-'+bid,title=title,author='; '.join(names),description=desc,genre=genre,year=integer(b.get('publication_year')),isbn=b.get('isbn13') or b.get('isbn') or None,work_id=wid,source='UCSD Goodreads',source_url=b.get('url') or b.get('link'),tags=' '.join(clean(x.get('name')) for x in (b.get('popular_shelves') or [])[:15] if isinstance(x,dict)),cover_url=None)
        if len(candidates)<capacity:candidates.append(item)
        else:
            j=rng.randrange(n)
            if j<capacity:candidates[j]=item
    ids={b['id'] for b in candidates}; buckets=collections.defaultdict(list); counts=collections.Counter(); seen_r=set()
    for r in records(reviews,stats,'reviews'):
        bid='gr-'+str(r.get('book_id') or '')
        if bid not in ids:continue
        rid=str(r.get('review_id') or ''); text=str(r.get('review_text') or '').strip(); rating=integer(r.get('rating'))
        if not rid or not text or rating not in range(1,6):stats['reviews_ineligible']+=1;continue
        if rid in seen_r:stats['duplicate_reviews']+=1;continue
        seen_r.add(rid); counts[bid]+=1; row=(rid,rating,text)
        if len(buckets[bid])<per_book:buckets[bid].append(row)
        else:
            j=rng.randrange(counts[bid]);
            if j<per_book:buckets[bid][j]=row
    eligible=[b for b in candidates if len(buckets[b['id']])>=min_reviews]; rng.shuffle(eligible); selected=eligible[:limit]
    if not selected:raise ValueError('No eligible books with joined reviews. Verify genre files, IDs and language filter.')
    if out.exists():raise FileExistsError(f'{out} exists; choose a new database filename to avoid overwriting')
    tmp=out.with_suffix('.tmp.db'); tmp.unlink(missing_ok=True)
    try:
        init(tmp)
        with connect(tmp) as c:
            for b in selected:
                insert_book(c,b)
                for rid,rating,text in buckets[b['id']]:insert_review(c,'gr-'+rid,b['id'],rating,text,'UCSD Goodreads')
            c.execute('INSERT INTO metadata VALUES (?,?)',('dataset','UCSD Goodreads academic-use snapshot'))
            c.execute('INSERT INTO metadata VALUES (?,?)',('sampling',json.dumps(dict(seed=seed,requested=limit,per_book=per_book,min_reviews=min_reviews,genre=genre))))
        from .validate import validate
        result=validate(tmp)
        if not result['passed']:raise ValueError(result)
        os.replace(tmp,out)
    finally:tmp.unlink(missing_ok=True)
    report={'validation':result,'scan':dict(stats),'eligible_candidates':len(eligible),'requested_books':limit,'target_met':len(selected)==limit,'sentiment_model':sentiment_backend()[0], 'input_files':{k:{'name':pathlib.Path(p).name,'bytes':pathlib.Path(p).stat().st_size,'sha256':hash_file(p)} for k,p in [('books',books),('reviews',reviews),('authors',authors)]}}
    out.with_suffix('.validation.json').write_text(json.dumps(report,indent=2),encoding='utf8');return report

def hash_file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--books',required=True);p.add_argument('--reviews',required=True);p.add_argument('--authors',required=True);p.add_argument('--out',default=str(ROOT/'data/goodreads.db'));p.add_argument('--limit',type=int,default=1000);p.add_argument('--per-book',type=int,default=20);p.add_argument('--min-reviews',type=int,default=5);p.add_argument('--genre',default='Mystery'); a=p.parse_args(); print(json.dumps(import_data(a.books,a.reviews,a.authors,a.out,a.limit,a.per_book,a.min_reviews,a.genre),indent=2))
if __name__=='__main__':main()
