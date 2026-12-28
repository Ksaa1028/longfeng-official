"""Run using python -m unittest -v. Temporary database only. No external calls."""
from tempfile import TemporaryDirectory
import unittest
from io import BytesIO
from datetime import datetime,timedelta
import secrets,sqlite3
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from fastapi.testclient import TestClient
from app import build,TZ,BASE,JOIN_END,WISH_END,START,phase

URL="https://journey.example.test"
HEAD={"origin":URL,"X-Journey":"2027"}

class TestEvent(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=datetime(2027,1,5,20,tzinfo=TZ)
        self.creds={k:secrets.token_hex(24) for k in ("ops","it")}
        self.db=self.tmp.name+"/test.db"
        self.app=build(self.db,self.creds,{URL},clock=lambda:self.now)
        self.c=TestClient(self.app,base_url=URL,headers=HEAD)

    def post(self,url,**data):
        return self.c.post(BASE+"/"+url,json=data)

    def get(self,url):
        return self.c.get(BASE+"/"+url)

    def login(self,role="ops"):
        r=self.post("login",password=self.creds[role])
        self.assertEqual(r.json(),dict(role=role))
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        self.assertIn("Secure",r.headers["set-cookie"])

    def record(self,**kwargs):
        data={"key":secrets.token_hex(16),"name":"模拟甲","phone":"13900000001","consent":True}
        return {**data,**kwargs}

    def wish(self,text="平安喜乐"):
        return self.post("wishes",wish=text,key=secrets.token_hex(16))

    def test_schedule_and_retry(self):
        self.now=START-timedelta(seconds=1)
        self.assertEqual(self.wish().status_code,409)
        self.assertEqual(self.get("status").json()["stage"],"early")
        self.now=START
        self.assertTrue(self.wish().json()["received"])
        self.now=JOIN_END-timedelta(seconds=1)
        payload=self.record(member="否")
        self.assertTrue(self.post("registrations",**payload).json()["received"])
        self.now=JOIN_END
        self.assertTrue(self.post("registrations",**payload).json()["received"])
        self.assertEqual(self.post("registrations",**self.record()).status_code,409)
        self.assertEqual(self.get("status").json()["stage"],"guide")
        self.now=WISH_END-timedelta(seconds=1)
        self.assertTrue(self.wish().json()["received"])
        self.now=WISH_END
        self.assertEqual(self.wish().status_code,409)
        self.assertEqual(phase(self.now)["stage"],"ended")

    def test_anonymous_and_invalid(self):
        self.assertEqual(self.wish("愿"*101).status_code,400)
        self.assertEqual(self.wish("   ").status_code,400)
        self.assertEqual(self.post("wishes",wish="喜乐",**self.record()).status_code,400)
        for kwargs in (dict(phone="123"),dict(consent=False),dict(name=""),dict(member="x"),dict(wish="多余")):
            self.assertEqual(self.post("registrations",**self.record(**kwargs)).status_code,400)
        self.assertEqual(self.wish("心愿"*50).status_code,200)
        with sqlite3.connect(self.db) as db:
            self.assertEqual([r[1] for r in db.execute("pragma table_info(wishes)")],["id","created","token","wish"])

    def test_auth(self):
        for url in ("summary","export/wishes","export/it","export/registrations"):
            self.assertEqual(self.get(url).status_code,401)
        r=self.c.post(BASE+"/login",json=dict(password=self.creds["ops"]),headers={"origin":"https://example.org"})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.post("login",password="wrong").status_code,401)
        self.login("it")
        self.assertEqual(self.get("summary?tab=wishes").status_code,403)
        self.assertIsNone(self.get("summary").json()["counts"]["wishes"])
        self.assertEqual(self.get("summary").json()["rows"],[])
        for kind in ("wishes","registrations"):
            self.assertEqual(self.get("export/"+kind).status_code,403)
        self.assertEqual(self.get("export/it").status_code,200)
        self.post("logout")
        self.assertEqual(self.get("summary").status_code,401)

    def test_parallel_retries_and_changed_payload(self):
        payload=self.record()
        def one(_):
            cli=TestClient(self.app,base_url=URL,headers=HEAD)
            return cli.post(BASE+"/registrations",json=payload).status_code
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(list(pool.map(one,range(8))),[200]*8)
        self.assertEqual(self.post("registrations",**{**payload,"name":"改了"}).status_code,409)
        self.login()
        self.assertEqual(self.get("summary").json()["counts"]["total"],1)

    def test_count_filter_and_pages(self):
        self.login()
        for _ in range(21):
            self.assertTrue(self.wish().json()["received"])
        self.assertEqual(len(self.get("summary?tab=wishes&page=2").json()["rows"]),1)
        self.assertTrue(self.post("registrations",**self.record(member="是")).json()["received"])
        self.now+=timedelta(days=1)
        for i,kwargs in enumerate((dict(member="否"),dict(member="不确定"),dict())):
            self.assertTrue(self.post("registrations",**self.record(phone="1390000000"+str(1+i),**kwargs)).json()["received"])
        full=self.get("summary").json()
        self.assertEqual(full["counts"],dict(wishes=21,total=4,unique=3,extra=1,members={"是":1,"否":1,"不确定":1,"未填":1}))
        self.assertNotIn("13900000001",str(full))
        self.assertNotIn("平安",str(full))
        jan=self.get("summary?start=2027-01-06&end=2027-01-06").json()
        self.assertEqual((jan["counts"]["total"],jan["counts"]["wishes"],jan["counts"]["extra"]),(3,0,0))
        self.assertEqual(self.get("summary?start=2027-01-07&end=2027-01-06").status_code,400)
        self.assertEqual(self.get("export/it?start=2027-02-30").status_code,400)

    def test_excel_separation(self):
        self.login()
        self.wish("=2+3 <测试心愿> &")
        self.post("registrations",**self.record(name="=模拟甲",member="是"))
        self.post("registrations",**self.record(name="模拟乙",member="不确定"))
        for kind in ("wishes","registrations","it"):
            r=self.get("export/"+kind)
            self.assertEqual(r.status_code,200)
            self.assertIn("no-store",r.headers["cache-control"])
            with ZipFile(BytesIO(r.content)) as z:
                self.assertIsNone(z.testzip())
                for p in z.namelist():
                    ET.fromstring(z.read(p))
                xml=z.read("xl/worksheets/sheet1.xml").decode()
                self.assertEqual("13900000001" in xml,kind!="wishes")
                self.assertEqual("模拟甲" in xml,kind=="registrations")
                self.assertEqual("测试心愿" in xml,kind=="wishes")
                self.assertNotIn("<f>=",xml)
                self.assertEqual(xml.count("<f>"),2 if kind=="it" else 0)
                self.assertIn("统计与说明",z.read("xl/workbook.xml").decode())
                if kind=="it":
                    self.assertIn("E2:E3",xml)
                    self.assertIn("请人工核对",xml)

    def test_storage_after_restart(self):
        from pathlib import Path
        with self.assertRaises(RuntimeError):
            build("relative.db", self.creds, {URL})
        with self.assertRaises(RuntimeError):
            build(Path(__file__).resolve().with_name("local-test.db"), self.creds, {URL})
        self.assertTrue(self.wish().json()["received"])
        self.assertTrue(self.post("registrations", **self.record(member="否")).json()["received"])
        self.login()
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM wishes").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM registrations").fetchone()[0], 1)
        restarted=build(self.db, self.creds, {URL}, clock=lambda:self.now)
        self.c=TestClient(restarted, base_url=URL, headers=HEAD)
        self.assertEqual(self.get("summary").status_code, 401)
        self.login()
        counts=self.get("summary").json()["counts"]
        self.assertEqual((counts["wishes"], counts["total"], counts["members"]["否"]), (1,1,1))

    def test_rate_and_secrets(self):
        for _ in range(8):
            self.post("login",password="unknown")
        self.assertEqual(self.post("login",password="unknown").status_code,429)
        with self.assertRaises(RuntimeError):
            build(self.db,{"ops":"a"*30,"it":"a"*30},{URL})

    def test_it_local_verification(self):
        from pathlib import Path
        from verify import check
        tmp=Path(self.tmp.name)
        self.login("it")
        for i in (1,1,2,3):
            self.post("registrations",**self.record(phone="1390000000"+str(i),member="是"))
        xlsx=tmp/"check.xlsx"
        xlsx.write_bytes(self.get("export/it").content)
        crm=tmp/"phones.csv"
        crm.write_text("手机号\n+8613900000001\n13900000002\n13900000002\n", encoding="utf-8")
        feedback=tmp/"return.csv"
        result=check(xlsx,crm,feedback)
        self.assertEqual(result,{"报名笔数":4,"去重手机号数":3,"已匹配":2,"未匹配":1,"需复核":1,"自报差异":1})
        back=feedback.read_text(encoding="utf-8-sig")
        self.assertNotIn("1390000000",back)
        self.assertEqual(len(back.splitlines()),5)
        self.assertRaises(FileExistsError,check,xlsx,crm,feedback)
        crm.write_text("手机号\nINVALID\n", encoding="utf-8")
        self.assertRaises(ValueError,check,xlsx,crm,tmp/"out.csv")

if __name__=="__main__":
    unittest.main()
