"""P3.2 clients against CPU stubs and the actual P2 mock Gateway."""
import asyncio
import copy
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

from native_gateway_fixture import make_app, api_client, body_for, MODEL

ROOT = Path(__file__).resolve().parents[1]


def load(monkeypatch, name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def helper(monkeypatch):
    mod = load(monkeypatch, 'p32_helper', 'tools/hermes_resource_queue.py')
    monkeypatch.setattr(mod.ResourceLease, 'start_heartbeat', lambda self: None)
    return mod


@pytest.fixture
def plugin(monkeypatch, helper):
    mod = load(monkeypatch, 'p32_plugin', 'integrations/hermes/ai-platform-messaging/__init__.py')
    monkeypatch.setattr(mod, 'resource_helper', lambda: helper)
    context = ModuleType('gateway.session_context')
    env = {'HERMES_SESSION_PLATFORM': 'telegram', 'HERMES_SESSION_CHAT_ID': 'fixture'}
    context.get_session_env = lambda key, default: env.get(key, default)
    monkeypatch.setitem(sys.modules, 'gateway.session_context', context)
    return mod


@pytest.fixture
def rtx(monkeypatch):
    # Only the versioned adapter is imported. The private application is absent.
    package = ModuleType('p32_magazyn')
    package.__path__ = []
    monkeypatch.setitem(sys.modules, package.__name__, package)
    for name in ('ecu_ai', 'ecu_smart_extract', 'store'):
        stub = ModuleType(package.__name__ + '.' + name)
        monkeypatch.setitem(sys.modules, stub.__name__, stub)
        setattr(package, name, stub)
    class Problem(Exception):
        pass
    package.store.Problem = Problem
    package.ecu_ai._image_bytes = lambda value: b'fixture'
    package.ecu_ai._OCR_PROMPT = 'fixture OCR'
    package.ecu_smart_extract.PROMPT = 'fixture classify'
    package.ecu_smart_extract.enrich = lambda *args: {'complete': True}
    mod = load(monkeypatch, 'p32_magazyn.ecu_rtx', 'integrations/magazyn/ecu_rtx.py')
    mod.test_uuid_preflight = mod._gpu
    monkeypatch.setattr(mod, '_gpu', lambda: (9000, 16000))
    # No live HTTP or subprocesses, even if a test forgets to install its stub.
    monkeypatch.setattr(mod, 'urlopen', lambda *a, **k: pytest.fail('real HTTP forbidden'))
    monkeypatch.setattr(mod.subprocess, 'run', lambda *a, **k: pytest.fail('real GPU forbidden'))
    monkeypatch.setattr(mod.threading, 'Thread', lambda **kwargs: SimpleNamespace(start=lambda: None))
    return mod


def snapshots(multi=True):
    ids = ['fixture-card-b'] if multi else []
    lease = {'lease_id': 'fixture-lease', 'job_id': 2, 'state': 'active',
             'job': {'job_id': 'job_fixture', 'resource_ids': ids, 'request_id': 'fixture-request'}}
    row = {'admission_blocked': False, 'active_count': 1, 'queued_count': 0}
    residency = {'state': 'llm', 'recovery_required': False}
    rm = {**row, 'active': [copy.deepcopy(lease)], 'gpu_residency': dict(residency)}
    if multi:
        rm.update(active_count=2, queued_count=3, effective_capacity=2, max_concurrency=2,
                  resources={'fixture-card-a': {**row, 'queued_count': 3}, 'fixture-card-b': dict(row)})
        rm['gpu_residency'].update(state='mixed', resources={
            'fixture-card-a': {'state': 'vision', 'recovery_required': False},
            'fixture-card-b': dict(residency)})
    else:
        rm['active_count'] = 0
        rm['active'] = []
    return lease, rm


def wire(monkeypatch, mod, lease, rm, *, finish='stop'):
    calls = []
    def request(method, url, payload=None, **kwargs):
        calls.append((method, url, payload, kwargs))
        if url.endswith('/status'):
            return copy.deepcopy(rm)
        if method == 'DELETE':
            return {'released': True}
        if url == mod.RTX_CHAT:
            return {'choices': [{'finish_reason': finish, 'message': {'content': 'fixture complete'}}]}
        return copy.deepcopy(lease)
    monkeypatch.setattr(mod, '_json', request)
    return calls


def session(mod):
    value = mod.RtxSession()
    value._sid, value._owner, value._phase = 'session', 7, 'checking'
    return value


@pytest.mark.parametrize('source,workload,extra', [
    ('legacy-worker', None, {}), ('telegram-chat', None, {'workload': 'llm'}),
    ('discord-chat', None, {'workload': 'llm'}), ('worker', 'llm', {'workload': 'llm'}),
])
def test_helper_legacy_payloads(monkeypatch, helper, source, workload, extra):
    calls = []
    monkeypatch.setattr(helper, '_json', lambda *a, **k: calls.append(a) or
                        {'lease_id': 'fixture', 'job_id': 1, 'state': 'active'})
    lease = helper.acquire_resource(target=None, source=source, workload=workload)
    assert calls[0][2] == {'source': source, 'priority': 50, **extra}
    lease.release()
    assert calls[-1][0] == 'DELETE'


def test_helper_explicit_model_rejection_never_retries(monkeypatch, helper):
    calls = []
    def reject(*args, **kwargs):
        calls.append(args)
        raise helper.ResourceQueueError('binding rejected')
    monkeypatch.setattr(helper, '_json', reject)
    with pytest.raises(helper.ResourceQueueError):
        helper.acquire_resource(target=None, source='telegram-chat', model='unknown')
    assert len(calls) == 1
    assert calls[0][2] == {'source': 'telegram-chat', 'priority': 50, 'workload': 'llm', 'model': 'unknown'}


@pytest.mark.parametrize('model', ['', ' ', [], 17])
def test_helper_invalid_explicit_model(monkeypatch, helper, model):
    monkeypatch.setattr(helper, '_json', lambda *a, **k: pytest.fail('invalid binding sent'))
    with pytest.raises(helper.ResourceQueueError):
        helper.acquire_resource(target=None, source='telegram-chat', model=model)


@pytest.mark.parametrize('model', [MODEL, None])
@pytest.mark.parametrize('failure', ['', 'next', 'reservation'])
def test_real_execute_public_model_headers_and_finally(monkeypatch, helper, plugin, model, failure):
    calls = []
    def request(method, path, payload=None, **kwargs):
        calls.append((method, path, payload))
        if method == 'GET' and failure == 'reservation':
            raise RuntimeError('status failed')
        return {'lease_id': 'fixture', 'job_id': 1, 'state': 'active', 'job': {'request_id': 'rm-request'}}
    monkeypatch.setattr(helper, '_json', request)
    original = {'messages': [], 'extra_headers': {'keep': 'value'}}
    if model is not None:
        original['model'] = model
    before = copy.deepcopy(original)
    def next_call(req):
        assert req['extra_headers'] == {'keep': 'value', 'X-AI-Resource-Lease': 'fixture',
                'X-AI-Resource-Lease-Release': '1', 'X-Request-Id': 'rm-request'}
        if failure == 'next':
            raise RuntimeError('inference failed')
        return 'answer'
    if failure == 'next':
        with pytest.raises(RuntimeError, match='inference failed'):
            plugin.execute(original, next_call, base_url='http://localhost:11435/clients/hermes/v1')
    elif failure == 'reservation':
        denied = plugin.execute(original, lambda r: pytest.fail('inference after reservation failure'),
                                base_url='http://localhost:11435/clients/hermes/v1')
        assert denied.denied and denied.choices == [] and denied.error.code == '503'
    else:
        assert plugin.execute(original, next_call, base_url='http://localhost:11435/v1') == 'answer'
    assert original == before
    assert calls[0][2] == {'source': 'telegram-chat', 'priority': 50, 'workload': 'llm',
                          **({'model': model} if model else {})}
    assert calls[-1] == ('DELETE', '/resource/leases/fixture', None)


@pytest.mark.parametrize('model', [None, '', [], 1])
def test_execute_explicit_invalid_not_generic(monkeypatch, helper, plugin, model):
    monkeypatch.setattr(helper, 'acquire_resource', lambda **k: pytest.fail('generic retry'))
    denied = plugin.execute({'model': model}, lambda r: pytest.fail('inference'),
                            base_url='http://localhost:11435/v1')
    assert denied.denied and denied.choices == [] and denied.error.code == '503'


def test_unmanaged_execute_passthrough(plugin):
    request = {'model': MODEL}
    assert plugin.execute(request, lambda r: r, base_url='https://example.invalid/v1') is request


def test_discord_intercept_uses_only_platform_turn(monkeypatch, plugin):
    calls = []
    monkeypatch.setattr(plugin, 'resource_helper', lambda: pytest.fail('double acquire'))
    source = SimpleNamespace(platform=SimpleNamespace(value='discord'), chat_id='fixture',
                             thread_id=None, user_id='fixture', guild_id=None)
    event = SimpleNamespace(source=source, get_command=lambda: None)
    gateway = SimpleNamespace(_is_user_authorized_for_source=lambda s: True)
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return b'{"answer":"fixture","conversation_id":"fixture"}'
    def post(request, **kwargs):
        calls.append(request)
        return Response()
    monkeypatch.setattr(plugin, 'urlopen', post)
    async def turn(event, gateway, request_id):
        plugin._technical_turn('fixture question', request_id, event.source)
    monkeypatch.setattr(plugin, 'discord_technical_turn', turn)
    async def run():
        assert plugin.observe(event, gateway) == {'action': 'skip', 'reason': 'discord-technical-only'}
        await asyncio.gather(*plugin._discord_tasks)
    asyncio.run(run())
    assert len(calls) == 1
    assert calls[0].full_url.endswith('/api/v1/conversation/turn')
    assert not any('lease' in name.lower() for name in calls[0].headers)


def test_rtx_other_resource_busy_and_local_queue_do_not_block(monkeypatch, rtx):
    lease, rm = snapshots()
    # Other-resource recovery is also local, aggregate blocked is not global UPS.
    rm['gpu_residency'].update(state='blocked', recovery_required=True)
    rm['gpu_residency']['resources']['fixture-card-a'] = {'state': 'blocked', 'recovery_required': True}
    rm['resources']['fixture-card-a']['admission_blocked'] = True
    rm['resources']['fixture-card-b']['queued_count'] = 1  # queued behind our lease
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value.status(7)['ready']
    payload = next(c[2] for c in calls if c[0] == 'POST' and c[1].endswith('/resource/leases'))
    assert payload == {'source': 'magazyn-ecu-rtx-on-demand', 'priority_class': 'background',
                       'workload': 'llm', 'model': rtx.MODEL, 'profile': 'rtx'}
    assert value.scan(7, 'session', 'fixture', 'text', [])['complete']
    value.deactivate(7, 'session')
    assert calls[-1][0] == 'DELETE'


@pytest.mark.parametrize('state', ['queued', 'missing', 'failed'])
def test_rtx_busy_cleanup_no_wait(monkeypatch, rtx, state):
    lease, rm = snapshots()
    lease['state'] = state
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'busy'
    assert calls[-1][0] == 'DELETE'
    assert not any(c[1] == rtx.RTX_CHAT for c in calls)


@pytest.mark.parametrize('change', [
    'global', 'local_block', 'local_recovery', 'local_state', 'missing_ids', 'many_ids',
    'unknown_id', 'null_ids', 'missing_resources', 'empty_resources', 'null_resources',
    'missing_residency_rows', 'wrong_residency_rows', 'bad_counter', 'bad_admission',
    'bad_residency', 'missing_active', 'wrong_active', 'wrong_active_job', 'no_job',
])
def test_rtx_rejects_bad_assignment_or_status(monkeypatch, rtx, change):
    lease, rm = snapshots()
    if change == 'global': rm['admission_blocked'] = True
    elif change == 'local_block': rm['resources']['fixture-card-b']['admission_blocked'] = True
    elif change == 'local_recovery': rm['gpu_residency']['resources']['fixture-card-b']['recovery_required'] = True
    elif change == 'local_state': rm['gpu_residency']['resources']['fixture-card-b']['state'] = 'switching'
    elif change == 'missing_ids': lease['job'].pop('resource_ids')
    elif change == 'many_ids': lease['job']['resource_ids'] = ['fixture-card-a', 'fixture-card-b']
    elif change == 'unknown_id': lease['job']['resource_ids'] = ['unknown']
    elif change == 'null_ids': lease['job']['resource_ids'] = None
    elif change == 'missing_resources': rm.pop('resources')
    elif change == 'empty_resources': rm['resources'] = {}
    elif change == 'null_resources': rm['resources'] = None
    elif change == 'missing_residency_rows': rm['gpu_residency'].pop('resources')
    elif change == 'wrong_residency_rows': rm['gpu_residency']['resources'].pop('fixture-card-b')
    elif change == 'bad_counter': rm['resources']['fixture-card-b']['active_count'] = '1'
    elif change == 'bad_admission': rm['admission_blocked'] = 'false'
    elif change == 'bad_residency': rm['gpu_residency']['resources']['fixture-card-b'] = None
    elif change == 'missing_active': rm.pop('active')
    elif change == 'wrong_active': rm['active'][0]['job']['resource_ids'] = ['fixture-card-a']
    elif change == 'wrong_active_job': rm['active'][0]['job']['job_id'] = 'another'
    elif change == 'no_job': lease.pop('job')
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase in ('busy', 'error')
    assert not any(c[1] == rtx.RTX_CHAT for c in calls)
    if any(c[0] == 'POST' for c in calls):
        assert calls[-1][0] == 'DELETE'


@pytest.mark.parametrize('empty', [False, True])
def test_rtx_legacy_single_resource_rollback(monkeypatch, rtx, empty):
    lease, rm = snapshots(multi=False)
    if empty:
        rm['resources'] = {}
        rm['gpu_residency']['resources'] = {}
    wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'ready'


@pytest.mark.parametrize('field', ['active_count', 'queued_count'])
def test_rtx_legacy_busy_preflight(monkeypatch, rtx, field):
    lease, rm = snapshots(multi=False)
    rm[field] = 1
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'busy'
    assert not any(c[0] == 'POST' for c in calls)


@pytest.mark.parametrize('values,acquired', [([8299], False), ([9000, 8299], True)])
def test_rtx_vram_before_and_after_grant(monkeypatch, rtx, values, acquired):
    lease, rm = snapshots()
    calls = wire(monkeypatch, rtx, lease, rm)
    free = iter(values)
    monkeypatch.setattr(rtx, '_gpu', lambda: (next(free), 16000))
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'busy'
    assert any(c[0] == 'POST' for c in calls) is acquired
    if acquired: assert calls[-1][0] == 'DELETE'
    assert not any(c[1] == rtx.RTX_CHAT for c in calls)


def test_rtx_incomplete_answer_releases(monkeypatch, rtx):
    lease, rm = snapshots()
    calls = wire(monkeypatch, rtx, lease, rm, finish='length')
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'error'
    assert calls[-1][0] == 'DELETE'


@pytest.mark.parametrize('change', ['binding', 'global', 'recovery', 'http'])
def test_rtx_post_request_changed_binding_rejected(monkeypatch, rtx, change):
    lease, rm = snapshots()
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'ready'
    original = rtx._json
    def changed(method, url, *args, **kwargs):
        result = original(method, url, *args, **kwargs)
        if url == rtx.RTX_CHAT:
            if change == 'binding': lease['job']['resource_ids'] = ['fixture-card-a']
            elif change == 'global': rm['admission_blocked'] = True
            elif change == 'recovery': rm['gpu_residency']['resources']['fixture-card-b']['recovery_required'] = True
            else: raise RuntimeError('request failed')
        return result
    monkeypatch.setattr(rtx, '_json', changed)
    with pytest.raises(rtx.Problem):
        value.scan(7, 'session', 'image', '', [])
    assert value._phase == 'error'
    assert calls[-1][0] == 'DELETE'


@pytest.mark.parametrize('expired,failing', [(False, False), (True, False), (False, True)])
def test_rtx_heartbeat_idle_and_failure_cleanup(monkeypatch, rtx, expired, failing):
    lease, rm = snapshots()
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    if expired: value._deadline = 0
    original = rtx._json
    def heartbeat(method, url, *args, **kwargs):
        if failing and url.endswith('/heartbeat'):
            calls.append((method, url, None, {}))
            raise RuntimeError('heartbeat lost')
        return original(method, url, *args, **kwargs)
    monkeypatch.setattr(rtx, '_json', heartbeat)
    waits = iter([False, False, True])
    value._shutdown = SimpleNamespace(wait=lambda _: next(waits), set=lambda: None)
    value._keepalive('session', 'fixture-lease')
    if expired or failing:
        assert value._phase == ('off' if expired else 'error')
        assert calls[-1][0] == 'DELETE'
    else:
        assert sum(c[1].endswith('/heartbeat') for c in calls) == 2
        assert value._phase == 'ready'


def test_clients_with_actual_p2_gateway(monkeypatch, helper, plugin, rtx):
    """Bridge synchronous clients to ASGI within one event loop, without IPC."""
    async def run():
        app = make_app(multi=True)
        async with api_client(app) as client:
            # Capture actual client payloads and replay through P2 ASGI HTTP.
            # This tests the public contract without a socket or worker thread.
            payloads = []
            monkeypatch.setattr(helper, '_json', lambda method, path, payload=None, **k:
                payloads.append(payload) or {'lease_id': 'fixture', 'job_id': 1, 'state': 'active',
                                             'job': {'request_id': 'fixture'}})
            plugin.execute({'model': MODEL}, lambda r: r, base_url='http://localhost:11435/v1')
            a = (await client.post('/resource/leases', json=payloads[0])).json()
            lease, rm = snapshots()
            calls = wire(monkeypatch, rtx, lease, rm)
            value = session(rtx)
            value._prepare('session')
            payload = next(c[2] for c in calls if c[0] == 'POST' and c[1].endswith('/resource/leases'))
            response = await client.post('/resource/leases', json=payload)
            assert response.status_code == 201
            b = response.json()
            assert a['state'] == b['state'] == 'active'
            assert a['job']['resource_ids'] == ['gpu-a']
            assert b['job']['resource_ids'] == ['gpu-b']
            status = (await client.get('/status')).json()
            value._binding = rtx._reservation_binding(b)
            def actual_snapshot(method, url, *args, **kwargs):
                return status if url.endswith('/status') else b
            monkeypatch.setattr(rtx, '_json', actual_snapshot)
            value._check_lease(b['lease_id'])
            headers = {'X-AI-Resource-Lease': b['lease_id']}
            assert (await client.post('/v1/chat/completions', headers=headers, json=body_for())).status_code == 409
            assert (await client.post('/clients/magazyn-rtx/v1/chat/completions', headers=headers,
                        json=body_for(model=rtx.MODEL))).status_code == 200
            queued = (await client.post('/resource/leases', json=payload)).json()
            assert queued['state'] == 'queued'
            await client.delete('/resource/leases/' + queued['lease_id'])
            for item in (a, b):
                await client.delete('/resource/leases/' + item['lease_id'])
            assert (await client.get('/status')).json()['active_count'] == 0
    asyncio.run(run())


@pytest.mark.parametrize('device,output,valid', [
    ('GPU-fixture', 'NVIDIA GeForce RTX 5060 Ti, 9000, 16000', True),
    ('0', 'NVIDIA GeForce RTX 5060 Ti, 9000, 16000', False),
    ('GPU-fixture', 'Other GPU, 9000, 16000', False),
    ('GPU-fixture', 'RTX 5060 Ti, broken, 16000', False),
    ('GPU-fixture', 'RTX 5060 Ti, 9000, 16000\nRTX 5060 Ti, 9000, 16000', False),
])
def test_original_uuid_vram_preflight_with_subprocess_stub(monkeypatch, rtx, device, output, valid):
    monkeypatch.setenv('MAGAZYN_ECU_RTX_DEVICE', device)
    calls = []
    monkeypatch.setattr(rtx.subprocess, 'run', lambda args, **k:
                        calls.append(args) or SimpleNamespace(stdout=output))
    if valid:
        assert rtx.test_uuid_preflight() == (9000, 16000)
        assert calls[0][:3] == ['nvidia-smi', '-i', 'GPU-fixture']
    else:
        with pytest.raises(rtx.Busy):
            rtx.test_uuid_preflight()
    if device == '0': assert calls == []


@pytest.mark.parametrize('change', ['capacity', 'queued_binding', 'residency_rows', 'aggregate_type'])
def test_legacy_requires_consistent_empty_view(monkeypatch, rtx, change):
    lease, rm = snapshots(multi=False)
    rm['resources'] = {}
    if change == 'capacity': rm['effective_capacity'] = 2
    elif change == 'queued_binding': rm['queued'] = [{'job': {'resource_ids': ['other']}}]
    elif change == 'residency_rows': rm['gpu_residency']['resources'] = {'other': {}}
    else: rm['gpu_residency']['recovery_required'] = 'false'
    calls = wire(monkeypatch, rtx, lease, rm)
    value = session(rtx)
    value._prepare('session')
    assert value._phase == 'error'
    assert not any(c[0] == 'POST' for c in calls)


@pytest.mark.parametrize('fault', [
    'post_denied', 'helper_load', 'status_read', 'lease_changed',
    'job_changed', 'not_active', 'missing_request_id', 'null_request_id',
    'empty_request_id', 'release_error',
])
def test_p32_a01_pre_execution_failure_short_circuits(monkeypatch, helper, plugin, fault):
    calls = []
    def rm(method, path, payload=None, **kwargs):
        calls.append((method, path, payload))
        if method == 'POST' and fault == 'post_denied':
            raise helper.ResourceQueueError('fixture refused')
        if method == 'GET' and fault in ('status_read', 'release_error'):
            raise RuntimeError('fixture status unavailable')
        result = {'lease_id': 'fixture', 'job_id': 1, 'state': 'active',
                  'job': {'request_id': 'rm-request'}}
        if method == 'GET':
            if fault == 'lease_changed': result['lease_id'] = 'another'
            if fault == 'job_changed': result['job_id'] = 2
            if fault == 'not_active': result['state'] = 'queued'
            if fault == 'missing_request_id': result['job'].pop('request_id')
            if fault == 'null_request_id': result['job']['request_id'] = None
            if fault == 'empty_request_id': result['job']['request_id'] = ' '
        return result

    monkeypatch.setattr(helper, '_json', rm)
    if fault == 'helper_load':
        def no_helper():
            raise ImportError('fixture missing helper')
        monkeypatch.setattr(plugin, 'resource_helper', no_helper)
    if fault == 'release_error':
        original_release = helper.ResourceLease.release
        def release_then_raise(self):
            original_release(self)
            raise RuntimeError('fixture release bookkeeping')
        monkeypatch.setattr(helper.ResourceLease, 'release', release_then_raise)
    # Native Hermes' public execution middleware contract: a normal return
    # without next_call short-circuits the downstream call. The actual pinned
    # SDK chain and response validator are additionally checked by live-source
    # CPU-only audit; upstream code is not vendored into this repo.
    request = {'model': MODEL, 'messages': [], 'extra_headers': {'keep': 'value'}}
    before = copy.deepcopy(request)
    denial = plugin.execute(request, lambda req: pytest.fail('terminal must not run'),
                            base_url='http://127.0.0.1:11435/clients/hermes/v1')
    assert denial.denied is True and denial.choices == []
    assert denial.error.code == '503' and 'inference not sent' in denial.error.message
    assert request == before
    if fault == 'helper_load':
        assert calls == []
    elif fault == 'post_denied':
        assert [x[0] for x in calls] == ['POST']
    else:
        assert [x[0] for x in calls] == ['POST', 'GET', 'DELETE']
    assert all(x[2].get('model') == MODEL for x in calls if x[0] == 'POST')
