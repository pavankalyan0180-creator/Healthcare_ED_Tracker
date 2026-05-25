import os


BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def normalize_database_url(url):
    if url and url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def get_database_url():
    configured_url = normalize_database_url(os.environ.get("DATABASE_URL"))
    if configured_url:
        return configured_url
    return "sqlite:///" + os.path.join(BASE_DIR, "ed.db")


def get_sqlite_path():
    database_url = get_database_url()
    if database_url.startswith("sqlite:///"):
        return database_url.replace("sqlite:///", "", 1)
    return os.path.join(BASE_DIR, "ed.db")


def get_upload_folder():
    return os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))
