#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)).
"""Offline release mapping and source-closure regressions."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WineReleaseTests(unittest.TestCase):
    def test_unqualified_release_cannot_prepare_assets(self):
        result = subprocess.run(
            [sys.executable, '-I', ROOT / 'scripts/prepare-wine-release.py',
             'nonexistent-candidate', 'unused-output', '--release', 'wine-11.22-macgacha-9.9'],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('invalid choice', result.stderr)

    def test_wine1122_mapping_never_relabels_historical_release_or_accepts_paths(self):
        spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/prepare-wine-release.py')
        release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(release)
        # Every qualified release keeps its own archive digest. A later build never replaces an earlier one.
        self.assertEqual(release.QUALIFIED_RELEASES['wine-11.22-macgacha-1.0'],
                         '4daf157d0438c014ce3d9175cdf846f36ddc7f2b3514d4180ff3602b31591423')
        self.assertEqual(release.QUALIFIED_RELEASES['wine-11.22-macgacha-1.1'],
                         '7f94d744e0337aff77041d844dbc58af50727166fc303dc6b3f8330e7171e21e')
        self.assertEqual(release.QUALIFIED_RELEASES['wine-11.22-macgacha-1.3'],
                         'a2a485c34f24217677ea2246a14513cd44ba915a91891f092596f1b55ea43797')
        self.assertEqual(release.QUALIFIED_RELEASES['wine-11.22-macgacha-1.4'],
                         '6788f1a311bb41bfdb9c4fa19e918155f6a866bd92ddcf95b65fceb7bfb2e7d5')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); candidate = root / 'candidate'; candidate.mkdir()
            runtime = candidate / 'wine'; (runtime / 'bin').mkdir(parents=True)
            (runtime / 'bin/wine').write_text('wrapper')
            (runtime / 'bin/wine.real').write_bytes(b'loader')
            sources = candidate / 'source-inputs'; sources.mkdir()
            (sources / 'upstream.tar.xz').write_bytes(b'official source')
            receipt = dict(version='11.22-candidate', entries=release.build.inventory(runtime),
                           sourceInputEntries=release.build.inventory(sources))
            (candidate / 'receipt.json').write_text(json.dumps(receipt))
            archive = candidate / '11.22-candidate.tar.xz'
            release.build.archive(runtime, archive)
            expected = release.build.sha(archive)
            name = 'wine-11.22-macgacha-1.0'
            release.prepare(candidate, root / 'release', expected, name=name)
            self.assertEqual((root / 'release' / (name + '.tar.xz')).read_bytes(), archive.read_bytes())
            self.assertFalse((root / 'release/wine-11.20-macgacha-1.0.tar.xz').exists())
            with tarfile.open(root / 'release' / (name + '-sources.tar.xz')) as source_archive:
                mapping = json.load(source_archive.extractfile('sources/RELEASE-MAPPING.json'))
                self.assertEqual(mapping['release'], name)
                self.assertEqual(mapping['sha256'], expected)
            for bad in ['../wine', '/tmp/wine', 'wine-11.22/escape']:
                with self.assertRaises(ValueError):
                    release.prepare(candidate, root / 'bad', expected, name=bad)
                self.assertFalse((root / 'bad').exists())

    def test_maps_qualified_bytes_and_retains_complete_sources(self):
        spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/prepare-wine-release.py')
        release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(release)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); candidate = root / 'candidate'; candidate.mkdir()
            runtime = candidate / 'wine'; (runtime / 'bin').mkdir(parents=True)
            (runtime / 'bin/wine').write_text('wrapper')
            (runtime / 'bin/wine.real').write_bytes(b'loader')
            sources = candidate / 'source-inputs'; sources.mkdir()
            (sources / 'original.tar.gz').write_bytes(b'original source')
            receipt = dict(version='preview4', entries=release.build.inventory(runtime),
                           sourceInputEntries=release.build.inventory(sources))
            (candidate / 'receipt.json').write_text(json.dumps(receipt))
            release.build.archive(runtime, candidate / 'preview4.tar.xz')
            expected = release.build.sha(candidate / 'preview4.tar.xz')
            release.prepare(candidate, root / 'release', expected)
            binary = root / 'release/wine-11.20-macgacha-1.0.tar.xz'
            self.assertEqual(release.build.sha(binary), expected)
            with tarfile.open(root / 'release/wine-11.20-macgacha-1.0-sources.tar.xz') as archive:
                self.assertEqual(archive.extractfile('sources/source-inputs/original.tar.gz').read(), b'original source')
                self.assertIn('sources/receipt.json', archive.getnames())
            (sources / 'original.tar.gz').write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'source'):
                release.prepare(candidate, root / 'bad', expected)
            self.assertFalse((root / 'bad').exists())


if __name__ == '__main__': unittest.main()
