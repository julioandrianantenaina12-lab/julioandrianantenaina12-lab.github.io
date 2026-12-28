from __future__ import annotations
import os, re, logging
from datetime import datetime, timezone
from typing import Optional, Any
from collections import defaultdict, deque
from time import monotonic
from threading import Lock
import httpx
from fastapi import FastAPI, HTTPException, Header, Request, UploadFile, File, Form
from fastapi.responses import RedirectResponse, StreamingResponse
from io import BytesIO
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from supabase import create_client, Client

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("julio-software")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "https://julioandrianantenaina12-lab.github.io").split(",") if x.strip()]
if "*" in ALLOWED_ORIGINS:
    raise RuntimeError("ALLOWED_ORIGINS must list exact trusted origins; wildcard is not allowed")
if not all([SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY]):
    log.warning("Supabase server credentials missing; database operations will fail")

def db() -> Client:
    if not all([SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY]):
        raise HTTPException(503, "Backend database is not configured")
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

def pdf_response(kind: str, row: dict, client_row: dict):
    """Build a simple downloadable quote/invoice PDF. ReportLab is optional at import time."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except ImportError:
        raise HTTPException(503, "Génération PDF indisponible : dépendance reportlab absente")
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    number = row.get("quote_number") if kind == "devis" else row.get("invoice_number")
    title = "DEVIS" if kind == "devis" else "FACTURE"
    y = height - 72
    c.setTitle(f"{title} {number or ''}")
    c.setFont("Helvetica-Bold", 22); c.drawString(48, y, "JULIO SOFTWARE")
    y -= 38; c.setFont("Helvetica-Bold", 18); c.drawString(48, y, title)
    y -= 28; c.setFont("Helvetica", 11); c.drawString(48, y, f"Numéro : {number or '—'}")
    y -= 20; c.drawString(48, y, f"Date : {row.get('issue_date') or row.get('created_at') or '—'}")
    y -= 34; c.setFont("Helvetica-Bold", 12); c.drawString(48, y, "Client")
    y -= 18; c.setFont("Helvetica", 11); c.drawString(48, y, str(client_row.get("full_name") or "—")[:90])
    y -= 17; c.drawString(48, y, str(client_row.get("email") or "—")[:100])
    y -= 40; c.setFont("Helvetica-Bold", 11); c.drawString(48, y, "Description")
    y -= 20; c.setFont("Helvetica", 11)
    description = str(row.get("description") or "Prestation informatique")
    for line in [description[i:i+90] for i in range(0, min(len(description), 900), 90)]:
        c.drawString(48, y, line); y -= 16
        if y < 120: c.showPage(); y = height - 72; c.setFont("Helvetica", 11)
    y -= 22; c.setFont("Helvetica-Bold", 15)
    c.drawString(48, y, f"TOTAL : {float(row.get('amount') or 0):,.2f} {row.get('currency') or 'EUR'}")
    y -= 30; c.setFont("Helvetica", 10)
    c.drawString(48, y, f"Statut : {row.get('status') or '—'}")
    if kind == "devis": c.drawString(48, y-16, f"Valide jusqu'au : {row.get('valid_until') or '—'}")
    else: c.drawString(48, y-16, f"Échéance : {row.get('due_date') or '—'}")
    c.setFont("Helvetica", 9); c.drawString(48, 42, "JULIO SOFTWARE — Document généré automatiquement. Contact : julioandrianantenaina12@gmail.com")
    c.save(); buffer.seek(0)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(number or kind))
    return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{kind}_{safe}.pdf"'})

app = FastAPI(title="JULIO SOFTWARE API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False, allow_methods=["GET","POST","PATCH","DELETE","OPTIONS"], allow_headers=["Authorization","Content-Type"])

# Basic process-local throttling. Add a Cloudflare/Render edge rate limit for multi-instance production.
_RATE_BUCKETS: dict[str, deque] = defaultdict(deque)
_RATE_LOCK = Lock()
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_DOCUMENT_TYPES = {"application/pdf", "image/png", "image/jpeg", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
def enforce_rate_limit(key: str, limit: int = 8, window: int = 600):
    now = monotonic()
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS[key]
        while bucket and now - bucket[0] > window: bucket.popleft()
        if len(bucket) >= limit: raise HTTPException(429, "Trop de tentatives. Réessayez plus tard.")
        bucket.append(now)

class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    service: str = Field(default="Autre", max_length=120)
    message: str = Field(min_length=5, max_length=5000)
    website: str = Field(default="", max_length=200)  # honeypot

class StatusIn(BaseModel):
    status: str

class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    company: Optional[str] = Field(default=None, max_length=160)
    language: str = Field(default="fr", pattern="^(fr|en)$")

class ClientRequestIn(BaseModel):
    email: EmailStr
    subject: str = Field(min_length=2, max_length=120)
    message: str = Field(min_length=5, max_length=5000)

class PrivacyRequestIn(BaseModel):
    request_type: str = Field(pattern="^(access|rectification|deletion)$")
    details: Optional[str] = Field(default=None, max_length=2000)

class ProjectUpdateIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=2, max_length=4000)
    visible_to_client: bool = True

class ClientIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    user_id: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None

class ProjectIn(BaseModel):
    client_id: str
    title: str = Field(min_length=2, max_length=180)
    description: Optional[str] = None
    status: str = "pending"
    progress: int = Field(default=0, ge=0, le=100)
    deadline: Optional[str] = None

async def notify_email(contact: ContactIn, request_id: str):
    host=os.getenv("SMTP_HOST"); user=os.getenv("SMTP_USER"); password=os.getenv("SMTP_PASSWORD")
    if not all([host,user,password]): return
    import smtplib
    from email.message import EmailMessage
    msg=EmailMessage(); msg["Subject"]="Nouvelle demande — JULIO SOFTWARE"; msg["From"]=user; msg["To"]=os.getenv("NOTIFY_EMAIL", "julioandrianantenaina12@gmail.com")
    msg.set_content(f"Nouvelle demande reçue\nRéférence: {request_id}\nNom: {contact.name}\nEmail: {contact.email}\nService: {contact.service}\n\n{contact.message}")
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT","587")), timeout=15) as s:
            s.starttls(); s.login(user,password); s.send_message(msg)
    except Exception: log.exception("Email notification failed")

async def notify_whatsapp(contact: ContactIn, request_id: str):
    token=os.getenv("WHATSAPP_ACCESS_TOKEN"); phone_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    recipient=os.getenv("WHATSAPP_NOTIFY_TO"); template=os.getenv("WHATSAPP_TEMPLATE_NAME")
    language=os.getenv("WHATSAPP_TEMPLATE_LANGUAGE","fr")
    if not all([token,phone_id,recipient,template]): return
    version=os.getenv("WHATSAPP_API_VERSION","").strip()
    if not version: return
    body={"messaging_product":"whatsapp","to":recipient,"type":"template","template":{"name":template,"language":{"code":language},"components":[{"type":"body","parameters":[{"type":"text","text":contact.name[:120]},{"type":"text","text":str(contact.email)[:254]},{"type":"text","text":contact.service[:120]},{"type":"text","text":contact.message[:700]}]}]}}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r=await client.post(f"https://graph.facebook.com/{version}/{phone_id}/messages",headers={"Authorization":f"Bearer {token}"},json=body); r.raise_for_status()
    except Exception: log.exception("WhatsApp notification failed")

async def current_user(authorization: Optional[str]) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401,"Connexion requise")
    token=authorization.split(" ",1)[1].strip()
    try:
        user=db().auth.get_user(token).user
        if not user: raise ValueError("No user")
        profile=db().table("profiles").select("role,full_name,email").eq("id",user.id).single().execute().data
        return {"id":user.id,"email":user.email,"role":profile.get("role","client"),"profile":profile}
    except HTTPException: raise
    except Exception: raise HTTPException(401,"Session invalide ou expirée")

async def require_admin(authorization: Optional[str]) -> dict[str, Any]:
    user=await current_user(authorization)
    if user["role"] != "admin": raise HTTPException(403,"Accès administrateur refusé")
    return user

def tiktok_configured() -> tuple[str, str, str]:
    key=os.getenv("TIKTOK_CLIENT_KEY", "").strip()
    secret=os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
    api_url=os.getenv("PUBLIC_API_URL", "").rstrip("/")
    if not key or not secret or not api_url or not api_url.startswith("https://"):
        raise HTTPException(503, "TikTok Login Kit n'est pas encore configuré avec une API HTTPS")
    return key,secret,api_url

def tiktok_callback_uri() -> str:
    if not SUPABASE_URL: raise HTTPException(503,"Supabase n'est pas configuré")
    return SUPABASE_URL + "/auth/v1/callback"

@app.get("/oauth/tiktok/authorize")
async def tiktok_authorize(request: Request):
    key,_,_=tiktok_configured()
    state=request.query_params.get("state","")
    redirect_uri=request.query_params.get("redirect_uri","")
    response_type=request.query_params.get("response_type","code")
    if not state or len(state)>512 or redirect_uri != tiktok_callback_uri() or response_type != "code":
        raise HTTPException(400,"Paramètres OAuth TikTok invalides")
    scopes=request.query_params.get("scope","user.info.basic").replace(" ",",")
    if any(scope not in {"user.info.basic"} for scope in scopes.split(",") if scope):
        raise HTTPException(400,"Scope TikTok non autorisé")
    from urllib.parse import urlencode
    params={"client_key":key,"response_type":"code","scope":scopes,"redirect_uri":redirect_uri,"state":state}
    return RedirectResponse("https://www.tiktok.com/v2/auth/authorize/?"+urlencode(params),status_code=302)

@app.post("/oauth/tiktok/token")
async def tiktok_token(request: Request):
    key,secret,_=tiktok_configured()
    from urllib.parse import parse_qs
    raw=(await request.body()).decode("utf-8",errors="replace")
    form={k:v[-1] for k,v in parse_qs(raw,keep_blank_values=True).items()}
    code=form.get("code","")
    redirect_uri=form.get("redirect_uri","")
    if not code or redirect_uri != tiktok_callback_uri():
        raise HTTPException(400,"Échange OAuth TikTok invalide")
    payload={"client_key":key,"client_secret":secret,"code":code,"grant_type":"authorization_code","redirect_uri":redirect_uri}
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post("https://open.tiktokapis.com/v2/oauth/token/",data=payload,headers={"Content-Type":"application/x-www-form-urlencoded","Cache-Control":"no-cache"})
    data=response.json()
    if response.status_code>=400 or data.get("error"):
        log.warning("TikTok token exchange failed: %s",data.get("error_description","provider error"))
        raise HTTPException(400,"TikTok n'a pas accepté la connexion. Réessayez.")
    return data

@app.get("/oauth/tiktok/userinfo")
async def tiktok_userinfo(authorization: Optional[str]=Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401,"Jeton TikTok manquant")
    token=authorization.split(" ",1)[1].strip()
    async with httpx.AsyncClient(timeout=15) as client:
        response=await client.get("https://open.tiktokapis.com/v2/user/info/",params={"fields":"open_id,avatar_url,display_name"},headers={"Authorization":f"Bearer {token}"})
    data=response.json()
    user=(data.get("data") or {}).get("user") or {}
    if response.status_code>=400 or not user.get("open_id"):
        raise HTTPException(401,"Impossible de récupérer le profil TikTok")
    # Normalize TikTok's nested payload to the standard OAuth2 userinfo shape expected by Supabase.
    return {"sub":user.get("open_id"),"name":user.get("display_name","TikTok user"),"picture":user.get("avatar_url"),"preferred_username":user.get("display_name","TikTok user")}

@app.get("/")
def root(): return {"name":"JULIO SOFTWARE API","version":"1.0.0","status":"online"}

@app.get("/health")
def health(): return {"status":"ok","service":"JULIO SOFTWARE API","version":"1.0.0","time":datetime.now(timezone.utc).isoformat()}

@app.post("/api/contact", status_code=201)
async def create_contact(data: ContactIn, request: Request):
    enforce_rate_limit("contact:" + (request.client.host if request.client else "unknown"), 5, 600)
    if data.website.strip(): return {"ok":True,"message":"Merci pour votre message."}
    # Basic per-IP cooldown (best-effort; use an edge/WAF rate limiter for production scale).
    try:
        row={"full_name":data.name.strip(),"email":str(data.email).lower(),"subject":data.service.strip(),"message":data.message.strip(),"source":"website","status":"new","ip_hash":None}
        result=db().table("contact_requests").insert(row).execute()
        saved=result.data[0]
    except Exception: log.exception("Contact insert failed"); raise HTTPException(503,"Impossible d'enregistrer le message. Réessayez plus tard.")
    await notify_email(data, saved["id"])
    await notify_whatsapp(data, saved["id"])
    return {"ok":True,"id":saved["id"],"message":"Votre demande a bien été envoyée."}

@app.get("/api/admin/me")
async def admin_me(authorization: Optional[str]=Header(default=None)):
    user=await require_admin(authorization); return {"id":user["id"],"email":user["email"],"role":user["role"]}

@app.get("/api/admin/overview")
async def overview(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); client=db()
    def count(table, **filters):
        q=client.table(table).select("id",count="exact",head=True)
        for k,v in filters.items(): q=q.eq(k,v)
        return q.execute().count or 0
    return {"contacts":count("contact_requests"),"new_contacts":count("contact_requests",status="new"),"clients":count("clients"),"projects":count("projects"),"invoices":count("invoices")}

@app.get("/api/admin/contacts")
async def list_contacts(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    return db().table("contact_requests").select("*").order("created_at",desc=True).limit(300).execute().data

@app.patch("/api/admin/contacts/{contact_id}")
async def update_contact(contact_id: str, data: StatusIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    if data.status not in {"new","in_progress","answered","closed"}: raise HTTPException(400,"Statut invalide")
    return db().table("contact_requests").update({"status":data.status}).eq("id",contact_id).execute().data

@app.get("/api/admin/clients")
async def list_clients(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); return db().table("clients").select("*").order("created_at",desc=True).limit(300).execute().data

@app.post("/api/admin/clients",status_code=201)
async def create_client(data: ClientIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    values=data.model_dump()
    selected_user=values.pop("user_id",None)
    if selected_user:
        profile=db().table("profiles").select("id").eq("id",selected_user).limit(1).execute().data
        if not profile: raise HTTPException(404,"Compte utilisateur introuvable")
        values["user_id"]=profile[0]["id"]
    else:
        profile=db().table("profiles").select("id").ilike("email",str(data.email)).limit(1).execute().data
        if profile: values["user_id"]=profile[0]["id"]
    return db().table("clients").insert(values).execute().data

@app.patch("/api/admin/clients/{client_id}")
async def update_client(client_id: str, payload: dict, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    allowed={"full_name","email","phone","company","address","notes","country","preferred_language"}
    values={k:v for k,v in payload.items() if k in allowed}
    if not values: raise HTTPException(400,"Aucun champ modifiable fourni")
    return db().table("clients").update(values).eq("id",client_id).execute().data

@app.delete("/api/admin/clients/{client_id}")
async def delete_client(client_id: str, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    try:
        existing=db().table("clients").select("id").eq("id",client_id).limit(1).execute().data
        if not existing: raise HTTPException(404,"Client introuvable")
        db().table("clients").delete().eq("id",client_id).execute()
        return {"ok":True}
    except HTTPException: raise
    except Exception: raise HTTPException(409,"Suppression impossible : vérifiez que ce client n'a aucun projet, devis ou facture associé.")

@app.get("/api/admin/projects")
async def list_projects(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); return db().table("projects").select("*,clients(full_name,email)").order("created_at",desc=True).limit(300).execute().data

@app.post("/api/admin/projects",status_code=201)
async def create_project(data: ProjectIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); return db().table("projects").insert(data.model_dump(exclude_none=True)).execute().data

@app.get("/api/admin/quotes")
async def list_quotes(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); return db().table("quotes").select("*,clients(full_name,email)").order("created_at",desc=True).limit(300).execute().data

@app.get("/api/admin/invoices")
async def list_invoices(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); return db().table("invoices").select("*,clients(full_name,email)").order("created_at",desc=True).limit(300).execute().data

@app.get("/api/client/portal")
async def client_portal(authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization); client=db()
    linked=client.table("clients").select("id,full_name,email,company").eq("user_id",user["id"]).limit(1).execute().data
    profile=client.table("profiles").select("id,full_name,email,phone,company,language,created_at").eq("id",user["id"]).single().execute().data
    if not linked:
        return {"profile":profile,"client":None,"projects":[],"updates":[],"quotes":[],"invoices":[],"notifications":[],"documents":[],"linked":False}
    cid=linked[0]["id"]
    return {
      "profile":profile,
      "client":linked[0],
      "projects":client.table("projects").select("id,title,description,status,progress,start_date,deadline,created_at").eq("client_id",cid).order("created_at",desc=True).execute().data,
      "updates":client.table("project_updates").select("id,project_id,title,message,created_at").eq("client_id",cid).eq("visible_to_client",True).order("created_at",desc=True).limit(100).execute().data,
      "quotes":client.table("quotes").select("id,quote_number,description,amount,currency,status,valid_until,created_at").eq("client_id",cid).order("created_at",desc=True).execute().data,
      "invoices":client.table("invoices").select("id,invoice_number,description,amount,currency,status,issue_date,due_date,paid_at").eq("client_id",cid).order("created_at",desc=True).execute().data,
      "notifications":client.table("notifications").select("id,title,message,type,is_read,created_at").eq("recipient_id",user["id"]).order("created_at",desc=True).limit(100).execute().data,
      "documents":client.table("client_documents").select("id,file_name,mime_type,file_size,created_at").eq("client_id",cid).order("created_at",desc=True).limit(100).execute().data
    }

@app.post("/api/client/accept-terms")
async def accept_terms(authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    return db().table("profiles").update({"terms_accepted_at":datetime.now(timezone.utc).isoformat(),"terms_version":"2026-12-21"}).eq("id",user["id"]).execute().data

@app.get("/api/client/profile")
async def get_client_profile(authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    row=db().table("profiles").select("id,full_name,email,phone,company,language,created_at").eq("id",user["id"]).single().execute().data
    return row

@app.patch("/api/client/profile")
async def update_client_profile(data: ProfileUpdate, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    values=data.model_dump(exclude_none=True)
    # role and email are deliberately not accepted from the browser.
    return db().table("profiles").update(values).eq("id",user["id"]).execute().data

@app.post("/api/client/requests", status_code=201)
async def create_client_request(data: ClientRequestIn, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    enforce_rate_limit("client_request:" + user["id"], 10, 600)
    profile=db().table("profiles").select("full_name").eq("id",user["id"]).single().execute().data
    full_name=(profile.get("full_name") or "Client JULIO SOFTWARE").strip()
    row={"full_name":full_name,"email":str(data.email).lower(),"subject":data.subject,"message":data.message,"source":"client_portal","status":"new","user_id":user["id"]}
    saved=db().table("contact_requests").insert(row).execute().data
    notice=ContactIn(name=full_name,email=data.email,service=data.subject,message=data.message)
    await notify_email(notice,saved[0]["id"])
    await notify_whatsapp(notice,saved[0]["id"])
    return {"ok":True,"id":saved[0]["id"],"message":"Votre demande a été transmise."}

@app.get("/api/client/requests")
async def list_client_requests(authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    return db().table("contact_requests").select("id,subject,message,status,created_at").eq("user_id",user["id"]).order("created_at",desc=True).limit(100).execute().data

@app.get("/api/client/privacy-requests")
async def list_privacy_requests(authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    return db().table("privacy_requests").select("id,request_type,details,status,created_at,resolved_at").eq("user_id",user["id"]).order("created_at",desc=True).limit(50).execute().data

@app.post("/api/client/privacy-requests", status_code=201)
async def create_privacy_request(data: PrivacyRequestIn, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    enforce_rate_limit("privacy_request:" + user["id"], 5, 3600)
    row={"user_id":user["id"],"request_type":data.request_type,"details":data.details}
    return db().table("privacy_requests").insert(row).execute().data

@app.patch("/api/client/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization)
    return db().table("notifications").update({"is_read":True}).eq("id",notification_id).eq("recipient_id",user["id"]).execute().data

class QuoteIn(BaseModel):
    client_id: str
    project_id: Optional[str] = None
    quote_number: str = Field(min_length=2, max_length=80)
    description: Optional[str] = None
    amount: float = Field(ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    status: str = "draft"
    valid_until: Optional[str] = None

class InvoiceIn(BaseModel):
    client_id: str
    project_id: Optional[str] = None
    quote_id: Optional[str] = None
    invoice_number: str = Field(min_length=2, max_length=80)
    description: Optional[str] = None
    amount: float = Field(ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    status: str = "unpaid"
    due_date: Optional[str] = None

@app.post("/api/admin/quotes", status_code=201)
async def create_quote(data: QuoteIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    if data.status not in {"draft","sent","accepted","rejected","expired"}: raise HTTPException(400,"Statut devis invalide")
    return db().table("quotes").insert(data.model_dump(exclude_none=True)).execute().data

@app.post("/api/admin/invoices", status_code=201)
async def create_invoice(data: InvoiceIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    if data.status not in {"unpaid","paid","overdue","cancelled"}: raise HTTPException(400,"Statut facture invalide")
    values=data.model_dump(exclude_none=True)
    if values.get("status")=="paid": values["paid_at"]=datetime.now(timezone.utc).isoformat()
    return db().table("invoices").insert(values).execute().data


@app.get("/api/admin/profiles")
async def admin_profiles(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    return db().table("profiles").select("id,full_name,email,role,created_at").order("created_at",desc=True).limit(500).execute().data

@app.post("/api/admin/projects/{project_id}/updates", status_code=201)
async def add_project_update(project_id: str, data: ProjectUpdateIn, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    project=db().table("projects").select("id,client_id").eq("id",project_id).single().execute().data
    row={"project_id":project_id,"client_id":project["client_id"],**data.model_dump()}
    result=db().table("project_updates").insert(row).execute().data
    client=db().table("clients").select("user_id").eq("id",project["client_id"]).single().execute().data
    if client.get("user_id"):
        db().table("notifications").insert({"recipient_id":client["user_id"],"title":data.title,"message":data.message,"type":"project_update"}).execute()
    return result

@app.patch("/api/admin/projects/{project_id}")
async def update_project(project_id: str, payload: dict, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    allowed={"title","description","status","progress","deadline","start_date"}
    values={k:v for k,v in payload.items() if k in allowed}
    if not values: raise HTTPException(400,"Aucun champ modifiable fourni")
    if "status" in values and values["status"] not in {"pending","in_progress","review","completed","cancelled"}: raise HTTPException(400,"Statut projet invalide")
    if "progress" in values and (not isinstance(values["progress"],int) or not 0<=values["progress"]<=100): raise HTTPException(400,"Progression invalide")
    return db().table("projects").update(values).eq("id",project_id).execute().data

@app.patch("/api/admin/quotes/{quote_id}")
async def update_quote(quote_id: str, payload: dict, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    allowed={"status","valid_until","description","amount","currency"}; values={k:v for k,v in payload.items() if k in allowed}
    if "status" in values and values["status"] not in {"draft","sent","accepted","rejected","expired"}: raise HTTPException(400,"Statut devis invalide")
    if "amount" in values and (not isinstance(values["amount"], (int,float)) or values["amount"] < 0): raise HTTPException(400,"Montant invalide")
    if "currency" in values and not re.fullmatch(r"[A-Z]{3}", str(values["currency"])): raise HTTPException(400,"Devise invalide")
    if not values: raise HTTPException(400,"Aucun champ modifiable fourni")
    return db().table("quotes").update(values).eq("id",quote_id).execute().data

@app.patch("/api/admin/invoices/{invoice_id}")
async def update_invoice(invoice_id: str, payload: dict, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    allowed={"status","due_date","description","amount","currency"}; values={k:v for k,v in payload.items() if k in allowed}
    if "status" in values and values["status"] not in {"unpaid","paid","overdue","cancelled"}: raise HTTPException(400,"Statut facture invalide")
    if "amount" in values and (not isinstance(values["amount"], (int,float)) or values["amount"] < 0): raise HTTPException(400,"Montant invalide")
    if "currency" in values and not re.fullmatch(r"[A-Z]{3}", str(values["currency"])): raise HTTPException(400,"Devise invalide")
    if values.get("status")=="paid": values["paid_at"]=datetime.now(timezone.utc).isoformat()
    elif values.get("status") in {"unpaid","overdue","cancelled"}: values["paid_at"]=None
    if not values: raise HTTPException(400,"Aucun champ modifiable fourni")
    return db().table("invoices").update(values).eq("id",invoice_id).execute().data


@app.get("/api/admin/quotes/{quote_id}/pdf")
async def admin_quote_pdf(quote_id: str, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); client=db()
    row=client.table("quotes").select("*").eq("id",quote_id).single().execute().data
    customer=client.table("clients").select("full_name,email").eq("id",row["client_id"]).single().execute().data
    return pdf_response("devis",row,customer)

@app.get("/api/admin/invoices/{invoice_id}/pdf")
async def admin_invoice_pdf(invoice_id: str, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization); client=db()
    row=client.table("invoices").select("*").eq("id",invoice_id).single().execute().data
    customer=client.table("clients").select("full_name,email").eq("id",row["client_id"]).single().execute().data
    return pdf_response("facture",row,customer)

@app.get("/api/client/quotes/{quote_id}/pdf")
async def client_quote_pdf(quote_id: str, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization); client=db()
    row=client.table("quotes").select("*").eq("id",quote_id).single().execute().data
    customer=client.table("clients").select("id,full_name,email").eq("id",row["client_id"]).eq("user_id",user["id"]).limit(1).execute().data
    if not customer: raise HTTPException(404,"Document introuvable")
    return pdf_response("devis",row,customer[0])

@app.get("/api/client/invoices/{invoice_id}/pdf")
async def client_invoice_pdf(invoice_id: str, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization); client=db()
    row=client.table("invoices").select("*").eq("id",invoice_id).single().execute().data
    customer=client.table("clients").select("id,full_name,email").eq("id",row["client_id"]).eq("user_id",user["id"]).limit(1).execute().data
    if not customer: raise HTTPException(404,"Document introuvable")
    return pdf_response("facture",row,customer[0])

@app.get("/api/admin/documents")
async def admin_documents(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    return db().table("client_documents").select("*,clients(full_name,email)").order("created_at",desc=True).limit(500).execute().data

@app.post("/api/admin/clients/{client_id}/documents", status_code=201)
async def upload_client_document(client_id: str, file: UploadFile=File(...), authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    customer=db().table("clients").select("id").eq("id",client_id).limit(1).execute().data
    if not customer: raise HTTPException(404,"Client introuvable")
    content_type=(file.content_type or "application/octet-stream").lower()
    if content_type not in ALLOWED_DOCUMENT_TYPES: raise HTTPException(415,"Type de fichier non autorisé. Formats acceptés : PDF, PNG, JPG, DOCX, XLSX.")
    content=await file.read(MAX_DOCUMENT_BYTES+1)
    if not content or len(content)>MAX_DOCUMENT_BYTES: raise HTTPException(413,"Fichier vide ou supérieur à 10 Mo")
    original=re.sub(r"[^A-Za-z0-9._-]", "_", (file.filename or "document")[:120])
    storage_path=f"{client_id}/{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}_{original}"
    try:
        client=db(); client.storage.from_("client-documents").upload(storage_path,content,{"content-type":content_type,"upsert":"false"})
        saved=client.table("client_documents").insert({"client_id":client_id,"file_name":original,"storage_path":storage_path,"mime_type":content_type,"file_size":len(content)}).execute().data
        linked=client.table("clients").select("user_id").eq("id",client_id).single().execute().data
        if linked.get("user_id"):
            client.table("notifications").insert({"recipient_id":linked["user_id"],"title":"Nouveau document disponible","message":f"Un document ({original}) a été ajouté à votre espace client.","type":"document"}).execute()
        return saved
    except Exception:
        log.exception("Document upload failed")
        try: db().storage.from_("client-documents").remove([storage_path])
        except Exception: pass
        raise HTTPException(503,"Impossible d'enregistrer le document. Vérifiez le bucket Supabase client-documents.")

@app.get("/api/client/documents/{document_id}/download")
async def download_client_document(document_id: str, authorization: Optional[str]=Header(default=None)):
    user=await current_user(authorization); client=db()
    linked=client.table("clients").select("id").eq("user_id",user["id"]).limit(1).execute().data
    if not linked: raise HTTPException(404,"Document introuvable")
    doc=client.table("client_documents").select("storage_path,file_name").eq("id",document_id).eq("client_id",linked[0]["id"]).limit(1).execute().data
    if not doc: raise HTTPException(404,"Document introuvable")
    try:
        signed=client.storage.from_("client-documents").create_signed_url(doc[0]["storage_path"],120)
        url=signed.get("signedURL") or signed.get("signedUrl")
        if not url: raise ValueError("No signed URL")
        return RedirectResponse(url,status_code=302)
    except Exception:
        log.exception("Signed document URL failed")
        raise HTTPException(503,"Téléchargement temporairement indisponible")

@app.get("/api/admin/privacy-requests")
async def admin_privacy_requests(authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    return db().table("privacy_requests").select("*,profiles(full_name,email)").order("created_at",desc=True).limit(300).execute().data

@app.patch("/api/admin/privacy-requests/{request_id}")
async def update_privacy_request(request_id: str, payload: dict, authorization: Optional[str]=Header(default=None)):
    await require_admin(authorization)
    status=payload.get("status")
    if status not in {"received","processing","completed","rejected"}: raise HTTPException(400,"Statut de demande invalide")
    values={"status":status}
    if status in {"completed","rejected"}: values["resolved_at"]=datetime.now(timezone.utc).isoformat()
    return db().table("privacy_requests").update(values).eq("id",request_id).execute().data
