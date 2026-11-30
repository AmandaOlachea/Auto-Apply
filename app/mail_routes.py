from fastapi import APIRouter, Body, Request
from fastapi.responses import HTMLResponse
from . import auth, db, mail
from .workflow import lock_user

router = APIRouter(prefix="/api/v1/mail")


@router.post("/connect")
def connect(request: Request):
    s = auth.identity(request)
    with db.transaction() as c:
        lock_user(c, s["user_id"])
        return {"url": mail.begin(c, s)}


@router.get("/callback")
def landing():
    # Strict cookies return on the same-origin fetch after top-level OAuth navigation.
    return HTMLResponse(
        """<!doctype html><html lang="en"><meta charset="utf-8"><title>Connect mailbox</title><main><h1>Connect read-only mailbox</h1><p id="status">Confirm this mailbox connection for your AutoApply account.</p><button id="finish">Finish connection</button></main><script>
    const params=new URLSearchParams(location.search);history.replaceState({},'',location.pathname);
    document.querySelector('#finish').onclick=async function(){this.disabled=true;try{
      const session=await fetch('/api/v1/state').then(r=>r.json());
      const reply=await fetch('/api/v1/mail/finish',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':session.csrf},body:JSON.stringify({code:params.get('code'),state:params.get('state')})});
      if(!reply.ok)throw Error(); location.replace('/#interview-tracker');
    }catch(e){document.querySelector('#status').textContent='Connection failed. Sign in and reconnect from Interview Tracker.'}}
    </script></html>""",
        headers={
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        },
    )


@router.post("/finish")
def finish(request: Request, b: dict = Body()):
    s = auth.identity(request)
    with db.transaction() as c:
        lock_user(c, s["user_id"])
        mail.exchange(c, s, str(b.get("state", "")), str(b.get("code", "")))
    return {"ok": True}
