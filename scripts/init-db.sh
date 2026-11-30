#!/bin/sh
set -eu
# The bootstrap script generates hexadecimal values; pass the application secret as a psql variable.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=app_password="$(cat /run/secrets/app_db_password)" <<'SQL'
CREATE ROLE autoapply LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER SCHEMA public OWNER TO autoapply;
GRANT CONNECT ON DATABASE autoapply TO autoapply;
SQL

