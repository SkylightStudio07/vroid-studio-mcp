"""Import a handed-off VRM in Unity batch mode and report what the importer produced.

Close the project in the Unity editor first: batch mode cannot open a project that is already open.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unity', required=True, help='path to Unity.exe')
    parser.add_argument('--project', required=True)
    parser.add_argument('--asset', required=True, help='project-relative path, e.g. Assets/Characters/name.vrm')
    parser.add_argument('--keep-fixture', action='store_true')
    parser.add_argument('--shots', help='also render front/side views into this directory (needs a GPU; not -nographics)')
    parser.add_argument('--log', help='keep the Unity log at this path')
    args = parser.parse_args()
    project = Path(args.project).resolve()
    editor = project / 'Assets' / 'Editor'
    fixture = editor / 'VroidHandoffCheck.cs'
    created_folder = not editor.exists()
    editor.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).parent / 'unity-check' / 'VroidHandoffCheck.cs', fixture)
    with tempfile.TemporaryDirectory(prefix='vroid-handoff-check-') as scratch:
        report, log = Path(scratch) / 'report.json', Path(scratch) / 'unity.log'
        command = [args.unity, '-batchmode', '-projectPath', str(project), '-executeMethod', 'VroidHandoffCheck.Run',
                   '-handoffAsset', args.asset, '-handoffReport', str(report), '-logFile', str(log)]
        command += ['-handoffShots', str(Path(args.shots).resolve())] if args.shots else ['-nographics']
        code = subprocess.run(command).returncode
        result = json.loads(report.read_text(encoding='utf-8')) if report.exists() else {}
        errors = [line for line in log.read_text(encoding='utf-8', errors='replace').splitlines()
                  if 'error CS' in line or 'Exception' in line][:20] if log.exists() else []
        if args.log and log.exists():
            shutil.copyfile(log, args.log)
    if not args.keep_fixture:
        for path in (fixture, fixture.with_suffix('.cs.meta')):
            path.unlink(missing_ok=True)
        if created_folder and not any(editor.iterdir()):
            editor.rmdir()
            editor.with_name('Editor.meta').unlink(missing_ok=True)
    ok = code == 0 and result.get('prefab') and result.get('renderers', 0) > 0 and result.get('missing_materials') == 0
    print(json.dumps({'ok': bool(ok), 'unity_exit': code, 'report': result, 'log_errors': errors}, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
