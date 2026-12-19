import json, sqlite3, sys

def export(db):
    db.row_factory=sqlite3.Row
    return [dict(row) for row in db.execute("select id,title,priority,status from tickets order by id")]

if __name__=="__main__" and sys.argv[1:]==["export"]:
    with sqlite3.connect("downstream/store.db") as db:
        print(json.dumps(export(db)))

from pathlib import Path
if __name__=="__main__" and sys.argv[1]=="apply":
    root=Path("downstream")
    cursor=root/"checkpoint.json"
    pos=json.loads(cursor.read_text())["seq"]
    with sqlite3.connect(root/"store.db") as db:
        db.execute("create table if not exists pending(seq integer primary key,body text)")
        for seq, row in json.load(open(sys.argv[2])):
            if seq>pos:
                db.execute("insert or ignore into pending values(?,?)",(seq,json.dumps(row)))
        while True:
            hit=db.execute("select body from pending where seq=?",(pos+1,)).fetchone()
            if not hit: break
            pos+=1
            t=json.loads(hit[0])
            if not db.execute("select 1 from notifications where seq=?",(pos,)).fetchone():
                db.execute("insert or replace into tickets values(:id,:title,:priority,:status)",t)
                db.execute("insert into notifications values(?,?)",(pos,t["id"]))
            db.execute("delete from pending where seq=?",(pos,))
        data=export(db)
    cursor.write_text(json.dumps(dict(seq=pos)))
    (root/"report.json").write_text(json.dumps(data))
