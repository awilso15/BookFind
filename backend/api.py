import json,uuid,urllib.parse,pathlib,os,sqlite3
from .store import connect,list_books,insert_book,insert_review,seed,DEFAULT
from .engine import Index,sentiment_backend
from .validate import validate
from . import comparison
STATUSES=('Want to read','Reading','Completed')
class API:
    def __init__(self,path=DEFAULT):
        self.path=path
        if pathlib.Path(path).resolve()==(DEFAULT.parent/'research_snapshot.db').resolve():
            raise ValueError('The research snapshot is immutable. Copy it to a writable application database first.')
        seed(path);comparison.install(path)
    def handle(self,method,path,query=None,body=None):
        q=query or {}; b=body or {}; seg=path.strip('/').split('/')
        def get(k,default=''):return q.get(k,default)
        try:
            with connect(self.path) as c:
                mode=comparison.select(c,get('sentiment_model')); books=comparison.enrich(c,list_books(c),mode)
                if path=='/api/status' and method=='GET':
                    r=validate(self.path); ok=comparison.available(c); return 200,{**r,'active_model':comparison.NAME if ok else sentiment_backend()[0],'comparison_available':ok,'default_sentiment_model':'weighted' if ok else 'textblob','comparison_models':['weighted','textblob'] if ok else ['textblob']}
                if path=='/api/search' and method=='GET':
                    return 200,Index(books).rank(get('q'),get('method','bm25'),float(get('weight','.3')),get('genre'),float(get('min_rating','0')),int(get('limit','50')))
                if path=='/api/books' and method=='GET':return 200,books
                if path=='/api/books' and method=='POST':
                    fields={k:str(b.get(k,'')).strip() for k in ('title','author','description','genre')}
                    if any(not v or len(v)> (5000 if k=='description' else 200) for k,v in fields.items()):raise ValueError('All four fields required; description max 5000 characters')
                    year=int(b['year']) if b.get('year') else None
                    if year is not None and not 1<=year<=2100:raise ValueError('Invalid year')
                    if any(x['title'].casefold()==fields['title'].casefold() and x['author'].casefold()==fields['author'].casefold() for x in books):return 409,{'error':'Book already exists'}
                    bid='local-'+uuid.uuid4().hex;insert_book(c,dict(**fields,id=bid,year=year,source='local user',tags=''));return 201,{'id':bid}
                if path=='/api/library' and method=='GET':
                    status={r['book_id']:r['status'] for r in c.execute('SELECT * FROM reading_lists')};return 200,[{**x,'status':status[x['id']]} for x in books if x['id'] in status]
                if len(seg)>=3 and seg[:2]==['api','books']:
                    bid=seg[2]; book=next((x for x in books if x['id']==bid),None)
                    if not book:return 404,{'error':'Book not found'}
                    if len(seg)==3 and method=='GET':return 200,book
                    if len(seg)==4 and seg[3]=='reviews':
                        if method=='GET':return 200,comparison.reviews(c,bid,mode)
                        if method=='POST':
                            text=str(b.get('review_text','')).strip(); rating=int(b.get('rating',0))
                            if not text or len(text)>5000 or rating not in range(1,6):raise ValueError('Review text and integer rating 1–5 required')
                            if comparison.available(c):
                                return 201,comparison.insert(c,'local-'+uuid.uuid4().hex,bid,rating,text,mode)
                            # Reject mixed scoring models in a single database.
                            models={x[0] for x in c.execute('SELECT DISTINCT model FROM reviews')}
                            if models and models!={sentiment_backend()[0]}:return 409,{'error':'Stored reviews use '+', '.join(sorted(models))+'. Install/select the same sentiment model or rescore the entire database before submitting.'}
                            s=insert_review(c,'local-'+uuid.uuid4().hex,bid,rating,text,'local user');return 201,s
                    if len(seg)==4 and seg[3]=='sentiment' and method=='GET':return 200,{k:book[k] for k in ('sentiment','positive_count','neutral_count','negative_count','review_count')}
                    if len(seg)==4 and seg[3]=='similar' and method=='GET':
                        candidates=Index(books).rank(book['genre']+' '+book['description'],'tfidf',limit=10);return 200,[x for x in candidates if x['id']!=bid][:5]
                if len(seg)==3 and seg[:2]==['api','library']:
                    bid=seg[2]
                    if not any(x['id']==bid for x in books):return 404,{'error':'Book not found'}
                    if method in ('POST','PATCH'):
                        status=b.get('status');
                        if status not in STATUSES:raise ValueError('Invalid reading status')
                        c.execute('INSERT INTO reading_lists VALUES (?,?) ON CONFLICT(book_id) DO UPDATE SET status=excluded.status',(bid,status));return 200,{'status':status}
                    if method=='DELETE':c.execute('DELETE FROM reading_lists WHERE book_id=?',(bid,));return 200,{'deleted':True}
                return 404,{'error':'Endpoint not found'}
        except (ValueError,TypeError,OverflowError) as e:return 400,{'error':str(e)}
        except sqlite3.IntegrityError:return 409,{'error':'Database constraint violation'}
