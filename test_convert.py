from pathlib import Path
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import convert


class ConverterTest(unittest.TestCase):
    def test_batch_from_public_spotify_matches_simpmusic_schema(self):
        script = Path(__file__).with_name('convert.py')
        links = ['https://open.spotify.com/playlist/37i9dQZF1DX4JAvHpjipBk?si=abc',
                 'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M']
        with TemporaryDirectory(dir=script.parent) as work:
            result = subprocess.run([sys.executable, str(script), *links], cwd=work,
                                    capture_output=True, encoding='utf-8',
                                    env={**os.environ, 'PYTHONUTF8': '1'}, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            files = list(Path(work).glob('simpmusic-import-*.json'))
            self.assertEqual(len(files), 1)
            data = json.loads(files[0].read_text(encoding='utf-8'))
        self.assertEqual(set(data), {'songs', 'playlists'})
        self.assertEqual(len(data['playlists']), 2)
        self.assertEqual(len(data['playlists'][0]['keys']), 100)
        songs = {s['key']: s for s in data['songs']}
        self.assertEqual(len(songs), len(data['songs']))
        for p in data['playlists']:
            self.assertEqual(set(p), {'title', 'thumbnail', 'keys'})
            self.assertTrue(p['keys'])
            for key in p['keys']:
                self.assertRegex(key, r'^spotify:track:[A-Za-z0-9]{22}$')
                track = songs[key]
                types = {k: type(v) for k, v in track.items()}
                self.assertEqual(types, dict(key=str, title=str, artistName=list,
                                            albumName=str, durationSeconds=int,
                                            isExplicit=bool, thumbnails=str))
                self.assertTrue(track['artistName'])

    def test_api_mode_still_accepts_public_playlists_it_cannot_access_via_api(self):
        pid = 'a' * 22
        result = ('Public', '', [], 0)
        denied = HTTPError(convert.API + pid, 403, 'Forbidden', {}, None)
        with patch.object(convert, 'api_playlist', side_effect=denied), \
             patch.object(convert, 'public_playlist', return_value=result) as public:
            self.assertEqual(convert.load_playlist(pid, 'test-token'), result)
        public.assert_called_once_with(pid)

    def test_api_follows_pages_and_preserves_duplicates(self):
        pid = 'a' * 22
        uri = 'spotify:track:' + 'b' * 22
        track = dict(uri=uri, name='Song', artists=[{'name': 'Band'}], duration_ms=123456,
                     explicit=True, album={'name': 'Album', 'images': [{'url': 'cover'}]})
        root = convert.API + pid
        next_url = root + '/items?offset=50&limit=50'
        responses = [dict(name='Private', images=[]),
                     dict(items=[{'item': track}, {'item': None}], next=next_url, total=3),
                     dict(items=[{'track': track}], next=None, total=3)]
        with patch.object(convert, 'fetch', side_effect=[json.dumps(x) for x in responses]) as fetch:
            title, thumbnail, songs, count = convert.api_playlist(pid, 'test-token')
        self.assertEqual((title, thumbnail, count), ('Private', '', 3))
        self.assertEqual([s['key'] for s in songs], [uri, uri])
        self.assertEqual(songs[0]['albumName'], 'Album')
        self.assertEqual(songs[0]['durationSeconds'], 123)
        self.assertEqual(fetch.call_args.args, (next_url, 'test-token'))

    def test_api_rejects_changed_total_during_pagination(self):
        pid = 'a' * 22
        next_url = convert.API + pid + '/items?offset=1'
        responses = [dict(name='Private'),
                     dict(items=[{'item': None}], next=next_url, total=3),
                     dict(items=[{'item': None}], next=None, total=2)]
        with patch.object(convert, 'fetch', side_effect=[json.dumps(x) for x in responses]):
            with self.assertRaisesRegex(ValueError, 'jumlah item berubah'):
                convert.api_playlist(pid, 'test-token')


if __name__ == '__main__':
    unittest.main()
