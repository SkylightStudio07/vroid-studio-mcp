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

    def test_iris_visibility(self):
        # The hidden frame retains the lid. Only the iris and its upper extension change.
        hidden = np.full((18, 36, 3), 240, dtype=np.uint8)
        hidden[5:7, :] = 20
        shown = hidden.copy()
        shown[7:13, 6:11] = (12, 130, 190)
        shown[7:13, 24:29] = (170, 40, 52)
        shown[3, 9] = shown[4, 10] = (12, 130, 190)
        shown[2, 30, 0] = 239
        Image.fromarray(hidden).save(self.folder / 'off.png')
        Image.fromarray(shown).convert('RGBA').save(self.folder / 'on.png')
        cmd = [sys.executable, 'orch/iris_visibility.py', 'on.png', 'off.png',
               '--box', '3', '2', '16', '16', '--box', '20', '2', '33', '16', '--noise', '1']
        result = json.loads(subprocess.check_output(cmd, cwd=self.folder))
        left, right = result['windows']
        self.assertEqual(left['regions'], [
            dict(pixels=30, box=[6, 7, 11, 13]), dict(pixels=2, box=[9, 3, 11, 5])])
        self.assertEqual(left['peak'], 228)
        self.assertEqual((right['pixels'], right['raw_pixels']), (30, 31))
        self.assertEqual(right['regions'], [dict(pixels=30, box=[24, 7, 29, 13])])

        from orch.iris_visibility import compare
        on, off = self.folder / 'on.png', self.folder / 'off.png'
        Image.fromarray(hidden).save(on)
        self.assertEqual(compare(on, off)['windows'][0]['regions'], [])
        with self.assertRaises(ValueError):
            compare(on, off, [[0, 0, 37, 18]])
        with self.assertRaises(ValueError):
            compare(on, on)
        Image.new('RGBA', (36, 18), (50, 30, 70, 0)).save(on)
        with self.assertRaises(ValueError):
            compare(on, off)
        Image.new('RGB', (35, 18)).save(on)
        with self.assertRaises(ValueError):
            compare(on, off)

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
