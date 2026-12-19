"""WAHA's pinned-cohort Earth Search inventory. No raster reads or accuracy estimates."""
import argparse, calendar, hashlib, json, math, re, subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from score import partition

HOST = "earth-search.aws.element84.com"
URL = f"https://{HOST}/v1/search"
COLLECTION = "sentinel-2-l2a"
AOI = (53.30, 22.92, 54.32, 23.22)
BLOB = "eec94b18a46d3dadb794e56824531b9325152569"
ROSTER_PIN = "22ff01514925bf12bdd443387a5cb63435f7f7e7"
SCENE = re.compile(r"^(S2[A-Z])_(\d\d[A-Z]{3})_(\d{8})_(\d+)_L2A$")
NEEDED = ("red", "nir", "scl")
MONTHS = [f"{y}-{m:02d}" for y in range(2017,2027) for m in range(1,13)
          if (y,m)<=(2026,10)]

def finite_box(value):
    if (not isinstance(value,list) or len(value)!=4 or
        any(type(x) not in (int,float) or not math.isfinite(x) for x in value) or
        not -180 <= value[0] < value[2] <= 180 or not -90 <= value[1] < value[3] <= 90):
        raise ValueError("invalid WGS84 bbox")
    return value

def read_roster(path):
    raw = Path(path).read_bytes()
    git = hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    if git != BLOB:
        raise ValueError("units.geojson doesn't match the pinned census blob")
    rows=[];ids=set()
    for f in json.loads(raw)["features"]:
        p=f["properties"]; k=p["id"]; lon,lat=p["lon"],p["lat"]
        if k in ids or not(AOI[0]<=lon<=AOI[2] and AOI[1]<=lat<=AOI[3]):
            raise ValueError("duplicate block or invalid coordinates")
        ids.add(k)
        x=Decimal(str(lon)); band=int(x*10); off=x-Decimal(band)/10
        role=("test" if partition(lon) else "calibration") if Decimal("0.01")<=off<=Decimal("0.09") else "buffer"
        rows.append({"id":k,"lon":lon,"lat":lat,"role":role})
    if len(rows)!=1563:
        raise ValueError("unexpected census size")
    return sorted(rows,key=lambda x:x["id"]),hashlib.sha256(raw).hexdigest()

def fetch(url):
    dest=urlsplit(url)
    if dest.scheme!="https" or dest.netloc!=HOST or dest.path!="/v1/search" or dest.fragment:
        raise ValueError("unrecognized STAC map endpoint")
    return json.loads(subprocess.check_output(
        ["curl","-fsS","--max-time","45","--retry","1","--retry-delay","1",url],
        timeout=95, stderr=subprocess.PIPE))

def request_window(month):
    year,m=map(int,month.split("-"))
    return (f"{month}-01T00:00:00Z",f"{month}-{calendar.monthrange(year,m)[1]}T23:59:59.999999Z")

def timestamp(value):
    if not isinstance(value,str) or not value.endswith("Z"):raise ValueError("expected UTC datetime")
    return datetime.fromisoformat(value.replace("Z","+00:00"))

def inventory(month, opener=fetch):
    lower,upper=request_window(month)
    first=URL+"?"+urlencode({"collections":COLLECTION,"bbox":",".join(map(str,AOI)),
                             "datetime":f"{lower}/{upper}","limit":100})
    pages=0;seen_urls=set();raw={};latest={}
    current=first
    while current:
        if current in seen_urls or pages>=100:
            raise ValueError("broken pagination (cycle or >100 pages)")
        parsed=urlsplit(current)
        if parsed.scheme!="https" or parsed.netloc!=HOST or parsed.path!="/v1/search" or parsed.fragment:
            raise ValueError("unsafe STAC pagination link")
        seen_urls.add(current)
        p=opener(current);pages+=1
        if p.get("type")!="FeatureCollection" or not isinstance(p.get("features"),list) or not isinstance(p.get("links"),list):
            raise ValueError("incomplete STAC feature collection")
        for it in p["features"]:
            key=it["id"]; props=it["properties"]; m=SCENE.fullmatch(key)
            acquired=timestamp(props["datetime"])
            if not (m and acquired.strftime("%Y%m%d")==m[3] and timestamp(lower)<=acquired<=timestamp(upper)
                    and it["collection"]==COLLECTION):
                raise ValueError("unexpected scene identity, day or collection")
            if key in raw:raise ValueError("repeated item ID across pages")
            raw[key]=it
            uniq=m[1],m[2],m[3]
            if uniq not in latest or int(m[4])>latest[uniq][0]:latest[uniq]=(int(m[4]),key)
        nxt=[l for l in p["links"] if l.get("rel")=="next"]
        if len(nxt)>1 or (nxt and (nxt[0].get("method","GET")!="GET" or
                                   not isinstance(nxt[0].get("href"),str) or not nxt[0]["href"])):
            raise ValueError("unsupported pagination link")
        current=nxt[0]["href"] if nxt else None

    scenes=[];reasons=Counter()
    for _,sid in sorted(latest.values(),key=lambda x:(raw[x[1]]["properties"]["datetime"],x[1])):
        it=raw[sid];p=it["properties"]
        c=p.get("eo:cloud_cover")
        if type(c) not in (int,float) or not math.isfinite(c) or not 0<=c<=100:
            reasons["unknown_tile_cloud"]+=1;continue
        if c>=20:
            reasons["tile_cloud_at_least_20_percent"]+=1;continue
        box=finite_box(it["bbox"])
        if box[2]<AOI[0] or box[0]>AOI[2] or box[3]<AOI[1] or box[1]>AOI[3]:
            raise ValueError("STAC scene bbox does not meet AOI")
        assets={}
        for name in NEEDED:
            a=it.get("assets",{}).get(name,{})
            href=a.get("href")
            if not isinstance(href,str) or urlsplit(href).scheme!="https":break
            assets[name]={"href":href,"raster_bands":a.get("raster:bands")}
        if len(assets)!=len(NEEDED):
            reasons["missing_https_required_asset"]+=1;continue
        scenes.append({"id":sid,"tile":SCENE.fullmatch(sid)[2],"acquired_utc":p["datetime"],
                       "record_created_utc":p.get("created"),"record_updated_utc":p.get("updated"),
                       "historical_actionable_utc":None,"safe_product_uri":p.get("s2:product_uri"),
                       "processing_baseline":p.get("s2:processing_baseline"),
                       "boa_offset_already_applied":p.get("earthsearch:boa_offset_applied"),
                       "cloud_percent_tile":c,"bbox":box,"assets":assets})
    return {"month":month,"query_window":[lower,upper],"status":"complete","pages":pages,
            "raw_items":len(raw),"processing_duplicates":len(raw)-len(latest),
            "latest_items":len(latest),"excluded_latest_items":dict(sorted(reasons.items())),
            "candidates":scenes}

def with_coverage(month, roster, opener=fetch):
    try:
        m=inventory(month,opener)
    except (ValueError,KeyError,TypeError,AttributeError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
        return {"month":month,"query_window":request_window(month),"status":"failed","error_type":type(e).__name__}
    roles=Counter(x["role"] for x in roster)
    hits=Counter()
    boxes={tuple(x["bbox"]) for x in m["candidates"]}
    for pt in roster:
        if any(a<=pt["lon"]<=c and b<=pt["lat"]<=d for a,b,c,d in boxes):hits[pt["role"]]+=1
    m["bbox_only_possible"]={r:{"matched":hits[r],"total":roles[r]} for r in sorted(roles)}
    return m

def compact(month):
    if month["status"]!="complete":return month
    m={k:v for k,v in month.items() if k!="candidates"}
    m["candidate_count"]=len(month["candidates"])
    m["candidate_tiles"]=sorted({x["tile"] for x in month["candidates"]})
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("units_geojson");p.add_argument("--mode",choices=["preflight","full"],default="preflight")
    p.add_argument("--month",action="append",metavar="YYYY-MM",help="repeat 2017-01 through 2026-10; supersedes mode")
    p.add_argument("--workers",type=int,choices=range(1,7),default=4)
    p.add_argument("--summary-only",action="store_true")
    a=p.parse_args()
    if a.month and any(m not in MONTHS for m in a.month):p.error("--month must be zero-padded YYYY-MM within 2017-01 through 2026-10")
    roster,sha256=read_roster(a.units_geojson)
    periods=sorted(set(a.month)) if a.month else (MONTHS if a.mode=="full" else sorted({MONTHS[0], MONTHS[-1]} | {MONTHS[i*12+(i%10)] for i in range(10)}))
    with ThreadPoolExecutor(a.workers) as pool:
        rows=list(pool.map(lambda month:with_coverage(month,roster),periods))
    good=[r for r in rows if r["status"]=="complete"]
    counts=Counter(r["role"] for r in roster)
    print(json.dumps({"scope":"STAC candidate inventory, not block-pixel availability or warning quality",
          "generated_utc":datetime.now(timezone.utc).isoformat(),"census_source_ref":ROSTER_PIN,
          "census_blob":BLOB,"census_sha256":sha256,"census_roles":dict(counts),
          "total_designed_months":len(MONTHS),"requested":len(rows),"completed":len(good),
          "failed":len(rows)-len(good),"complete_empty":sum(not r["candidates"] for r in good),
          "months":[compact(m) for m in rows] if a.summary_only else rows},indent=2,allow_nan=False))
    return int(len(rows)!=len(good))

if __name__=="__main__":
    raise SystemExit(main())
