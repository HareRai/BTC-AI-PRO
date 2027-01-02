"""Read-only independently reproduce the isolated native queue selection.
Every fetched pair still has the unchanged original worker exact replay.
No artificial/current data; deny if any request was not actually needed."""
import json
from interval_study import require
FOUR=14400000;FLOOR=22000
OTHER={'period:1h':3600000,'period:30m':1800000,'period:15m':900000,'period:5m':300000,'period:1m':60000}
def order(names,wall,low,high):
    if len(names)<2 or names[0]!='period:4h' or wall<=0 or low<=0 or high<low:return names
    end=wall//FOUR*FOUR
    if low//FOUR*FOUR!=end or high//FOUR*FOUR!=end or max(FLOOR-(wall-end),FLOOR-(low-end))<=0:return names
    for i,k in enumerate(names[1:],1):
        step=OTHER.get(k)
        if step and all(v//step*step==end for v in (wall,low,high)):
            return [k,*names[:i],*names[i+1:]]
    return names

def audit_order(lines,target):
    step=None;queued=None;count=0;choices=[];target_deferrals=[]
    for line in lines:
        e=json.loads(line)
        if 'event' not in e and e.get('mode')=='step':step=e
        elif e.get('event')=='step':
            require(step is not None,'missing raw worker ordering receipt')
            data=json.loads(step['raw'])['data'];packet=data['packet'];fixed=data['proof']['fixed'];names=step['result']['needs']
            wall,elapsed=packet['wall'],packet['elapsed'];lo=fixed['low']+elapsed-fixed['originElapsed'];hi=fixed['high']+elapsed-fixed['originElapsed']
            require(wall==e['wall'] and elapsed==e['elapsed'] and names==e['original_needs'],'native original needs mismatch')
            expected=order(names,wall,lo,hi);require(expected==e['ordered_needs'] and sorted(expected)==sorted(names),'native exact required-set order mismatch')
            updates=packet['updates'];require(len(updates)<=1,'unexpected parallel refresh')
            if updates:
                u=updates[0];key=u['kind']+':'+u['name'];require(queued==key,'completed refresh was not the selected original need');queued=None
            selected=e['selected_refresh'];require(type(selected) is str,'incorrect selected refresh type')
            if selected:
                require(queued is None and expected and selected==expected[0],'original serialized refresh choice mismatch');queued=selected
                choices.append(dict(name=selected,wall=wall,elapsed=elapsed,original=names,ordered=expected))
                if names[0]!=selected and target<=min(wall,lo) and max(wall,hi)<target+FLOOR:
                    target_deferrals.append(choices[-1])
            require(e['pending']==(queued is not None),'native pending mismatch')
            count+=1;step=None
    require(count>20 and bool(target_deferrals),'natural target did not exercise actual settlement deferral')
    return {'actual_order_pass':True,'verified_steps':count,'actual_refresh_count':len(choices),'target_deferrals':target_deferrals,'final_pending':queued,'ready':False,'publish':False}
