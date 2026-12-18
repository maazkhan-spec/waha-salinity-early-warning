"""Offline synthetic smoke of the published commands. Never real farm data."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent

def read(p):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def write(p, header, data):
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(data)

class PilotTest(unittest.TestCase):
    def cmd(self, *args, ok=True):
        result = subprocess.run([sys.executable, str(HERE/"pilot.py"), *map(str, args)],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def test_full_flow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pairs, run = root/"pairs.csv", root/"new"
            pairs.write_text((HERE/"pairs_template.csv").read_text() +
                             "P001,B001,B002\nP002,B003,B004\nP003,B005,B006\nP004,B007,B008\n",
                             encoding="utf-8")
            self.cmd("prepare", pairs, run)
            self.cmd("prepare", pairs, run, ok=False)  # never overwrite existing keys
            private, sheet = run/"coordinator-private"/"key.csv", run/"assessor-only"/"visits.csv"
            key = {r["visit_code"]:r for r in read(private)}
            obs = read(sheet)
            header = list(obs[0])
            self.assertEqual(header, (HERE/"observations_template.csv").read_text().strip().split(","))
            self.assertEqual(len(key), 8)
            for r in obs:
                self.assertRegex(r["visit_code"], r"^V[A-F0-9]{10}$")
                self.assertFalse(any(r[h] for h in header[1:]))
                k = key[r["visit_code"]]
                flagged = k["arm"] == "flagged"
                if k["pair"] == "P004" and flagged:
                    r.update(visit_outcome="declined", permission="no")
                else:
                    value = {"P001": ("2","0"), "P002": ("0","1"),
                             "P003": ("3.5","3.5"), "P004": ("1","2")}[k["pair"]][not flagged]
                    r.update(visit_outcome="measured", permission="yes", meter_qc="pass", ec_ds_m=value)
            receipt = root/"receipt"
            write(sheet,header,obs)
            self.cmd("lock",sheet,receipt)
            report = json.loads(self.cmd("report",run,sheet,receipt))
            self.assertEqual([report[k] for k in ("complete_pairs","incomplete_pairs","positive","zero","negative")],
                             [3,1,1,1,1])
            self.assertEqual(report["median_flagged_minus_comparison_ds_m"],0)
            self.assertEqual(report["visit_outcomes"]["declined"],1)
            self.assertNotIn("visit_code", str(report))
            sheet.write_bytes(sheet.read_bytes()+b"\n")
            self.cmd("report",run,sheet,receipt,ok=False)
            for r in obs:
                r.update(visit_outcome="not_visited",permission="not_obtained",meter_qc="",ec_ds_m="")
            write(sheet,header,obs[:-1])
            self.cmd("lock",sheet,root/"empty-check")
            no = json.loads(self.cmd("report",run,sheet,root/"empty-check"))
            self.assertIsNone(no["median_flagged_minus_comparison_ds_m"])
            self.assertEqual(no["attempted_visits"],0)
            self.assertEqual(no["visit_outcomes"]["not_returned"],1)
            obs[0]["ec_ds_m"]="0"
            write(sheet,header,obs)
            self.cmd("lock",sheet,root/"invalid",ok=False)
            self.assertFalse((root/"invalid").exists())
            obs[0].update(visit_outcome="measured",permission="yes",meter_qc="pass")
            for bogus in ("", "-1", "NaN", "inf", "2500 uS/cm"):
                obs[0]["ec_ds_m"]=bogus
                write(sheet,header,obs)
                self.cmd("lock",sheet,root/"invalid",ok=False)
            obs[0]["ec_ds_m"]="0"
            obs[0]["visit_code"]=obs[1]["visit_code"]
            write(sheet,header,obs)
            self.cmd("lock",sheet,root/"invalid",ok=False)

    def test_no_cross_pair_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/"pairs.csv"
            f.write_text((HERE/"pairs_template.csv").read_text() + "P001,B001,B002\nP002,B003,B001\n")
            self.cmd("prepare",f,Path(tmp)/"new",ok=False)
            self.assertFalse((Path(tmp)/"new").exists())

if __name__ == "__main__":
    unittest.main()
