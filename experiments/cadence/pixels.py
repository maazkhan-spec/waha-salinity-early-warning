"""WAHA review-only QA of first eligible SCL-screened satellite pixels."""
import argparse
import gzip
import hashlib
import json
import math
from collections import Counter
from decimal import Decimal
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr

from inventory import AOI, read_roster, timestamp

MANIFEST_PIN = "72c2a8a32ab0ab27eaf6bc6863f90ecfb189a514"
MANIFEST_SHA256 = "502fe39f2d8d79722f77600be53cf42a07c4b298449ef8bc2d780dd3490c6019"
BANDS = (534, 542)
MONTHS = ("2023-07", "2024-08")
CLEAR = (4, 5, 6, 7)  # includes SCL unclassified; not proof of cloud-free pixels.
W = round((AOI[2] - AOI[0]) / .000195)
H = round((AOI[3] - AOI[1]) / .000180)
DX = (AOI[2] - AOI[0]) / W
DY = (AOI[3] - AOI[1]) / H

def raster_bounds(window):
    x0, y0, x1, y1 = window
    return AOI[0] + x0*DX, AOI[3] - y1*DY, AOI[0] + x1*DX, AOI[3] - y0*DY

def aligned_window(bbox):
    x0, y0, x1, y1 = bbox
    return (max(0, math.floor((x0-AOI[0])/DX)), max(0, math.floor((AOI[3]-y1)/DY)),
            min(W, math.ceil((x1-AOI[0])/DX)), min(H, math.ceil((AOI[3]-y0)/DY)))

def extent(windows):
    return tuple(f(w[i] for w in windows) for i,f in enumerate((min,min,max,max)))

def intersection(a,b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]

def subset(arr, outer, inner):
    x0,y0,x1,y1=inner
    return arr[y0-outer[1]:y1-outer[1], x0-outer[0]:x1-outer[0]]

def make_mask(geometry):
    poly=ogr.CreateGeometryFromJson(json.dumps(geometry))
    x0,x1,y0,y1=poly.GetEnvelope()
    bbox=x0,y0,x1,y1
    window=aligned_window(bbox)
    left,_,_,top=raster_bounds(window)
    w,h=window[2]-window[0],window[3]-window[1]
    if w<=0 or h<=0:
        return bbox,window,np.zeros((0,0),dtype=bool)
    ll=osr.SpatialReference()
    ll.ImportFromEPSG(4326)
    ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    source=ogr.GetDriverByName("Memory").CreateDataSource("")
    layer=source.CreateLayer("polygon",srs=ll)
    f=ogr.Feature(layer.GetLayerDefn());f.SetGeometry(poly);layer.CreateFeature(f)
    target=gdal.GetDriverByName("MEM").Create("",w,h,1,gdal.GDT_Byte)
    target.SetProjection(ll.ExportToWkt())
    target.SetGeoTransform((left,DX,0,top,0,-DY))
    # Default polygon-center scan conversion. Do not clip the polygon to a particular COG.
    if gdal.RasterizeLayer(target,[1],layer,burn_values=[1])!=0:
        raise ValueError("block mask rasterization failed")
    return bbox,window,target.ReadAsArray().astype(bool)

def decode(vals, nodata, scale=1.0, offset=0.0):
    return np.where(vals==nodata, np.nan, vals)*scale+offset

def asset_to_arrays(scene, window):
    out={}
    nx,ny=window[2]-window[0],window[3]-window[1]
    for key in ("red","nir","scl"):
        meta=scene["assets"][key]
        b=(meta["raster_bands"] or [{}])[0]
        no=b.get("nodata",0)
        path=meta["href"]
        if not path.startswith("https://sentinel-cogs.s3.us-west-2.amazonaws.com/"):
            raise ValueError("unexpected COG origin")
        source=gdal.Open("/vsicurl/"+path)
        if source is None:raise ValueError("unavailable COG")
        target=gdal.Warp("",source,format="MEM",dstSRS="EPSG:4326",
                         outputBounds=raster_bounds(window),width=nx,height=ny,
                         resampleAlg="near" if key=="scl" else "average",
                         srcNodata=no,dstNodata=float("nan"),outputType=gdal.GDT_Float32,
                         warpOptions=["INIT_DEST=NO_DATA"],errorThreshold=0)
        if target is None:raise ValueError("raster warp failed")
        vals=target.ReadAsArray()
        if vals is None or vals.shape!=(ny,nx):raise ValueError("raster dimensions changed")
        # Never convert a missing DN to a finite reflectance through offset.
        out[key]=(decode(vals,no) if key=="scl"
                  else decode(vals,no,float(b["scale"]),
                              0 if scene["boa_offset_already_applied"] else float(b.get("offset",0))))
        target=source=None
    return out

def summarize(mask, red, nir, scl):
    n=int(mask.sum())
    if not n:return {"total_polygon_cells":0,"valid_joint_cells":0,"eligible":False}
    with np.errstate(invalid="ignore",divide="ignore"):
        den=nir+red
        ndvi=(nir-red)/den
    ok=(mask & np.isin(scl,CLEAR) & np.isfinite(red) & np.isfinite(nir) &
        np.isfinite(ndvi) & (den>0) & (ndvi>=-1) & (ndvi<=1))
    valid=int(ok.sum())
    result={"total_polygon_cells":n,"valid_joint_cells":valid,"eligible":valid*5>=n*3}
    if result["eligible"]:
        result["scl_valid_classes"]={str(c):int(np.sum(ok&(scl==c))) for c in CLEAR}
        result["median_raw_ndvi"]=float(np.median(ndvi[ok]))
    return result

def candidate_fields(scene):
    keys=["id","tile","acquired_utc","record_created_utc","record_updated_utc","safe_product_uri",
          "processing_baseline","boa_offset_already_applied","historical_actionable_utc","cloud_percent_tile","assets"]
    info={k:scene[k] for k in keys}
    if info["historical_actionable_utc"] is not None:
        raise ValueError("cannot certify actionability in this exercise")
    return info

def inspect(roster, month_record, band, extract=asset_to_arrays, mask_fn=make_mask):
    month=month_record["month"]
    blocks={};results={}
    for f in roster:
        key=f["properties"]["id"]
        bbox,window,mask=mask_fn(f["geometry"])
        blocks[key]=(bbox,window,mask)
        n=int(mask.sum())
        results[key]={"block_id":key,"band":band,"month":month,"status":"pending" if n else "unknown_grid_support",
                      "total_polygon_cells":n,"intersecting_attempts":0,"valid_joint_cells":None}
    if month_record["status"]!="complete":
        for r in results.values():
            if r["status"]=="pending":r["status"]="unknown_catalogue"
        return {"month":month,"band":band,"candidate_count":None,"raster_reads":0,"rows":list(results.values())}
    candidates=sorted(month_record["candidates"],key=lambda s:(timestamp(s["acquired_utc"]),s["id"]))
    reads=0
    for scene in candidates:
        pending=[i for i,(b,_,_) in blocks.items() if results[i]["status"]=="pending" and intersection(b,scene["bbox"])]
        if not pending:continue
        win=extent([blocks[i][1] for i in pending])
        reads+=1
        records=[results[i] for i in pending]
        for r in records:r["intersecting_attempts"]+=1
        try:
            a=extract(scene,win)
        except (RuntimeError,ValueError,TypeError,KeyError) as e:
            for r in records:
                r.update(status="unknown_raster_error",blocked_scene_id=scene["id"],blocked_error_type=type(e).__name__)
            continue
        for i in pending:
            _,small,mask=blocks[i]
            score=summarize(mask,*[subset(a[k],win,small) for k in ("red","nir","scl")])
            r=results[i]
            if score["eligible"]:
                r.update(score,status="usable",scene=candidate_fields(scene))
            else:
                r["max_valid_joint_cells_seen"]=max(r.get("max_valid_joint_cells_seen",0),score["valid_joint_cells"])
    for r in results.values():
        if r["status"]=="pending":
            r["status"]="unusable_below_coverage" if r["intersecting_attempts"] else "unknown_no_intersecting_catalog_candidate"
    return {"month":month,"band":band,"candidate_count":len(candidates),"raster_reads":reads,"rows":list(results.values())}

def source_months(path):
    with gzip.open(path,"rb") as f: raw=f.read()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:
        raise ValueError("scene manifest doesn't match the exact archived preflight")
    arr=json.loads(raw)["months"]
    return {r["month"]:r for r in arr}

def features_in_band(features, roster, band):
    keys={r["id"] for r in roster if r["role"]=="test" and int(Decimal(str(r["lon"]))*10)==band}
    return sorted((f for f in features if f["properties"]["id"] in keys),key=lambda x:x["properties"]["id"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("units");p.add_argument("manifest");p.add_argument("--band",type=int,required=True,choices=BANDS)
    p.add_argument("--month",required=True,choices=MONTHS)
    a=p.parse_args()
    gdal.UseExceptions()
    for k,v in {"GDAL_DISABLE_READDIR_ON_OPEN":"EMPTY_DIR","CPL_VSIL_CURL_ALLOWED_EXTENSIONS":".tif",
                "GDAL_HTTP_TIMEOUT":"20","GDAL_HTTP_MAX_RETRY":"1","GDAL_HTTP_RETRY_DELAY":"2",
                "CPL_VSIL_CURL_CACHE_SIZE":"33554432"}.items():gdal.SetConfigOption(k,v)
    roster,_=read_roster(a.units)
    fs=json.loads(Path(a.units).read_bytes())["features"]
    selected=features_in_band(fs,roster,a.band)
    if len(selected)!={534:89,542:34}[a.band]:raise ValueError("selected census band count changed")
    result=inspect(selected,source_months(a.manifest)[a.month],a.band)
    result.update(manifest_pin=MANIFEST_PIN,scope="raw SCL-screened NDVI; not normalized, actionable or farm truth",
                  gdal_release=gdal.VersionInfo("RELEASE_NAME"),counts=dict(Counter(r["status"] for r in result["rows"])))
    print(json.dumps(result,indent=2,allow_nan=False))
    
if __name__=="__main__":main()
