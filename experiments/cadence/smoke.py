"""Read actual public, off-quarter source pixels for the predeclared feasibility example.
Requires system GDAL Python bindings and numpy. Run from repo root.
"""
import json, calendar, math, subprocess, sys, urllib.parse
from datetime import datetime
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr, osr

ROOT = Path(__file__).resolve().parents[2]
URL = "https://earth-search.aws.element84.com/v1/search"
gdal.UseExceptions()
for k,v in {"GDAL_DISABLE_READDIR_ON_OPEN":"EMPTY_DIR","CPL_VSIL_CURL_ALLOWED_EXTENSIONS":".tif","GDAL_HTTP_TIMEOUT":"20","GDAL_HTTP_MAX_RETRY":"1"}.items():
    gdal.SetConfigOption(k,v)

def items(box,year,month):
    q={"collections":"sentinel-2-l2a","bbox":",".join(map(str,box)),"datetime":f"{year}-{month:02d}-01T00:00:00Z/{year}-{month:02d}-{calendar.monthrange(year,month)[1]}T23:59:59Z","limit":"100"}
    url=URL+"?"+urllib.parse.urlencode(q)
    seen={}
    while url:
        page=json.loads(subprocess.check_output(["curl","-fsSL","--max-time","35","--retry","1",url]))
        for it in page["features"]:
            sat,tile,day,version=it["id"].split("_")[:4]
            key=sat,tile,day
            if key not in seen or int(version)>int(seen[key]["id"].split("_")[3]):seen[key]=it
        url=next((x["href"] for x in page["links"] if x["rel"]=="next"),None)
    return sorted((i for i in seen.values() if i["properties"].get("eo:cloud_cover",100)<20),key=lambda i:(i["properties"]["datetime"],i["id"]))

def run(units,periods=((2024,2),(2024,3))):
    feature=next(f for f in units["features"] if f["properties"]["id"]==50)
    poly=ogr.CreateGeometryFromJson(json.dumps(feature["geometry"]))
    x0,x1,y0,y1=poly.GetEnvelope()
    ll=osr.SpatialReference();ll.ImportFromEPSG(4326);ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    target=osr.SpatialReference();target.ImportFromEPSG(32639);target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    poly.Transform(osr.CoordinateTransformation(ll,target))
    a,b,c,d=poly.GetEnvelope()
    a,c=20*math.floor(a/20),20*math.floor(c/20)
    b,d=20*math.ceil(b/20),20*math.ceil(d/20)
    ny,nx=int((d-c)/20),int((b-a)/20)
    inside=np.zeros((ny,nx),dtype=bool)
    for i,j in np.ndindex(inside.shape):
        p=ogr.Geometry(ogr.wkbPoint);p.AddPoint_2D(a+20*j+10,d-20*i-10);inside[i,j]=poly.Contains(p)
    assert inside.any()
    results=[]
    for year,month in periods:
        candidates=items((x0,y0,x1,y1),year,month)
        rec={"month":f"{year}-{month:02d}","candidate_count":len(candidates),"block_id":50,"eligible_pixels":int(inside.sum()),"selected":None}
        for it in candidates:
            prop=it["properties"];bands={}
            for key in ("red","nir","scl"):
                asset=it["assets"][key]
                ds=gdal.Warp("", "/vsicurl/"+asset["href"],format="MEM",dstSRS="EPSG:32639",outputBounds=(a,c,b,d),width=nx,height=ny,resampleAlg="near" if key=="scl" else "average",srcNodata=0,dstNodata=0,outputType=gdal.GDT_Float32)
                arr=ds.ReadAsArray();arr[arr==0]=np.nan
                if key!="scl":
                    meta=asset["raster:bands"][0]
                    arr=arr*meta["scale"]+(0 if prop.get("earthsearch:boa_offset_applied") else meta.get("offset",0))
                bands[key]=arr
            red,nir=bands["red"],bands["nir"]
            valid=inside & np.isin(bands["scl"],[4,5,6,7]) & np.isfinite(red+nir) & ((red+nir)>0)
            if valid.sum()<0.6*inside.sum():continue
            rec["selected"]={"scene_id":it["id"],"acquired":prop["datetime"],"catalog_record_created":prop.get("created"),"historical_first_availability_verified":False,"valid_pixels":int(valid.sum()),"median_raw_ndvi":float(np.median((nir[valid]-red[valid])/(nir[valid]+red[valid]))),"assets":{k:it["assets"][k]["href"] for k in bands}}
            break
        results.append(rec)
    return {"type":"archive pixel feasibility only; not alert performance", "months":results}

if __name__=="__main__":
    units=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"site/data/units.geojson"
    periods=[tuple(map(int,x.split("-"))) for x in sys.argv[2:]] or [(2024,2),(2024,3)]
    print(json.dumps(run(json.loads(units.read_text()),periods),indent=2,allow_nan=False))
