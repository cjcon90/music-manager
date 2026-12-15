import os

BEETSDIR = os.environ.get("BEETSDIR", "/config")
BEETS_DB_PATH = os.path.join(BEETSDIR, "musiclibrary.db")
BEET_LOCK_FILE = os.path.join(BEETSDIR, "beets.lock")

SCRIPTS_DIR = os.environ.get("SCRIPTS_DIR", "/scripts")
IMPORT_QUEUE_DIR = os.path.join(SCRIPTS_DIR, "import-queue")
IMPORT_FAILED_LOG = os.path.join(SCRIPTS_DIR, "import-failed.log")
IMPORT_FAILED_DISMISSED_LOG = os.path.join(SCRIPTS_DIR, "import-failed-dismissed.log")
ON_COMPLETE_LOG = os.path.join(SCRIPTS_DIR, "on-complete.log")
LOCK_FILE = os.path.join(SCRIPTS_DIR, "manual-match.lock")
IMPORT_ACTIVE_FILE = os.path.join(SCRIPTS_DIR, "import-active")
WISHLIST_FILE = os.path.join(SCRIPTS_DIR, "wishlist.json")

MB_CONTACT = os.environ.get("MB_CONTACT", "music-manager@localhost")
MB_USER_AGENT = f"music-manager/1.0 ( {MB_CONTACT} )"

MUSIC_LIBRARY_DIR = os.environ.get("MUSIC_LIBRARY_DIR", "/media/music")
IMPORT_BASE_DIR = os.environ.get("IMPORT_BASE_DIR", "/media/downloads/complete/music")
IMPORT_STAGE_DIR = os.environ.get("IMPORT_STAGE_DIR", "/media/import-stage")

SECRET_KEY = os.environ.get("SECRET_KEY")
AUTH_USERNAME = os.environ.get("AUTH_USERNAME", "cjcon90")
AUTH_PASSWORD_HASH = os.environ.get("AUTH_PASSWORD_HASH", "")

# Base of the links in push notifications, which open outside the app.
PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://music-manager.cjcon90.dev")
