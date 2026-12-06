import os


class Config:
    DATABASE = os.environ.get("CADENCE_DATABASE")
    COOKIE_SECURE = os.environ.get("CADENCE_COOKIE_SECURE", "1") == "1"
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    SESSION_HOURS = 168
    ANON_MINUTES = 20
    PASSWORD_METHOD = "scrypt:32768:8:1"
    # Exact public hostname for this deployment; an explicit env list replaces it.
    TRUSTED_HOSTS = os.environ.get(
        "CADENCE_TRUSTED_HOSTS", "cadence.abinaavk.com,localhost,127.0.0.1"
    ).split(",")

    VAPID_PRIVATE_KEY = os.environ.get("CADENCE_VAPID_PRIVATE_KEY")
    VAPID_PUBLIC_KEY = os.environ.get("CADENCE_VAPID_PUBLIC_KEY")
    VAPID_SUBJECT = os.environ.get("CADENCE_VAPID_SUBJECT", "mailto:admin@example.invalid")

    BACKUP_DIR = os.environ.get("CADENCE_BACKUP_DIR")

    PROXY_HOPS = os.environ.get("CADENCE_PROXY_HOPS", "0") == "1"
