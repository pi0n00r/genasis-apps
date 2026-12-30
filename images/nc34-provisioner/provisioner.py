#!/usr/bin/env python3
"""One-shot, catalog-scoped Nextcloud 34 provisioning inside its Compose project."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import provision_apps
import provision_context_agent

ROOT = Path('/opt/nc34')
STATE = Path('/state/reconciliation.json')
HTML_APPS = Path('/nc-html/custom_apps')
SERVICE = 'nc34-provisioner'
BASE = (
    'ghcr.io/pi0n00r/genasis-nextcloud34-common:'
    '34.0.7-5eef1caad232b54db02991e80ada3881549f9b00'
    '@sha256:5e1f3d4f8b4a94e3c1af4a8496c6050af7d9d648955fb86c4088e5cfbcba72e7'
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(*args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=60, check=False)
    require(result.returncode == 0, f'{args[0]} {args[1]} failed: {result.stderr.strip()[:300]}')
    return result.stdout


def inspect(kind, identity):
    data = json.loads(command('docker', kind, 'inspect', identity))
    require(isinstance(data, list) and len(data) == 1, f'Ambiguous {kind} identity')
    return data[0]


def service(project, name):
    ids = command('docker', 'ps', '-a', '--filter', f'label=com.docker.compose.project={project}',
                  '--filter', f'label=com.docker.compose.service={name}', '--format', '{{.ID}}').splitlines()
    require(len(ids) == 1, f'Expected exactly one {name} in the current Compose project')
    details = inspect('container', ids[0])
    labels = details.get('Config', {}).get('Labels') or {}
    require(labels.get('com.docker.compose.project') == project and
            labels.get('com.docker.compose.service') == name, f'{name} Compose identity changed')
    return details


def verify_files():
    manifest = json.loads((ROOT / 'build-manifest.json').read_text())
    require(manifest.get('schema') == 1 and manifest.get('chart_version') == '1.2.9' and
            manifest.get('nextcloud_image') == BASE, 'Provisioner build manifest mismatch')
    for name, expected in manifest['files'].items():
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and
                hashlib.sha256(path.read_bytes()).hexdigest() == expected, f'Locked file changed: {name}')
    return manifest


def verify_image(container, languages):
    configured = container['Config']['Image']
    image_id = container['Image']
    base = inspect('image', BASE)
    expected_repo = BASE.split(':', 1)[0] + '@sha256:' + BASE.rsplit('@sha256:', 1)[1]
    require(expected_repo in base.get('RepoDigests', []), 'Nextcloud base RepoDigest mismatch')
    if not languages:
        require(configured == BASE and image_id == base['Id'], 'Nextcloud base image mismatch')
        return
    require(all(re.fullmatch(r'[A-Za-z0-9_-]{3,7}', x) for x in languages), 'Invalid OCR language')
    lines = [
        f'FROM {BASE}',
        ("RUN apt-get update -o APT::Update::Error-Mode=any || "
         "{ echo 'Failed to update apt cache. Exiting...'; exit 1; }")]
    for lang in languages:
        package = 'tesseract-ocr-' + lang.replace('_', '-')
        lines.append(
            f"RUN apt-get install -y --no-install-recommends {package} || "
            f"{{ echo 'Failed to install [{package}]. Exiting...'; exit 1; }}")
    dockerfile_sha = hashlib.sha256(('\n'.join(lines) + '\n').encode()).hexdigest()
    tag = 'ix-' + BASE.split('@', 1)[0] + '_' + dockerfile_sha
    child = inspect('image', tag)
    base_layers = base.get('RootFS', {}).get('Layers') or []
    child_layers = child.get('RootFS', {}).get('Layers') or []
    require(configured == tag and child.get('Id') == image_id and base_layers and
            child_layers[:len(base_layers)] == base_layers, 'Nextcloud OCR child image mismatch')


def verify_mounts(own, nextcloud):
    def html_source(container, target):
        matches = [m for m in container.get('Mounts', []) if m.get('Destination') == target]
        require(len(matches) == 1 and matches[0].get('Type') == 'bind' and matches[0].get('RW') is True,
                f'{target} must be one writable HTML bind mount')
        return matches[0].get('Source')
    require(html_source(own, '/nc-html') == html_source(nextcloud, '/var/www/html'),
            'Provisioner and Nextcloud HTML mounts differ')
    require(HTML_APPS.is_dir() and not HTML_APPS.is_symlink(), 'Custom apps directory unavailable')
    sockets = [m for m in own.get('Mounts', []) if m.get('Destination') == '/var/run/docker.sock']
    require(len(sockets) == 1 and sockets[0].get('Source') == '/var/run/docker.sock',
            'Docker socket mount changed')
    state_mounts = [m for m in own.get('Mounts', []) if m.get('Destination') == '/state']
    require(len(state_mounts) == 1 and state_mounts[0].get('Type') == 'bind' and
            state_mounts[0].get('RW') is True and state_mounts[0].get('Source') != html_source(own, '/nc-html'),
            'Private reconciliation state mount changed')


def receipt(state, generation, detail=None):
    payload = {'schema': 1, 'state': state, 'generation': generation,
               'timestamp': datetime.now(timezone.utc).isoformat(), 'detail': detail}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=STATE.parent, prefix='.reconciliation-', delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            stream.write((json.dumps(payload, sort_keys=True, separators=(',', ':')) + '\n').encode())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, STATE)
        fd = os.open(STATE.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def ready(project, container_id):
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        nextcloud = service(project, 'nextcloud')
        harp = service(project, 'harp')
        require(nextcloud['Id'] == container_id and nextcloud['State']['Running'], 'Nextcloud container changed')
        require(harp['State']['Running'], 'HaRP stopped during provisioning')
        if nextcloud['State'].get(
                'Health',
                {}).get('Status') == 'healthy' and harp['State'].get(
                'Health',
                {}).get('Status') == 'healthy':
            try:
                status = json.loads(provision_apps.run_occ(container_id, 'status', '--output=json'))
                if (status.get('installed') is True and status.get('maintenance') is False and
                        str(status.get('versionstring', '')).startswith('34.0.7')):
                    return
            except (RuntimeError, ValueError):
                pass
        time.sleep(10)
    raise RuntimeError('Nextcloud/HaRP did not become ready within 600 seconds')


def main():
    verify_files()
    own = inspect('container', os.environ['HOSTNAME'])
    labels = own.get('Config', {}).get('Labels') or {}
    project = labels.get('com.docker.compose.project')
    require(project == 'ix-nextcloud' and labels.get('com.docker.compose.service') == SERVICE,
            'Provisioner must run in the reviewed nextcloud Compose project')
    nextcloud = service(project, 'nextcloud')
    require(nextcloud['State']['Running'], 'Nextcloud is not running')
    languages = [x for x in os.environ.get('OCR_LANGUAGES', '').split(',') if x]
    verify_image(nextcloud, languages)
    verify_mounts(own, nextcloud)
    generation_input = {'project': project, 'chart_version': '1.2.9',
                        'configured_image': nextcloud['Config']['Image'],
                        'image_id': nextcloud['Image'], 'files': verify_files()['files']}
    generation = hashlib.sha256(
        json.dumps(
            generation_input,
            sort_keys=True,
            separators=(
                ',',
                ':')).encode()).hexdigest()
    previous = json.loads(STATE.read_text()) if STATE.is_file() else None
    if previous is not None:
        require(previous.get('schema') == 1 and previous.get('generation') == generation,
                'A prior provisioner receipt belongs to another generation; review before retry')
    receipt('pending', generation)
    try:
        ready(project, nextcloud['Id'])
        if previous is None:
            provision_apps.provision(
                ROOT / 'app-packages.lock.yaml',
                HTML_APPS,
                Path('/state/cache'),
                nextcloud['Id'],
                install_absent=True)
            outcome = provision_context_agent.provision(
                nextcloud['Id'],
                ROOT / 'context-agent.lock.yaml',
                ROOT / 'context-agent-info.xml')
        else:
            provision_apps.provision(
                ROOT / 'app-packages.lock.yaml',
                HTML_APPS,
                Path('/state/cache'),
                nextcloud['Id'],
                install_absent=False)
            current = provision_context_agent.installed_version(nextcloud['Id'])
            if current != ('2.13.0.1', 'enabled'):
                raise RuntimeError('Existing Context Agent version differs; explicit operator recovery required')
            try:
                outcome = provision_context_agent.provision(
                    nextcloud['Id'], ROOT / 'context-agent.lock.yaml', ROOT / 'context-agent-info.xml')
            except RuntimeError:
                outcome = provision_context_agent.provision(
                    nextcloud['Id'],
                    ROOT / 'context-agent.lock.yaml',
                    ROOT / 'context-agent-info.xml',
                    repair_runtime=True)
        verify_image(service(project, 'nextcloud'), languages)
        receipt('qualified', generation, outcome)
        print(json.dumps({'state': 'qualified', 'generation': generation, 'context_agent': outcome}, sort_keys=True))
    except Exception as error:
        receipt('failed', generation, type(error).__name__ + ': ' + str(error)[:200])
        raise


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print('NC34 provisioner failed: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
