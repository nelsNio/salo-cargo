"""No production settings or database are used in these tests."""
import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from backend import app as cargo

class DriverIntegration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.saved=(cargo.DATABASE_URL,cargo.DB_PATH)
        cargo.DATABASE_URL="";cargo.DB_PATH=Path(self.temp.name)/"test.db"
        self.saved_env={k:os.environ.get(k) for k in ("SALO_ADMIN_PASSWORD","SALO_REVIEW_PASSWORD","SALO_SESSION_SECRET","DATABASE_URL")}
        os.environ.update(SALO_ADMIN_PASSWORD="test-admin-password-only",SALO_REVIEW_PASSWORD="test-review-password-only",SALO_SESSION_SECRET="test-session-secret-not-real-123456")
        os.environ.pop("DATABASE_URL",None)
        cargo.init_db()
        self.admin=self.client();self.login(self.admin,"admin","test-admin-password-only")
        self.driver=self.client();self.other=self.client();self.partner=self.client()
        self.login(self.partner,"socio","test-review-password-only")
        self.d1=self.post(self.admin,"/api/drivers",{"name":"Conductor demo"}).json()["id"]
        self.d2=self.post(self.admin,"/api/drivers",{"name":"Conductor ajeno"}).json()["id"]
        self.v1=self.post(self.admin,"/api/vehicles",{"name":"Vehículo demo"}).json()["id"]
        self.v2=self.post(self.admin,"/api/vehicles",{"name":"Vehículo ajeno"}).json()["id"]
        for did,uid,vid,client in ((self.d1,"demo",self.v1,self.driver),(self.d2,"other",self.v2,self.other)):
            a=self.put(self.admin,f"/api/driver-admin/accounts/{did}",{"username":uid,"vehicle_ids":[vid]})
            self.assertEqual(a.status_code,200,a.text)
            self.login(client,uid,a.json()["temporary_password"])
        for id,did,vid in (("M-DEMO",self.d1,self.v1),("M-OTRO",self.d2,self.v2)):
            r=self.post(self.admin,"/api/trips/bundle",{"trip":{"id":id,"trip_date":"2026-10-31","origin":"Tunja","destination":"Duitama","driver_id":did,"vehicle_id":vid,"freight":1200000,"trip_expenses":100000},"payments":[],"expenses":[{"category":"ACPM","description":"Combustible demo","amount":100000}]})
            self.assertEqual(r.status_code,201,r.text)
            self.assertEqual(self.post(self.admin,"/api/payments",{"payment_date":"2026-11-01","trip_id":id,"payment_type":"Saldo","amount":1000000}).status_code,201)
    def tearDown(self):
        for c in (self.admin,self.driver,self.other,self.partner):c.close()
        cargo.DATABASE_URL,cargo.DB_PATH=self.saved
        for k,v in self.saved_env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        self.temp.cleanup()
    def client(self):return TestClient(cargo.app,base_url="http://testserver",headers={"Origin":"http://testserver"})
    def post(self,c,url,data):return c.post(url,json=data)
    def put(self,c,url,data):return c.put(url,json=data)
    def login(self,c,user,pwd):self.assertEqual(self.post(c,"/api/session/login",{"user":user,"password":pwd}).status_code,200)
    def submit(self,ident="fictional12345678",**kwargs):
        x={"id":ident,"trip_id":"M-DEMO","expense_date":"2026-11-01","category":"Peajes","description":"Peaje demo","amount":38500,"paid_by":"Conductor"}|kwargs
        return self.post(self.driver,f"/api/driver/vehicles/{self.v1}/expenses",x)
    def test_scope_and_no_backdoor(self):
        anon=self.client()
        for path in ("/api/trips","/api/state","/api/drivers","/api/expenses","/api/reports/2026/11","/api/driver/profile","/api/driver-admin/accounts"):
            self.assertEqual(anon.get(path).status_code,401,path)
            self.assertEqual(self.driver.get(path).status_code,403,path) if path!="/api/driver/profile" else None
        self.assertEqual(self.driver.get(f"/api/driver/vehicles/{self.v2}/records").status_code,403)
        self.assertEqual(self.partner.get("/api/driver-admin/submissions").status_code,403)
        self.assertEqual(self.put(self.partner,"/api/trips/M-DEMO",{}).status_code,403)
        self.assertEqual(self.admin.put("/api/state",json={}).status_code,410)
        self.assertEqual(self.driver.get("/admin/",follow_redirects=False).status_code,403)
        self.assertEqual(self.submit(trip_id="M-OTRO").status_code,403)
        self.assertEqual(self.driver.get(f"/api/driver/vehicles/{self.v1}/records").json()["trips"][0]["id"],"M-DEMO")
        self.assertEqual(self.admin.post("/api/session/logout",json={},headers={"Origin":"https://unrelated.example"}).status_code,403)
    def test_posted_once_across_months(self):
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.submit(amount=555).status_code,409)
        base=self.driver.get(f"/api/driver/vehicles/{self.v1}/records").json()
        self.assertEqual(base["trips"][0]["trip_expenses"],100000)
        path="/api/driver-admin/submissions/fictional12345678"
        first=self.put(self.admin,path,{"decision":"Aprobado"}).json()
        self.assertEqual(first,self.put(self.admin,path,{"decision":"Aprobado"}).json())
        self.assertEqual(self.put(self.admin,path,{"decision":"Rechazado"}).status_code,409)
        final=self.driver.get(f"/api/driver/vehicles/{self.v1}/records").json()
        self.assertEqual(final["trips"][0]["trip_expenses"],138500)
        self.assertEqual(len([x for x in final["expenses"] if x["submission_id"]]),1)
        self.assertEqual(sum(x["amount"] for x in final["expenses"] if x["expense_date"]=="2026-11-01"),38500)
        self.assertEqual(self.put(self.admin,f"/api/expenses/{first['expense_id']}",{"expense_date":"2026-11-01","trip_id":"M-DEMO","category":"Peajes","description":"test","amount":10}).status_code,409)
        self.assertEqual(self.admin.delete("/api/trips/M-DEMO").status_code,409)
        cargo.init_db()
        self.assertEqual(self.driver.get(f"/api/driver/vehicles/{self.v1}/records").json()["trips"][0]["trip_expenses"],138500)
    def test_reject_and_revoke(self):
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.put(self.admin,"/api/driver-admin/submissions/fictional12345678",{"decision":"Rechazado","note":"Duplicado"}).status_code,200)
        self.assertEqual(self.driver.get(f"/api/driver/vehicles/{self.v1}/records").json()["trips"][0]["trip_expenses"],100000)
        self.assertEqual(self.put(self.admin,f"/api/driver-admin/accounts/{self.d1}",{"username":"demo","vehicle_ids":[]}).status_code,200)
        self.assertEqual(self.driver.get(f"/api/driver/vehicles/{self.v1}/records").status_code,403)
    def test_photo_private(self):
        photo="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLttAAAAABJRU5ErkJggg=="
        self.assertEqual(self.submit(photo=photo).status_code,201)
        self.assertEqual(self.other.get("/api/driver/submissions/fictional12345678/photo").status_code,404)
        self.assertEqual(self.driver.get("/api/driver/submissions/fictional12345678/photo").headers["content-type"],"image/png")
        self.assertEqual(self.admin.get("/api/driver-admin/submissions/fictional12345678/photo").status_code,200)
        self.assertEqual(self.submit(ident="testingwrongformat",photo="data:image/svg+xml;base64,AAAA").status_code,422)

if __name__=="__main__":unittest.main()
