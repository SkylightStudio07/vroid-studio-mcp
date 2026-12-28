"""Create a local study from the repository root. No app calls or reference uploads."""
import argparse
from pathlib import Path
import re
import shutil


def start(root, name):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name):
        raise ValueError('Use a lowercase project slug such as example-maid')
    template = root / 'docs/templates/character-edit-session.md'
    if not (template.is_file() and (root / 'tools/face-bridge').is_dir()):
        raise ValueError('Run from the vroid-studio-mcp repository root')
    folder = root / 'run/characters' / name
    folder.mkdir(parents=True, exist_ok=False)
    for sub in ('reference', 'turnaround', 'eyes', 'review', 'rounds/01'):
        (folder / sub).mkdir(parents=True)
    source = Path(__file__).resolve().parent
    for path in source.rglob('*.py'):
        if path == Path(__file__).resolve():
            continue
        dest = folder / path.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    session = template.read_text(encoding='utf-8').replace(
        '../character-editing-harness.md', '../../../../../docs/character-editing-harness.md')
    (folder / 'rounds/01/Session.md').write_text(session, encoding='utf-8')
    return folder


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    args = parser.parse_args()
    print(start(Path.cwd(), args.name))
