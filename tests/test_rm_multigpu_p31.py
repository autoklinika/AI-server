"""P3.1 configuration contracts only; no manager, GPU or live configuration."""
import configparser
from pathlib import Path
import shutil
import subprocess

import pytest

from ai_bridge.providers.accelerators import AcceleratorRegistry

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / 'deploy/direct-v2'
UNITS = DEPLOY / 'systemd/system'


def ini(path):
    value = configparser.ConfigParser(interpolation=None, strict=True)
    value.read(path)
    return value


def directives(path):
    result = {}
    for line in path.read_text().splitlines():
        if line and not line.startswith(('#', ';', '[')):
            key, value = line.split('=', 1)
            result.setdefault(key, []).append(value)
    return result


def test_exact_presets_and_inactive_registry():
    original = ini(DEPLOY / 'models.ini.example')
    registry = AcceleratorRegistry.model_validate_json(
        (DEPLOY / 'accelerators.multigpu.json.example').read_text())
    assert not registry.active_accelerators
    seen = set()
    for resource, count, port in zip(registry.accelerators, (4, 3), (11437, 11438)):
        name = resource.accelerator_id
        subset = ini(DEPLOY / f'models.{name}.ini.example')
        profiles = set(subset.sections()) - {'*'}
        assert len(profiles) == count
        assert profiles == set(resource.native_models)
        assert not profiles & seen
        seen |= profiles
        for section in subset.sections():
            expected = dict(original[section])
            for key in ('device', 'mmproj-device'):
                if key in expected:
                    expected[key] = resource.runtime_binding
            if section == 'DIRECT-QWEN4':
                expected['lazy-mode'] = 'on'
            assert dict(subset[section]) == expected
        assert not resource.enabled and not resource.binding_verified
        assert resource.device_identity.startswith('P3-REPLACE-')
        assert resource.runtime_binding == ('ROCm0' if name == 'radeon' else 'CUDA0')
        assert resource.native_url == f'http://127.0.0.1:{port}'
        assert directives(DEPLOY / f'{name}.env.example') == {'NATIVE_PORT': [str(port)]}
        assert str(resource.native_cgroup) == f'/sys/fs/cgroup/system.slice/ai-llama@{name}.service'
        assert str(resource.recovery_marker) == f'/var/lib/ai-platform-gpu/{name}.blocked'
        with pytest.raises(ValueError):
            registry.resource_for_model(next(iter(profiles)))
    assert seen == set(original.sections()) - {'*'}


def test_router_reuses_original_runtime_and_cache():
    original = directives(UNITS / 'ai-llama.service.example')
    candidate = directives(UNITS / 'ai-llama@.service.example')
    cache = directives(UNITS / 'ai-llama.service.d/20-cache.conf.example')
    for key, values in original.items():
        if key not in {'Description', 'Environment', 'ExecStart'}:
            assert candidate[key] == values
    expected = original['ExecStart'][0].replace('--port 11437', '--port ${NATIVE_PORT}').replace('models.ini', 'models.%i.ini')
    assert candidate['ExecStart'] == [expected]
    assert candidate['Slice'] == ['system.slice']
    assert candidate['CacheDirectoryMode'] == cache['CacheDirectoryMode'] == ['0700']
    assert candidate['CacheDirectory'] == ['ai-llama-%i']
    assert candidate['Environment'] == [
        original['Environment'][0].replace('ai-llama.service', 'ai-llama@%i.service'),
        'XDG_CACHE_HOME=/var/cache/ai-llama-%i', original['Environment'][1]]
    assert candidate['EnvironmentFile'] == ['/etc/ai-platform/llama/%i.env']
    assert set(candidate) == set(original) | {'Slice', 'CacheDirectory', 'CacheDirectoryMode', 'EnvironmentFile'}


def test_gateway_is_same_service_with_only_router_dependencies_replaced():
    original = directives(UNITS / 'ai-gateway.service.example')
    candidate = directives(UNITS / 'ai-gateway.multigpu.service.example')
    expected = dict(original)
    for key in ('Requires', 'After'):
        expected[key] = [original[key][0].replace('ai-llama.service', 'ai-llama@radeon.service ai-llama@rtx.service')]
    assert candidate == expected  # includes all hardening, credentials, UPS, RADIO, startup
    assert candidate['StateDirectory'] == ['ai-platform-gpu']
    assert 'Conflicts' not in candidate
    assert len(candidate['ExecStart']) == 1
    assert candidate['TimeoutStopSec'] == ['40s']


def test_offline_systemd_verify(tmp_path):
    """Isolated file-only root. Executable/dependency stubs never execute."""
    if not shutil.which('systemd-analyze'):
        pytest.skip('systemd-analyze unavailable; offline verification NOT RUN')
    units = tmp_path / 'etc/systemd/system'
    units.mkdir(parents=True)
    for source, target in [
        ('ai-gateway.multigpu.service.example', 'ai-gateway.service'),
        ('ai-llama@.service.example', 'ai-llama@.service'),
    ]:
        shutil.copyfile(UNITS / source, units / target)
        for command in directives(UNITS / source)['ExecStart']:
            binary = tmp_path / command.split()[0].lstrip('/')
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_text('#!/bin/sh\nexit 0\n')
            binary.chmod(0o755)
    for name in ('sysinit.target', 'basic.target', 'shutdown.target', 'network.target',
                 'network-online.target', 'multi-user.target'):
        (units / name).write_text('[Unit]\nDescription=Offline fixture\n')
    for name in ('ai-egpu-gen3-ha', 'ai-platform-radio', 'ai-ups-rm-coordinator'):
        (units / f'{name}.service').write_text(
            '[Unit]\nDescription=Offline dependency stub\n[Service]\nExecStart=/bin/true\n')
    binary = tmp_path / 'bin/true'
    binary.parent.mkdir()
    binary.write_text('#!/bin/sh\nexit 0\n')
    binary.chmod(0o755)
    result = subprocess.run([
        'systemd-analyze', '--root=' + str(tmp_path), '--man=no', 'verify',
        'ai-gateway.service', 'ai-llama@radeon.service', 'ai-llama@rtx.service',
    ], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not result.stderr.strip(), result.stderr


@pytest.mark.parametrize('name,backend,port', [('radeon', 'rocm', 11437), ('rtx', 'cuda', 11438)])
def test_native_backend_dropin_changes_only_executable_context(name, backend, port):
    value = directives(UNITS / f'ai-llama@{name}.service.d/30-native-backend.conf.example')
    folder = f'/opt/ai-platform/llama-b12974-{backend}'
    expected = directives(UNITS / 'ai-llama@.service.example')['ExecStart'][0]
    expected = expected.replace('/opt/ai-platform/llama-b12974', folder)
    expected = expected.replace('${NATIVE_PORT}', str(port)).replace('%i', name)
    library_path = (f'{folder}:{folder}/_rocm_sdk_core/lib:{folder}/_rocm_sdk_libraries/lib'
                    if backend == 'rocm'
                    else f'{folder}:{folder}/cudart-llama-b12974-bin-ubuntu-cuda-12.8-x64')
    assert value == {'WorkingDirectory': [folder], 'Environment': ['LD_LIBRARY_PATH=' + library_path],
                     'ExecStart': ['', expected]}
