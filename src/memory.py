import sqlite3
from pathlib import Path
DB=Path('state/history.db')
def connect():
    DB.parent.mkdir(parents=True,exist_ok=True); c=sqlite3.connect(DB)
    c.execute('create table if not exists clips(id integer primary key, hook text, catchphrase_id text, hold3 real default 0, avg_watch real default 0, replays real default 0, created text default current_timestamp)')
    return c
def recent(limit=20):
    c=connect(); rows=c.execute('select hook,catchphrase_id from clips order by id desc limit ?', (limit,)).fetchall(); c.close(); return rows
def winner_summary():
    c=connect(); rows=c.execute('select hook,catchphrase_id,hold3,avg_watch,replays from clips order by (hold3+avg_watch/60+replays*0.2) desc limit 5').fetchall(); c.close()
    return '; '.join(f'{h or ""} [{cf or "none"}; hold {ho:.2f}, watch {aw:.1f}s, replays {rp:.1f}]' for h,cf,ho,aw,rp in rows) or 'No performance history yet.'
def record(hook,phrase):
    c=connect(); c.execute('insert into clips(hook,catchphrase_id) values(?,?)',(hook,phrase)); c.commit(); c.close()
