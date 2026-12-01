#!/usr/bin/env python3
"""Publish an exact verified distribution ZIP without building or repackaging it."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile


def output(*args):
    return subprocess.check_output(list(map(str, args)), text=True).strip()


def publish_omarchy_latest(repository, tag, source, archive, checksum, notes):
    name = f'omarchy-{checksum}.zip'
    title = 'Omarchy for LargeDroid'
    url = f'https://github.com/{repository}/releases/download/{tag}/{name}'
    notes = f'**Current download:** [Omarchy ZIP]({url})\n\n{notes}'
    view = ['gh', 'release', 'view', tag, '-R', repository, '--json', 'isDraft,assets']
    previous = subprocess.run(view, capture_output=True, text=True)
    release = json.loads(previous.stdout) if previous.returncode == 0 else None
    if release is not None and release['isDraft']:
        raise ValueError('The Omarchy channel already exists as a draft')
    assets = release['assets'] if release else []
    matching = next((item for item in assets if item['name'] == name), None)
    if matching is None:
        with tempfile.TemporaryDirectory(prefix='arlinux-publish-') as temporary:
            asset = Path(temporary) / name
            shutil.copyfile(archive, asset)
            if release is None:
                subprocess.run(['gh', 'release', 'create', tag, str(asset), '-R', repository,
                                '--target', source, '--title', title, '--latest', '--notes', notes], check=True)
            else:
                subprocess.run(['gh', 'release', 'upload', tag, str(asset), '-R', repository], check=True)
    release = json.loads(output(*view))
    uploaded = [item for item in release['assets'] if item['state'] == 'uploaded'
                and re.fullmatch(r'omarchy-[0-9a-f]{64}\.zip', item['name'])
                and item['digest'] == 'sha256:' + item['name'][len('omarchy-'):-len('.zip')]]
    ordered = sorted(uploaded, key=lambda item: int(item['apiUrl'].rsplit('/', 1)[-1]), reverse=True)
    current = ordered[0] if ordered else None
    if release['isDraft'] or current is None or current['name'] != name or current['size'] != archive.stat().st_size:
        raise ValueError('Published Omarchy channel does not point to the verified archive')
    subprocess.run(['gh', 'release', 'edit', tag, '-R', repository,
                    '--title', title, '--latest', '--notes', notes], check=True)
    # Keep the previous immutable URL available for readers already downloading it.
    for obsolete in ordered[2:]:
        subprocess.run(['gh', 'release', 'delete-asset', tag, obsolete['name'],
                        '-R', repository, '--yes'], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('distribution', choices=('debian', 'lxqt', 'plasma', 'arch', 'omarchy'))
    parser.add_argument('tag')
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    omarchy_channel = args.distribution == 'omarchy' and args.tag == 'omarchy-latest'
    if not omarchy_channel and not re.fullmatch(r'v\d+\.\d+\.\d+', args.tag):
        raise ValueError('Use a version tag such as v0.1.4, or omarchy-latest for Omarchy')
    framework = Path(__file__).resolve().parents[1]
    if output('git', '-C', framework, 'status', '--porcelain', '--untracked-files=normal'):
        raise ValueError('Commit framework changes before publishing')
    archive = args.archive.resolve(strict=True)
    # Consume the producer's receipt and ordinary bundle safety/hash validation.
    receipt = json.loads(archive.with_suffix('.json').read_text())
    with archive.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    if receipt['desktopSha256'] != checksum:
        raise ValueError('Archive differs from its producer receipt')
    subprocess.run([sys.executable, str(framework/'tools/bundle.py'), 'verify', str(archive)], check=True)
    with zipfile.ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read('manifest.json'))
        if manifest['distributionId'] != args.distribution or 'device-build' in bundle.namelist():
            raise ValueError('Expected a consumer bundle for the requested distribution')
    recipe = json.loads((framework/f'tools/build/components/{args.distribution}.json').read_text())
    repository = recipe['repository']
    tree = output('git', '-C', framework, 'ls-tree', 'HEAD', 'distributions/'+args.distribution)
    source = tree.split()[2]
    output('gh', 'api', f'repos/{repository}/commits/{source}', '--jq', '.sha')
    component_receipt = archive.parent / 'github-component.json'
    revision = (json.loads(component_receipt.read_text())['framework'] if component_receipt.is_file()
                else output('git', '-C', framework, 'rev-parse', 'HEAD'))
    notes = (f'Import this ZIP into ARLinux 0.6.4 or later. Keep it zipped. '
             f'Guest Tools are supplied by the APK and pinned when the environment is created.\n\n'
             f'- Protocol: {manifest["protocol"]}\n- Distribution source: `{source}`\n'
             f'- Framework: `{revision}`\n- Size: {archive.stat().st_size} bytes\n'
             f'- SHA-256: `{checksum}`\n')
    if omarchy_channel:
        publish_omarchy_latest(repository, args.tag, source, archive, checksum, notes)
        print(output('gh', 'release', 'view', args.tag, '-R', repository, '--json', 'url', '--jq', '.url'))
        return
    with tempfile.TemporaryDirectory(prefix='arlinux-publish-') as temporary:
        asset = Path(temporary)/(args.distribution+'.zip')
        shutil.copyfile(archive, asset)
        subprocess.run(['gh', 'release', 'create', args.tag, str(asset),
                        '-R', repository, '--target', source,
                        '--title', f'{args.distribution.title()} {args.tag}', '--notes', notes], check=True)
    print(output('gh', 'release', 'view', args.tag, '-R', repository, '--json', 'url', '--jq', '.url'))


if __name__ == '__main__':
    main()
