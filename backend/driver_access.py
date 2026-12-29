"""Authenticated, same-origin conductor pilot; normalized records remain authoritative."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, HTMLResponse
from pydantic import BaseModel, Field, ConfigDict
from threading import Lock

COOKIE = "salo_session"
TTL = 8 * 3600
pending_attempts = {}
attempt_lock = Lock()

def config():
    admin = os.environ.get("SALO_ADMIN_PASSWORD", "")
    review = os.environ.get("SALO_REVIEW_PASSWORD", "")
    secret = os.environ.get("SALO_SESSION_SECRET", "")
    if len(admin) < 16 or len(secret) < 32 or (review and len(review) < 16) or review == admin:
        return None
    return admin, review, secret

def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def decode(data):
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240000).hex()

def same_password(password, stored):
    try:
        return hmac.compare_digest(password_hash(password, stored.split(":")[0]), stored)
    except ValueError:
        return False

def session_stamp(value, secret):
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()

def session_token(role, driver_id, value, secret):
    body = encode(json.dumps([role, driver_id, int(time.time()) + TTL, session_stamp(value, secret)]).encode())
    return body + "." + session_stamp(body, secret)

def identity(request, db):
    cfg = config()
    if not cfg:
        return None
    admin, review, secret = cfg
    try:
        body, sig = request.cookies.get(COOKIE, "").split(".")
        if not hmac.compare_digest(sig, session_stamp(body, secret)):
            return None
        role, did, expiry, stamp = json.loads(decode(body))
        if expiry < time.time():
            return None
        if role == "admin" or role == "review":
            value = admin if role == "admin" else review
            if not value:
                return None
        elif role == "driver":
            with db() as conn:
                row = conn.execute("SELECT a.password_hash FROM driver_accounts a JOIN drivers d ON d.id=a.driver_id WHERE a.driver_id=? AND d.active=1 AND a.active=1", (did,)).fetchone()
                if not row:
                    return None
                value = row["password_hash"]
        else:
            return None
        if hmac.compare_digest(stamp, session_stamp(value, secret)):
            return (role, did)
    except (ValueError, TypeError, UnicodeError):
        pass
    return None

def same_origin(request):
    origin = request.headers.get("origin", "")
    url = urlsplit(origin)
    return url.scheme in ("http","https") and url.netloc.lower() == request.headers.get("host","").lower()

def install(app, db, frontend_path):
    def reject(code, message):
        return JSONResponse({"detail":message}, status_code=code)
    @app.middleware("http")
    async def guard(request, call_next):
        path = request.url.path
        if path == "/api/health":
            return await call_next(request)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not same_origin(request):
            return reject(403, "Origen no autorizado")
        if path in ("/login", "/api/session/login"):
            response = await call_next(request)
        else:
            if not config():
                return reject(503, "Configura el acceso seguro antes de habilitar esta rama")
            actor = identity(request, db)
            if not actor:
                return reject(401,"Inicia sesión") if path.startswith("/api/") else RedirectResponse("/login",302)
            request.state.actor = actor
            role, did = actor
            if path == "/":
                return RedirectResponse({"admin":"/admin/","review":"/review/","driver":"/conductor/"}[role],302)
            if path.startswith("/api/driver/") or path.startswith("/conductor"):
                if role != "driver":
                    return reject(403,"Acceso restringido")
            elif path.startswith("/api/driver-admin/"):
                if role != "admin":
                    return reject(403,"Acceso restringido")
            elif path == "/api/session/logout":
                pass
            elif path.startswith("/api/"):
                if role == "driver" or (role == "review" and request.method != "GET"):
                    return reject(403,"Acceso restringido")
                if path == "/api/state":
                    return reject(410,"La sincronización por sobrescritura está deshabilitada")
            elif role == "driver" or (role == "review" and not path.startswith("/review")) or (role == "admin" and not path.startswith("/admin")):
                return reject(403,"Acceso restringido")
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    class Login(BaseModel):
        user: str = Field(min_length=1,max_length=60)
        password: str = Field(min_length=1,max_length=160)

    @app.get("/login", include_in_schema=False)
    def login_page():
        head = frontend_path.read_text().split("</head>", 1)[0].replace('<script src="frontend-config.js"></script>', "")
        return HTMLResponse(head + """</head><body><header><h1>SaloCargo</h1><p>Acceso seguro · Operación de transporte</p></header><main class="wrap"><section class="card" style="max-width:460px;margin:22px auto"><h2>Inicia sesión</h2><p>Ingresa con tu cuenta de administrador, socio o conductor.</p><form id="loginForm" class="form" style="grid-template-columns:1fr"><label>Usuario<input name="user" autocomplete="username" placeholder="Tu usuario" required></label><label>Contraseña<input name="password" type="password" autocomplete="current-password" required></label><button class="primary">Ingresar</button><p id="loginMessage" role="alert"></p></form></section></main><script>document.getElementById('loginForm').onsubmit=async e=>{e.preventDefault();let f=e.target,b=f.querySelector('button'),msg=document.getElementById('loginMessage');b.disabled=true;try{let r=await fetch('/api/session/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(f)))});let data=await r.json();if(!r.ok)throw Error(data.detail);location.assign(data.next)}catch(err){msg.textContent=err.message;b.disabled=false}};</script></body></html>""")

    @app.post("/api/session/login")
    def login(item: Login, request: Request):
        cfg = config()
        if not cfg:
            raise HTTPException(503,"Acceso pendiente de configuración")
        admin, review, secret = cfg
        user = item.user.strip().lower()
        key = (request.client.host if request.client else "unknown", user)
        with attempt_lock:
            now = time.monotonic()
            if len(pending_attempts) > 10000:
                pending_attempts.clear()
            hist = [x for x in pending_attempts.get(key,[]) if now-x<600]
            if len(hist)>=10:
                raise HTTPException(429,"Espera unos minutos para volver a intentar")
            pending_attempts[key] = hist+[now]
        role, did, val = None, None, None
        if user == "admin" and hmac.compare_digest(item.password.encode(),admin.encode()):
            role, val = "admin", admin
        elif user == "socio" and review and hmac.compare_digest(item.password.encode(),review.encode()):
            role, val = "review", review
        else:
            with db() as conn:
                acct = conn.execute("SELECT a.* FROM driver_accounts a JOIN drivers d ON d.id=a.driver_id WHERE a.username=? AND a.active=1 AND d.active=1",(user,)).fetchone()
            if acct and same_password(item.password,acct["password_hash"]):
                role,did,val = "driver",acct["driver_id"],acct["password_hash"]
        if not role:
            raise HTTPException(401,"Usuario o contraseña incorrectos")
        with attempt_lock:
            pending_attempts.pop(key,None)
        resp = JSONResponse({"next":{"admin":"/admin/","review":"/review/","driver":"/conductor/"}[role]})
        # Heroku terminates HTTPS at its router. Local synthetic tests use http://localhost.
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto","").split(",")[0] == "https" or bool(os.environ.get("DATABASE_URL"))
        resp.set_cookie(COOKIE,session_token(role,did,val,secret),max_age=TTL,httponly=True,secure=secure,samesite="strict",path="/")
        return resp

    @app.post("/api/session/logout")
    def logout():
        r = JSONResponse({"next":"/login"}); r.delete_cookie(COOKIE,path="/"); return r

    def driver_id(request):
        return request.state.actor[1]

    def allowed(conn,did):
        return [dict(r) for r in conn.execute("""SELECT v.id,v.name,v.plate FROM driver_vehicles a JOIN vehicles v ON v.id=a.vehicle_id WHERE a.driver_id=? AND v.active=1 ORDER BY v.name,v.id""",(did,))]

    class AccountIn(BaseModel):
        username: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]{2,39}$")
        active: bool = True
        vehicle_ids: list[int] = Field(max_length=100)
        reset_password: bool = False

    @app.get("/api/driver-admin/accounts")
    def accounts():
        with db() as conn:
            return [dict(r) | {"vehicle_ids":[v["id"] for v in allowed(conn,r["driver_id"])]} for r in conn.execute("SELECT driver_id,username,active FROM driver_accounts ORDER BY username")]

    @app.put("/api/driver-admin/accounts/{did}")
    def account(did:int,item:AccountIn):
        if item.username in ("admin","socio"):
            raise HTTPException(422,"Usuario reservado")
        with db() as conn:
            if not conn.execute("SELECT 1 FROM drivers WHERE id=? AND active=1",(did,)).fetchone():
                raise HTTPException(404,"Conductor no activo")
            for vid in set(item.vehicle_ids):
                if not conn.execute("SELECT 1 FROM vehicles WHERE id=? AND active=1",(vid,)).fetchone():
                    raise HTTPException(422,"Vehículo no activo")
            duplicate=conn.execute("SELECT 1 FROM driver_accounts WHERE username=? AND driver_id<>?",(item.username,did)).fetchone()
            if duplicate: raise HTTPException(409,"Usuario en uso")
            old=conn.execute("SELECT password_hash FROM driver_accounts WHERE driver_id=?",(did,)).fetchone()
            password=secrets.token_urlsafe(20) if not old or item.reset_password else None
            hashed=password_hash(password) if password else old["password_hash"]
            conn.execute("INSERT INTO driver_accounts(driver_id,username,password_hash,active) VALUES(?,?,?,?) ON CONFLICT(driver_id) DO UPDATE SET username=excluded.username,password_hash=excluded.password_hash,active=excluded.active",(did,item.username,hashed,int(item.active)))
            conn.execute("DELETE FROM driver_vehicles WHERE driver_id=?",(did,))
            for vid in sorted(set(item.vehicle_ids)):
                conn.execute("INSERT INTO driver_vehicles(driver_id,vehicle_id) VALUES(?,?)",(did,vid))
        return {"driver_id":did,"username":item.username,"temporary_password":password}

    @app.get("/api/driver/profile")
    def profile(request:Request):
        did=driver_id(request)
        with db() as conn:
            name=conn.execute("SELECT name FROM drivers WHERE id=?",(did,)).fetchone()["name"]
            return {"name":name,"vehicles":allowed(conn,did)}

    def check_vehicle(conn,did,vid):
        if not any(v["id"]==vid for v in allowed(conn,did)):
            raise HTTPException(403,"Vehículo no autorizado")

    def records(conn,did,vid):
        check_vehicle(conn,did,vid)
        trips=[dict(r) for r in conn.execute("SELECT id,trip_date,origin,destination,client,freight,trip_expenses,operational_status,collection_closed FROM trips WHERE driver_id=? AND vehicle_id=? ORDER BY trip_date DESC,id",(did,vid))]
        payments=[dict(r) for r in conn.execute("SELECT p.id,p.payment_date,p.trip_id,p.payment_type,p.amount FROM payments p JOIN trips t ON t.id=p.trip_id WHERE t.driver_id=? AND t.vehicle_id=? ORDER BY p.payment_date DESC",(did,vid))]
        expenses=[dict(r) for r in conn.execute("""SELECT e.id,e.expense_date,e.trip_id,e.category,e.description,e.amount,e.paid_by,e.status,s.id AS submission_id FROM expenses e JOIN trips t ON t.id=e.trip_id LEFT JOIN driver_submissions s ON s.expense_id=e.id WHERE t.driver_id=? AND t.vehicle_id=? ORDER BY e.expense_date DESC,e.id DESC""",(did,vid))]
        submissions=[dict(r) for r in conn.execute("""SELECT s.id,s.trip_id,s.expense_date,s.category,s.description,s.amount,s.paid_by,s.status,s.review_note,s.expense_id,CASE WHEN s.image_data IS NULL THEN 0 ELSE 1 END has_photo FROM driver_submissions s JOIN trips t ON t.id=s.trip_id WHERE s.driver_id=? AND s.vehicle_id=? AND t.driver_id=? AND t.vehicle_id=? ORDER BY s.created_at DESC,s.id""",(did,vid,did,vid))]
        return {"trips":trips,"payments":payments,"expenses":expenses,"submissions":submissions}

    @app.get("/api/driver/vehicles/{vid}/records")
    def get_records(vid:int,request:Request):
        with db() as conn:
            return records(conn,driver_id(request),vid)

    class Submit(BaseModel):
        model_config = ConfigDict(extra="forbid")
        id: str = Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")
        trip_id: str = Field(min_length=1,max_length=80)
        expense_date: date
        category: str = Field(min_length=1,max_length=80)
        description: str = Field(min_length=1,max_length=400)
        amount: int = Field(gt=0,le=100000000)
        paid_by: str = Field(pattern=r"^(Banco|Caja|Conductor)$")
        notes: str = Field(default="",max_length=500)
        photo: str | None = Field(None,max_length=4200000)

    def check_photo(photo):
        if not photo: return None
        try:
            mime,encoded=photo.split(",",1)
            if mime not in ("data:image/jpeg;base64","data:image/png;base64","data:image/webp;base64"): raise ValueError()
            raw=base64.b64decode(encoded,validate=True)
            if len(raw)>3000000 or not raw: raise ValueError()
            if mime.startswith("data:image/jpeg") and not raw.startswith(b"\xff\xd8\xff"): raise ValueError()
            if mime.startswith("data:image/png") and not raw.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError()
            if mime.startswith("data:image/webp") and not (raw[:4]==b"RIFF" and raw[8:12]==b"WEBP"): raise ValueError()
        except (ValueError,TypeError):
            raise HTTPException(422,"Comprobante debe ser JPG, PNG o WebP (máximo 3 MB)")
        return photo

    @app.post("/api/driver/vehicles/{vid}/expenses",status_code=201)
    def submit(vid:int,item:Submit,request:Request):
        did=driver_id(request); image=check_photo(item.photo)
        with db() as conn:
            check_vehicle(conn,did,vid)
            trip=conn.execute("SELECT 1 FROM trips WHERE id=? AND driver_id=? AND vehicle_id=? AND operational_status='Activo'",(item.trip_id,did,vid)).fetchone()
            if not trip: raise HTTPException(403,"Viaje no autorizado o anulado")
            conn.execute("""INSERT INTO driver_submissions(id,driver_id,vehicle_id,trip_id,expense_date,category,description,amount,paid_by,notes,image_data,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
                         (item.id,did,vid,item.trip_id,item.expense_date.isoformat(),item.category.strip(),item.description.strip(),item.amount,item.paid_by,item.notes,image,str(int(time.time()))))
            row=conn.execute("SELECT driver_id,vehicle_id,trip_id,expense_date,category,description,amount,paid_by,notes,image_data,status FROM driver_submissions WHERE id=?",(item.id,)).fetchone()
            expected=(did,vid,item.trip_id,item.expense_date.isoformat(),item.category.strip(),item.description.strip(),item.amount,item.paid_by,item.notes,image)
            if not row or tuple(row[k] for k in ("driver_id","vehicle_id","trip_id","expense_date","category","description","amount","paid_by","notes","image_data"))!=expected:
                raise HTTPException(409,"Identificador de envío ya utilizado")
            return {"id":item.id,"status":row["status"]}

    @app.get("/api/driver-admin/submissions")
    def admin_submissions():
        with db() as conn:
            return [dict(r) for r in conn.execute("""SELECT s.id,s.trip_id,s.expense_date,s.category,s.description,s.amount,s.paid_by,s.notes,s.status,s.review_note,s.expense_id,d.name AS driver,v.name AS vehicle,CASE WHEN s.image_data IS NULL THEN 0 ELSE 1 END has_photo FROM driver_submissions s JOIN drivers d ON d.id=s.driver_id JOIN vehicles v ON v.id=s.vehicle_id ORDER BY CASE WHEN s.status='Pendiente' THEN 0 ELSE 1 END,s.created_at DESC""")]

    class Decision(BaseModel):
        decision: str = Field(pattern=r"^(Aprobado|Rechazado)$")
        note: str = Field(default="",max_length=500)

    @app.put("/api/driver-admin/submissions/{sid}")
    def decide(sid:str,item:Decision):
        with db() as conn:
            # Claim the transition atomically. A concurrent retry waits and then sees the final state.
            cur=conn.execute("UPDATE driver_submissions SET status=?,review_note=? WHERE id=? AND status='Pendiente'",(item.decision,item.note,sid))
            row=conn.execute("SELECT * FROM driver_submissions WHERE id=?",(sid,)).fetchone()
            if not row: raise HTTPException(404,"Solicitud no existe")
            if cur.rowcount==0:
                if row["status"]!=item.decision: raise HTTPException(409,"Solicitud ya resuelta")
                return {"status":row["status"],"expense_id":row["expense_id"]}
            if item.decision=="Rechazado": return {"status":"Rechazado","expense_id":None}
            # Use original trip and vehicle; if reassigned, return for review rather than charge the wrong driver.
            upd=conn.execute("UPDATE trips SET trip_expenses=trip_expenses+? WHERE id=? AND driver_id=? AND vehicle_id=? AND operational_status='Activo'",(row["amount"],row["trip_id"],row["driver_id"],row["vehicle_id"]))
            if upd.rowcount!=1: raise HTTPException(409,"El viaje cambió de asignación o está anulado")
            expense=conn.execute("""INSERT INTO expenses(expense_date,trip_id,category,description,amount,paid_by,status,notes) VALUES(?,?,?,?,?,?,?,?) RETURNING id""",(row["expense_date"],row["trip_id"],row["category"],row["description"],row["amount"],row["paid_by"],"Validado",row["notes"])).fetchone()["id"]
            conn.execute("UPDATE driver_submissions SET expense_id=? WHERE id=?",(expense,sid))
            return {"status":"Aprobado","expense_id":expense}

    def photo_response(row):
        if not row or not row["image_data"]: raise HTTPException(404,"No hay comprobante")
        mime,data=row["image_data"].split(",",1)
        return Response(base64.b64decode(data),media_type=mime.split(":")[1].split(";")[0],headers={"Content-Disposition":"inline","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

    @app.get("/api/driver-admin/submissions/{sid}/photo")
    def admin_photo(sid:str):
        with db() as conn: return photo_response(conn.execute("SELECT image_data FROM driver_submissions WHERE id=?",(sid,)).fetchone())

    @app.get("/api/driver/submissions/{sid}/photo")
    def driver_photo(sid:str,request:Request):
        with db() as conn:
            did=driver_id(request)
            row=conn.execute("SELECT s.image_data,s.vehicle_id FROM driver_submissions s JOIN trips t ON t.id=s.trip_id WHERE s.id=? AND s.driver_id=? AND t.driver_id=? AND t.vehicle_id=s.vehicle_id",(sid,did,did)).fetchone()
            if not row: raise HTTPException(404,"No hay comprobante")
            check_vehicle(conn,did,row["vehicle_id"])
            return photo_response(row)

    @app.get("/conductor/",include_in_schema=False)
    def driver_page():
        # Exactly the existing markup and styles, without legacy all-fleet data or scripts.
        markup=frontend_path.read_text().split("<script>",1)[0].replace('<script src="frontend-config.js"></script>', "")
        return HTMLResponse(markup + '<script src="/conductor/driver.js"></script></body></html>')

    @app.get("/conductor/driver.js",include_in_schema=False)
    def driver_js():
        return Response((frontend_path.parent/"driver.js").read_text(),media_type="application/javascript")
