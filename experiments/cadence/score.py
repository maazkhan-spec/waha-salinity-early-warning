"""Paired holdout scorecard for dated monthly inputs. Standard library only.
See README. Deliberately not a downloader, normalizer or efficacy certificate.
"""
import argparse, calendar, csv, json, math, statistics
from collections import Counter, defaultdict
from itertools import groupby
from datetime import date
from decimal import Decimal
from pathlib import Path

START, END = date(2023,1,1), date(2026,10,31)
QUARTERS={1,4,7,10}
def parse_day(s):return date.fromisoformat(s)
def plus_three(d):
    m=(d.month+2)%12+1
    y=d.year+(d.month+2)//12
    return date(y,m,min(d.day,calendar.monthrange(y,m)[1]))
def partition(lon):
    x=Decimal(str(lon))
    if not Decimal("53.30")<=x<=Decimal("54.32"):raise ValueError("outside WAHA longitude bounds")
    band=int(x*10)
    offset=x-Decimal(band)/10
    return band%2==0 and Decimal("0.01")<=offset<=Decimal("0.09")
def require(ok,message):
    if not ok:raise ValueError(message)
def monthly_count(months):
    return sum(1 for year in range(START.year,END.year+1) for month in months if START<=date(year,month,1)<=END)
def evaluate(roster,observations):
    # Supply complete locked source roster, including training bands, without outcome filters.
    ids=set();hold={}
    for r in roster:
        k=r["block_id"]
        require(k and k not in ids,"empty/duplicate roster ID");ids.add(k)
        if not partition(r["longitude"]):continue
        cls=r["outcome"]
        require(cls in {"collapse","healthy","other","unknown"},"invalid outcome")
        event=parse_day(r["event_date"]) if r["event_date"] else None
        require((cls=="collapse")==bool(event),"unexpected or missing event date")
        hold[k]=(cls,event)
    require(bool(hold),"empty spatial holdout")
    rows=defaultdict(list); seen=set(); scenes=set()
    for r in observations:
        k=r["block_id"]
        require(k in ids,"observation missing from roster")
        if k not in hold:continue
        d=parse_day(r["acquired_date"]); ready=parse_day(r["available_date"])
        require(d<=ready and r["scene_id"].strip(),"missing provenance or availability precedes acquisition")
        require(r["kind"]=="observed","only measured observations accepted")
        key=(k,d.year,d.month)
        require(key not in seen and (k,r["scene_id"]) not in scenes,"duplicate month or scene")
        seen.add(key);scenes.add((k,r["scene_id"]))
        v=float(r["adjusted_vigour"]);cov=float(r["valid_fraction"])
        require(math.isfinite(v) and math.isfinite(cov) and 0<=cov<=1,"invalid signal/coverage")
        if START<=d<=ready<=END and cov>=.60:rows[k].append((ready,d,v))
    def arm(q):
        months=QUARTERS if q else set(range(1,13))
        early={};fp={};leads=[];count=present=eligible=0;cohorts=Counter()
        for k,(cls,event) in hold.items():
            if cls=="collapse" and not START<=event<=END:
                cohorts["events_outside_window"]+=1;continue
            cohorts[cls]+=1;eligible+=1
            seq=sorted((a,d,v) for a,d,v in rows[k] if d.month in months)
            count+=len(seq);present+=bool(seq);alert=None
            # Process at availability, not observation label. Overlapping late arrivals
            # cannot advance the clock; re-evaluate chronological prefix known that day.
            history=[]
            for ready,batch in groupby(seq,key=lambda record:record[0]):
                history.extend((d,v) for _,d,v in batch)
                ordered=sorted(history)
                if len(ordered)>=2 and all(x<.75 for _,x in ordered[-2:]):
                    alert=ready;break
            if cls=="collapse":
                early[k]=bool(alert and plus_three(alert)<=event)
                if alert:leads.append((event-alert).days)
            elif cls=="healthy":fp[k]=bool(alert)
        def ratio(n,d):return {"numerator":n,"denominator":d,"rate":n/d if d else None}
        return {"early_at_least_3_calendar_months":ratio(sum(early.values()),len(early)),
                "healthy_ever_alerted":ratio(sum(fp.values()),len(fp)),
                "median_lead_days_among_alerted_collapses":statistics.median(leads) if leads else None,
                "alerted_collapses_with_lead":len(leads),
                "usable_periods":ratio(count,eligible*monthly_count(months)),
                "blocks_with_no_usable_period":eligible-present,
                "holdout_counts":dict(cohorts)},early,fp
    q,qe,qf=arm(True);m,me,mf=arm(False)
    def discord(a,b):
        return {"quarterly_only":sum(a[k] and not b[k] for k in a),"monthly_only":sum(b[k] and not a[k] for k in a)}
    return {"scope":"retrospective paired, frozen satellite labels; not field accuracy",
            "start":str(START),"end":str(END),"roster_size":len(ids),"spatial_holdout_size":len(hold),
            "quarterly":q,"monthly":m,"paired_early":discord(qe,me),"paired_healthy_alerts":discord(qf,mf)}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("roster");p.add_argument("observations")
    a=p.parse_args()
    with open(a.roster,newline="") as r,open(a.observations,newline="") as o:
        print(json.dumps(evaluate(csv.DictReader(r),csv.DictReader(o)),indent=2,allow_nan=False))
if __name__=="__main__":main()
