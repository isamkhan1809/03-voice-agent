import os

try:  # python.org builds of Python on macOS ship without a CA bundle; use certifi's for model downloads
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass
