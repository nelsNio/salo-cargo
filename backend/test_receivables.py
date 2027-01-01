"""Synthetic receivable parity checks. No production DB, URL or settings."""
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse
from fastapi.testclient import TestClient
from backend import app as cargo


class ReceivablesTest(unittest.TestCase):
    def test_balance_filter_and_liquidation_parity(self):
        with tempfile.TemporaryDirectory() as temp:
            saved = cargo.DATABASE_URL, cargo.DB_PATH
            test_dsn = os.getenv("SALO_TEST_PG_DSN", "")
            if test_dsn:
                parsed = urlparse(test_dsn)
                if parsed.hostname not in ("127.0.0.1", "localhost") or parsed.port != 55432 or parsed.path != "/postgres":
                    raise RuntimeError("Use an empty disposable PostgreSQL instance on localhost:55432/postgres")
            cargo.DATABASE_URL, cargo.DB_PATH = test_dsn, Path(temp) / "test.db"
            try:
                cargo.init_db()
                with cargo.db() as conn:
                    self.assertEqual(conn.execute("SELECT COUNT(*) n FROM trips").fetchone()["n"], 0, "Test DB must be empty")
                self.run_fixture()
            finally:
                cargo.DATABASE_URL, cargo.DB_PATH = saved

    def run_fixture(self):
        c = TestClient(cargo.app)
        def post(path, data):
            r = c.post(path, json=data)
            self.assertEqual(r.status_code, 201, r.text)
            return r.json()
        def put(path, data):
            r = c.put(path, json=data)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()
        def get(path, **params):
            r = c.get(path, params=params)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()
        d1 = post("/api/drivers", {"name":"Conductor demo"})["id"]
        d2 = post("/api/drivers", {"name":"Otro demo"})["id"]
        v1 = post("/api/vehicles", {"name":"Vehículo demo"})["id"]
        v2 = post("/api/vehicles", {"name":"Otro vehículo"})["id"]
        base = {"origin":"Tunja", "destination":"Duitama", "trip_date":"2027-01-05",
                "freight":1000000, "trip_expenses":100000, "driver_id":d1, "vehicle_id":v1}
        specs = {
            "DEMO-A": {},
            "DEMO-B": {"collection_closed":True},
            "DEMO-C": {"operational_status":"Anulado", "driver_id":d2, "vehicle_id":v2},
            "DEMO-D": {"freight":700000, "driver_id":None, "vehicle_id":None},
            "DEMO-OLD": {"trip_date":"2026-12-31", "freight":1200000},
        }
        def code(key): return base | specs[key] | {"id":key}
        for key in specs:
            post("/api/trips", code(key))
        for key, date, kind, amount in [
            ("DEMO-A","2027-01-05","Anticipo",600000), ("DEMO-A","2027-02-01","Saldo",550000),
            ("DEMO-B","2027-01-05","Anticipo",200000), ("DEMO-OLD","2027-01-03","Saldo",800000),
        ]:
            post("/api/payments", {"trip_id":key,"payment_date":date,"payment_type":kind,"amount":amount})
        def by_id(): return {t["id"]:t for t in get("/api/trips")}
        trips = by_id()
        self.assertEqual({k:v["pending"] for k,v in trips.items()},
            {"DEMO-A":-150000,"DEMO-B":0,"DEMO-C":1000000,"DEMO-D":700000,"DEMO-OLD":400000})
        self.assertEqual(trips["DEMO-A"]["payment_status"],"Pagado")
        self.assertEqual(trips["DEMO-B"]["payment_status"],"Liquidado")
        self.assertEqual(trips["DEMO-C"]["operational_status"],"Anulado")
        self.assertEqual(trips["DEMO-C"]["payment_status"],"Pendiente")
        self.assertEqual(trips["DEMO-OLD"]["payment_status"],"Parcial")
        self.assertEqual(trips["DEMO-A"]["received"],1150000)
        self.assertEqual(trips["DEMO-A"]["net"],1050000)
        def selected(**p): return {r["id"] for r in get("/api/trips",**p)}
        self.assertEqual(selected(year=2027,month=1,payment_status="Pendiente"),{"DEMO-C","DEMO-D"})
        self.assertEqual(selected(year=2027,month=1,payment_status="Pendiente",operational_status="Anulado"),{"DEMO-C"})
        self.assertEqual(selected(year=2027,month=1,driver=str(d1),vehicle=str(v1),payment_status="Liquidado"),{"DEMO-B"})
        self.assertEqual(selected(year=2027,driver="unassigned",vehicle="unassigned"),{"DEMO-D"})
        self.assertEqual(selected(month=12),{"DEMO-OLD"})
        self.assertEqual(get("/api/receivables/summary",year=2027)["pending"],1550000)
        self.assertEqual(get("/api/receivables/summary",year=2027)["months"]["01"],1550000)
        self.assertEqual(get("/api/receivables/summary",year=2027,driver=d1,vehicle=v1)["pending"],-150000)
        self.assertEqual(get("/api/receivables/summary",year=2027,driver="unassigned")["pending"],700000)
        self.assertEqual(get("/api/receivables/summary",year=2026)["pending"],400000)
        report = get("/api/reports/2027/1")
        self.assertEqual(report["pending"],1550000)
        # January includes the collection from the December trip, not the February payment.
        self.assertEqual(sum(p["amount"] for p in report["payments"]),1600000)
        self.assertEqual(get("/api/reports/2026/12")["pending"],400000)
        self.assertEqual(len(get("/api/reports/2026/12")["payments"]),0)
        self.assertEqual(c.get("/api/trips",params={"payment_status":"INVALID"}).status_code,422)
        self.assertEqual(c.get("/api/receivables/summary",params={"year":2027,"driver":"1 OR 1=1"}).status_code,422)

        # Open a stale edit before liquidation. Saving only the note does not
        # resend collection_closed and must not reverse the intentional action.
        put("/api/trips/DEMO-B/collection",{"collection_closed":False})
        self.assertEqual(by_id()["DEMO-B"]["payment_status"],"Parcial") # advance only
        self.assertEqual(get("/api/receivables/summary",year=2027)["pending"],2350000)
        old_trip=code("DEMO-OLD")|{"notes":"Nota editada"}
        put("/api/trips/DEMO-OLD/collection",{"collection_closed":True})
        put("/api/trips/DEMO-OLD",old_trip)
        self.assertEqual(by_id()["DEMO-OLD"]["pending"],0)
        put("/api/trips/DEMO-OLD/collection",{"collection_closed":False})
        put("/api/trips/DEMO-OLD",old_trip|{"notes":"Otra nota"})
        self.assertEqual(by_id()["DEMO-OLD"]["pending"],400000)
        self.assertEqual(by_id()["DEMO-OLD"]["received"],800000)
        self.assertEqual(sum(p["amount"] for p in get("/api/reports/2027/1")["payments"]),1600000)
        self.assertEqual(len(get("/api/payments")),4)
        c.close()


if __name__ == "__main__":
    unittest.main()
