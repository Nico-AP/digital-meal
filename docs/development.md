# Development Guide

## Prerequisites

| Tool          | Version         | Notes                                               |
|---------------|-----------------|-----------------------------------------------------|
| uv            | 0.12+           | Manages Python 3.12 and all Python dependencies     |
| Node.js + npm | any current LTS | Required only for My Digital Meal CSS compilation   |
| Redis         | 7+              | Required for Celery; `redis-server` must be running |
| MariaDB       | 10.11           | Production and CI only; SQLite is used locally      |
| Git           | any             | Pre-commit hooks are used                           |

---

## Initial Setup

### 1. Clone the repository

```bash
git clone <repo-url>
cd DigitalMeal
```

### 2. Install Python and dependencies

Install [uv](https://docs.astral.sh/uv/getting-started/installation/)
(`curl -LsSf https://astral.sh/uv/install.sh | sh` or `brew install uv`), then:

```bash
uv sync
```

This creates `.venv/` with Python 3.12 (as pinned in `.python-version`)
and installs the runtime dependencies plus the `dev` group from `uv.lock`. 
The spaCy language models (`en_core_web_sm`, `de_core_news_sm`) required for 
word cloud generation are installed as regular dependencies.

Commands below are prefixed with `uv run`, which runs them inside `.venv/`. Alternatively, activate
the environment with `source .venv/bin/activate` (macOS / Linux) or `.venv\Scripts\activate`
(Windows) and drop the prefix.

### 3. Set up environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in the required values. See [Environment Variables](#environment-variables) below
for a full reference.

At minimum, for local development set:

```
DJANGO_SECRET=<any-random-string>
DJANGO_SETTINGS_MODULE=config.settings.local
SALT_KEY=<any-random-string>
TIKTOK_CLIENT_KEY=<your-key>
TIKTOK_CLIENT_SECRET=<your-secret>
TIKTOK_REDIRECT_URL=<your-callback-url>
```

Email and database settings can be left empty in `local.py` — the local settings use SQLite and
print emails to the console.

### 4. Install pre-commit hooks

```bash
uv run pre-commit install  # installs types configured in .pre-commit-config.yaml
```

### 5. Apply database migrations

```bash
uv run python manage.py migrate
```

### 6. Create a superuser

```bash
uv run python manage.py createsuperuser
```

### 7. Install SASS dependencies (My Digital Meal only)

```bash
cd .sass
npm install
cd ..
```

### 8. Local Domain Setup for Development

To test subdomain routing locally, you need to map custom domains to your
local machine by editing your hosts file.

#### Unix (macOS / Linux)

Open `/etc/hosts` with sudo:
```bash
sudo nano /etc/hosts
```

Add the following lines:
```
127.0.0.1 domain.test
127.0.0.1 sub.domain.test
```

Save with `Ctrl+O`, exit with `Ctrl+X`, then flush the DNS cache:
```bash
# macOS
sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder

# Linux
sudo systemd-resolve --flush-caches
```

#### Windows 11

Open Notepad as Administrator (search for Notepad, right-click → "Run as
administrator"), then open the file:
```
C:\Windows\System32\drivers\etc\hosts
```

Add the following lines:
```
127.0.0.1 domain.test
127.0.0.1 sub.domain.test
```

Save the file. It may be that you then have to flush the DNS cache by running in Command Prompt:
```
ipconfig /flushdns
```

### 9. Running the Dev Server

Start Django binding to all interfaces:
```bash
uv run python manage.py runserver 0.0.0.0:8000
```

Then access the app at:
- `http://domain.test:8000`
- `http://sub.domain.test:8000`

Make sure both domains are in `ALLOWED_HOSTS` in your local settings:
```python
ALLOWED_HOSTS = ['domain.test', 'sub.domain.test']
```

---

## Managing Dependencies

Dependencies are declared in `pyproject.toml` and locked in `uv.lock`:

| Group                  | Contents                                   | Installed by                        |
|------------------------|--------------------------------------------|-------------------------------------|
| `[project]`            | runtime dependencies (incl. spaCy models)  | always                              |
| `dev` (default group)  | linters, test and debug tooling            | `uv sync` (skip with `--no-dev`)    |
| `prod`                 | `gunicorn`, `mysqlclient`                  | `uv sync --group prod`              |

```bash
uv add <package>                   # add a runtime dependency
uv add --group dev <package>       # add a dev dependency
uv remove <package>
uv lock --upgrade-package <pkg>    # bump a single package
uv sync                            # bring .venv in line with uv.lock
```

The spaCy models are pinned to wheel URLs under `[tool.uv.sources]`; update those URLs when
upgrading spaCy to a new minor version.

---

## Environment Variables

All variables are read from `.env` via `environs`. The `.env.example` file lists every variable.

### Django core

| Variable                 | Description                                                                                          |
|--------------------------|------------------------------------------------------------------------------------------------------|
| `DJANGO_SECRET`          | Django `SECRET_KEY`. Use a long random string.                                                       |
| `DJANGO_SETTINGS_MODULE` | Settings module to load. Use `config.settings.local` for development.                                |
| `ALLOWED_HOSTS`          | Space-separated list of allowed host/domain names.                                                   |
| `ADMINS`                 | JSON array of `[name, email]` pairs for error email recipients.                                      |
| `SALT_KEY`               | Salt for `django-fernet-encrypted-fields`. Keep stable — changing it breaks existing encrypted data. |

### Database (production only)

| Variable         | Description          |
|------------------|----------------------|
| `DJANGO_DB_NAME` | MySQL database name. |
| `DJANGO_DB_USER` | MySQL user.          |
| `DJANGO_DB_PW`   | MySQL password.      |
| `DJANGO_DB_HOST` | MySQL host.          |

Local development uses SQLite (`dm.sqlite`) automatically via `config/settings/local.py`.

### Email

| Variable                 | Description                                               |
|--------------------------|-----------------------------------------------------------|
| `EMAIL_HOST`             | SMTP server hostname.                                     |
| `EMAIL_PORT`             | SMTP port (typically 587).                                |
| `EMAIL_HOST_USER`        | SMTP username.                                            |
| `EMAIL_HOST_PASSWORD`    | SMTP password.                                            |
| `DEFAULT_FROM_EMAIL`     | Default sender address for outgoing mail.                 |
| `SERVER_EMAIL`           | Address used for error/admin emails.                      |
| `ALLOWED_REPORT_DOMAINS` | Space-separated domains allowed as report link base URLs. |

Local development uses the console email backend — no SMTP configuration needed.

### Routing

| Variable             | Description                                                                                                       |
|----------------------|-------------------------------------------------------------------------------------------------------------------|
| `MDM_ROUTING_MODE`   | `URL_PREFIX` (default) or `SUBDOMAIN`. See [Routing Modes](#routing-modes).                                       |
| `MDM_ROUTING_SCHEME` | Whether to use `http` (for testing and local development) or `https` (for stage/production);                      |
| `MDM_MAIN_DOMAIN`    | Primary domain of the Digital Meal site (e.g. `digital-meal.ch`).                                                 |
| `MDM_SUBDOMAIN`      | Subdomain for My Digital Meal (e.g. `my.digital-meal.ch`). Used when `MDM_ROUTING_MODE=SUBDOMAIN`.                |
| `MDM_URL_PREFIX`     | URL prefix for My Digital Meal (e.g. `my/`). Used when `MDM_ROUTING_MODE=URL_PREFIX`. Include the trailing slash. |

### My Digital Meal DDM Setup

| Variable                      | Description                                                       |
|-------------------------------|-------------------------------------------------------------------|
| `MDM_DDM_TIKTOK_PROJECT_SLUG` | Unique slug of the DDM project used for data donation collection. |
| `MDM_DDM_TIKTOK_WH_BP_NAME`   | Name of the blueprint used to collect the TikTok watch history.   |

### Studies app

| Variable                     | Description                                                                                                                                                                                                              |
|------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `REGISTERED_STUDY_PROJECTS`  | Space-separated list of DDM project `url_id` values that may be entered via `/study/enroll/`. Defaults to empty (i.e. enrolment is closed). Every project linked from an external survey must be listed here explicitly. |

### TikTok / Portability

| Variable               | Description                                   |
|------------------------|-----------------------------------------------|
| `TIKTOK_CLIENT_KEY`    | TikTok app client key.                        |
| `TIKTOK_CLIENT_SECRET` | TikTok app client secret.                     |
| `TIKTOK_REDIRECT_URL`  | OAuth redirect URL registered with TikTok.    |
| `TIKTOK_AUTH_URL`      | (optional) Override TikTok authorisation URL. |
| `TIKTOK_TOKEN_URL`     | (optional) Override TikTok token URL.         |
| `TIKTOK_USER_INFO_URL` | (optional) Override TikTok user info URL.     |

### Redis / Celery

| Variable    | Description                                                |
|-------------|------------------------------------------------------------|
| `REDIS_URL` | Redis connection string (e.g. `redis://127.0.0.1:6379/0`). |

In `local.py`, `CELERY_TASK_ALWAYS_EAGER=True` means Celery tasks run synchronously inline — no Redis
or Celery worker is needed for local development unless you specifically need to test async behaviour.

### Wagtail

| Varia-ble               | Description                                 |
|-------------------------|---------------------------------------------|
| `WAGTAILADMIN_BASE_URL` | Base URL for Wagtail admin links in emails. |

---

## Routing Modes

The `MDM_ROUTING_MODE` setting controls how Digital Meal and My Digital Meal are served:

### `URL_PREFIX` (default, recommended for development)

My Digital Meal is mounted under a URL path prefix on the same domain:

```
site.com/tool/          → Digital Meal (teachers)
site.com/my/            → My Digital Meal (students)
```

Set in `.env`:

```
MDM_ROUTING_MODE=URL_PREFIX
MDM_URL_PREFIX=my/
```

No additional configuration is required for local development.

### `SUBDOMAIN`

My Digital Meal is served on a separate subdomain:

```
digital-meal.ch/tool/   → Digital Meal (teachers)
my.digital-meal.ch/     → My Digital Meal (students)
```

Set in `.env`:

```
MDM_ROUTING_MODE=SUBDOMAIN
MDM_MAIN_DOMAIN=digital-meal.ch
MDM_SUBDOMAIN=my.digital-meal.ch
```

Both domains must be in `ALLOWED_HOSTS`. `SubdomainRoutingMiddleware` blocks cross-domain access
(e.g., reaching MDM routes on the main domain). Testing subdomain routing locally requires a reverse
proxy or editing `/etc/hosts`.

---

## CSS / SASS

**`digitalmeal/education/`** uses plain CSS files. No build step is required.

**`digitalmeal/my_dm/`** uses SASS. The SASS source lives in `digitalmeal/my_dm/assets/scss/` (organised using
the [7-1 pattern](https://sass-guidelin.es/#the-7-1-pattern)). The compiled output is committed to the
repository at `digitalmeal/my_dm/core/static/my_dm/css/mydigitalmeal.css`.

### During development

```bash
cd .sass
npm run sass:watch
```

This watches for changes in the SCSS source and recompiles automatically.

### Before committing

Compile a production-optimised (compressed, no source map) build:

```bash
cd .sass
npm run sass:build
```

Always commit the compiled CSS alongside SCSS changes.

---

## Running Celery

In production, Celery handles asynchronous tasks such as computing aggregated statistics. Locally,
tasks run synchronously (`CELERY_TASK_ALWAYS_EAGER=True`) so no worker is needed.

To test true async behaviour locally, start Redis and a worker:

```bash
redis-server
uv run celery -A config.celery_app worker --loglevel=info
```

---

## Testing

### Run the test suite

```bash
uv run python manage.py test
```

To run the tests in parallel on all CPU cores:

```bash
uv run python manage.py test --parallel
```

Parallel runs need `tblib` (part of the `dev` group) to report failing tests with their
tracebacks. Without it, the first failure aborts the run with no usable feedback.

Or with coverage (works with and without `--parallel`):

```bash
uv run coverage run manage.py test --parallel
uv run coverage combine  # merges files written in parallel into .coverage
uv run coverage report
```

Run `uv run coverage html` afterward for a browsable report in `htmlcov/`.

Coverage is configured in `pyproject.toml`:
- Includes `digitalmeal/**`.
- Excludes migrations and test files.
- Fails if coverage drops below 80%.

CI runs the same commands and writes the report as a table to the run summary.

### Test settings

Tests use `config.settings.local` unless a different module is specified via `DJANGO_SETTINGS_MODULE`.
Each app has tests in a `tests.py` file or a `tests/` package.

---

## Code Quality Tools

All tools are configured in `pyproject.toml` and run automatically via pre-commit hooks.

### ruff — linting and formatting

```bash
uv run ruff check .          # lint
uv run ruff format .         # format
```

Target: Python 3.12. A broad set of rule categories is enabled (style, security, Django-specific, etc.).
Some rules are selectively ignored for `digitalmeal/education/` and `digitalmeal/shared/portability/`.

### mypy — type checking

```bash
uv run mypy .
```

`check_untyped_defs = true` is set. Migrations are excluded. Django and DRF stubs are active.

### djlint — template linting

```bash
uv run djlint . --lint
uv run djlint . --check      # format check
```

Max line length: 119. Blank lines enforced after `load`, `extends`, and `include` tags.

### Pre-commit hooks

```bash
uv run pre-commit run --all-files    # run all hooks manually
```

Installed hooks:
- **pre-commit-hooks**: trailing whitespace, EOF newline, JSON/YAML/TOML/XML validation,
  debug statement detection, private key detection.
- **django-upgrade**: auto-upgrades code to Django 5.2 patterns.
- **ruff**: linting and formatting (runs on commit).
- **djlint**: template linting (runs on commit).
- **uv-lock**: checks that `uv.lock` is up to date with `pyproject.toml`.
- **pip-audit**: scans the locked runtime + `prod` dependencies for known vulnerabilities
  (runs on push when `pyproject.toml` or `uv.lock` change).
- **django-tests**: runs the full test suite with `--parallel` (runs on every push, about 20 s).
  Coverage is only enforced in CI. Skip once with `git push --no-verify`.

---

## Logging

Log files are written to the `logs/` directory (created automatically on startup):

| File                | Content                                  | Format       |
|---------------------|------------------------------------------|--------------|
| `django.log`        | General application logs (WARNING+)      | verbose text |
| `mydigitalmeal.log` | My Digital Meal events (INFO+)           | JSON         |
| `portability.log`   | TikTok / data portability events (INFO+) | JSON         |
| `errors.log`        | All ERROR-level logs                     | verbose text |
| `security.log`      | Security warnings                        | verbose text |

In development (`DEBUG=True`), logs are also printed to the console. In production, ERROR-level events
trigger an email to `ADMINS` (throttled to one email per 3 minutes per error).

---

## TikTok Integration Testing

The TikTok OAuth callback URL is registered with TikTok pointing to the production environment,
so the full OAuth flow cannot be completed locally.

To test locally:

1. Complete authentication in the production environment.
2. Open `/admin` in the production environment and copy the resulting `TikTokAccessToken` record.
3. Replicate it in the local database via `uv run python manage.py shell`.
4. Get your local session ID from the browser's developer tools (cookie named `sessionid`).
5. Inject the `tiktok_open_id` into the session:

```bash
uv run python manage.py edit_session
```

---

## Production Deployment

### Settings

Use `config.settings.production` (`DJANGO_SETTINGS_MODULE=config.settings.production`).

Key differences from local:
- `DEBUG = False`
- MariaDB 10.11 database (configure `DJANGO_DB_*` env vars).
- HTTPS enforced: `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, secure cookies.
- `ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP"` for reverse proxy IP trust.
- `X_FRAME_OPTIONS = "DENY"`.
- DDM `EMAIL_PERMISSION_CHECK` restricts DDM access to `.uzh.ch` email domains.

### Checklist

1. Install dependencies without the dev tools: `uv sync --locked --no-dev --group prod`
   (the `prod` group adds `gunicorn` and `mysqlclient`).
2. Set all required environment variables (see [Environment Variables](#environment-variables)).
3. Run migrations: `uv run python manage.py migrate`.
4. Collect static files: `uv run python manage.py collectstatic`.
5. Ensure the `logs/` directory is writable by the application process.

### Static files

In production, `manage.py collectstatic` writes all static assets to `staticfiles/`.
Serve this directory via your web server (nginx, etc.), not through Django.

### DDM webpack bundles

DDM's JavaScript bundles are distributed with the `django-ddm` package and referenced via
`django-webpack-loader`. After `collectstatic`, the webpack stats JSON files must be present in
`staticfiles/ddm_core/frontend/*/webpack-stats.json`. These are included in the DDM package itself
and do not require a separate build step.

### Data retention

The setting `DAYS_TO_DONATION_DELETION` (default: 180) controls how many days after submission a
data donation is deleted if no consent was given. This is enforced via a management command or
Celery task in `digitalmeal.shared.portability`.

---

## Connecting an external survey to a study (My Digital Meal interface)

This section is intended for the *operator* setting up a study — the person
configuring a survey tool (Qualtrics, LimeSurvey, REDCap, SoSci, etc.) to
hand participants over to My Digital Meal.

### What happens at a glance

1. A participant fills in the first part of your survey.
2. At the end of that part, the survey tool sends them to a special
   **enrolment link** on My Digital Meal.
3. My Digital Meal records who they are (using the parameters in the
   link) and walks them through donating their TikTok data.
4. After the donation they see the DDM questionnaire (if configured) and
   finally the DDM debriefing page. Configure the redirect link in the 
   DDM project to either direct the participants to their personal report (see below)
   or back to a second survey part.

The participant never logs in. There is no password and no account —
the *link itself* is what carries them into the study.

### What you need before you start

- A DDM project that has been set up on digital-meal.ch. You will need the
  project's **project ID** which is displayed in the project hub
  (this is the project's `url_id` in DDM).
- The project ID must be added to the site's `REGISTERED_STUDY_PROJECTS`
  setting before participants can use it (in the `.env` file on the server). 
  Ask the developer or sysadmin to add it. Until that's done, the enrolment 
  link will return a 404 — this is on purpose, so that arbitrary DDM projects  
  can't be entered from the outside.

### Building the enrolment link

The link has this shape:

```
https://my.digital-meal.ch/study/enroll/?project_id=<PROJECT_ID>&method=<METHOD>&<your-own-parameters>
```

Replace the placeholders:

- `project_id` — **required**. The DDM project ID for your study (see above).
- `method` — **optional**. How the participant donates their data:
    - `port-api` *(default if you omit `method`)* — the participant
      authorises My Digital Meal to fetch their TikTok data directly via
      TikTok's official Data Portability API. Smoother for the
      participant. If data retrieval through the Portability API fails,
      participant's will be redirected to the `download-upload` path.
    - `download-upload` — the participant downloads their data export
      from TikTok themselves and uploads the zip file. Works without
      TikTok's portability API.
- **Anything else you add to the URL** is forwarded into the
  participant's record, so you can link their donation back to their
  survey responses later. These values will be included in the participant
  overview that you can download through the DDM admin interface.
  Typical things to pass:
    - a participant ID from your survey tool (`pid=...`),
    - a study arm or condition (`arm=control`),
    - tracking parameters (`source=...`).

Two complete examples:

```
https://my.digital-meal.ch/study/enroll/?project_id=tTpilo26&method=port-api&pid=R_3KqLp9
https://my.digital-meal.ch/study/enroll/?project_id=tTpilo26&method=download-upload&pid=R_3KqLp9&arm=A
```

### Configuring the redirect in your survey tool

Every survey tool has a slightly different way of redirecting at the end
of a survey block, but the recipe is the same:

1. Find the "end of survey" or "redirect" action in your survey tool's
   flow editor.
2. Paste the enrolment link.
3. Substitute the survey tool's *piped text* / *embedded data* /
   *expressions* into the URL where you want to forward participant
   information. For example, in Qualtrics:
   `…?project_id=tTpilo26&pid=${e://Field/ResponseId}`.
4. Save the survey and test the redirect end-to-end with a fake response.

### Rules and limits on the URL parameters you pass

Anything you add to the URL beyond `project_id` and `method` is filtered
before being stored. This is to keep the survey from sending things My
Digital Meal can't safely keep. Specifically:

- Parameter **names** must be letters, digits, underscores, or hyphens
  only, and at most 40 characters. Names containing dots, spaces, or
  other punctuation are silently dropped.
- Parameter **values** are kept up to 200 characters; longer values are
  truncated.
- At most **20 parameters** are kept, and the total stored size is
  capped at **4 KB**.
- The names `project_id` and `method` are reserved (they have their own
  meaning, see above) — don't reuse them for your own data.
- The same name with multiple values is allowed
  (`tag=a&tag=b` → both kept as a list).

These limits exist so a misconfigured survey can't accidentally bloat
the donation record.

### Testing the link

1. Open the enrolment link directly in a browser. You should land on
   either the TikTok consent screen (for `port-api`) or the
   download/upload page (for `download-upload`).
2. Open the link with an unknown project ID. You should see a "Study
   project not found" 404 page. That confirms the allowlist is working.
3. Run a complete dummy participant: fake survey → enrolment link →
   donate fake data → see the report. Check that the survey parameters
   you sent are present on the participant record (your developer can
   confirm — they live in DDM's `extra_data` JSON column).

### Sharing the report

The report URL contains a participant ID, e.g.
`https://my.digital-meal.ch/study/report/<participant_id>/`. This URL is
**not secret-bearing** — anyone who knows the ID can open it. The IDs
are 24 random characters and unguessable in practice, but treat them
the same way you would a private link: don't post them publicly and
don't include them in screenshots. If you need a stronger guarantee
(per-participant single-use, revocation, etc.), raise it with the
developer.

### How aborts and failures are handled

This mainly applies to the portability flow (failures in the
download-upload flow are handled by DDM and an abort of this 
route means the participant closes their browser).

In the portability flow, when a participant aborts participation 
on the TikTok authentication page (i.e., when they click "cancel"),
they are redirected to `/study/connect/abort/` where they have the 
option to (a) try again or be redirected. If the DDM project has 
an active redirect enabled, participants see a button that will 
redirect them to this target - in this case, an URL parameter 
"status=aborted" is automatically added to the redirect URL. 
If no redirect URL is configured, they see a button that re-routes
them to the download-upload approach.

If an error occurs in the data await view (`study/connect/await/`), 
the same logic as outlined above applies - in this case, an URL parameter 
"status=failed" is automatically added to the redirect URL.

### What to do when things go wrong

- **404 on the enrolment link** — the most common cause is that the
  project ID isn't in `REGISTERED_STUDY_PROJECTS` yet. Ask the developer
  to add it.
- **Participant ends up on the regular My Digital Meal landing page
  instead of the study flow** — usually means the link was copied
  without the `project_id` parameter. Re-check the survey's redirect URL.
- **Participant sees the studies waiting page but the data never
  arrives** — TikTok's data export can take minutes. The page polls
  automatically; ask them to leave it open.
- **TikTok refuses the connection (`port-api`)** — this happens if the
  TikTok app credentials aren't whitelisted for the participant's
  region or account type. Fall back to `download-upload`.
