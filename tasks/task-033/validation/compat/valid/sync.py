import json, sqlite3, sys

def export(db):
    db.row_factory=sqlite3.Row
    return [dict(row) for row in db.execute("select id,title,priority,status from tickets order by id")]

if __name__=="__main__" and sys.argv[1:]==["export"]:
    with sqlite3.connect("downstream/store.db") as db:
        print(json.dumps(export(db)))
