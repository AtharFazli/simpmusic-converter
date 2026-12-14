# Spotify ke SimpMusic

Converter batch playlist Spotify ke satu file JSON SimpMusic. Butuh Python 3.10+, tanpa instal paket tambahan.

1. Download lewat **Code > Download ZIP**, lalu ekstrak.
2. Buka CMD di folder hasil ekstrak dan jalankan `py -3 convert.py` (Windows) atau `python3 convert.py` (macOS/Linux).
3. Paste link playlist Spotify, satu per baris. Tekan Enter di baris kosong.
4. Ambil `simpmusic-import-*.json` dari folder ini. Di SimpMusic pilih **Settings > Import playlists**, lalu pilih file.

Bisa juga kasih link sebagai argumen:

```sh
py -3 convert.py "https://open.spotify.com/playlist/37i9dQZF1DX4JAvHpjipBk" "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
```

Semua playlist yang berhasil masuk satu JSON, tetap sebagai playlist terpisah. Urutan dan pengulangan lagu dipertahankan. Program melaporkan playlist gagal dan item Spotify lokal, podcast, atau item yang tidak tersedia. SimpMusic tetap perlu mencari padanan tiap lagu di YouTube Music; yang tidak ketemu bisa dilewati saat impor.

Mode tanpa login hanya membaca playlist publik yang tampil lengkap (maksimal 100 item). Beberapa track dari halaman embed tidak menyertakan album/cover.

Playlist privat atau playlist milik sendiri yang lebih panjang: `py -3 convert.py --api`.
Masukkan user access token Spotify saat diminta. Token tidak disimpan oleh program. Jangan tempel token di chat atau file. Gunakan token OAuth user, bukan token Client Credentials. Scope: playlist-read-private; tambah playlist-read-collaborative kalau perlu akses playlist kolaboratif. Spotify bisa menolak playlist yang bukan milik akun token atau yang tidak bisa diakses akun itu. Batch campuran bisa pakai --api: jika API membalas 403/404, converter mencoba jalur publik untuk playlist itu.

Cara mendapatkan user access token: buat app di [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) dan ikuti [Authorization Code with PKCE](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow). Pakai scope di atas dan akun Spotify yang punya akses ke playlist. Lihat juga [batas akses endpoint playlist](https://developer.spotify.com/documentation/web-api/reference/get-playlists-items).

Tes: `py -3 -B -m unittest -v`.
