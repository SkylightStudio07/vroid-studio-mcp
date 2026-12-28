"""Offline checks for the installed layout and UV recovery. No app required."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/vroid-character/scripts'
sys.path.insert(0, str(SCRIPTS))
from start_character import start


class CharacterSkill(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        (self.root / 'tools/face-bridge').mkdir(parents=True)
        (self.root / 'docs/templates').mkdir(parents=True)
        (self.root / 'docs/templates/character-edit-session.md').write_text('session')
        self.folder = start(self.root, 'first')
        env = patch.dict(os.environ, VROID_TEXTURE_ROOT=str(self.root / 'textures'))
        env.start()
        self.addCleanup(env.stop)

    def test_independent_workspaces(self):
        other = start(self.root, 'second')
        for folder in [self.folder, other]:
            result = subprocess.check_output([sys.executable, '-c',
                'import vc; print(vc.texture_workspace())'], cwd=folder, text=True)
            self.assertEqual(Path(result.strip()), self.root / 'textures' / folder.name)
            self.assertFalse((folder / 'SELECTED.txt').exists())
        with self.assertRaises(FileExistsError):
            start(self.root, 'first')
        with self.assertRaises(ValueError):
            start(self.root, '../first')

    def test_unseen_iris(self):
        for name in ['base', 'candidate']:
            folder = self.folder / name
            folder.mkdir()
            data = dict(fingerprint=dict(params={}, textures={}), jitter=dict(max_delta=0),
                        eyes=[dict(found=False), dict(found=False)])
            (folder / 'report.json').write_text(json.dumps(data))
            Image.new('RGB', (128, 80)).save(folder / 'front.png')
        subprocess.run([sys.executable, 'orch/eyecheck.py', 'compare', 'base', 'candidate'],
                       check=True, cwd=self.folder, stdout=subprocess.PIPE)
        rep = json.loads((self.folder / 'candidate/compare.json').read_text())
        self.assertFalse(rep['face_data_changed'])
        self.assertEqual(rep['iris_detection'], 'unverified')

    def test_uv(self):
        # Load the staged module without invoking the live MCP client.
        import importlib.util
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location('uvpass', self.folder / 'orch/uvpass.py')
        uv = importlib.util.module_from_spec(spec)
        fake = SimpleNamespace(texture_workspace=lambda: str(self.folder))
        with patch.dict(sys.modules, vc=fake), patch.object(sys, 'path', sys.path.copy()):
            spec.loader.exec_module(uv)
        orig = np.full((4, 8, 4), 73, dtype=np.uint8)
        state = orig.copy()
        revision = 1

        def call(name, **args):
            nonlocal revision
            if name == 'texture_export':
                Image.fromarray(state).save(args['output_path'])
            elif name == 'texture_import':
                self.assertEqual(args['expected_revision'], revision)
                with Image.open(args['input_path']) as image:
                    state[:] = np.asarray(image)
                revision += 1
            else:
                self.fail(name)
            return dict(ok=True, revision=revision, pixel_sha256=state.tobytes().hex())

        uv.vc.text = call
        uv.target = lambda *_: ('face', 'line')
        output = self.folder / 'test.npz'
        with patch.object(uv, 'grab', side_effect=RuntimeError('lost frame')):
            with self.assertRaisesRegex(RuntimeError, 'lost frame'):
                uv.main('line', output)
        self.assertFalse(output.exists())
        np.testing.assert_array_equal(state, orig)
        uv.grab = lambda: state[..., 0].astype(np.int16)
        uv.main('line', output)
        np.testing.assert_array_equal(state, orig)
        with np.load(output) as maps:
            y, x = np.indices(state.shape[:2])
            np.testing.assert_array_equal(maps['u'], x // 2 * 2 + 1)
            np.testing.assert_array_equal(maps['v'], y // 2 * 2 + 1)


if __name__ == '__main__':
    unittest.main()
