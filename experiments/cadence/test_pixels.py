import math
import unittest
import numpy as np
from osgeo import gdal
from pixels import decode, inspect, make_mask, raster_bounds, summarize

def scene(tag="a", dt="2023-07-02T10:00:00Z", bbox=None):
    return dict(id=tag,tile="39QYF",acquired_utc=dt,record_created_utc="2024-10-10T10:00:00Z",
                record_updated_utc=None,safe_product_uri="example",processing_baseline="05.00",
                boa_offset_already_applied=True,historical_actionable_utc=None,cloud_percent_tile=0,
                assets={},bbox=bbox or [53.3,22.92,54.32,23.22])

def arrays(s,w):
    nx,ny=w[2]-w[0],w[3]-w[1]
    return {a:np.full((ny,nx),v,dtype=np.float32) for a,v in {"red":.2,"nir":.4,"scl":4}.items()}

def masks(geometry):
    if geometry=="empty":
        return (53.55,23.,53.6,23.05),(5,5,10,15),np.zeros((10,5),dtype=bool)
    return (53.55,23.,53.6,23.05),(5,5,10,15),np.ones((10,5),dtype=bool)

def roster():
    return [{"properties":{"id":12},"geometry":"present"},{"properties":{"id":23},"geometry":"empty"}]

class PixelTest(unittest.TestCase):
    def test_grid_and_polygon_center_count(self):
        gdal.UseExceptions()
        a,b,c,d=raster_bounds((1100,1100,1110,1110))
        part=[[a,b],[a,d],[c,d],[c,b],[a,b]]
        ex=raster_bounds((1120,1120,1123,1122))
        e,f,g,h=ex
        other=[[e,f],[e,h],[g,h],[g,f],[e,f]]
        bounds,window,mask=make_mask(dict(type="MultiPolygon",coordinates=[[part],[other]]))
        self.assertEqual(int(mask.sum()),106)
        self.assertTrue(bounds[0]<bounds[2] and window[0]<window[2])
    def test_joint_valid_59_percent_of_whole_polygon(self):
        a=np.ones((10,10),dtype=bool);red=np.full(a.shape,.2);nir=np.full(a.shape,.4);scl=np.full(a.shape,4)
        nir.flat[:39]=np.nan;red.flat[39]=np.nan;scl.flat[40]=9
        r=summarize(a,red,nir,scl)
        self.assertEqual(r,dict(total_polygon_cells=100,valid_joint_cells=59,eligible=False))
        scl.flat[40]=7
        r=summarize(a,red,nir,scl)
        self.assertTrue(r["eligible"]);self.assertEqual(r["scl_valid_classes"]["7"],1)
        self.assertEqual(r["valid_joint_cells"],60)
    def test_nodata_offset_and_nonphysical_ratio(self):
        v=decode(np.array([0.,1000.,2000.]),0,.0001,-.1)
        self.assertTrue(math.isnan(v[0]));self.assertAlmostEqual(v[1],0.)
        v=decode(np.array([0.,2000.]),0,.0001)
        self.assertTrue(math.isnan(v[0]));self.assertAlmostEqual(v[1],.2)
        r=summarize(np.ones((1,2),dtype=bool), np.array([[-.05,0]]), np.array([[.1,0]]),np.full((1,2),4))
        self.assertEqual(r["valid_joint_cells"],0)
    def test_earliest_failure_is_unknown(self):
        def broken(s,w):
            if s["id"]=="a":raise RuntimeError("transient")
            return arrays(s,w)
        m=dict(month="2023-07",status="complete",candidates=[scene("b","2023-07-02T10:00:00.010Z"),scene()])
        z=inspect(roster(),m,534,broken,masks)
        self.assertEqual(z["raster_reads"],1)
        self.assertEqual(z["rows"][0]["status"],"unknown_raster_error")
        self.assertEqual(z["rows"][1]["status"],"unknown_grid_support")
    def test_later_after_resolved_low_coverage(self):
        def partial(s,w):
            a=arrays(s,w)
            if s["id"]=="a":a["scl"].flat[:30]=8
            return a
        m=dict(month="2023-07",status="complete",candidates=[scene("b","2023-07-02T10:00:00.010Z"),scene()])
        z=inspect(roster(),m,534,partial,masks)
        self.assertEqual(z["raster_reads"],2)
        self.assertEqual(z["rows"][0]["scene"]["id"],"b")
        self.assertEqual(z["rows"][0]["max_valid_joint_cells_seen"],20)
    def test_no_overlap_and_no_manifest_are_explicit(self):
        m=dict(month="2023-07",status="complete",candidates=[scene(bbox=[54,23,54.2,23.2])])
        self.assertEqual(inspect(roster(),m,534,arrays,masks)["rows"][0]["status"],"unknown_no_intersecting_catalog_candidate")
        m["status"]="failed"
        self.assertEqual(inspect(roster(),m,534,arrays,masks)["rows"][0]["status"],"unknown_catalogue")
if __name__=="__main__":unittest.main()
