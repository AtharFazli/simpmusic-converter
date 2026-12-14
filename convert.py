import argparse
import base64
from datetime import datetime
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


SPOTIFY = 'https://open.spotify.com'
API = 'https://api.spotify.com/v1/playlists/'
ID = '[A-Za-z0-9]{22}'
TRACK = re.compile(r'spotify:track:' + ID)


def playlist_id(link):
    uri = re.fullmatch(r'spotify:playlist:(' + ID + ')', link)
    if uri:
        return uri[1]
    parts = urlsplit(link)
    path = re.fullmatch(r'/(?:intl-[a-zA-Z-]+/)?playlist/(' + ID + r')/?', parts.path)
    if parts.scheme != 'https' or parts.netloc.lower() != 'open.spotify.com' or not path:
        raise ValueError('Link bukan playlist Spotify (pakai Share > Copy link to playlist).')
    return path[1]


def fetch(url, token=None):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    if token:
        req.add_unredirected_header('Authorization', f'Bearer {token}')
    with urlopen(req, timeout=20) as response:
        return response.read()


def script_data(page, name, encoded=False):
    match = re.search(rb'<script\b[^>]*\bid="' + name + rb'"[^>]*>(.*?)</script>', page, re.S)
    if not match:
        raise ValueError('Data playlist tidak ada di halaman Spotify. Kalau privat, pakai --api.')
    return json.loads(base64.b64decode(match[1]) if encoded else match[1])


def image(sources):
    return sources[0]['url'] if sources else ''


def song(uri, title, artists, duration, explicit, album='', cover=''):
    if not isinstance(title, str) or not title.strip() or not artists or not all(
        isinstance(a, str) and a.strip() for a in artists
    ):
        raise ValueError('Judul atau artis lagu tidak lengkap.')
    return dict(key=uri, title=title, artistName=artists, albumName=album,
                durationSeconds=duration, isExplicit=explicit, thumbnails=cover)


def public_playlist(pid):
    url = f'{SPOTIFY}/playlist/{pid}'
    state = script_data(fetch(url), b'initialState', encoded=True)
    info = state['entities']['items'].get(f'spotify:playlist:{pid}')
    if not info or info.get('__typename') != 'Playlist':
        raise ValueError('Playlist tidak tersedia tanpa login. Coba --api.')
    content = info['content']
    total = content['totalCount']
    if total > 100:
        raise ValueError(f'{total} item; halaman publik maksimal 100. Pakai --api untuk playlist milik lu.')
    full = {}
    for entry in content['items']:
        track = entry['itemV3']['data']
        if TRACK.fullmatch(track.get('uri', '')):
            full[track['uri']] = track

    if len(content['items']) == total:
        rows = [entry['itemV3']['data'] for entry in content['items']]
    else:
        data = script_data(fetch(f'{SPOTIFY}/embed/playlist/{pid}'), b'__NEXT_DATA__')
        rows = data['props']['pageProps']['state']['data']['entity']['trackList']
    if len(rows) != total:
        raise ValueError(f'Spotify menampilkan {len(rows)} dari {total} item. Pakai --api; playlist ini tidak ditulis.')

    songs = []
    for track in rows:
        uri = track.get('uri', '')
        if not TRACK.fullmatch(uri):
            continue
        detail = full.get(uri)
        if detail and detail.get('identityTrait'):
            identity = detail['identityTrait']
            album = ((identity.get('contentHierarchyParent') or {}).get('identityTrait') or {}).get('name') or ''
            visual = (detail.get('visualIdentityTrait') or {}).get('squareCoverImage') or {}
            cover = ((visual.get('image') or {}).get('data') or {}).get('sources')
            experience = detail['consumptionExperienceTrait']
            songs.append(song(uri, identity['name'], [a['name'] for a in identity['contributors']['items']],
                              (experience.get('duration') or {}).get('seconds') or 0,
                              'CONTENT_RATING_EXPLICIT' in (experience.get('contentRatings') or []),
                              album, image(cover)))
        else:
            # ponytail: embed has no album/cover per track; use Web API for richer metadata.
            # shortcut: use embed's artist credit as-is, use Web API for separate artist names.
            songs.append(song(uri, track['title'], [track['subtitle']], (track.get('duration') or 0) // 1000,
                              bool(track.get('isExplicit'))))
    covers = (info.get('images') or {}).get('items') or []
    return info['name'], image(covers[0].get('sources') if covers else []), songs, total


def api_playlist(pid, token):
    root = API + pid
    info = json.loads(fetch(root, token))
    endpoint = root + '/items'
    url = endpoint + '?limit=50&additional_types=track,episode'
    visited = set()
    songs = []
    count = 0
    total = None
    while url:
        if url.split('?', 1)[0] != endpoint or url in visited:
            raise ValueError('Spotify API mengirim URL pagination yang tidak valid.')
        visited.add(url)
        page = json.loads(fetch(url, token))
        if total is not None and page['total'] != total:
            raise ValueError('Spotify API: jumlah item berubah saat membaca playlist. Coba lagi.')
        total = page['total']
        count += len(page['items'])
        for entry in page['items']:
            track = entry.get('item', entry.get('track')) or {}
            uri = track.get('uri', '')
            if entry.get('is_local') or track.get('is_local') or not TRACK.fullmatch(uri):
                continue
            album = track.get('album') or {}
            songs.append(song(uri, track['name'], [a['name'] for a in track['artists']],
                              track['duration_ms'] // 1000, track['explicit'],
                              album.get('name') or '', image(album.get('images'))))
        url = page['next']
        if not url and count != page['total']:
            raise ValueError(f'Spotify API mengirim {count} dari {page["total"]} item. Coba lagi.')
    return info['name'], image(info.get('images')), songs, count


def load_playlist(pid, token):
    if not token:
        return public_playlist(pid)
    try:
        return api_playlist(pid, token)
    except HTTPError as exc:
        if exc.code not in (403, 404):
            raise
        try:
            return public_playlist(pid)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as fallback:
            raise ValueError(f'Spotify API HTTP {exc.code}; jalur publik juga gagal: {fallback}') from None


def main():
    parser = argparse.ArgumentParser(description='Gabungkan link playlist Spotify ke satu JSON SimpMusic.')
    parser.add_argument('links', nargs='*', help='Link Spotify; kosong untuk paste beberapa baris.')
    parser.add_argument('--api', action='store_true', help='Pakai Web API; prompt token jika SPOTIFY_ACCESS_TOKEN kosong.')
    args = parser.parse_args()
    links = args.links
    if not links:
        print('Paste link Spotify, satu per baris. Enter di baris kosong untuk convert.')
        for line in sys.stdin:
            if not line.strip():
                break
            links.extend(line.split())
    if not links:
        parser.error('Belum ada link playlist.')
    token = (os.getenv('SPOTIFY_ACCESS_TOKEN') or getpass('Spotify user access token: ')).strip() if args.api else None
    if args.api and not token:
        parser.error('Token kosong.')

    playlists, songs, seen = [], {}, set()
    failed = False
    for index, link in enumerate(links, 1):
        try:
            pid = playlist_id(link)
            if pid in seen:
                continue
            seen.add(pid)
            title, cover, tracks, total = load_playlist(pid, token)
            if not tracks:
                raise ValueError('Tidak ada lagu Spotify yang bisa diimpor.')
            playlists.append(dict(title=title, thumbnail=cover, keys=[s['key'] for s in tracks]))
            for track in tracks:
                key = track['key']
                if key not in songs or track['albumName']:
                    songs[key] = track
            skipped = f'; {total - len(tracks)} item non-lagu/lokal/tidak tersedia dilewati' if total != len(tracks) else ''
            print(f'[{index}] {title}: {len(tracks)} lagu{skipped}')
        except HTTPError as exc:
            failed = True
            hint = {401: ' Token salah atau kedaluwarsa.', 403: ' Cek izin akses playlist.',
                    404: ' Cek link dan apakah playlist bisa diakses.',
                    429: ' Kena batas request Spotify; coba lagi nanti.'}.get(exc.code, '')
            print(f'[{index}] Gagal: Spotify HTTP {exc.code}.{hint}', file=sys.stderr)
            if exc.code in (401, 429):
                break
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            failed = True
            print(f'[{index}] Gagal: {exc}', file=sys.stderr)

    if not playlists:
        print('Tidak ada JSON yang dibuat.', file=sys.stderr)
        return 1
    out = Path(f'simpmusic-import-{datetime.now():%Y%m%d-%H%M%S-%f}.json')
    temp = out.with_suffix('.tmp')
    with temp.open('x', encoding='utf-8') as file:
        try:
            json.dump(dict(songs=list(songs.values()), playlists=playlists), file, ensure_ascii=False, indent=2)
        except BaseException:
            file.close()
            temp.unlink(missing_ok=True)
            raise
    temp.rename(out)
    print(f'{len(playlists)} playlist, {len(songs)} lagu unik: {out.resolve()}')
    return int(failed)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, KeyboardInterrupt, EOFError) as exc:
        raise SystemExit(f'Berhenti: {exc}') from None
