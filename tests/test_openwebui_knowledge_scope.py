import asyncio
import httpx
import pytest
from ai_bridge.platform import openwebui_knowledge_scope as m

@pytest.mark.parametrize("role,ns,types,allowed",[
("admin",["ecu-repair"],["documentation"],True),
("admin",["automotive-electronics"],["vendor-datasheet"],True),
("workshop",["automotive-electronics"],["vendor-datasheet","vendor-application-note"],True),
("workshop",["ecu-repair"],["documentation"],False),
("admin",["ecu-repair-legacy"],["documentation"],False),
("admin",["ecu-repair","automotive-electronics"],["documentation"],False),
("workshop",["automotive-electronics"],["documentation"],False),
("admin",[],["documentation"],False),
("admin",["ecu-repair"],[],False),
("unknown",["automotive-electronics"],["vendor-datasheet"],False)])
def test_scope(role,ns,types,allowed):
    args=(role,"ecu-repair",ns,types,"hybrid",5,{})
    if allowed: m.authorize_scope(*args)
    else:
        with pytest.raises(m.ScopeError) as e:m.authorize_scope(*args)
        assert e.value.status==403

@pytest.mark.parametrize("auth,role,groups,expected",[
("Bearer valid","admin",[], "admin"),
("Bearer valid","user",[{"id":"workshop"}],"workshop"),
("Bearer valid","user",[{"id":"other"}],403),
("Bearer valid","pending",[],403),
("Bearer invalid","admin",[],401),
("","admin",[],401)])
def test_auth(auth,role,groups,expected):
    def handler(req):
        assert req.url.host=="127.0.0.1" and req.url.port==3000
        if req.headers.get("authorization")!="Bearer valid":return httpx.Response(401)
        if req.url.path.endswith("/auths/"):return httpx.Response(200,json={"id":"user","role":role})
        if req.url.path.endswith("/groups/"):return httpx.Response(200,json=groups)
        raise AssertionError(str(req.url))
    f=m.authenticate(auth,"workshop",httpx.MockTransport(handler))
    if isinstance(expected,str): assert asyncio.run(f)==expected
    else:
        with pytest.raises(m.ScopeError) as e:asyncio.run(f)
        assert e.value.status==expected
def test_fail_closed():
    def handler(req):raise httpx.ConnectError("unavailable")
    with pytest.raises(m.ScopeError) as e:asyncio.run(m.authenticate("Bearer token","workshop",httpx.MockTransport(handler)))
    assert e.value.status==503
    with pytest.raises(m.ScopeError) as e:asyncio.run(m.authenticate("Bearer token",""))
    assert e.value.status==503
