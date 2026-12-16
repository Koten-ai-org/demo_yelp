# LocalAI (Yelp Demo)

Vite + React SPA for local business discovery. Home is the ask screen. It posts `POST /api/search` and keeps the written reply in the chat, with places for the latest reply in the rail. Explore posts the same route for a catalog search. Business details still read the bundled sample catalog in `frontend/src/data/catalog.json` (100 businesses; the first is Trend Eye Care). Photos are static files under `frontend/public/business-images`.

Home and Explore need the API process, a Zeus URL, and `LLM_API_KEY`.

## Features

- Home is the ask screen. An empty visit shows the hero, the summary chip, the composer, and four starters. The first send stays on the page and opens the chat and the rail
- The written reply stays in the chat. Places for the latest reply sit in the rail
- AI summary on writes that reply in the bubble. Summary off shows how many places came back, and the rail still lists them
- Follow-ups keep the same chat. A follow-up that says “which”, “those”, “these”, “them”, “narrow”, or “only” searches inside the previous turn’s results. A query containing “open” keeps places marked open
- Explore and the business page use the same chrome. Explore searches the live catalog through `POST /api/search` and keeps open, price (`$`–`$$$$`), and category filters, the area summary, the result grid, and a Leaflet map
- Business page with a photo gallery, reviews, a good / bad / best-for insight, a map, and Ask about this place
- Header count is the number of `Business` documents in the database

Home and Explore go through `frontend/src/api/client.ts` to `POST /api/search`. Suggestions, reviews, and insights in that file still use the sample catalog. The SearchBar can debounce a local typeahead (`enableSuggest`), and no page turns that on.

## Prerequisites

- Docker with BuildKit
- Sibling checkout `../zeus_client_python` (the Compose backend build context is the parent directory)
- `config.json` in this directory as a file
- A `.env` file with `LLM_API_KEY` and `ZEUS_PASSWORD`

## Quick start

Reload, the frontend rebuild, and the Vite dev profile are in [`AGENTS.md`](AGENTS.md).

```bash
cd demo_yelp
[ -f .env ] || cp .env.example .env   # leaves an existing .env in place
# set LLM_API_KEY and ZEUS_PASSWORD in .env when the file is new
DOCKER_BUILDKIT=1 docker compose up -d --build
```

- nginx UI: http://localhost:3000
- API: http://localhost:5000

`docker compose logs -f` follows the containers.

## Load the Yelp dataset

`scripts/import_yelp_demo_data.py` fills the `yelp-demo` bucket. It checks Couchbase, downloads the academic JSON from the static CDN into `data/demo/`, then loads each file with `cbimport`. Nothing is downloaded until the username, password, and bucket check succeed, and until `cbimport` is available.

Run it on the host, in the project virtualenv. The API container does not include this script or `cbimport`.

```bash
cd demo_yelp
source .venv/bin/activate
pip install python-dotenv   # already present unless the venv was installed with --no-deps
python scripts/import_yelp_demo_data.py
```

Create the bucket in Couchbase before you run the script. The script does not create it. The name is `ZEUS_BUCKET` (`yelp-demo` in `.env.example`). The cluster user is `COUCHBASE_USERNAME` / `COUCHBASE_PASSWORD`, which is separate from `ZEUS_USERNAME` / `ZEUS_PASSWORD`. A `$` in the password is kept as written.

| Variable | Required | Purpose |
|----------|----------|---------|
| `COUCHBASE_USERNAME` | yes | Couchbase user. `.env.example` uses `Administrator` |
| `COUCHBASE_PASSWORD` | yes | Couchbase password. Empty stops the script before any download |
| `ZEUS_BUCKET` | yes | Bucket to import into. `.env.example` uses `yelp-demo` |
| `COUCHBASE_HOST` | no | Cluster host for `couchbase://` and for the management check on port 8091. When unset, the host is taken from `COUCHBASE_QUERY_URL`, then `localhost` |
| `YELP_DEMO_DATA_URL` | no | CDN directory of the JSON files. Default `https://koten-static-cdn.nyc3.cdn.digitaloceanspaces.com/yelp-demo/data` |

`COUCHBASE_QUERY_URL` is also what the API uses for N1QL (port 8093). The import script only reads its hostname.

The check calls `http://<host>:8091/pools/default`, then `http://<host>:8091/pools/default/buckets/<bucket>`. A rejected login or a missing bucket stops the script before the download. Couchbase must accept that user on the management port and on the data service (`cbimport` uses `couchbase://<host>`).

`cbimport` is looked up on `PATH`, then at `/opt/couchbase/bin/cbimport`, then under `tools/couchbase-dev-tools/`. If it is missing, the script asks:

```text
cbimport was not found. Download and install the latest Couchbase command-line tools? [y/N]
```

Answer `y` to download the Couchbase dev tools for this machine (`x86_64` or `aarch64`) into `tools/couchbase-dev-tools/`. That directory is gitignored, and the install does not need root. Answer `n`, or run the script without a terminal, and it stops before the download. `cbimport` is what loads the JSON. Install it and run the script again.

The CDN does not publish a file list. The script downloads these JSON Lines files. Together they are about 6 GB. The review file is about 5.1 GB, so leave that much free disk under `data/demo/` (also gitignored).

| File | Document key |
|------|----------------|
| `yelp_academic_dataset_business_with_type.json` | `biz:yelp:%business_id%` |
| `yelp_academic_dataset_checkin_with_type.json` | `checkin::#MONO_INCR#` |
| `yelp_academic_dataset_review_with_type.json` | `rev:%review_id%` |
| `yelp_academic_dataset_tip_with_type.json` | `tip::#MONO_INCR#` |
| `yelp_academic_dataset_user_with_type.json` | `user:%user_id%` |

Progress goes to stderr. A download prints a percent from `Content-Length` (`name  42.1%  512 MiB / 1.2 GiB`). Each file is written to `data/demo/<name>.partial` and renamed when the byte count matches. Run the script again to resume a partial file or to skip a file that is already the right size. `cbimport --verbose` is streamed the same way. When its lines have no percent, the script prints one from the number of JSON lines saved during the download.

`cbimport` is invoked once per file, in the order above. The dataset path is a `file://` URL. A non-zero exit stops the remaining files. The password is given to `cbimport` as `CB_PASSWORD` and is not placed on the command line or printed. Those document keys are the ones the app reads: business detail looks up `biz:yelp:<id>`, reviews look up `rev:<id>`, and user hydrate looks up `user:<id>`. Check-in and tip each have their own counter so the two imports do not overwrite each other.

If one of the five files cannot be downloaded, the script does not start `cbimport`. `yelp_academic_dataset_user_with_type.json` has returned HTTP 403 from the CDN. In that case the other files still download, and the import waits until that object is readable. Run the script again after it is. Completed files are left in place.

## Example queries

These match businesses in the 100-row catalog (Coffee & Tea, parks, Philadelphia, Tampa, and similar).

1. `coffee in Philadelphia`
2. `italian dinner`
3. `parks in Tampa`
4. On the ask screen, follow up with `which of these are open?`

## Catalog and photos

`frontend/src/data/catalog.json` is an array of business cards. Fields include `business_id`, `name`, `categories`, `rating`, `review_count`, `price`, `hours_today`, `is_open`, `address`, `city`, `state`, `latitude`, `longitude`, `description`, `image`, and `images`.

Photos live next to the SPA and are copied into the Vite build:

```text
frontend/public/business-images/
  manifest.json
  biz:<business_id>/
    1.png
    2.png
    3.png
```

Catalog image fields are relative (`/business-images/biz:<id>/1.png`). Vite and the nginx image serve `public/` at the site root, so those URLs resolve with no API.

`scripts/upload_business_images_spaces.sh` can copy that tree to the DigitalOcean Space `koten-yelp-demo-photos`. `scripts/finalize_business_images.py` rebuilds `manifest.json` and can stamp Couchbase. Neither script changes what the SPA loads. The catalog keeps the relative paths above.

| Variable | Purpose |
|----------|---------|
| `DO_SPACES_KEY` / `DO_SPACES_SECRET` | Required by the upload script |
| `DO_SPACES_PHOTOS_BUCKET` | Default `koten-yelp-demo-photos` |
| `DO_SPACES_PHOTOS_REGION` | Default `nyc3` |
| `BUSINESS_IMAGES_BASE_URL` | Optional absolute prefix (no trailing slash) passed to finalize when rewriting the manifest |
| `FINALIZE_SKIP_COUCHBASE` | `1` to rebuild the manifest only |

## Adding a field to Yelp JSON

`scripts/add_json_field.py` writes one key/value pair onto every object in a JSON file. Yelp academic dumps are JSON Lines (one object per line, including very long lines). The same script also accepts a JSON array or a single JSON object. With `--format auto` (the default) a line that is one complete JSON object is JSON Lines, including a one-record file. A file whose only value is a JSON array stays an array. A line that does not parse on its own is pretty-printed.

`scripts/truncate_yelp_subset.py` is a compatibility entry point. It calls the same `main`.

Pass `-o` to write a new file, or `--in-place` to replace the input. Both write a temporary file in the destination directory and rename it into place only after the write succeeds, so a failed run leaves an existing file unchanged. A symlink stays a symlink; the file it points at is the one that changes. An existing key is left unchanged unless you pass `--overwrite`. You need `-o` or `--in-place`.

```bash
cd demo_yelp

# Add type=User on every line and write a new file
python scripts/add_json_field.py yelp_academic_dataset_user.json \
  -k type -v User \
  -o users_with_type.json

# Replace the input file
python scripts/add_json_field.py data.json -k type -v User --in-place

# Boolean, number, and JSON values
python scripts/add_json_field.py data.json -k active -v true --value-type bool
python scripts/add_json_field.py data.json -k score -v 10 --value-type int
python scripts/add_json_field.py data.json -k meta -v '{"source":"yelp"}' --value-type json
```

| Flag | Default | Purpose |
|------|---------|---------|
| `input` | | Path of the JSON or JSONL file |
| `-k`, `--key` | required | Field name to add, such as `type` |
| `-v`, `--value` | required | Value to set. Interpretation depends on `--value-type` |
| `--value-type` | `str` | `str`, `int`, `float`, `bool`, `null`, or `json` |
| `-o`, `--output` | | Output path. Temp file, then an atomic rename. Required when `--in-place` is omitted |
| `--in-place` | off | Replace the resolved input through a temp file and an atomic rename |
| `--overwrite` | off | Replace the key when the object already has it |
| `--format` | `auto` | `auto`, `jsonl`, `array`, or `object` |
| `--indent` | | Pretty-print indent for array or object output. JSON Lines stay one record per line |
| `--progress-every` | `100000` | Print progress every N records. `0` turns that off |

`--value-type bool` accepts `true`, `false`, `1`, `0`, `yes`, `no`, `y`, and `n`. `--value-type json` parses `--value` with `json.loads`. `--value-type null` stores JSON `null`.

JSON Lines output is one compact object per line, with non-ASCII characters left as themselves. Blank lines in a JSONL input are copied through. Progress (`processed N records...`) and the final count go to stderr: `Added '<key>'=<value> to N record(s)`.

A missing input file, a value that does not match `--value-type`, or a line that is not valid JSON stops the run. If an in-place run fails, the temporary file is removed and the original file stays as it was.

## Docker

`Dockerfile.frontend` builds the SPA and serves it with nginx, including `business-images` from `frontend/public`.

```bash
cd demo_yelp
docker build -f Dockerfile.frontend -t local-guide-frontend .
```

nginx still proxies `/api/` and `/static/` to `BACKEND_UPSTREAM`. Home and Explore post `/api/search` through that proxy. Business detail does not.

| Variable | Default | Purpose |
|----------|---------|---------|
| `BACKEND_UPSTREAM` | `http://backend:5000` | nginx `proxy_pass` target (no trailing slash) |
| `NGINX_ENVSUBST_FILTER` | `BACKEND_` | Limit envsubst to backend knobs |

Compose start, API reload, and the Vite dev profile are in [`AGENTS.md`](AGENTS.md).

## Project layout

```text
demo_yelp/
├── AGENTS.md                 # coding agents run the app with Docker Compose
├── frontend/                 # React SPA, catalog, and photos
│   ├── src/data/catalog.json
│   ├── src/api/client.ts     # Zeus search, sample reviews, insight
│   └── public/business-images/
├── src/local_guide/          # FastAPI + Zeus client (ask screen and Explore)
├── scripts/                  # Demo import, JSON field helper, image upload / finalize
├── docker/                   # nginx template for Dockerfile.frontend
├── Dockerfile.frontend
├── Dockerfile.backend
├── tests/                    # Python API tests
├── .env.example              # copy to .env; secret lines stay empty
├── config.json               # secret-free sentinels (no API key)
└── docker-compose.yml
```

## Python API

`src/local_guide` is still a FastAPI app over the Couchbase `yelp-demo` bucket via [`kotenai-zeus-client`](../zeus_client_python) (`run_agent`, `run_search`, `run_verb` / `run_find`). `pyproject.toml` depends on the sibling checkout `file:../zeus_client_python`. The Docker release target still installs git tag `0.3.0-alpha` until a `0.3.1` tag exists. `pytest` covers this package, not the SPA.

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/search` | One agent turn `{query, chat_id?, ai_process_result?}` |
| GET | `/api/suggest?q=&limit=` | No-LLM typeahead (`run_search`) |
| GET | `/api/tool-order` | Trace panel tool axes |
| GET | `/api/health` | Liveness, `zeus_client_version`, corpus size |
| GET | `/api/business/{id}` | Detail via V2 `find` |
| GET | `/api/business/{id}/reviews` | Reviews via V2 `find` |
| POST | `/api/business/{id}/insight` | AI review summary |

Home (the ask screen) and Explore call the agent. Open the SPA with `?debug=true` (`1`, `yes`, and `on` count too). That loads `zeus_client_chat_trace/latest` from the CDN. The lightning toggle is bottom-left. Hub for that panel is `http://zeus-dev.local:9091`, not public Zeus `:8080`. A truthy debug flag on `POST /api/search` sets rewind for that turn only and the ask screen mounts one Turn traces card. Explore uses the live Zeus catalog. Suggest and business detail stay on the local catalog and do not mount a trace card.

The script URL is `https://koten-static-cdn.nyc3.cdn.digitaloceanspaces.com/zeus_client_chat_trace/latest/zeus_client_chat_trace.js`. `scripts/vendor_trace.sh` is an obsolete stub and exits with an error. The bundle is not vendored into `src/local_guide/static/`.

`config.json` is committed and secret-free. Copy `.env.example` to `.env` when `.env` is absent (`[ -f .env ] || cp .env.example .env`), then set `LLM_API_KEY` and `ZEUS_PASSWORD`. An existing `.env` stays as it is. Do not put the API key or the Zeus password in `config.json`. The file stores env **names** (`zeus.password_env` = `ZEUS_PASSWORD`, `llm.api_key_env` = `LLM_API_KEY`) and sentinels (`zeus.auth_mode` = `ZEUS_AUTH_MODE`, `zeus.username` = `ZEUS_USERNAME`, `settings.mode` = `ZEUS_MODE`, `llm.base_url` = `LLM_BASE_URL`, `llm.model` = `LLM_MODEL`). The data target is `yelp-demo` / `_default` / `_default`.

| Name | Description |
|------|-------------|
| `ZEUS_URL` | Zeus base URL. Compose sets `http://host.docker.internal:8080`, which wins over `.env` |
| `ZEUS_AUTH_MODE` | `basic` or `bearer`. Replaces the `ZEUS_AUTH_MODE` sentinel when `ZEUS_URL` is set |
| `ZEUS_USERNAME` | Basic auth user (`demo_1` in `.env.example`) |
| `ZEUS_PASSWORD` | Basic auth password. Only the name `ZEUS_PASSWORD` is stored in `config.json` |
| `ZEUS_BUCKET` / `ZEUS_SCOPE` / `ZEUS_COLLECTION` | `yelp-demo` / `_default` / `_default` |
| `ZEUS_MODE` | Agent mode. Replaces the `ZEUS_MODE` sentinel. `.env.example` uses `analytics` |
| `LLM_BASE_URL` | Replaces the `LLM_BASE_URL` sentinel (`https://api.x.ai/v1` in `.env.example`) |
| `LLM_MODEL` | Replaces the `LLM_MODEL` sentinel (`grok-4.5-latest` in `.env.example`) |
| `LLM_API_KEY` | Required for agent turns. Set it in `.env`, not in `config.json` |
| `COUCHBASE_QUERY_URL` / `COUCHBASE_USERNAME` / `COUCHBASE_PASSWORD` | N1QL hydrate for suggest and business detail. The same username and password are required by the dataset import |
| `COUCHBASE_HOST` | Optional cluster host for the dataset import. Otherwise the host in `COUCHBASE_QUERY_URL`, then `localhost` |
| `YELP_DEMO_DATA_URL` | CDN directory for `scripts/import_yelp_demo_data.py`. Has a default; see [Load the Yelp dataset](#load-the-yelp-dataset) |

| Symptom | Fix |
|---------|-----|
| `no Zeus URL configured` | Set `ZEUS_URL` |
| `LLM_API_KEY is not set` | Set `LLM_API_KEY` in `.env` |
| Docker API cannot reach Zeus | Use `host.docker.internal` |
| SPA has no photos | Files belong under `frontend/public/business-images/biz:<id>/{1,2,3}.png` |

## Host processes

Use these when Compose is not the process under test. `pytest` stays here: the API image does not install pytest, and Compose does not mount `tests/`.

```bash
cd demo_yelp
[ -f .env ] || cp .env.example .env
# set LLM_API_KEY and ZEUS_PASSWORD in .env when the file is new
python3 -m venv .venv && source .venv/bin/activate
pip install -e ../zeus_client_python
pip install -e ".[dev]" --no-deps
pytest -q
```

```bash
cd demo_yelp
source .venv/bin/activate
python -m local_guide    # http://localhost:5000
```

Host SPA (Node.js 20+). Vite proxies `/api` and `/static` to `VITE_API_PROXY`, or to `http://127.0.0.1:5000` when that variable is unset.

```bash
cd demo_yelp/frontend
npm install
npm run dev       # http://localhost:5173
```

```bash
cd demo_yelp/frontend
npm run build     # output in frontend/dist
npm run preview
```
