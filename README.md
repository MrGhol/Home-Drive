# Home Drive

**A self-hosted photo and video server for your home network, with a FastAPI backend, a browser gallery and a native Android client that finds the server on its own via mDNS.**

<!-- demo GIF here -->

Home Drive keeps your media on a machine you own. A Python server indexes a `media/` folder, generates thumbnails and streams video with HTTP range requests. An Android app (Java) discovers the server on the LAN, then lets you browse, view, upload and auto-back-up photos without any cloud service.

---

## Features

### Backend (`main.py`, FastAPI)
- **REST API with 19 endpoints** for folders, file listing, search, thumbnails, streaming, upload, delete and web login (plus two optional debug endpoints). Interactive docs are served at `/docs`.
- **mDNS / Zeroconf advertising**: on startup the server registers a `_http._tcp.local.` service with TXT records (`name`, `version`, `api`, `server_id`) and unregisters it on shutdown. A persistent UUID in `server_id.txt` lets clients recognise the same server across IP changes.
- **HTTP range streaming** (`GET /media/{path}`): parses `Range: bytes=start-end` and suffix ranges, returns `206 Partial Content` with `Content-Range`, streams 1 MiB chunks asynchronously (`aiofiles`), and returns `416` for unsatisfiable ranges. Video players can therefore seek without downloading the whole file.
- **Image thumbnails with fallbacks**: 320×320 WebP thumbnails, cached in `media/.thumbs/`, keyed by a SHA-1 hash of the path and regenerated when the source changes. Damaged or unusual files go through a fallback chain: full decode, half-resolution decode, JPEG draft-mode decode, a byte scan for the JPEG start-of-image marker, and an ffmpeg decode. If all of them fail, the server draws a placeholder tile with the file's extension and name. EXIF orientation is applied, and HEIC/HEIF is supported through `pillow-heif`.
- **Concurrency-safe thumbnail cache**: a per-file `asyncio.Lock` stops two requests from generating the same thumbnail at once. Writes are atomic (temp file, then rename). Cached files are fully decoded before they are served, and corrupt ones are evicted.
- **Video thumbnails with ffmpeg**: four strategies, from a frame at 0.5 s with autorotate down to an MJPEG fallback for old ffmpeg builds. A semaphore allows at most 2 ffmpeg processes at a time.
- **In-memory search index**: case-insensitive substring search on file names (an empty query returns nothing; `limit` defaults to 50, max 200). The index is built at startup, updated incrementally on upload, delete and rename, and fully rebuilt every 60 s to pick up changes made outside the API.
- **EXIF capture dates**: `DateTimeOriginal` is extracted and cached per folder in `.metadata.json`.
- **Upload validation**: uploads are streamed to disk with size caps (200 MB per photo, 500 MB per video). Filenames are sanitised, and photos are checked with Pillow and videos with `ffprobe` when it is installed. Name conflicts are resolved automatically (`name_1.jpg`), or the file is replaced with `?overwrite=true`.
- **Basic hardening**: an optional API key (`X-Api-Key` header, compared in constant time, or a session cookie for the web UI; keys in the query string are rejected), per-IP sliding-window rate limits (2000 requests / 30 s on reads, 120 requests / 60 s on uploads, folder/file changes and login), path-traversal checks on file paths, generic error messages to clients (details go to the server log), CORS closed by default, and a decompression-bomb limit (200 MP by default).

### Web gallery (`web/index.html`)
- A single-file HTML/CSS/JS gallery served at `/web/`, with no build step.
- Folder grid with rename and delete, lazy-loaded thumbnails (IntersectionObserver), a video list, search, upload, a full-screen viewer with previous/next and download, and a dark/light theme.
- When the server has an API key, the page asks for it on the first `401` and exchanges it for a session cookie (see [Authentication](#authentication)). The 🔑 button logs in again or logs out.

### Android client (`Android/`, Java)
- **Server discovery** with Android `NsdManager` (mDNS). Results are filtered on the server's TXT records. You can also enter an IP manually and check it against `/health`.
- **Tabs**: Media (a timeline grouped by date, with pinch-to-change grid density), Albums (folder browser), Search and Settings.
- **Viewer**: a swipeable full-screen viewer (ViewPager2) with zoomable photos (PhotoView) and video playback through Media3/ExoPlayer, with selectable playback speed (0.5x to 2x). It also offers share, delete and file info.
- **Multi-select** in albums, with share, download and delete actions.
- **Upload**: pick a file, choose a target album, and resolve name conflicts with Rename, Overwrite or Skip.
- **Auto-backup**: a WorkManager job runs every hour. It uploads new `DCIM/Camera` photos and videos to an `AutoBackup` album, at most 10 per run, with optional Wi-Fi-only and charging-only conditions.
- The API key is stored encrypted (AES-GCM, key held in the Android Keystore; older plaintext values are migrated) and sent as an `X-Api-Key` header on every request to the server: Retrofit API calls, Glide thumbnails and ExoPlayer streaming share one OkHttp client. Debug builds log only request lines, never bodies or the key. Warnings appear when a cleartext `http://` URL is not a private or LAN address.

---

## Architecture

```mermaid
flowchart LR
    subgraph LAN
        A[Android app<br/>Retrofit · Glide · ExoPlayer · WorkManager]
        W[Browser<br/>web/index.html]
        subgraph Server[Home Drive server · FastAPI + Uvicorn]
            API[REST API]
            IDX[(In-memory<br/>search index)]
            TH[Thumbnail pipeline<br/>Pillow → ffmpeg → placeholder]
            ST[Range streaming<br/>206 Partial Content]
            MD[Zeroconf mDNS<br/>_http._tcp]
        end
        FS[(media/<br/>photos · videos · .thumbs)]
    end
    MD -- advertise --> A
    A -- "GET /health, REST, multipart upload" --> API
    W -- REST --> API
    API --> IDX
    API --> TH --> FS
    API --> ST --> FS
```

1. When the server starts, it clears stale placeholder thumbnails, builds the search index and registers the mDNS service.
2. The Android app browses `_http._tcp`, resolves the service, checks the TXT records and confirms the server with `GET /health`.
3. Lists and searches return JSON, and the client loads `/thumbnail/...` for grids and `/media/...` for full-size viewing and streaming.

---

## API overview

All endpoints except `/`, `/health`, `/auth/*` and `/docs` require authentication when `MEDIA_API_KEY` is set. The full schema is at `http://<server>:8000/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Server info and feature list |
| GET | `/health` | Discovery handshake: name, version, `server_id`, LAN IP |
| POST | `/auth/login` | Exchange the API key (`{"key": "..."}`) for a session cookie |
| POST | `/auth/logout` | Clear the session cookie |
| GET | `/folders/photos` | Photo albums with file count, size and preview |
| POST | `/folders/photos/{name}` | Create an album |
| PUT | `/folders/photos/{name}` | Rename an album (`{"new_name": "..."}`) |
| DELETE | `/folders/photos/{name}` | Delete an album |
| GET | `/folders/browse?path=` | Hierarchical browse: subfolders and files |
| GET | `/files/photos/{name}?skip=&limit=` | Paginated photos with EXIF date (limit ≤ 200) |
| GET | `/files/videos?skip=&limit=` | Paginated videos |
| GET | `/search?q=&skip=&limit=` | File-name search (non-empty `q`, limit ≤ 200, default 50) |
| GET | `/thumbnail/{path}` | WebP thumbnail (cached) |
| GET | `/thumbnail/video/{path}` | Video thumbnail via ffmpeg |
| GET | `/media/{path}` | Original file, with HTTP range support |
| POST | `/upload/photos/{name}?overwrite=` | Multipart photo upload |
| POST | `/upload/videos?overwrite=` | Multipart video upload |
| DELETE | `/files/{path}` | Delete a file and its thumbnail |
| GET | `/open/{path}` | Minimal HTML preview page |
| GET / DELETE | `/debug/thumbnail/{path}` | Inspect or reset a cached thumbnail (only with `HOMEDRIVE_DEBUG=1`) |

Accepted upload types: images `jpeg, png, webp, gif, heic, heif` (and other `image/*` that Pillow can open); videos `mp4, mov, mkv, webm, avi` (and other `video/*`).

### Authentication

- **No key (default)**: if `MEDIA_API_KEY` is unset, every endpoint is open and the server logs a warning at startup. This is meant for a trusted LAN only.
- **API clients (Android, scripts)**: send `X-Api-Key: <key>` on every request. `?api_key=` in the URL is not accepted, because URLs end up in logs and browser history.
- **Web UI**: browsers cannot add headers to `<img>`/`<video>` requests, so the page posts the key to `POST /auth/login`. The server answers with an `HttpOnly`, `SameSite=Strict` cookie (`Secure` when served over HTTPS) holding a signed, expiring token (30 days), not the key itself. Changing `MEDIA_API_KEY` invalidates all sessions.
- **Failed-login throttling**: wrong keys (header or `/auth/login`) and invalid session cookies are counted per IP. After `AUTH_FAIL_LIMIT` different wrong credentials within 5 minutes, every request from that IP that carries a key or cookie gets `429` (with `Retry-After`) until the window expires. Re-sending the same stale cookie counts only once, so an expired browser session does not lock you out.

```bash
curl -H "X-Api-Key: $MEDIA_API_KEY" http://<server-ip>:8000/folders/photos
```

---

## Tech stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.9+ (tested with 3.14), FastAPI, Uvicorn, Pydantic, aiofiles, python-multipart |
| Media | Pillow, pillow-heif, ffmpeg/ffprobe (optional) |
| Discovery | zeroconf (server), Android NsdManager (client) |
| Web UI | Plain HTML/CSS/JavaScript |
| Tests | pytest, FastAPI TestClient (httpx) |
| Android | Java 11, minSdk 30 / targetSdk 36, Retrofit 2 + OkHttp, Gson, Glide, PhotoView, AndroidX Media3 (ExoPlayer), WorkManager, Material Components, ViewBinding |

---

## Getting started

### 1. Run the server

```bash
git clone https://github.com/MrGhol/Home-Drive.git
cd Home-Drive

python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# optional, for video thumbnails and video validation: install ffmpeg and put it on PATH

# recommended: protect the server with a key
export MEDIA_API_KEY="choose-a-long-random-string"   # PowerShell: $env:MEDIA_API_KEY = "..."

python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

Start the server from the repository root, because `web/` and `server_id.txt` are resolved relative to the working directory. Media is stored in `./media` unless `MEDIA_DIR` is set. On first start the server creates `media/photos`, `media/videos` and `media/.thumbs`.

Run a single Uvicorn worker (no `--workers N`): the search index, rate limiters and thumbnail locks live in process memory, and every worker would also register its own mDNS service.

- Web gallery: `http://<server-ip>:8000/web/`
- API docs: `http://<server-ip>:8000/docs`

### 2. Configuration (environment variables)

| Variable | Default | Effect |
|---|---|---|
| `MEDIA_DIR` | `./media` | Media root |
| `MEDIA_API_KEY` | unset | Turns on API-key protection (header or web session cookie) |
| `HOMEDRIVE_DEBUG` | unset | `1` registers the `/debug/thumbnail/...` diagnostic endpoints |
| `WRITE_RATE_LIMIT` | `120` | Write requests (uploads, folder/file changes, login) allowed per IP per 60 s |
| `AUTH_FAIL_LIMIT` | `10` | Distinct failed keys/cookies per IP within 5 min before authentication is answered with `429` |
| `PORT` | `8000` | Port advertised over mDNS. Pass the same value to `--port` |
| `SERVER_NAME` | `HomeDrive` | Name advertised over mDNS |
| `CORS_ALLOW_ORIGINS` | unset (no cross-origin) | Comma-separated allowed origins |
| `MAX_IMAGE_PIXELS` | `200000000` | Pillow decompression-bomb limit (`0` turns it off) |

### 3. Build the Android app

1. Open the `Android/` folder in Android Studio. The project uses Gradle 9.2.1 and AGP 9.0.1, and the device needs Android 11 (API 30) or later.
2. Run the app on a phone that is on the same Wi-Fi network as the server.
3. Pick the discovered server, or enter `http://<server-ip>:8000` and, if you set one, the API key.

### 4. Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

The suite uses FastAPI's `TestClient` against a temporary `MEDIA_DIR`, so it never touches your real media. It covers authentication (header, cookie, rejected query keys), album delete/rename protection, rate limiting, search validation, thumbnail routing, hidden debug endpoints and generic error responses. The real video-thumbnail test runs when `ffmpeg` is on `PATH` or the `imageio-ffmpeg` package is installed, and is skipped otherwise.

### Media layout

```
media/
├── photos/
│   └── <album>/
│       ├── IMG_0001.jpg
│       └── .metadata.json   # cached EXIF dates
├── videos/
│   └── clip.mp4
└── .thumbs/
    └── <sha1>.webp          # generated thumbnails
```

---

## Project structure

```
Home-Drive/
├── main.py                 # FastAPI server: API, thumbnails, streaming, index, mDNS
├── requirements.txt        # Server dependencies (requirements-dev.txt adds pytest)
├── tests/                  # pytest suite (TestClient, temporary media folder)
├── web/index.html          # Single-file web gallery
├── media/                  # Runtime media root (contents git-ignored)
└── Android/                # Android Studio project
    └── app/src/main/java/com/example/homeserver/
        ├── MainActivity.java          # Bottom navigation + drawer host
        ├── ConnectionFragment.java    # Discovery list + manual connect
        ├── DiscoveryManager.java      # NsdManager mDNS discovery
        ├── TimelineFragment.java      # Date-grouped media timeline
        ├── PhotosFragment.java        # Album browser + multi-select
        ├── SearchFragment.java
        ├── ViewerFragment.java        # Photo/video viewer (ExoPlayer)
        ├── UploadFragment.java        # Upload with conflict resolution
        ├── SettingsFragment.java      # Server, API key, auto-backup settings
        ├── AutoBackupWorker.java      # Hourly WorkManager camera backup
        ├── NetworkUtils.java          # Private/LAN address checks
        ├── HomeDriveGlideModule.java  # Glide uses the authenticated OkHttp client
        └── data/                      # Retrofit API, shared OkHttp client, encrypted key store, models
```

---

## Security notes

Home Drive is built for a **trusted home LAN**. It uses plain HTTP, and the Android app allows cleartext traffic. If you need access from outside your network, put it behind a VPN or a TLS reverse proxy and set `MEDIA_API_KEY`. Do not expose port 8000 directly to the internet.

---

## License

Released under the [MIT License](LICENSE).
