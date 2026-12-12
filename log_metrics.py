import argparse
from src.memory import connect
def main():
    p=argparse.ArgumentParser(description='Log local performance metrics for a clip row ID')
    p.add_argument('id',type=int); p.add_argument('--hold3',type=float,default=0); p.add_argument('--avg-watch',type=float,default=0); p.add_argument('--replays',type=float,default=0)
    a=p.parse_args(); c=connect(); c.execute('update clips set hold3=?,avg_watch=?,replays=? where id=?',(a.hold3,a.avg_watch,a.replays,a.id)); c.commit(); c.close()
if __name__=='__main__': main()
