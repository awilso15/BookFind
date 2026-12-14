"""Bring a previous v0.5.x user's catalog into the expanded catalog without changing the old DB.
Run from the NEW BookFind folder: python3 -m backend.merge_catalog --previous /path/to/old/data/bookfind.db
Stop both servers first. The new database is backed up before replacement.
"""
import argparse, pathlib, shutil, sqlite3, tempfile, os, datetime
from contextlib import closing
from .store import DEFAULT,connect
from .comparison import available
from .validate import validate

def norm(s):return ' '.join(str(s or '').casefold().split())
def merge(previous, target=DEFAULT):
 previous=pathlib.Path(previous).expanduser().resolve();target=pathlib.Path(target).resolve()
 if previous==target or not previous.is_file() or not target.is_file() or previous.name=='research_snapshot.db' or target.name=='research_snapshot.db':raise ValueError('Use distinct existing writable application database paths, not the research snapshot.')
 with connect(previous) as c:
  if not available(c):raise ValueError('Previous database must be a dual-model v0.5.x database.')
  if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Previous database failed integrity check.')
 with connect(target) as c:
  if not available(c) or c.execute('SELECT COUNT(DISTINCT genre) FROM books').fetchone()[0]<6:raise ValueError('Target must be the expanded v0.5.3 database.')
 fd,tmp=tempfile.mkstemp(prefix='bookfind-migration-',suffix='.db',dir=str(target.parent));os.close(fd);tmp=pathlib.Path(tmp)
 try:
  # SQLite backup includes committed WAL data and leaves original unchanged.
  with closing(sqlite3.connect(str(previous))) as src,closing(sqlite3.connect(str(tmp))) as dst:src.backup(dst)
  with connect(tmp) as c:
   c.execute('ATTACH DATABASE ? AS expansion',(str(target),))
   ids={r[0] for r in c.execute('SELECT id FROM books')};works={r[0] for r in c.execute('SELECT work_id FROM books WHERE work_id IS NOT NULL')};titles={(norm(r[0]),norm(r[1])) for r in c.execute('SELECT title,author FROM books')}
   incoming=list(c.execute("SELECT * FROM expansion.books WHERE genre NOT IN ('Fantasy','Mystery') AND source='UCSD Goodreads metadata' ORDER BY id"));added=0;skipped=0;review_count=0
   for b in incoming:
    bid=b['id'];t=(norm(b['title']),norm(b['author']))
    if bid in ids or b['work_id'] in works or t in titles:skipped+=1;continue
    c.execute('INSERT INTO books SELECT * FROM expansion.books WHERE id=?',(bid,))
    review_count+=c.execute('INSERT INTO reviews SELECT * FROM expansion.reviews WHERE book_id=?',(bid,)).rowcount
    c.execute('INSERT INTO lr_scores SELECT s.* FROM expansion.lr_scores s JOIN expansion.reviews r ON r.id=s.review_id WHERE r.book_id=?',(bid,))
    c.execute('INSERT INTO review_provenance SELECT p.* FROM expansion.review_provenance p JOIN expansion.reviews r ON r.id=p.review_id WHERE r.book_id=?',(bid,))
    ids.add(bid);works.add(b['work_id']);titles.add(t);added+=1
   c.execute("INSERT OR REPLACE INTO metadata VALUES ('catalog_expansion','v0.5.3 migration; previous personal records preserved')")
   if not available(c) or c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Migration integrity failure.')
  result=validate(tmp)
  if not result['passed']:raise ValueError('Migration validation failed.')
  backup=target.with_name('bookfind.before-migration-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.db')
  if backup.exists():raise FileExistsError(backup)
  with closing(sqlite3.connect(str(target))) as src,closing(sqlite3.connect(str(backup))) as dst:src.backup(dst)
  # Target server must be stopped; no stale WAL may accompany the replacement.
  if pathlib.Path(str(target)+'-wal').exists() or pathlib.Path(str(target)+'-shm').exists():raise ValueError('Stop the target server and close database tools before migration.')
  os.replace(tmp,target)
  return dict(added_books=added,added_reviews=review_count,skipped_existing_or_duplicate_books=skipped,books=result['books'],reviews=result['reviews'],backup=str(backup))
 finally:
  if tmp.exists():tmp.unlink()
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--previous',required=True);a=p.parse_args();print(merge(a.previous))
