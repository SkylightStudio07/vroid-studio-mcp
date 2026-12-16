"""Export the model open in the app as VRM and place it in a game-engine project.

Unity only for now. The app must be running with a model open. The VRM is written to a staging
directory, checked, then moved into the project so the editor reimports it in place.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'comfy-bridge'))

UNIVRM_GIT = 'https://github.com/vrm-c/UniVRM.git?path=/Packages/{path}#{version}'
UNIVRM_PACKAGES = {'com.vrmc.gltf': 'UniGLTF', 'com.vrmc.univrm': 'VRM', 'com.vrmc.vrm': 'VRM10'}
IMPORTER = {'vrm0': 'com.vrmc.univrm', 'vrm1': 'com.vrmc.vrm'}
EXTENSION = {'vrm0': 'VRM', 'vrm1': 'VRMC_vrm'}


class HandoffError(Exception):
    pass


def read_vrm(path):
    """Return the glTF JSON of a binary VRM, or raise if the container is malformed."""
    data = Path(path).read_bytes()
    if len(data) < 20 or data[:4] != b'glTF':
        raise HandoffError('VRM_INVALID: not a binary glTF container')
    version, total = struct.unpack('<II', data[4:12])
    length, kind = struct.unpack('<II', data[12:20])
    if version != 2 or total != len(data) or kind != 0x4E4F534A or 20 + length > len(data):
        raise HandoffError('VRM_INVALID: bad glTF header or JSON chunk')
    return json.loads(data[20:20 + length]), hashlib.sha256(data).hexdigest(), len(data)


def summarize(gltf, fmt):
    extensions = gltf.get('extensions') or {}
    if EXTENSION[fmt] not in extensions:
        raise HandoffError(f'VRM_INVALID: expected {EXTENSION[fmt]} extension for {fmt}, found {sorted(extensions)}')
    accessors = gltf['accessors']
    meshes = [{'name': m.get('name'), 'vertices': sum(accessors[a]['count'] for a in {p['attributes']['POSITION'] for p in m['primitives']}),
               'morph_targets': len(m['primitives'][0].get('targets', []))} for m in gltf.get('meshes', [])]
    if not meshes or not gltf.get('skins'):
        raise HandoffError('VRM_INVALID: no skinned meshes')
    meta = extensions[EXTENSION[fmt]].get('meta', {})
    return {'meshes': meshes, 'materials': len(gltf.get('materials', [])), 'images': len(gltf.get('images', [])),
            'title': meta.get('name') if fmt == 'vrm1' else meta.get('title')}


def unity_target(profile, name):
    project = Path(profile['project']).resolve()
    manifest = project / 'Packages' / 'manifest.json'
    if not manifest.is_file() or not (project / 'Assets').is_dir():
        raise HandoffError(f'UNITY_PROJECT: {project} is not a Unity project (Packages/manifest.json and Assets/ required)')
    folder = (project / profile.get('folder', 'Assets/Characters')).resolve()
    if (project / 'Assets').resolve() not in [folder, *folder.parents]:
        raise HandoffError('UNITY_PROJECT: folder must be inside Assets/')
    if not name or any(c in name for c in '\\/:*?"<>|') or name.startswith('.'):
        raise HandoffError('NAME: use a plain file name without extension')
    return project, manifest, folder / (name + '.vrm')


def ensure_univrm(manifest, fmt, version, install):
    """Report the UniVRM packages the format needs; add them to the manifest only when asked."""
    data = json.loads(manifest.read_text(encoding='utf-8'))
    dependencies = data.setdefault('dependencies', {})
    wanted = {p: UNIVRM_GIT.format(path=UNIVRM_PACKAGES[p], version=version) for p in ('com.vrmc.gltf', IMPORTER[fmt])}
    missing = {p: url for p, url in wanted.items() if p not in dependencies}
    if missing and install:
        backup = manifest.with_name('manifest.json.before-vroid-handoff')
        if not backup.exists():
            shutil.copyfile(manifest, backup)
        dependencies.update(missing)
        manifest.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        return {'installed': sorted(missing), 'missing': [], 'manifest_backup': str(backup)}
    return {'installed': [], 'missing': missing}


def export(client, staging, name, fmt, title, author, merge):
    state = client.call('state')
    if not state.get('in_edit') or not state.get('ready'):
        raise HandoffError('APP_NOT_READY: open a model in the app first')
    face = client.call('face_bridge_status')
    target = staging / (name + '.vrm')
    arguments = {'output_path': str(target), 'format': fmt}
    if title:
        arguments['title'] = title
    if author:
        arguments['author'] = author
    result = client.call('vrm_export', **arguments)
    merged = None
    if face.get('stored') and merge:
        from merge_face import merge as merge_face, MergeError
        package = client.call('face_package_export')
        probe = client.call('face_probe')
        plain = staging / (name + '.plain.vrm')
        target.replace(plain)
        try:
            merged = merge_face(plain, package['package_path'], probe['probe_path'], target)
        except MergeError as error:
            raise HandoffError(str(error))
        finally:
            Path(probe['probe_path']).unlink(missing_ok=True)
    return target, result, bool(face.get('stored')), merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--profile', default='unity')
    parser.add_argument('--name', required=True, help='asset file name without extension')
    parser.add_argument('--title')
    parser.add_argument('--author')
    parser.add_argument('--source', help='hand off this existing .vrm instead of exporting from the app')
    parser.add_argument('--expressions-from', help='restore appended face expressions from a matching extended VRM')
    parser.add_argument('--no-merge', action='store_true', help='do not bake an embedded face-bridge package into the VRM')
    parser.add_argument('--install-univrm', action='store_true',
                        help='add the missing UniVRM packages to the project manifest (a backup is kept)')
    args = parser.parse_args()
    try:
        config = json.loads(Path(args.config).read_text(encoding='utf-8'))
        profile = config.get('profiles', {}).get(args.profile)
        if not profile:
            raise HandoffError(f'PROFILE: {args.profile} is not defined in {args.config}')
        if profile.get('engine') != 'unity':
            raise HandoffError('PROFILE: only engine "unity" is supported')
        fmt = profile.get('format', 'vrm1')
        if fmt not in IMPORTER:
            raise HandoffError('PROFILE: format must be vrm0 or vrm1')
        project, manifest, destination = unity_target(profile, args.name)
        warnings = []
        with tempfile.TemporaryDirectory(prefix='vroid-handoff-') as staging:
            staging = Path(staging)
            if args.source:
                staged, exported, custom_face, merged = Path(args.source).resolve(), None, False, None
            else:
                from vroid_client import VroidClient
                staged, exported, custom_face, merged = export(VroidClient(config.get('vroid_mcp', 'http://127.0.0.1:17891/mcp')),
                                                               staging, args.name, fmt, args.title, args.author, not args.no_merge)
            expressions = None
            if args.expressions_from:
                from carry_expressions import carry
                extended = staging / (args.name + '.expressions.vrm')
                expressions = carry(staged, args.expressions_from, extended)
                staged = extended
            gltf, digest, size = read_vrm(staged)
            summary = summarize(gltf, fmt)
            if custom_face and not merged:
                warnings.append('The model embeds a Blender face-bridge package and it was not merged; the file has the stock face and no added meshes.')
            packages = ensure_univrm(manifest, fmt, profile.get('univrm_version', 'v0.131.5'), args.install_univrm)
            if packages['missing']:
                warnings.append('Unity will not import the file until these are in Packages/manifest.json (or rerun with --install-univrm): '
                                + json.dumps(packages['missing']))
            destination.parent.mkdir(parents=True, exist_ok=True)
            replaced = destination.exists()
            partial = destination.with_name('.' + destination.name + '.partial')
            shutil.copyfile(staged, partial)
            os.replace(partial, destination)
        print(json.dumps({'ok': True, 'engine': 'unity', 'project': str(project), 'asset': str(destination),
                          'asset_path': destination.relative_to(project).as_posix(), 'replaced': replaced, 'format': fmt,
                          'bytes': size, 'sha256': digest, 'summary': summary, 'packages': packages,
                          'export': exported, 'face_merge': merged, 'expressions': expressions,
                          'warnings': warnings}, indent=2, ensure_ascii=False))
    except Exception as error:
        code = type(error).__name__ if not isinstance(error, HandoffError) else 'HandoffError'
        print(json.dumps({'ok': False, 'error': f'{code}: {error}'}, ensure_ascii=False))
        sys.exit(1)


if __name__ == '__main__':
    main()
