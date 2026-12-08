# Digital Meal

This repository includes the websites and tools for Digital Meal Education and My Digital Meal.

For further information, see [here](docs/overview.md)

Digital Meal is developed by the [Media Use and Effects division of the University of Zurich](https://www.ikmz.uzh.ch/en/research/divisions/media-use-and-effects.html),
and was financially supported by [Citizen Science Zürich](https://www.citizenscience.uzh.ch/de.html).

> This repository is intended primarily for internal use and is not yet optimised for external projects
> or broader integrations.











---

## Used Frameworks

Digital Meal is built using:

- Python
- Django

It is developed to be used alongside [django-ddm](https://github.com/uzh/ddm),
a web application for collecting data donations and enriching them with questionnaire responses.

---

## Usage

> ⚠️ This repository is intended primarily for internal use.
> It is not yet optimized for external projects or broader integrations.

---

## Project Structure

The structure of the repository is organized as follows:

- **config/**: Central project configuration, including settings, URLs, and deployment entry points (WSGI/ASGI).

- **digitalmeal/**: Contains all application code: `education/` (Digital Meal Education), `my_dm/` (My Digital Meal) and `shared/` (modules used by both). Digital Meal Education has the following sub-applications and files:
  - **reports/**: Responsible for generating media usage reports.
  - **tool/**: Provides the admin interface for teachers to register and manage classes.
  - **website/**: Handles public-facing website components, including CMS (Wagtail) integration.
  - **urls.py**: Defines the main URL routes for the sub-applications.

- **digitalmeal/education/templates/**: Contains overrides of base templates from used dependencies (mainly allauth and Django defaults).

- **.env.example**: Example file listing the environmental variables needed for local or production deployment.

---

## Quickstart

Follow these steps to get a local development environment up and running:

1. **Clone the repository**

```bash
git clone https://github.com/your-username/digital-meal.git
cd digital-meal
```

2. **Install dependencies**

This project uses [uv](https://docs.astral.sh/uv/) to manage Python and its dependencies
(install it with `curl -LsSf https://astral.sh/uv/install.sh | sh` or `brew install uv`).

```bash
uv sync
```

This creates `.venv/` with Python 3.12 and installs all runtime and development dependencies,
including the spaCy language models used for the wordcloud pre-processing.
Prefix commands with `uv run` (as below) or activate the environment with `source .venv/bin/activate`.

3. **Install the pre-commit hooks**

```bash
uv run pre-commit install --hook-type pre-commit --hook-type pre-push
```

4. **Configure environment variables**

Copy the example environment file and adjust it as needed:

```bash
cp .env.example .env
```

Edit `.env` to set your local environment variables.

5. **Apply database migrations**

```bash
uv run python manage.py migrate
```

6. **Add necessary settings to settings.py.**

```python
DAYS_TO_DONATION_DELETION = 180  # Defines the timespan after which donations are deleted if no consent was given.
ALLOWED_REPORT_DOMAINS = [
    "some-domain.com"
]  # Is used to verify the report link domain when sending it via automated emails.
```

7. **Create a superuser (admin account)**

```bash
uv run python manage.py createsuperuser
```

8. **Run the development server**

```bash
uv run python manage.py runserver
```

9. **Access the application**

Open your browser and navigate to: http://127.0.0.1:8000/

---

## Development

### Testing TikTok Integration

The callback URL of TikTok is set to the production environment.

To test integration locally, authenticate/request data takeout in the production environment,
go to /admin and replicate the access token in the dev environment (`uv run python manage.py shell`).

Next, update the current session with the open_id by (1) getting the session ID from the
browser cookie (use dev tools) and (2) setting the "tiktok_open_id" in the session by using
`uv run python manage.py edit_session`.

### Compile CSS

My Digital Meal uses sass for css compilation.

When working css, run `cd .sass`; `npm run sass:watch`.
When ready to commit, run `npm run sass:build`.


## Contributors & Contact

Digital Meal is developed by the [Media Use and Effects division
of the University of Zurich](https://www.ikmz.uzh.ch/en/research/divisions/media-use-and-effects.html),
with financial support from [Citizen Science Zürich](https://www.citizenscience.uzh.ch/de.html).

Contact: [kontakt@digital-meal.ch](mailto:kontakt@digital-meal.ch).

---

## License

This project is licensed under the [GNU General Public License v3.0 (GPL-3.0)](https://www.gnu.org/licenses/gpl-3.0.html).
