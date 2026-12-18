#!/bin/bash
# Rebuild the THROWAWAY local PostgreSQL 16 used for PeerLearn's PostgreSQL-mode tests (Ubuntu sandbox, run as root).
# Never point this at Supabase or production. Idempotent: safe to re-run.
set -e
if [ ! -d /usr/lib/postgresql/16 ]; then apt-get update -q >/dev/null 2>&1; apt-get install -y -q postgresql postgresql-contrib locales >/dev/null 2>&1; fi
sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen; locale-gen en_US.UTF-8 >/dev/null 2>&1 || true
pip install -q --break-system-packages "psycopg[binary,pool]>=3.2" pytest streamlit bcrypt pandas requests pypdf pymupdf openpyxl Pillow python-dotenv 2>&1 | tail -1
if [ ! -d /tmp/pgdata ]; then mkdir /tmp/pgdata; chown postgres /tmp/pgdata; su postgres -c "/usr/lib/postgresql/16/bin/initdb -D /tmp/pgdata -A trust -U postgres" >/dev/null 2>&1; fi
cat > /tmp/pg_up.sh <<'EOS'
#!/bin/bash
# Background processes die between tool calls: run this at the START of every command that needs PostgreSQL.
if ! su postgres -c "/usr/lib/postgresql/16/bin/pg_isready -h 127.0.0.1 -p 54329" >/dev/null 2>&1; then
  rm -f /tmp/pgdata/postmaster.pid
  su postgres -c "/usr/lib/postgresql/16/bin/pg_ctl -D /tmp/pgdata -o '-p 54329 -k /tmp' -l /tmp/pg.log start" >/dev/null 2>&1
  for i in $(seq 1 20); do su postgres -c "/usr/lib/postgresql/16/bin/pg_isready -h 127.0.0.1 -p 54329" >/dev/null 2>&1 && break; sleep 0.5; done
fi
EOS
chmod +x /tmp/pg_up.sh; /tmp/pg_up.sh
python3 - <<'PY'
import psycopg
a = psycopg.connect("postgresql://postgres@127.0.0.1:54329/postgres", autocommit=True)
for name, coll in (("peerlearn_test", "C"), ("peerlearn_test_us", "en_US.UTF-8")):
    if not a.execute("select 1 from pg_database where datname=%s", (name,)).fetchone():
        a.execute(f"create database {name} encoding 'UTF8' lc_collate '{coll}' lc_ctype '{coll}' template template0")
print("ready: peerlearn_test (C collation) and peerlearn_test_us (en_US.UTF-8)")
PY
echo 'Run PostgreSQL-mode tests:  /tmp/pg_up.sh; PEERLEARN_TEST_DATABASE_URL="postgresql://postgres@127.0.0.1:54329/peerlearn_test_us" python -m pytest -q -p no:cacheprovider'
