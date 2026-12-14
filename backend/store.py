import sqlite3, pathlib, csv, os, random, hashlib
from contextlib import contextmanager
from .engine import sentiment
ROOT=pathlib.Path(__file__).resolve().parents[1]
DEFAULT=ROOT/'data/bookfind.db'
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS books(id TEXT PRIMARY KEY,title TEXT NOT NULL,author TEXT NOT NULL,description TEXT NOT NULL,genre TEXT NOT NULL,year INTEGER,isbn TEXT,work_id TEXT,source TEXT NOT NULL,source_url TEXT,tags TEXT DEFAULT '',cover_url TEXT,author_ids TEXT,catalog_rating REAL,catalog_ratings_count INTEGER,catalog_text_reviews_count INTEGER,language_code TEXT,genre_labels TEXT);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),review_text TEXT NOT NULL,compound REAL NOT NULL CHECK(compound BETWEEN -1 AND 1),label TEXT NOT NULL,model TEXT NOT NULL,source TEXT NOT NULL,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS reading_lists(book_id TEXT PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,status TEXT NOT NULL CHECK(status IN ('Want to read','Reading','Completed')));
CREATE INDEX IF NOT EXISTS reviews_book ON reviews(book_id); CREATE INDEX IF NOT EXISTS books_genre ON books(genre);
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);'''
@contextmanager
def connect(path=DEFAULT):
    c=sqlite3.connect(path); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
    try:
        with c: yield c
    finally: c.close()
def init(path=DEFAULT):
    pathlib.Path(path).parent.mkdir(parents=True,exist_ok=True)
    with connect(path) as c:
        c.executescript(SCHEMA)
        existing={r[1] for r in c.execute('PRAGMA table_info(books)')}
        for name,kind in [('author_ids','TEXT'),('catalog_rating','REAL'),('catalog_ratings_count','INTEGER'),('catalog_text_reviews_count','INTEGER'),('language_code','TEXT'),('genre_labels','TEXT')]:
            if name not in existing:c.execute(f'ALTER TABLE books ADD COLUMN {name} {kind}')
def insert_book(c,b):
    cols=('id','title','author','description','genre','year','isbn','work_id','source','source_url','tags','cover_url','author_ids','catalog_rating','catalog_ratings_count','catalog_text_reviews_count','language_code','genre_labels')
    c.execute('INSERT INTO books('+','.join(cols)+') VALUES('+','.join('?' for _ in cols)+')',tuple(b.get(k) for k in cols))
def insert_review(c,id,book_id,rating,text,source):
    s=sentiment(text); c.execute('INSERT INTO reviews(id,book_id,rating,review_text,compound,label,model,source) VALUES(?,?,?,?,?,?,?,?)',(id,book_id,rating,text,s['compound'],s['label'],s['model'],source)); return s

def list_books(c):
    return [dict(r) for r in c.execute('''SELECT b.*, COUNT(r.id) review_count, COALESCE(b.catalog_rating,AVG(r.rating)) avg_rating, AVG(r.rating) local_avg_rating, AVG(r.compound) sentiment, SUM(CASE WHEN r.label='positive' THEN 1 ELSE 0 END) positive_count,SUM(CASE WHEN r.label='neutral' THEN 1 ELSE 0 END) neutral_count,SUM(CASE WHEN r.label='negative' THEN 1 ELSE 0 END) negative_count FROM books b LEFT JOIN reviews r ON b.id=r.book_id GROUP BY b.id ORDER BY b.id''')]

def seed(path=DEFAULT):
    init(path)
    with connect(path) as c:
        if c.execute('SELECT COUNT(*) FROM books').fetchone()[0]:return
        urls={}
        templates={5:['I loved the clever characters and engaging writing. Excellent!','A wonderful, memorable read with brilliant ideas.','Beautiful writing and a compelling plot. I highly recommend it.'],4:['Good writing and enjoyable characters, but a little slow.','An engaging and clever story with some weak moments.','A fascinating read with a strong premise.'],3:['The story was fine. Some chapters were slow, others good.','Interesting premise but the execution felt uneven.','I read it over several evenings. The structure is straightforward.'],2:['The pacing was tedious and the characters felt flat.','A disappointing plot with confusing chapters.','I wanted to like it but the writing was boring.'],1:['Awful pacing and a frustrating story. I hated it.','Terrible execution and dull characters.','Very disappointing; I would not recommend it.']}
        rng=random.Random(42)
        for i,row in enumerate(csv.reader((ROOT/'data/catalog.tsv').read_text(encoding='utf8').splitlines(),delimiter='\t'),1):
            genre,title,author,year,desc=row; bid=f'pg-{i:03}'
            url=urls.get(genre)
            if title=='Frankenstein':url='https://www.gutenberg.org/ebooks/84'
            insert_book(c,dict(id=bid,title=title,author=author,description=desc,genre=genre,year=int(year),source='Fictional portfolio demo',source_url=url,tags=''))
            # Intentionally fictional, deterministic, not intended to approximate real popularity.
            base=rng.choice([2,3,4,4,5]); ratings=[min(5,max(1,base+rng.choice([-2,-1,0,0,1,2]))) for _ in range(10)]
            for j,r in enumerate(ratings):
                text=templates[r][rng.randrange(len(templates[r]))]+f' (Demo review {j+1}.)'
                insert_review(c,f'demo-{i}-{j}',bid,r,text,'synthetic')
        c.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('dataset','fictional titles + synthetic reviews; not Goodreads'))
