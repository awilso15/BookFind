"""Import Goodreads book metadata only, with full streaming audit and reproducible sampling."""
import argparse,collections,gzip,hashlib,heapq,json,math,pathlib
from .store import init,connect,insert_book
from .import_goodreads import clean,integer,hash_file
from .validate import validate
LANG={'eng','en','en-US','en-GB','en-CA','en-AU'}
GENRES={'Fantasy':'fantasy, paranormal','Mystery':'mystery, thriller, crime'}
def scan(path,label,limit):
    stats=collections.Counter();ids=set();works=set();heap=[];seen=set();languages=collections.Counter();keys=set()
    with gzip.open(path,'rt',encoding='utf8') as f:
        for line in f:
            stats['rows']+=1
            try:b=json.loads(line);assert isinstance(b,dict)
            except (ValueError,AssertionError):stats['malformed']+=1;continue
            keys.update(b);bid=str(b.get('book_id') or '');wid=str(b.get('work_id') or '');lang=b.get('language_code') or '';languages[lang or '(blank)']+=1
            if bid:
                if bid in ids:stats['duplicate_book_id_rows']+=1
                ids.add(bid)
            else:stats['missing_book_id']+=1
            if wid:works.add(wid)
            else:stats['missing_work_id']+=1
            title=clean(b.get('title'));desc=clean(b.get('description'));aids=[str(x['author_id']) for x in (b.get('authors') or []) if isinstance(x,dict) and x.get('author_id')]
            for k,v in [('title',title),('description',desc),('author_ids',aids),('isbn',b.get('isbn13') or b.get('isbn')),('year',integer(b.get('publication_year'))),('language',lang)]:
                if not v:stats['missing_'+k]+=1
            try:rating=float(b.get('average_rating'));assert math.isfinite(rating) and 0<=rating<=5
            except (TypeError,ValueError,AssertionError):rating=None;stats['invalid_or_missing_average_rating']+=1
            rc=integer(b.get('ratings_count'));tc=integer(b.get('text_reviews_count'))
            if rc is None or rc<0:stats['invalid_or_missing_ratings_count']+=1
            if tc is None or tc<0:stats['invalid_or_missing_text_reviews_count']+=1
            if 'review_text' in b:stats['rows_with_review_text']+=1
            if not (bid and wid and title and len(desc)>=40 and aids and lang in LANG and rating is not None and 1<=rating<=5 and rc is not None and rc>0 and tc is not None and tc>=0):continue
            stats['eligible_editions']+=1
            if wid in seen:continue
            seen.add(wid);stats['eligible_unique_works']+=1
            key=int(hashlib.sha256(('42:'+wid).encode()).hexdigest(),16)
            if len(heap)>=limit*3 and key>=-heap[0][0]:continue
            shelves=[clean(x.get('name')).replace('-',' ') for x in (b.get('popular_shelves') or [])[:30] if isinstance(x,dict) and clean(x.get('name')) not in {'to-read','owned','currently-reading','books-i-own','favorites','read','ebook','kindle','library','default','books','audiobook','e-book','wish-list'}]
            item=dict(id='gr-'+bid,title=title,author='Author name unavailable',description=desc,genre=label,year=integer(b.get('publication_year')),isbn=b.get('isbn13') or b.get('isbn') or None,work_id=wid,source='UCSD Goodreads metadata',source_url=b.get('url') or b.get('link'),tags=' '.join(shelves),cover_url=None,author_ids=json.dumps(aids),catalog_rating=rating,catalog_ratings_count=rc,catalog_text_reviews_count=tc,language_code=lang,genre_labels='{}')
            entry=(-key,wid,item)
            if len(heap)<limit*3:heapq.heappush(heap,entry)
            else:heapq.heapreplace(heap,entry)
    stats['unique_book_ids']=len(ids);stats['unique_work_ids']=len(works)
    return dict(stats),ids,works,[v[2] for v in sorted(heap,reverse=True)],dict(languages),sorted(keys)
def build(fantasy,mystery,genres,out,limit=500):
    inputs={'Fantasy':fantasy,'Mystery':mystery};reports={};bidsets={};worksets={};samples={}
    for label,p in inputs.items():
        s,ids,works,candidates,langs,keys=scan(p,label,limit);reports[label]={'counts':s,'languages':langs,'fields':keys};bidsets[label]=ids;worksets[label]=works;samples[label]=candidates;print(label,s,flush=True)
    allids=set.union(*bidsets.values());matches=set();genre_counts=collections.Counter();gstats=collections.Counter();selected_candidates={b['id'][3:] for rows in samples.values() for b in rows};candidate_genres={}
    with gzip.open(genres,'rt',encoding='utf8') as f:
        for line in f:
            gstats['rows']+=1
            try:g=json.loads(line);bid=str(g['book_id']);labels=g['genres'];assert isinstance(labels,dict)
            except (ValueError,KeyError,TypeError,AssertionError):gstats['malformed']+=1;continue
            if bid in allids:
                if bid in matches:gstats['duplicate_matching_id_rows']+=1
                matches.add(bid);genre_counts.update(labels.keys())
            if bid in selected_candidates:candidate_genres[bid]=labels
    print('genre scan',dict(gstats),'matches',len(matches),flush=True)
    chosen=[];seen=set()
    for label in ('Fantasy','Mystery'):
        for b in samples[label]:
            labels=candidate_genres.get(b['id'][3:],{})
            if b['work_id'] in seen or GENRES[label] not in labels:continue
            b['genre_labels']=json.dumps(labels,ensure_ascii=False);chosen.append(b);seen.add(b['work_id'])
            if sum(x['genre']==label for x in chosen)>=limit:break
    out=pathlib.Path(out);out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():raise FileExistsError(out)
    init(out)
    with connect(out) as c:
        for b in chosen:insert_book(c,b)
        c.execute('INSERT INTO metadata VALUES (?,?)',('dataset','UCSD Goodreads metadata only; no imported written reviews'))
        c.execute('INSERT INTO metadata VALUES (?,?)',('sampling','SHA256 seed 42; first eligible edition per work; balanced source genres; genre label verified; cross-genre dedup'))
    report={'input_files':{k:{'filename':pathlib.Path(p).name,'bytes':pathlib.Path(p).stat().st_size,'sha256':hash_file(p)} for k,p in {**inputs,'genres':genres}.items()},'book_files':reports,'cross_file_book_id_overlap':len(bidsets['Fantasy']&bidsets['Mystery']),'cross_file_work_id_overlap':len(worksets['Fantasy']&worksets['Mystery']),'unique_book_ids_union':len(allids),'genre_file':dict(gstats),'genre_join_unique_matches':len(matches),'genre_join_by_file':{k:len(v&matches) for k,v in bidsets.items()},'genre_label_counts_on_matching_rows':dict(genre_counts),'selected':dict(collections.Counter(b['genre'] for b in chosen)),'validation':validate(out),'limitations':['No written review file; text_reviews_count is only a count.','No author-name mapping; source author IDs retained.','Strict explicit English language codes exclude blank language metadata.','Sample is balanced by source genre and deduplicated by work; not representative of all Goodreads.']}
    out.with_suffix('.validation.json').write_text(json.dumps(report,indent=2),encoding='utf8');return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fantasy',required=True);p.add_argument('--mystery',required=True);p.add_argument('--genres',required=True);p.add_argument('--out',required=True);p.add_argument('--limit',type=int,default=500);a=p.parse_args();print(json.dumps(build(a.fantasy,a.mystery,a.genres,a.out,a.limit),indent=2))
