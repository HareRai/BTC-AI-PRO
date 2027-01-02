"""Conditional isolated Android app-process receipt replay, never market.
Verify Java elapsedRealtimeNanos with Go CLOCK_BOOTTIME and reject-only
stock Android network time; no key/cookie material is persisted.
"""
import json,sys
from pathlib import Path
from interval_study import require, integer, drift
from receipt_replay import replay
from series_replay import replay_series


def app_replay(raw):
    require('NTS_APP_ACQUISITION_COMPLETE attempts=5 ready=false publish=false' in raw and 'NTS_APP_ACQUISITION_REFUSED' not in raw,'app acquisition not completed')
    clocks=[json.loads(l.split('NTS_APP_CLOCK ',1)[1]) for l in raw.splitlines() if l.startswith('NTS_APP_CLOCK ')]
    lines=[l.split('NTS_APP_RAW ',1)[1] for l in raw.splitlines() if l.startswith('NTS_APP_RAW ')]
    require(len(clocks)==2 and [c['phase'] for c in clocks]==['before','after'],'Java clock brackets')
    first,last=clocks
    require(first['network_id'] and first['network_id']==last['network_id'],'active network changed')
    rows=[json.loads(l) for l in lines]
    series=replay_series('\n'.join(lines),'android')
    samples=[r for r in rows if r.get('kind')=='authenticated_sample']
    for c,r in zip(clocks,(samples[0],samples[-1])):
        a,b,u,v,net=(c.get(k) for k in ('boot0_ns','boot1_ns','w0_ms','w1_ms','os_network_ms'))
        require(all(integer(x) for x in (a,b,u,v,net)) and 0<=b-a<=20_000_000 and abs((v-u)*1_000_000-(b-a))<=5_000_000,'Java network clock unavailable/discontinuous')
        require((b<=r['boot0_ns'] if c['phase']=='before' else a>=r['boot1_ns']),'Go boot coordinate outside Java bracket')
        delta0=(a-r['boot1_ns'])//1_000_000;delta1=(b-r['boot1_ns'])//1_000_000+1
        require(max(abs(delta0),abs(delta1))<=45000,'bracket not contemporaneous')
        q=replay(r);pad=drift(max(abs(delta0),abs(delta1)))+5 # reject-only read-order margin
        require(q['low_epoch_ms']+delta0-pad-250<=net<=q['high_epoch_ms']+delta1+pad+250,'OS network time disagrees')
        # Java raw wall and Go wall agree in the same boot domain.
        require(abs(u-(r['w1_ns']//1_000_000+delta0))<=10,'Java/Go raw wall conflict')
    boot_elapsed=last['boot0_ns']-first['boot0_ns']
    require(abs((last['w0_ms']-first['w0_ms'])*1_000_000-boot_elapsed)<=10_000_000,'app wall/boot discontinuity')
    require(abs((last['os_network_ms']-first['os_network_ms'])*1_000_000-boot_elapsed)<=20_000_000,'OS network clock changed')
    return {'app_process_conditional_time_consistency':True,'java_go_boot_lineage_consistent':True,'os_network_reject_only':True,**series}

if __name__=='__main__':print(json.dumps(app_replay(Path(sys.argv[1]).read_text()),indent=2))
