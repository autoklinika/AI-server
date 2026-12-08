"""P3.3 CPU/mock only: no hardware isolation claim, host IPC or service calls."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
import stat

import pytest

from ai_bridge.gateway.vision_radio_client import RadioExecutorClient
from native_gateway_fixture import make_app, api_client, body_for, RTX_MODEL
from test_vision_engine_lifecycle import CPUContractExecutor, reserve, begin, execute
from test_vision_radio_executor import supervisor

REAL_IDLE_ROUTER = supervisor.idle_router


class LocalCPUExecutor(CPUContractExecutor):
    resource_id = 'gpu-a'


def local_app(tmp_path, runtime=None, **settings):
    runtime = runtime or LocalCPUExecutor()
    # Use the same validated registry produced by the existing fixture.
    def bind(data):
        from ai_bridge.providers.accelerators import AcceleratorRegistry
        runtime.scope = AcceleratorRegistry(**data).vision_scope()
    app = make_app(root=tmp_path, multi=True, vision_executor=runtime,
                   registry_edit=bind, gateway_vision_radio_per_resource=True, **settings)
    return app, runtime


def test_local_vision_parallel_rtx_queue_warm_and_return_to_llm(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path, gateway_native_keep_warm_model='DIRECT-QWEN4-RTX-32K,DIRECT-BGE')
        async with api_client(app) as client:
            assert (await client.post('/v1/chat/completions', json=body_for(model=RTX_MODEL))).status_code == 200
            b = app.state.test_natives['gpu-b']
            previous = list(b.paths)
            path = await reserve(client)
            lease = (await client.get(path)).json()
            assert lease['job']['resource_ids'] == ['gpu-a']
            use = await begin(client, path)
            assert runtime.session.resource_id == 'gpu-a'
            assert b.paths == previous and b.resident == 'DIRECT-QWEN4-RTX-32K'
            runtime.hold = True
            vision = asyncio.create_task(execute(client, use))
            await asyncio.wait_for(runtime.entered.wait(), 1)
            queued = (await client.post('/resource/leases', json={'workload': 'llm', 'model': body_for()['model']})).json()
            assert queued['state'] == 'queued'
            # Both generation and embedding actually traverse the native mock
            # while the Vision inspect coroutine remains active.
            assert (await client.post('/v1/chat/completions', json=body_for(model=RTX_MODEL))).status_code == 200
            assert (await client.post('/v1/embeddings', json={'model': 'bge-m3', 'input': 'fixture'})).status_code == 200
            assert not vision.done() and b.resident == 'DIRECT-BGE'
            status = (await client.get('/status')).json()
            rows = status['resource_manager']['resources']
            assert rows['gpu-a']['active_engine'] == 'vision'
            assert rows['gpu-b']['state'] == 'IDLE'
            assert status['gpu_residency']['state'] == 'mixed'
            assert status['gpu_residency']['resources']['gpu-b']['native_warm']
            assert not status['admission_blocked']
            await client.delete('/resource/leases/' + queued['lease_id'])
            previous = list(b.paths)
            runtime.resume.set()
            assert (await vision).status_code == 200
            assert (await client.delete(use)).status_code == 200
            assert (await client.delete(use)).status_code == 200
            await client.delete(path)
            assert b.paths == previous and b.resident == 'DIRECT-BGE'
            assert (await client.post('/v1/chat/completions', json=body_for())).status_code == 200
            assert b.paths == previous
            assert (await app.state.scheduler.snapshot())['active_count'] == 0
    asyncio.run(run())


@pytest.mark.parametrize('fault', ['cleanup', 'cancel', 'session', 'scope', 'unavailable'])
def test_local_uncertainty_global_fence_survives_restart(tmp_path, fault):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as client:
            path = await reserve(client)
            use = await begin(client, path)
            if fault == 'cancel':
                runtime.hold = True
                pending = asyncio.create_task(execute(client, use))
                await runtime.entered.wait()
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            else:
                if fault == 'session': runtime.generation = 'changed'
                if fault == 'scope': runtime.scope = {**runtime.scope, 'runtime_binding': 'Vulkan99'}
                if fault == 'unavailable': runtime.enabled = False
                response = await execute(client, use)
                if fault == 'cleanup':
                    assert response.status_code == 200
                    runtime.fail = 'cleanup'
                    assert (await client.delete(use)).status_code == 503
                else:
                    assert response.status_code == 503
            assert app.state.scheduler.admission_blocked
            assert (tmp_path / 'gpu.blocked').exists()
            await client.delete(path)
            assert await app.state.resource_leases.reap_expired() == 0
            assert (await app.state.scheduler.snapshot())['active_count'] == 1
        restarted, _ = local_app(tmp_path)
        async with api_client(restarted) as client:
            assert restarted.state.scheduler.admission_blocked
            assert (await client.post('/v1/chat/completions', json=body_for(model=RTX_MODEL))).status_code == 503
    asyncio.run(run())


@pytest.mark.parametrize('field,value', [('enabled', False), ('binding_verified', False)])
def test_local_disabled_unverified_before_admission(tmp_path, field, value):
    runtime = LocalCPUExecutor()
    def edit(data):
        data['accelerators'][0][field] = value
    with pytest.raises(ValueError):
        make_app(root=tmp_path, multi=True, vision_executor=runtime, registry_edit=edit,
                 gateway_vision_radio_per_resource=True)


@pytest.mark.parametrize('fault', ['legacy', 'resource', 'scope', 'unavailable'])
def test_root_gateway_mismatch_rejected_before_startup(tmp_path, fault):
    runtime = LocalCPUExecutor()
    def edit(data):
        from ai_bridge.providers.accelerators import AcceleratorRegistry
        runtime.scope = AcceleratorRegistry(**data).vision_scope()
        if fault == 'legacy': runtime.scope = None
        if fault == 'resource': runtime.resource_id = 'gpu-b'
        if fault == 'scope': runtime.scope = {**runtime.scope, 'native_url': 'http://127.0.0.1:9999'}
        if fault == 'unavailable': runtime.enabled = False
    with pytest.raises(ValueError, match='root scope'):
        make_app(root=tmp_path, multi=True, vision_executor=runtime, registry_edit=edit,
                 gateway_vision_radio_per_resource=True)


def test_local_no_client_selection_and_generic_remains_global(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as client:
            for key in ('resource_id', 'resource_ids', 'device_identity', 'gpu'):
                assert (await client.post('/resource/leases', json={'workload': 'vision-inspection', key: 'gpu-b'})).status_code == 400
            path = await reserve(client)
            await client.delete(path)
            runtime.enabled = False
            assert (await client.post('/resource/leases', json={'workload': 'vision-inspection'})).status_code == 400
            runtime.enabled = True
            for workload in ('external', 'llm', 'embeddings'):
                lease = (await client.post('/resource/leases', json={'workload': workload, 'source': 'gpu-a'})).json()
                assert set(lease['job']['resource_ids']) == {'gpu-a', 'gpu-b'}
                await client.delete('/resource/leases/' + lease['lease_id'])
    asyncio.run(run())


@pytest.mark.parametrize('block', ['ups', 'maintenance'])
def test_global_admission_still_blocks_local_vision(tmp_path, monkeypatch, block):
    async def run():
        app, _ = local_app(tmp_path, gateway_maintenance=block == 'maintenance')
        async with api_client(app) as client:
            if block == 'ups':
                from ai_bridge.gateway import scheduler
                monkeypatch.setattr(scheduler, 'power_failure_active', lambda: True)
            response = await client.post('/resource/leases', json={'workload': 'vision-inspection'})
            assert response.status_code == (429 if block == 'ups' else 503)
            assert (await app.state.scheduler.snapshot())['active_count'] == 0
    asyncio.run(run())


def test_local_ttl_and_pinned_ticket_mismatch(tmp_path):
    async def run():
        app, _ = local_app(tmp_path)
        async with api_client(app) as client:
            path = await reserve(client)
            leases = app.state.resource_leases
            rec = next(iter(leases._leases.values()))
            rec.last_heartbeat -= 100
            assert await leases.reap_expired() == 1
            path = await reserve(client)
            rec = next(iter(leases._leases.values()))
            rec.vision_resource_id = 'gpu-b'  # controlled trusted-state corruption
            response = await client.post(path + '/uses', json={'provider': 'vision-local', 'capability': 'pcb-inspection'})
            assert response.status_code == 409
            assert rec.external_use_id is None
            await client.delete(path)
    asyncio.run(run())


def test_client_health_scope_exact_and_session_not_arbitrary(monkeypatch):
    scope = {'accelerator_id': 'radeon', 'runtime_binding': 'Vulkan1'}
    client = RadioExecutorClient(scope=scope)
    answer = {'ok': True, 'implementation': 'radio-per-resource-v1', 'scope': dict(scope)}
    monkeypatch.setattr(client, '_call', lambda *a, **k: answer)
    assert client.available()
    answer['scope'] = {**scope, 'accelerator_id': 'rtx'}
    assert not client.available()
    answer['implementation'] = 'radio-legacy-exclusive-v1'
    assert not client.available()


@pytest.fixture
def root_scope(tmp_path, monkeypatch):
    scope = dict(accelerator_id='radeon', device_identity=supervisor.PCI + '/0x1002/0xffff',
                 backend='vulkan', native_executable=str(tmp_path / 'native-exe'),
                 runtime_binding='Vulkan1', native_url='http://127.0.0.1:11437',
                 native_cgroup='/sys/fs/cgroup/system.slice/' + supervisor.NATIVE_UNIT)
    config = tmp_path / 'direct-v2.env'
    item = {**scope, 'enabled': True, 'binding_verified': True, 'workload_classes': ['llm', 'vision']}
    data = {'accelerators': [item], 'provider_bindings': [{'provider_id': 'vision-local', 'accelerator_ids': ['radeon']}]}
    config.write_text('AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true\nAI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(data))
    monkeypatch.setattr(supervisor, 'GATEWAY_CONFIG', config)
    monkeypatch.setattr(supervisor, 'trusted_file', lambda path: None)
    return scope, data, config


def test_root_reads_existing_registry_only(root_scope):
    scope, _, config = root_scope
    assert supervisor.configured_scope() == scope
    config.write_text(config.read_text() + '\nAI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true')
    with pytest.raises(RuntimeError, match='duplicate'):
        supervisor.configured_scope()


@pytest.mark.parametrize('field,value', [('enabled', False), ('binding_verified', False),
    ('native_cgroup', '/sys/fs/cgroup/system.slice/ai-llama@rtx.service'),
    ('native_url', 'http://127.0.0.1:11438'), ('runtime_binding', 'P3-VERIFY-Vulkan1')])
def test_root_static_binding_rejections(root_scope, field, value):
    _, data, config = root_scope
    data['accelerators'][0][field] = value
    config.write_text('AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true\nAI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(data))
    with pytest.raises(RuntimeError): supervisor.configured_scope()


@pytest.fixture
def device_tree(tmp_path, monkeypatch, root_scope):
    scope, _, _ = root_scope
    paths = {name: tmp_path / name.lstrip('/') for name in (
        '/sys/class/drm', '/sys/module/amdgpu/srcversion', '/sys/class/kfd/kfd/dev', '/dev/kfd')}
    node = paths['/sys/class/drm'] / 'renderD128'
    device = tmp_path / 'devices' / supervisor.PCI
    driver = tmp_path / 'drivers/amdgpu'
    node.mkdir(parents=True); device.mkdir(parents=True); driver.mkdir(parents=True)
    (node / 'device').symlink_to(device, target_is_directory=True)
    (device / 'driver').symlink_to(driver, target_is_directory=True)
    (device / 'vendor').write_text('0x1002'); (device / 'device').write_text('0xffff')
    (node / 'dev').write_text('226:128')
    paths['/sys/module/amdgpu/srcversion'].parent.mkdir(parents=True)
    paths['/sys/module/amdgpu/srcversion'].write_text('fixture-driver')
    paths['/sys/class/kfd/kfd/dev'].parent.mkdir(parents=True)
    paths['/sys/class/kfd/kfd/dev'].write_text('3:231')
    render = supervisor.RENDER_DEVICE
    original_stat = Path.stat
    def fake_stat(path, **kw):
        if path in (render, paths['/dev/kfd']):
            return SimpleNamespace(st_ino=5, st_mode=stat.S_IFCHR, st_rdev=supervisor.os.makedev(226, 128) if path == render else 999)
        return original_stat(path, **kw)
    monkeypatch.setattr(Path, 'stat', fake_stat)
    monkeypatch.setattr(supervisor, 'Path', lambda path: paths.get(str(path), Path(path)))
    return scope, node, device, paths


def test_device_binding_uses_pci_vendor_device_and_dev_t(device_tree):
    scope, _, _, _ = device_tree
    evidence = supervisor.device_scope(scope)
    assert evidence[3] == supervisor.os.makedev(226, 128)


@pytest.mark.parametrize('fault', ['vendor', 'device', 'dev_t', 'renumber', 'driver', 'missing', 'identity', 'kfd_dev_t', 'kfd_missing'])
def test_device_drift_fails_closed(device_tree, fault):
    scope, node, device, paths = device_tree
    if fault in ('vendor', 'device'): (device / fault).write_text('0x0000')
    if fault == 'dev_t': (node / 'dev').write_text('226:129')
    if fault == 'kfd_missing': paths['/sys/class/kfd/kfd/dev'].unlink()
    if fault == 'kfd_dev_t': paths['/sys/class/kfd/kfd/dev'].write_text('3:232')
    if fault == 'renumber': node.rename(node.with_name('renderD129'))
    if fault == 'driver':
        (device / 'driver').unlink()
        (device / 'driver').symlink_to(device)
    if fault == 'missing': (device / 'vendor').unlink()
    if fault == 'identity': scope['device_identity'] = 'Vulkan1'
    with pytest.raises((RuntimeError, OSError)): supervisor.device_scope(scope)


def test_root_snapshot_passes_only_amd_and_kfd_but_keeps_all_kfd_pids(tmp_path, monkeypatch):
    root = tmp_path / 'kfd'; root.mkdir()
    (root / '444').mkdir()
    monkeypatch.setattr(supervisor, 'Path', lambda path: root if str(path) == '/sys/class/kfd/kfd/proc' else Path(path))
    instance = object.__new__(supervisor.Supervisor)
    instance.check_scope = lambda: {'accelerator_id': 'radeon'}
    calls = []
    def collect(**kw):
        calls.append(kw)
        # An RTX process with an AMD/KFD handle remains in the observed set.
        return ((444, 22),)
    instance.collect_clients = collect
    assert instance.snapshot() == (frozenset({(444, 22)}), frozenset({444}))
    assert calls == [{'gpu_paths': (supervisor.RENDER_DEVICE, Path('/dev/kfd'))}]
    instance.collect_clients = lambda **kw: None
    with pytest.raises(RuntimeError, match='incomplete'): instance.snapshot()


@pytest.mark.parametrize('fault', ['config', 'device', 'router', 'mode'])
def test_root_rechecks_scope_during_owned_session(root_scope, monkeypatch, fault):
    scope, _, _ = root_scope
    instance = object.__new__(supervisor.Supervisor)
    instance.scope = scope; instance.device_evidence = (1, 2)
    instance.active = {'router': (123, 42, 'invocation')}
    monkeypatch.setattr(supervisor, 'PER_RESOURCE', True)
    monkeypatch.setattr(supervisor, 'device_scope', lambda _: (1, 2))
    monkeypatch.setattr(supervisor, 'idle_router', lambda *args: (123, 42, 'invocation'))
    assert instance.check_scope() == scope
    if fault == 'config': monkeypatch.setattr(supervisor, 'configured_scope', lambda: {**scope, 'runtime_binding': 'Vulkan0'})
    if fault == 'device': monkeypatch.setattr(supervisor, 'device_scope', lambda _: (1, 3))
    if fault == 'router': monkeypatch.setattr(supervisor, 'idle_router', lambda *args: (123, 43, 'new-invocation'))
    if fault == 'mode': monkeypatch.setattr(supervisor, 'PER_RESOURCE', False)
    with pytest.raises(RuntimeError): instance.check_scope()


def test_no_socket_scope_selector_or_observer_protocol_extension(monkeypatch):
    import importlib.util
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('p33_observer', root / 'deploy/direct-v2/vision/vision-gpu-observer.py')
    observer = importlib.util.module_from_spec(spec); spec.loader.exec_module(observer)
    monkeypatch.setattr(observer, 'snapshot_gpu_clients', lambda **kw: pytest.fail('must reject before observing'))
    answer = observer.dispatch(json.dumps({'op': 'snapshot', 'version': 1, 'gpu_paths': ['/dev/dri/renderD129']}).encode(), peer_uid=1, trusted_uids=frozenset({1}))
    assert json.loads(answer)['status'] == 'invalid_request'
    instance = object.__new__(supervisor.Supervisor)
    for op in ('prepare', 'health', 'verify', 'inspect', 'cleanup'):
        with pytest.raises(RuntimeError): instance.dispatch({'op': op, 'scope': 'rtx'})
    assert supervisor.PER_RESOURCE is False


@pytest.mark.parametrize('fault', [None, 'pid_reuse', 'incomplete', 'permission', 'unknown_kfd'])
def test_existing_observer_actual_collector_controlled_proc(tmp_path, monkeypatch, fault):
    import importlib.util
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('p33_proc_observer', root / 'deploy/direct-v2/vision/vision-gpu-observer.py')
    observer = importlib.util.module_from_spec(spec); spec.loader.exec_module(observer)
    proc = tmp_path / 'proc'; proc.mkdir()
    amd, kfd, rtx = (tmp_path / name for name in ('amd', 'kfd', 'rtx'))
    fd_devices = {}
    for pid, handle in ((111, amd), (222, rtx), (333, kfd)):
        folder = proc / str(pid); (folder / 'fd').mkdir(parents=True)
        (folder / 'stat').write_text(f'{pid} (RTX name is not authority) S ' + '0 ' * 18 + '42 0')
        fd = folder / 'fd/1'; fd.touch(); fd_devices[fd] = handle
    original_stat = Path.stat
    def fake_stat(path, **kw):
        device = fd_devices.get(path, path)
        if device in (amd, kfd, rtx):
            if fault == 'permission' and path in fd_devices:
                raise PermissionError('fixture incomplete proc')
            return SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev={amd: 1, kfd: 2, rtx: 3}[device])
        return original_stat(path, **kw)
    monkeypatch.setattr(Path, 'stat', fake_stat)
    if fault == 'pid_reuse':
        counts = {}
        def changed(path):
            counts[path] = counts.get(path, 0) + 1
            return counts[path]
        monkeypatch.setattr(observer, 'pid_birth', changed)
    if fault == 'incomplete': (proc / '111/stat').unlink()
    observed = observer.snapshot_gpu_clients(proc_root=proc, gpu_paths=(amd, kfd))
    if fault in ('pid_reuse', 'incomplete', 'permission'):
        assert observed is None
    else:
        assert observed == ((111, 42), (333, 42))
        # Render-only RTX is outside the AMD scope; an RTX-named KFD holder
        # is still included, and cannot pass the supervisor baseline allowlist.
        allowed = {(111, 42)}
        assert not set(observed) <= allowed


@pytest.fixture
def router_tree(tmp_path, monkeypatch):
    unit = supervisor.NATIVE_UNIT
    group = tmp_path / 'cgroup/system.slice' / unit
    group.mkdir(parents=True); (group / 'cgroup.procs').write_text('123')
    proc = tmp_path / 'proc/123'; proc.mkdir(parents=True)
    exe = tmp_path / 'llama-server'; exe.touch()
    (proc / 'exe').symlink_to(exe)
    (proc / 'cgroup').write_text('0::/system.slice/' + unit)
    props = {'Id': unit, 'MainPID': '123', 'InvocationID': 'a' * 32,
             'ControlGroup': '/system.slice/' + unit, 'User': 'ai-llama', 'Group': 'ai-llama',
             'ActiveState': 'active', 'SubState': 'running', 'Delegate': 'no',
             'KillMode': 'control-group', 'FragmentPath': str(tmp_path / 'unit'), 'DropInPaths': ''}
    monkeypatch.setattr(supervisor, 'NATIVE_EXE', exe)
    monkeypatch.setattr(supervisor, 'Path', lambda path: {'/sys/fs/cgroup': tmp_path / 'cgroup', '/proc': tmp_path / 'proc'}.get(str(path), Path(path)))
    monkeypatch.setattr(supervisor, 'command', lambda *args: '\n'.join(k + '=' + v for k, v in props.items()))
    monkeypatch.setattr(supervisor, 'trusted_file', lambda path: None)
    monkeypatch.setattr(supervisor.pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=proc.stat().st_uid))
    monkeypatch.setattr(supervisor, 'birth', lambda pid: 42)
    return props, group, proc


@pytest.mark.parametrize('fault', [None, 'child', 'exe', 'cgroup', 'invocation', 'pid_reuse', 'unit', 'source'])
def test_idle_router_requires_exact_incarnation_and_containment(router_tree, monkeypatch, fault):
    props, group, proc = router_tree
    if fault == 'child': (group / 'cgroup.procs').write_text('123\n456')
    if fault == 'exe':
        (proc / 'exe').unlink(); (proc / 'exe').symlink_to(group)
    if fault == 'cgroup': (proc / 'cgroup').write_text('0::/system.slice/other.service')
    if fault == 'invocation': props['InvocationID'] = ''
    if fault == 'unit': props['Id'] = 'ai-llama@rtx.service'
    if fault == 'pid_reuse':
        starts = iter((42, 43)); monkeypatch.setattr(supervisor, 'birth', lambda pid: next(starts))
    if fault == 'source':
        def untrusted(path): raise RuntimeError('untrusted root source')
        monkeypatch.setattr(supervisor, 'trusted_file', untrusted)
    if fault is None:
        assert supervisor.idle_router() == (123, 42, 'a' * 32)
    else:
        with pytest.raises(RuntimeError): supervisor.idle_router()


@pytest.fixture
def owned_root(tmp_path, monkeypatch):
    """Existing Supervisor methods, only OS/systemd/worker I/O is controlled."""
    from test_vision_radio_executor import evidence
    instance = object.__new__(supervisor.Supervisor)
    instance.scope = {'accelerator_id': 'radeon',
                      'native_cgroup': '/sys/fs/cgroup/system.slice/' + supervisor.NATIVE_UNIT,
                      'native_executable': str(tmp_path / 'native-exe')}
    instance.active = None; instance.blocked = False
    instance.marker = tmp_path / 'ownership.dirty'
    instance.worker_uid = 994; instance.worker_gid = 972; instance.boot = 'fixture-boot'
    (tmp_path / 'sessions').mkdir()
    meminfo = tmp_path / 'meminfo'; meminfo.write_text('MemAvailable: 20971520 kB\n')
    boot = tmp_path / 'boot'; boot.write_text(instance.boot)
    runtime = tmp_path / 'python'; runtime.touch()
    proc = tmp_path / 'worker'; proc.mkdir(); (proc / 'exe').symlink_to(runtime)
    cgroup = tmp_path / 'cgroups'; (cgroup / 'system.slice').mkdir(parents=True)
    monkeypatch.setattr(supervisor, 'STATE', tmp_path)
    monkeypatch.setattr(supervisor, 'RUNTIME', runtime)
    monkeypatch.setattr(supervisor, 'Path', lambda path: {'/proc/meminfo': meminfo,
        '/proc/sys/kernel/random/boot_id': boot, '/proc/123': proc, '/proc/123/exe': proc / 'exe'}.get(str(path), Path(path)))
    original_stat = Path.stat
    def stat_worker(path, **kw):
        result = original_stat(path, **kw)
        return SimpleNamespace(st_uid=994) if path == proc else result
    monkeypatch.setattr(Path, 'stat', stat_worker)
    monkeypatch.setattr(supervisor.os, 'chown', lambda *a: None)
    monkeypatch.setattr(supervisor.os, 'fchown', lambda *a: None)
    monkeypatch.setattr(supervisor, 'birth', lambda pid: 42)
    monkeypatch.setattr(supervisor, 'idle_router', lambda *args: (321, 99, 'router-invocation'))
    monkeypatch.setattr(supervisor.time, 'sleep', lambda _: None)
    instance.check_scope = lambda: instance.scope
    phase = {'release': False, 'snapshots': 0, 'fault': None}
    terminal = evidence()
    def properties(unit):
        props = {**terminal, 'Id': unit, 'ControlGroup': '/system.slice/' + unit}
        if not phase['release']: props.update(MainPID='123', ActiveState='active', SubState='running')
        return props
    monkeypatch.setattr(supervisor, 'properties', properties)
    close = supervisor.closed_scope
    monkeypatch.setattr(supervisor, 'closed_scope', lambda props, expected: close(props, expected, cgroup))
    def command(*args):
        if args[0] == 'systemd-run':
            (instance.active['folder'] / 'data/ready.json').write_text('{"pid":123,"uid":994}')
            return ''
        if args[0] == 'journalctl':
            return '{"__CURSOR":"fixture", "MESSAGE":"' + ('amdgpu reset' if phase['fault'] == 'driver' else '') + '"}'
        if args[:2] == ('systemctl', 'show'):
            return phase.get('device_properties', 'DevicePolicy=closed\nDeviceAllow=/dev/dri/renderD128 rw\nDeviceAllow=/dev/kfd rw') if phase['fault'] != 'containment' else 'DevicePolicy=auto'
        assert args[:2] == ('systemctl', 'stop')
        return ''
    monkeypatch.setattr(supervisor, 'command', command)
    def control(folder, name):
        if name == 'execute': (folder / 'data/result.json').write_text('{}')
        if name == 'release': phase['release'] = True
    instance.control = control
    monkeypatch.setattr(supervisor, 'validate_result', lambda *args: {'image_id': supervisor.IMAGE_ID})
    def snapshot():
        phase['snapshots'] += 1
        owners = {(321, 99)}
        if instance.active and instance.active['phase'] == 'executing' and not phase['release']:
            owners.add((123, 42))
        if phase['fault'] == 'foreign': owners.add((999, 44))
        if phase['fault'] == 'reuse': owners = {(321, 100)}
        return frozenset(owners), frozenset(pid for pid, _ in owners)
    instance.snapshot = snapshot
    owner = {'lease_id': 'a' * 24, 'use_id': 'b' * 24, 'job_id': 1}
    return instance, owner, phase, meminfo


def test_supervisor_owned_local_execution_and_three_release_measurements(owned_root):
    instance, owner, phase, _ = owned_root
    session = instance.dispatch({'op': 'prepare', 'owner': owner})['session']
    assert session['resource_id'] == 'radeon' and instance.marker.exists()
    fields = {'owner': owner, 'session': session}
    assert instance.dispatch({'op': 'verify', **fields})['active']
    assert instance.dispatch({'op': 'inspect', **fields, 'image_id': supervisor.IMAGE_ID})['ok']
    before = phase['snapshots']
    answer = instance.dispatch({'op': 'cleanup', **fields})
    assert phase['snapshots'] - before == 3
    assert answer['gpu_reuse_safe'] == 'NOT_VERIFIED'
    assert not instance.marker.exists() and instance.active is None


@pytest.mark.parametrize('fault', ['foreign', 'reuse', 'driver', 'containment', 'scope'])
def test_supervisor_failure_retains_owned_marker_and_never_resets(owned_root, fault):
    instance, owner, phase, _ = owned_root
    session = instance.dispatch({'op': 'prepare', 'owner': owner})['session']
    phase['fault'] = fault
    if fault == 'scope':
        def drift(): raise RuntimeError('scope changed')
        instance.check_scope = drift
    with pytest.raises(RuntimeError):
        instance.dispatch({'op': 'inspect', 'owner': owner, 'session': session, 'image_id': supervisor.IMAGE_ID})
    assert instance.blocked and instance.marker.exists() and instance.active is not None


def test_unchanged_memory_gate_precedes_worker_and_marker(owned_root):
    instance, owner, phase, meminfo = owned_root
    meminfo.write_text('MemAvailable: 20971519 kB\n')
    with pytest.raises(RuntimeError, match='host memory'):
        instance.dispatch({'op': 'prepare', 'owner': owner})
    assert instance.active is None and not instance.marker.exists()
    assert phase['snapshots'] == 0


@pytest.mark.parametrize('uid', [0, 1000, 994])
def test_client_root_peer_identity_without_real_socket(monkeypatch, uid):
    import struct
    from ai_bridge.gateway import vision_radio_client as module
    scope = {'accelerator_id': 'radeon'}
    sent = []
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): pass
        def connect(self, path): assert path == str(module.SOCKET)
        def getsockopt(self, *args): return struct.pack('3i', 1, uid, 1)
        def sendall(self, value): sent.append(json.loads(value))
        def recv(self, size):
            return (json.dumps({'ok': True, 'implementation': 'radio-per-resource-v1', 'scope': scope}) + '\n').encode()
    monkeypatch.setattr(module.socket, 'socket', lambda *args: Connection())
    client = RadioExecutorClient(scope=scope)
    assert client.available() is (uid == 0)
    assert sent == ([{'op': 'health'}] if uid == 0 else [])


@pytest.mark.parametrize('stage', ['verify', 'cleanup'])
def test_scope_drift_at_verify_or_cleanup_cannot_remove_marker(owned_root, stage):
    instance, owner, phase, _ = owned_root
    session = instance.dispatch({'op': 'prepare', 'owner': owner})['session']
    fields = {'owner': owner, 'session': session}
    if stage == 'cleanup': instance.dispatch({'op': 'inspect', **fields, 'image_id': supervisor.IMAGE_ID})
    def drift(): raise RuntimeError('scope changed')
    instance.check_scope = drift
    with pytest.raises(RuntimeError): instance.dispatch({'op': stage, **fields})
    assert instance.blocked and instance.marker.exists()


def test_local_simultaneous_status_does_not_assign_vision_to_rtx(tmp_path):
    from native_gateway_fixture import success
    async def run():
        app, runtime = local_app(tmp_path)
        entered, finish = asyncio.Event(), asyncio.Event()
        async def hold(request):
            entered.set(); await finish.wait()
            return success(request)
        app.state.test_natives['gpu-b'].handler = hold
        async with api_client(app) as client:
            path = await reserve(client); use = await begin(client, path)
            rtx = asyncio.create_task(client.post('/v1/chat/completions', json=body_for(model=RTX_MODEL)))
            await asyncio.wait_for(entered.wait(), 1)
            status = (await client.get('/status')).json()
            assert status['active_count'] == 2
            rows = status['resource_manager']['resources']
            assert rows['gpu-a']['active_engine'] == 'vision'
            assert rows['gpu-b']['active_engine'] == 'llama-cpp'
            assert status['resource_manager']['state'] == 'RUNNING'
            assert status['resource_manager']['active_engine'] is None
            finish.set(); assert (await rtx).status_code == 200
            assert (await execute(client, use)).status_code == 200
            await client.delete(use); await client.delete(path)
    asyncio.run(run())


@pytest.fixture
def global_root(owned_root, root_scope, monkeypatch, tmp_path):
    instance, owner, phase, mem = owned_root
    scope, data, config = root_scope
    data['accelerators'][0]['native_models'] = ['radeon-model']
    data['accelerators'].append({**data['accelerators'][0], 'accelerator_id': 'rtx',
        'device_identity': 'fixture-rtx', 'runtime_binding': 'Vulkan0',
        'native_url': 'http://127.0.0.1:11438',
        'native_cgroup': '/sys/fs/cgroup/system.slice/ai-llama@rtx.service', 'native_models': ['rtx-model']})
    def save():
        config.write_text('AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=false\nAI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(data))
    save()
    instance.scope = supervisor.configured_scope(global_mode=True)
    instance.device_evidence = ('fixture-device',)
    monkeypatch.setattr(supervisor, 'device_scope', lambda _: instance.device_evidence)
    monkeypatch.setattr(supervisor, 'PER_RESOURCE', False)
    instance.check_scope = supervisor.Supervisor.check_scope.__get__(instance)
    paths = supervisor.Path
    groups = tmp_path / 'native-cgroups'; procs = tmp_path / 'native-proc'
    kfd = tmp_path / 'kfd'; kfd.mkdir()
    exe = tmp_path / 'native-exe'; exe.touch()
    monkeypatch.setattr(supervisor, 'NATIVE_EXE', exe)
    monkeypatch.setattr(supervisor, 'Path', lambda path: {'/sys/fs/cgroup': groups, '/proc': procs,
        '/sys/class/kfd/kfd/proc': kfd}.get(str(path), paths(path)))
    props = {}
    for unit, pid in [('ai-llama@radeon.service', 321), ('ai-llama@rtx.service', 322)]:
        group = groups / 'system.slice' / unit
        group.mkdir(parents=True); (group / 'cgroup.procs').write_text(str(pid))
        proc = procs / str(pid); proc.mkdir(parents=True)
        (proc / 'exe').symlink_to(exe)
        (proc / 'cgroup').write_text('0::/system.slice/' + unit)
        props[unit] = {'Id': unit, 'MainPID': str(pid), 'InvocationID': str(pid)[-1] * 32,
            'ControlGroup': '/system.slice/' + unit, 'User': 'ai-llama', 'Group': 'ai-llama',
            'ActiveState': 'active', 'SubState': 'running', 'Delegate': 'no',
            'KillMode': 'control-group', 'FragmentPath': str(tmp_path / 'native-unit'), 'DropInPaths': ''}
    monkeypatch.setattr(supervisor.pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=procs.stat().st_uid))
    monkeypatch.setattr(supervisor, 'idle_router', REAL_IDLE_ROUTER)
    command = supervisor.command
    calls = []
    def run(*args):
        if args[:2] == ('systemctl', 'show') and args[2].startswith('ai-llama'):
            calls.append(args[2])
            assert args[2] != 'ai-llama.service'
            return '\n'.join(k + '=' + v for k, v in props[args[2]].items())
        return command(*args)
    monkeypatch.setattr(supervisor, 'command', run)
    observed_calls = []
    def collect(**kw):
        observed_calls.append(kw)
        owners = {(321, 42), (322, 42)}
        if phase['fault'] == 'foreign': owners.add((777, 42))
        if instance.active and instance.active['phase'] == 'executing' and not phase['release']:
            owners.add((123, 42))
            (kfd / '123').mkdir(exist_ok=True)
        elif (kfd / '123').exists():
            (kfd / '123').rmdir()
        return owners
    instance.collect_clients = collect
    instance.snapshot = supervisor.Supervisor.snapshot.__get__(instance)
    return instance, owner, phase, data, save, props, groups, observed_calls, calls


def test_multiglobal_actual_supervisor_full_observer_and_return(global_root):
    instance, owner, phase, data, save, props, groups, observed, calls = global_root
    session = instance.dispatch({'op': 'prepare', 'owner': owner})['session']
    assert session['resource_id'] == 'radeon'
    fields = {'owner': owner, 'session': session}
    assert instance.dispatch({'op': 'inspect', **fields, 'image_id': supervisor.IMAGE_ID})['ok']
    before = len(observed)
    assert instance.dispatch({'op': 'cleanup', **fields})['proof'] == 'SUPERVISED_SCOPE_CLOSED'
    assert len(observed) - before == 3 and all(c == {} for c in observed)
    assert set(calls) == set(props) and not instance.marker.exists()
    assert instance.active is None


@pytest.mark.parametrize('fault', ['pid', 'birth', 'child', 'foreign', 'binding', 'missing', 'disabled', 'extension'])
def test_multiglobal_denies_incomplete_or_changed_evidence(global_root, monkeypatch, fault):
    instance, owner, phase, data, save, props, groups, observed, calls = global_root
    if fault == 'pid': props['ai-llama@rtx.service']['MainPID'] = '0'
    if fault == 'birth': monkeypatch.setattr(supervisor, 'birth', lambda pid: 43)
    if fault == 'child': (groups / 'system.slice/ai-llama@rtx.service/cgroup.procs').write_text('322\n999')
    if fault == 'foreign': phase['fault'] = 'foreign'
    if fault == 'binding': data['accelerators'][1]['runtime_binding'] = 'Vulkan7'; save()
    if fault == 'missing': data['provider_bindings'] = []; save()
    if fault == 'disabled': data['accelerators'][0]['binding_verified'] = False; save()
    if fault == 'extension':
        data['accelerators'].append({**data['accelerators'][1], 'accelerator_id': 'third'}); save()
    with pytest.raises((RuntimeError, KeyError)):
        instance.dispatch({'op': 'prepare', 'owner': owner})
    assert instance.active is None and not instance.marker.exists()


@pytest.mark.parametrize('stage', ['inspect', 'cleanup'])
def test_multiglobal_stale_binding_keeps_global_marker(global_root, stage):
    instance, owner, phase, data, save, *_ = global_root
    session = instance.dispatch({'op': 'prepare', 'owner': owner})['session']
    fields = {'owner': owner, 'session': session}
    if stage == 'cleanup': instance.dispatch({'op': 'inspect', **fields, 'image_id': supervisor.IMAGE_ID})
    data['accelerators'][1]['runtime_binding'] = 'Vulkan8'; save()
    with pytest.raises(RuntimeError):
        instance.dispatch({'op': stage, **fields, **({'image_id': supervisor.IMAGE_ID} if stage == 'inspect' else {})})
    assert instance.blocked and instance.marker.exists()


def test_multiglobal_gateway_drains_both_and_pins_vision_session(tmp_path):
    async def run():
        runtime = LocalCPUExecutor()
        def bind(data):
            from ai_bridge.providers.accelerators import AcceleratorRegistry
            runtime.scope = AcceleratorRegistry(**data).vision_global_scope()
        app = make_app(root=tmp_path, multi=True, vision_executor=runtime, registry_edit=bind,
                       gateway_native_keep_warm_model='DIRECT-QWEN4-RTX-32K,DIRECT-QWEN4')
        async with api_client(app) as c:
            for model in (body_for()['model'], RTX_MODEL):
                assert (await c.post('/v1/chat/completions', json=body_for(model=model))).status_code == 200
            path = await reserve(c)
            assert set((await c.get(path)).json()['job']['resource_ids']) == {'gpu-a', 'gpu-b'}
            use = await begin(c, path)
            assert runtime.session.resource_id == 'gpu-a'
            assert all(n.resident is None for n in app.state.test_natives.values())
            assert (await execute(c, use)).status_code == 200
            assert (await c.delete(use)).status_code == 200
            await c.delete(path)
            for model in (body_for()['model'], RTX_MODEL):
                assert (await c.post('/v1/chat/completions', json=body_for(model=model))).status_code == 200
            assert (await c.get('/status')).json()['active_count'] == 0
    asyncio.run(run())


def test_serial_root_busy_queues_second_vision_without_health(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c); use = await begin(c, path)
            runtime.hold = True
            task = asyncio.create_task(execute(c, use))
            await asyncio.wait_for(runtime.entered.wait(), 1)
            radio = RadioExecutorClient(scope=runtime.scope)
            calls = []
            def timeout(op, **fields):
                calls.append(op)
                raise TimeoutError('serial root busy in inspect')
            radio._call = timeout
            runtime.available = radio.available
            queued = await c.post('/resource/leases', json={'workload': 'vision-inspection'})
            assert queued.status_code == 201 and queued.json()['state'] == 'queued'
            assert calls == [] and runtime.calls.count('prepare') == 1
            assert (await c.post('/v1/chat/completions', json=body_for(model=RTX_MODEL))).status_code == 200
            runtime.available = lambda: True
            runtime.resume.set()
            assert (await task).status_code == 200
            assert (await c.delete(use)).status_code == 200
            await c.delete(path)
            next_path = '/resource/leases/' + queued.json()['lease_id']
            assert (await c.get(next_path)).json()['state'] == 'active'
            second = await begin(c, next_path)
            assert runtime.calls.count('prepare') == 2
            assert (await execute(c, second)).status_code == 200
            assert (await c.delete(second)).status_code == 200
            await c.delete(next_path)
    asyncio.run(run())


@pytest.mark.parametrize('fault', ['scope', 'unavailable', 'ups', 'recovery'])
def test_queued_vision_requires_fresh_transfer_proof(tmp_path, monkeypatch, fault):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c); use = await begin(c, path)
            queued = await reserve(c)
            assert (await execute(c, use)).status_code == 200
            assert (await c.delete(use)).status_code == 200
            await c.delete(path)
            if fault == 'scope': runtime.scope = {**runtime.scope, 'runtime_binding': 'Vulkan99'}
            if fault == 'unavailable': runtime.enabled = False
            if fault == 'ups':
                from ai_bridge.gateway import scheduler as module
                monkeypatch.setattr(module, 'power_failure_active', lambda: True)
            if fault == 'recovery': app.state.resource_leases._block()
            response = await c.post(queued + '/uses', json={'provider': 'vision-local', 'capability': 'pcb-inspection'})
            assert response.status_code in (400, 409, 429, 503)
            assert runtime.calls.count('prepare') == 1
    asyncio.run(run())


@pytest.mark.parametrize('operation', ['admission', 'begin', 'verify'])
def test_radio_health_timeout_does_not_block_independent_rtx(tmp_path, operation):
    """Real client's to_thread, simulated serial transport; no socket is opened."""
    import threading
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c) if operation != 'admission' else None
            use = await begin(c, path) if operation == 'verify' else None
            radio = RadioExecutorClient(scope=runtime.scope)
            entered, finished = threading.Event(), threading.Event()
            def timeout(op, **fields):
                assert op == 'health'
                entered.set()
                # Controlled synchronous transport timeout, not a real socket.
                threading.Event().wait(.5)
                finished.set()
                raise TimeoutError('serial root health timeout')
            radio._call = timeout
            runtime.available_async = radio.available_async
            if operation == 'admission':
                pending = asyncio.create_task(c.post('/resource/leases', json={'workload': 'vision-inspection'}))
            elif operation == 'begin':
                pending = asyncio.create_task(c.post(path + '/uses', json={'provider': 'vision-local', 'capability': 'pcb-inspection'}))
            else:
                pending = asyncio.create_task(c.get(use))
            # Deadline for scheduling the mock I/O, not an event-loop poller.
            await asyncio.sleep(.05)
            assert entered.is_set() and not finished.is_set()
            answer = await asyncio.wait_for(c.post('/v1/chat/completions', json=body_for(model=RTX_MODEL)), .2)
            assert answer.status_code == 200 and not finished.is_set()
            result = await asyncio.wait_for(pending, 2)
            assert result.status_code in (400, 409, 503)
            assert runtime.calls.count('prepare') == (1 if operation == 'verify' else 0)
    asyncio.run(run())


def test_stale_ticket_after_async_health_cannot_launch(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c)
            calls = 0
            async def available():
                nonlocal calls
                calls += 1
                if calls == 2:  # adapter's pre-transfer proof, after use pinned
                    rec = next(iter(app.state.resource_leases._leases.values()))
                    # Simulate loss of the exact scheduler ticket during I/O.
                    await app.state.scheduler.release_job(rec.job_id)
                return True
            runtime.available_async = available
            result = await c.post(path + '/uses', json={'provider': 'vision-local', 'capability': 'pcb-inspection'})
            assert result.status_code == 503
            assert 'prepare' not in runtime.calls and app.state.scheduler.admission_blocked
    asyncio.run(run())


def test_multiglobal_registry_extension_and_disabled_foreign_owner(global_root):
    instance, owner, phase, data, save, props, groups, observed, calls = global_root
    third = {**data['accelerators'][1], 'accelerator_id': 'third', 'device_identity': 'fixture-third',
             'native_url': 'http://127.0.0.1:11439', 'runtime_binding': 'Vulkan2',
             'native_cgroup': '/sys/fs/cgroup/system.slice/ai-llama@third.service', 'native_models': ['third-model']}
    data['accelerators'].append(third); save()
    extended = supervisor.configured_scope(global_mode=True)
    assert {supervisor.native_unit(s) for s in extended['native_scopes']} == {
        'ai-llama@radeon.service', 'ai-llama@rtx.service', 'ai-llama@third.service'}
    # Disabled instances cannot enter the allowlist, but their handles remain
    # visible to the full observer and deny prepare.
    third['enabled'] = False
    data['accelerators'][1]['enabled'] = False; save()
    instance.scope = supervisor.configured_scope(global_mode=True)
    assert len(instance.scope['native_scopes']) == 1
    with pytest.raises(RuntimeError, match='foreign GPU owner'):
        instance.dispatch({'op': 'prepare', 'owner': owner})
    assert instance.active is None and not instance.marker.exists()


def test_multiglobal_health_agreement_covers_entire_native_scope(global_root):
    instance, *_ = global_root
    client = RadioExecutorClient(scope=instance.scope)
    client._call = lambda op: instance.dispatch({'op': op})
    assert client.available()
    client.scope = {**client.scope, 'native_scopes': client.scope['native_scopes'][:1]}
    assert not client.available()
    client.scope = None
    assert not client.available()


def test_client_rechecks_ticket_after_its_own_health_before_prepare(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c)
            radio = RadioExecutorClient(scope=runtime.scope)
            async def health():
                rec = next(iter(app.state.resource_leases._leases.values()))
                # Preserve the reservation but change the ticket identity.
                scheduler = app.state.scheduler
                async with scheduler._lock:
                    scheduler._active[rec.job_id] = replace(scheduler._active[rec.job_id], request_id='changed')
                return True
            radio.available_async = health
            radio._call = lambda *a, **k: pytest.fail('root prepare must not be sent')
            runtime.prepare_checked = radio.prepare_checked
            result = await c.post(path + '/uses', json={'provider': 'vision-local', 'capability': 'pcb-inspection'})
            assert result.status_code == 503 and app.state.scheduler.admission_blocked
            assert 'prepare' not in runtime.calls
    asyncio.run(run())


def test_verify_health_wait_releases_registry_lock_and_rechecks_session(tmp_path):
    async def run():
        app, runtime = local_app(tmp_path)
        async with api_client(app) as c:
            path = await reserve(c); use = await begin(c, path)
            entered, resume = asyncio.Event(), asyncio.Event()
            async def health():
                entered.set(); await resume.wait(); return True
            runtime.available_async = health
            pending = asyncio.create_task(c.get(use))
            await asyncio.wait_for(entered.wait(), 1)
            assert (await asyncio.wait_for(c.get('/status'), 1)).status_code == 200
            queued = await asyncio.wait_for(c.post('/resource/leases', json={'workload': 'vision-inspection'}), 1)
            assert queued.status_code == 201 and queued.json()['state'] == 'queued'
            assert (await c.post('/v1/chat/completions', json=body_for(model=RTX_MODEL))).status_code == 200
            rec = next(r for r in app.state.resource_leases._leases.values() if r.external_use_id)
            rec.external_use_id = 'stale-after-await'
            resume.set()
            assert (await pending).status_code == 503
            assert app.state.scheduler.admission_blocked
    asyncio.run(run())


def test_client_post_verify_authorization_precedes_execution(monkeypatch):
    """CPU await ordering only; thread timing is covered by the separate tests."""
    from ai_bridge.gateway.vision_lifecycle import VisionOwner, VisionSession
    from ai_bridge.gateway.engine_lifecycle import EngineLifecycleError
    async def run():
        client = RadioExecutorClient()
        owner = VisionOwner('a' * 24, 'b' * 24, 1)
        session = VisionSession('generation', 'worker', 'local-primary')
        client.owner, client.session = owner, session
        order = []
        def call(op, **fields):
            order.append(op)
            assert op == 'verify'
            return {'active': True}
        client._call = call
        async def thread_fixture(fn, *args, **kw):
            await asyncio.sleep(0)
            return fn(*args, **kw)
        monkeypatch.setattr(asyncio, 'to_thread', thread_fixture)
        async def stale():
            order.append('current-owner')
            raise EngineLifecycleError('ticket changed during verify')
        client.authorize = stale
        with pytest.raises(EngineLifecycleError):
            await client.inspect(owner, session, supervisor.IMAGE_ID)
        assert order == ['verify', 'current-owner']
    asyncio.run(run())


@pytest.mark.parametrize('representation', ['template', 'quoted-null', 'absent', 'empty', 'legacy-registry'])
def test_a04_legacy_scope_config_preserves_single_resource(root_scope, representation):
    _, _, config = root_scope
    from ai_bridge.providers.accelerators import local_accelerator_registry
    root = Path(__file__).resolve().parents[1]
    line = next(s for s in (root / 'deploy/direct-v2/gateway.env.example').read_text().splitlines()
                if s.startswith('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY='))
    values = {
        'template': line,
        'quoted-null': "AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY='null'",
        'absent': '',
        'empty': 'AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=',
        'legacy-registry': 'AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY='
                           + local_accelerator_registry(vision=True).model_dump_json(),
    }
    config.write_text(values[representation] + '\n')
    assert supervisor.configured_scope(global_mode=True) is None


@pytest.mark.parametrize('raw', ['null', "'null'", ''])
def test_a04_local_scope_requires_explicit_registry(root_scope, raw):
    _, _, config = root_scope
    config.write_text('AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true\n'
                      'AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + raw)
    with pytest.raises((RuntimeError, ValueError)):
        supervisor.configured_scope()


@pytest.mark.parametrize('raw', [
    'false', 'true', '0', '[]', '"null"', '{', '{}',
    '{"accelerators":[]}', '{"accelerators":[{}]}',
    '{"accelerators":[null]}',
    '{"accelerators":[{"accelerator_id":"local-primary"}]}',
])
def test_a04_malformed_registry_is_not_legacy(root_scope, raw):
    _, _, config = root_scope
    config.write_text('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + raw)
    with pytest.raises((RuntimeError, ValueError)):
        supervisor.configured_scope(global_mode=True)


def test_a04_legacy_supervisor_start_health_and_recheck(root_scope, monkeypatch, tmp_path):
    """Actual constructor/health; all OS identity I/O uses synthetic fixtures."""
    _, _, config = root_scope
    config.write_text('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=null\n')
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setattr(supervisor, 'PER_RESOURCE', False)
    monkeypatch.setattr(supervisor, 'OBSERVER', root / 'deploy/direct-v2/vision/vision-gpu-observer.py')
    monkeypatch.setattr(supervisor, 'STATE', tmp_path)
    monkeypatch.setattr(supervisor.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(supervisor.pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=994))
    monkeypatch.setattr(supervisor.grp, 'getgrnam', lambda _: SimpleNamespace(gr_gid=972))
    files = {'/proc/self/mountinfo': '1 0 0:1 / /sys/fs/cgroup rw - cgroup2 cgroup rw\n',
             '/sys/fs/cgroup/cgroup.controllers': 'cpu memory\n',
             '/proc/sys/kernel/random/boot_id': 'fixture-boot\n'}
    mappings = {}
    for name, value in files.items():
        p = tmp_path / name.rsplit('/', 1)[-1]
        p.write_text(value)
        mappings[name] = p
    monkeypatch.setattr(supervisor, 'Path', lambda p: mappings.get(str(p), Path(p)))
    obj = supervisor.Supervisor()
    assert obj.scope is None and obj.config_pinned and not obj.blocked
    assert obj.dispatch({'op': 'health'}) == {
        'ok': True, 'implementation': 'radio-legacy-exclusive-v1'}
    # Changing the representation of absent configuration does not change mode.
    config.write_text("AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY='null'\n")
    assert obj.check_scope() is None
    # A bad value or explicit per-resource request must never silently select legacy.
    for value in ('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=false\n',
                  'AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true\n'
                  'AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=null\n'):
        config.write_text(value)
        with pytest.raises((RuntimeError, ValueError)):
            obj.dispatch({'op': 'health'})
    assert not obj.marker.exists()


@pytest.mark.parametrize('shared', [False, True])
def test_native_root_gateway_scope_agreement(tmp_path, monkeypatch, shared):
    from ai_bridge.providers.accelerators import AcceleratorRegistry
    data = json.loads((Path(__file__).resolve().parents[1] / 'deploy/direct-v2/accelerators.multigpu.json.example').read_text())
    for i, item in enumerate(data['accelerators']):
        item.update(enabled=True, binding_verified=True, device_identity=f'fixture-{i}')
        if shared:
            item.update(backend='cuda', runtime_binding=f'CUDA{i}',
                        native_executable='/opt/fixture/shared/llama-server')
    config = tmp_path / 'gateway.env'
    config.write_text('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(data))
    monkeypatch.setattr(supervisor, 'GATEWAY_CONFIG', config)
    monkeypatch.setattr(supervisor, 'trusted_file', lambda _: None)
    expected = AcceleratorRegistry.model_validate(data).vision_global_scope()
    assert supervisor.configured_scope(global_mode=True) == expected
    calls = []
    monkeypatch.setattr(supervisor, 'idle_router', lambda unit, exe: calls.append((unit, exe)))
    supervisor.Supervisor.routers(expected)
    assert calls == [(f"ai-llama@{a['accelerator_id']}.service", a['native_executable'])
                     for a in data['accelerators']]
    for field, value in [('backend', 'unknown'), ('runtime_binding', 'Vulkan7'),
                         ('native_executable', 'relative'), ('native_executable', None)]:
        broken = json.loads(json.dumps(data))
        broken['accelerators'][1][field] = value
        config.write_text('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(broken))
        with pytest.raises((RuntimeError, ValueError, TypeError)):
            supervisor.configured_scope(global_mode=True)


@pytest.mark.parametrize('backend', ['rocm', 'cuda'])
def test_idle_router_checks_resource_executable(router_tree, tmp_path, backend):
    props, _, proc = router_tree
    exe = tmp_path / backend / 'llama-server'
    exe.parent.mkdir(); exe.touch()
    (proc / 'exe').unlink(); (proc / 'exe').symlink_to(exe)
    assert supervisor.idle_router(props['Id'], str(exe)) == (123, 42, 'a' * 32)
    with pytest.raises(RuntimeError, match='incarnation'):
        supervisor.idle_router(props['Id'], str(supervisor.NATIVE_EXE))
    alias = tmp_path / 'alias'; alias.symlink_to(exe.parent, target_is_directory=True)
    with pytest.raises(RuntimeError, match='immutable'):
        supervisor.idle_router(props['Id'], str(alias / 'llama-server'))


@pytest.mark.parametrize('field,value', [('backend', 'cuda'),
    ('native_executable', '/opt/foreign/llama-server')])
def test_radio_rejects_native_contract_drift(root_scope, monkeypatch, field, value):
    scope, _, config = root_scope
    client = RadioExecutorClient(scope=scope)
    answer = {'ok': True, 'implementation': 'radio-per-resource-v1', 'scope': dict(scope)}
    monkeypatch.setattr(client, '_call', lambda *_args, **_kwargs: answer)
    assert client.available()
    answer['scope'][field] = value
    assert not client.available()
    data = json.loads(config.read_text().split('AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=')[1])
    data['accelerators'][0].pop('native_executable')
    config.write_text('AI_BRIDGE_GATEWAY_VISION_RADIO_PER_RESOURCE=true\nAI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY=' + json.dumps(data))
    with pytest.raises(KeyError):
        supervisor.configured_scope()

# Actual systemd 259 output uses repeated DeviceAllow= rows. Keep legacy
# flattened representation compatible, but reject every containment deviation.
@pytest.mark.parametrize('device_properties,accepted', [
    ('DevicePolicy=closed\nDeviceAllow=/dev/dri/renderD128 rw\nDeviceAllow=/dev/kfd rw', True),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rw /dev/dri/renderD128 rw', True),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rw', False),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rw\nDeviceAllow=/dev/kfd rw', False),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rw\nDeviceAllow=/dev/dri/renderD128 rw\nDeviceAllow=/dev/nvidia0 rw', False),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rwm\nDeviceAllow=/dev/dri/renderD128 rw', False),
    ('DevicePolicy=auto\nDeviceAllow=/dev/kfd rw\nDeviceAllow=/dev/dri/renderD128 rw', False),
    ('DevicePolicy=closed\nDevicePolicy=closed\nDeviceAllow=/dev/kfd rw\nDeviceAllow=/dev/dri/renderD128 rw', False),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd\nDeviceAllow=/dev/dri/renderD128 rw', False),
    ('DevicePolicy=closed\nDeviceAllow=/dev/kfd rw\nDeviceAllow=/dev/dri/renderD128 rw\nDeviceAllow=', False),
])
def test_systemd_device_allow_rows(owned_root, device_properties, accepted):
    instance, owner, phase, _ = owned_root
    phase['device_properties'] = device_properties
    if accepted:
        assert instance.dispatch({'op': 'prepare', 'owner': owner})['ok']
    else:
        with pytest.raises(RuntimeError, match='worker device containment changed'):
            instance.dispatch({'op': 'prepare', 'owner': owner})
        assert instance.blocked and instance.marker.exists()
