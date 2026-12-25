"""Read deployment configuration without a local credentials file."""

import os
from pathlib import Path


def required(name):
    value = os.environ.get(name)
    if not value or not value.strip():
        raise RuntimeError(f'Set {name} in the environment before starting FITTAU.')
    return value


def load_settings():
    secret = required('SECRET_KEY')
    if len(secret) < 32:
        raise RuntimeError('SECRET_KEY must be a fresh random value of at least 32 characters.')
    host = required('DB_HOST')
    local_db = host in {'127.0.0.1', 'localhost', '::1'}
    local_http = os.environ.get('FITTAU_LOCAL_HTTP') == '1'
    if local_http and (os.environ.get('RENDER') == 'true' or not local_db):
        raise RuntimeError('FITTAU_LOCAL_HTTP is only for a local loopback demo.')
    try:
        port = int(os.environ.get('DB_PORT', '3306'))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise RuntimeError('DB_PORT must be an integer from 1 to 65535.') from None
    db_config = dict(host=host, port=port, user=required('DB_USER'),
                     password=required('DB_PASSWORD'), database=required('DB_NAME'),
                     connection_timeout=5, charset='utf8mb4')
    if not local_db:
        ca = Path(required('DB_SSL_CA'))
        if not ca.is_file():
            raise RuntimeError('DB_SSL_CA must point to the MySQL provider’s CA certificate file.')
        db_config.update(ssl_ca=str(ca), ssl_verify_cert=True, ssl_verify_identity=True)
    return dict(SECRET_KEY=secret, DB_CONFIG=db_config, SESSION_COOKIE_SECURE=not local_http,
                SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                ALLOW_DEMO_SIGNUP=os.environ.get('FITTAU_ALLOW_DEMO_SIGNUP') == '1',
                MAX_CONTENT_LENGTH=64 * 1024)
