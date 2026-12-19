import unittest
from inventory import HOST, URL, compact, inventory, request_window, with_coverage

def scene(day, version=0, cloud=0.0, sid=None):
    return {"type":"Feature","id":sid or f"S2A_39QYF_{day.replace('-','')}_{version}_L2A",
            "collection":"sentinel-2-l2a","bbox":[53.4,23.0,54.1,23.1],
            "assets":dict((b,{"href":f"https://example.com/{b}.tif"}) for b in ("red","nir","scl")),
            "properties":{"eo:cloud_cover":cloud,"datetime":f"{day}T05:01:03.03Z",
            "created":"2024-05-10T02:04:06Z","s2:product_uri":"S2A_MSIL2A_test.SAFE"}}
def fc(features, nxt=None):
    return {"type":"FeatureCollection","features":features,"links":[nxt] if nxt else []}

class InventoryTests(unittest.TestCase):
    def test_strict_leap_month(self):
        self.assertTrue(request_window("2024-02")[1].startswith("2024-02-29"))
        self.assertTrue(request_window("2025-02")[1].startswith("2025-02-28"))
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([scene("2024-03-01")]))
    def test_deduplicate_before_cloud_gate_and_page(self):
        link={"rel":"next","href":URL+"?next=real-looking"}
        def load(u):
            if u==link["href"]:return fc([scene("2024-02-05",1,20),scene("2024-02-16")])
            return fc([scene("2024-02-05")],link)
        result=inventory("2024-02",load)
        self.assertEqual(result["pages"],2)
        self.assertEqual(result["latest_items"],2)
        self.assertEqual(result["processing_duplicates"],1)
        self.assertEqual(result["excluded_latest_items"],{"tile_cloud_at_least_20_percent":1})
        self.assertEqual(result["candidates"][0]["id"],"S2A_39QYF_20240216_0_L2A")
        self.assertIsNone(result["candidates"][0]["historical_actionable_utc"])
        self.assertIn("s2", result["candidates"][0]["safe_product_uri"].lower())
    def test_keep_failed_distinct_from_empty(self):
        fail=with_coverage("2024-02",[],lambda _:fc([],{"rel":"next","href":"https://example.net/search"}))
        self.assertEqual(fail["status"],"failed")
        self.assertNotIn("bbox_only_possible",fail)
        good=with_coverage("2024-02",[],lambda _:fc([]))
        self.assertEqual(good["status"],"complete")
        self.assertEqual(compact(good)["candidate_count"],0)
    def test_pagination_cycles_and_repeated_items(self):
        link={"rel":"next","href":URL+"?next=cycle"}
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([],link))
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([scene("2024-02-05")],link))
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([],dict(link,method="POST")))
    def test_cloud_unknown_missing_band_and_no_bbox_hit(self):
        no_band=scene("2024-02-07");del no_band["assets"]["scl"]
        roster=[dict(id=1,lon=53.5,lat=23.05,role="test"),dict(id=2,lon=53.9,lat=23.17,role="test")]
        m=with_coverage("2024-02",roster,lambda _:fc([scene("2024-02-01",cloud=float("nan")),no_band,scene("2024-02-23")]))
        s=compact(m)
        self.assertEqual(s["candidate_count"],1)
        self.assertEqual(s["bbox_only_possible"]["test"],{"matched":1,"total":2})
        self.assertEqual(s["excluded_latest_items"],{"unknown_tile_cloud":1,"missing_https_required_asset":1})
    def test_foreign_collection_and_invalid_bboxes(self):
        obj=scene("2024-02-05"); obj["collection"]="bogus"
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([obj]))
        obj["collection"]="sentinel-2-l2a";obj["bbox"]=[1,2,0,3]
        with self.assertRaises(ValueError):inventory("2024-02",lambda _:fc([obj]))

if __name__=="__main__":unittest.main()
