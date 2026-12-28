"""Validated scope for the existing Open WebUI KnowledgeService connection."""
import httpx

VENDOR_TYPES=frozenset(("vendor-datasheet","vendor-application-note","vendor-reference-design"))
DOC_TYPES=frozenset(("documentation",))
WEBUI="http://127.0.0.1:3000/api/v1"

class ScopeError(Exception):
    def __init__(self,status,code):
        self.status=status
        self.code=code

async def authenticate(authorization, workshop_group_id, transport=None):
    if not workshop_group_id:
        raise ScopeError(503,"knowledge_scope_not_configured")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise ScopeError(401,"unauthorized")
    # Only the existing local Open WebUI is contacted. Never log the token or
    # returned account data; no forwarding of arbitrary user-provided headers.
    try:
        async with httpx.AsyncClient(base_url=WEBUI,timeout=5,trust_env=False,
                                     follow_redirects=False,transport=transport) as c:
            r=await c.get("/auths/",headers={"Authorization":authorization})
            if r.status_code in (401,403): raise ScopeError(401,"unauthorized")
            if r.status_code!=200: raise ScopeError(503,"knowledge_identity_unavailable")
            u=r.json()
            if not isinstance(u,dict) or not u.get("id"): raise ScopeError(401,"unauthorized")
            if u.get("role")=="admin": return "admin"
            if u.get("role")!="user": raise ScopeError(403,"forbidden")
            g=await c.get("/groups/",headers={"Authorization":authorization})
            if g.status_code in (401,403): raise ScopeError(403,"forbidden")
            if g.status_code!=200: raise ScopeError(503,"knowledge_identity_unavailable")
            groups=g.json()
            if not isinstance(groups,list) or not any(isinstance(x,dict) and x.get("id")==workshop_group_id for x in groups):
                raise ScopeError(403,"forbidden")
            return "workshop"
    except ScopeError:
        raise
    except Exception:
        raise ScopeError(503,"knowledge_identity_unavailable") from None

def authorize_scope(role,domain,namespaces,source_types,mode,limit,filters):
    if domain!="ecu-repair" or mode!="hybrid" or not 1<=limit<=8 or filters:
        raise ScopeError(403,"forbidden")
    ns=tuple(namespaces); types=frozenset(source_types)
    if not types or len(types)!=len(source_types): raise ScopeError(403,"forbidden")
    if role in ("admin","workshop") and ns==("automotive-electronics",) and types<=VENDOR_TYPES:
        return
    if role=="admin" and ns==("ecu-repair",) and types==DOC_TYPES:
        return
    raise ScopeError(403,"forbidden")
