import csv,json
from pathlib import Path

def rows(name):
    with open(name+'.csv',newline='') as f:
        return list(csv.DictReader(f))

def emit(name,header,body):
    with open(name+'.csv','w',newline='') as f:
        w=csv.writer(f)
        w.writerow(header.split(','))
        w.writerows(body)

program=rows('program')
people=[p for p in rows('roster') if p['state']=='ok']
rooms={r['room']:r for r in rows('rooms')}
size={s['session']:sum(s['session'] in (p['am'],p['pm']) for p in people) for s in program}
for s in program:
    if s['slot'] >= '13:00' and s['room']=='N1':
        busy={v['room'] for v in program if v['slot']==s['slot']}
        _,s['room']=min((int(r['capacity']),k) for k,r in rooms.items()
                        if k not in busy and int(r['capacity'])>=size[s['session']])
loc={s['session']:s['room'] for s in program}
emit('schedule','session,slot,room,attendees',[(s['session'],s['slot'],s['room'],size[s['session']]) for s in program])
emit('passes','person,am_room,pm_room',[(p['person'],loc[p['am']],loc[p['pm']]) for p in people])
emit('signs','building,slot,session,room',[(rooms[s['room']]['building'],s['slot'],s['session'],s['room']) for s in program])
meals={}
for p in people:
    if p['meal']!='none':
        b=rooms[loc[p['pm']]]['building']
        meals.setdefault(b,dict(veg=0,regular=0))[p['meal']]+=1
Path('meals.json').write_text(json.dumps(meals))
