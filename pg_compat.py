"""PostgreSQL support for PeerLearn (Psycopg 3), behind the same interface the services already use.

The services were written for SQLite: ``conn.execute(sql, params)``, ``?`` placeholders, ``cursor.lastrowid``,
``row["column"]`` and ``dict(row)``. Instead of rewriting ~100 queries, this module gives PostgreSQL the same
surface. It is deliberately NOT a global search-and-replace: `translate()` handles a short, closed list of
constructs (listed below), skips string literals and comments, and **raises** on any SQLite-only syntax it does
not know, so a new unsupported query fails loudly in tests instead of misbehaving in production.

Constructs translated
    ?                         -> %s                      (outside string literals)
    datetime('now')           -> pl_now()                (SQL function from schema_postgres.sql, UTC text)
    datetime('now', ?)        -> pl_now_plus(%s)         (e.g. '+30 minutes')
    INSERT OR IGNORE INTO ... -> INSERT INTO ... ON CONFLICT DO NOTHING
    LIKE                      -> ILIKE                   (SQLite LIKE ignores case, PostgreSQL LIKE does not)
    INSERT ... INTO <table>   -> ... RETURNING id        (only tables with an identity ``id``; feeds lastrowid)

Supabase notes
    * Use the Transaction Pooler (port 6543). It does not support server-side prepared statements, so every
      connection is opened with ``prepare_threshold=None``.
    * SSL is required for any non-local host (``sslmode=require`` is added when the URL does not say otherwise).
    * Connections come from a small pool so each service call does not pay a new TLS handshake.
"""
from __future__ import annotations

import functools
import logging
import re
import threading

import psycopg
from psycopg import errors as pg_errors
from psycopg.adapt import Loader
from psycopg.conninfo import conninfo_to_dict, make_conninfo

log = logging.getLogger("peerlearn.db")
IntegrityError = pg_errors.IntegrityError
SCHEMA_LOCK_KEY = 727274          # arbitrary constant for pg_advisory_xact_lock during schema creation


class UnsupportedSQL(ValueError):
    """The statement uses SQLite-only syntax that pg_compat does not translate."""


# --------------------------------------------------------------------------------------------------
# SQL translation
# --------------------------------------------------------------------------------------------------
_LITERALS = re.compile(r"""('(?:[^']|'')*')|("(?:[^"]|"")*")|(--[^\n]*)|(/\*.*?\*/)""", re.S)
_NOW = re.compile(r"\bdatetime\(\s*'now'\s*\)", re.I)
_NOW_PLUS = re.compile(r"\bdatetime\(\s*'now'\s*,\s*\?\s*\)", re.I)
_INSERT_OR_IGNORE = re.compile(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", re.I)
_INSERT_TABLE = re.compile(r"^\s*INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)", re.I)
_LIKE = re.compile(r"\bLIKE\b", re.I)
# SQLite's LIKE has no escape character unless ESCAPE is given; PostgreSQL's default is backslash. Add ESCAPE '' (escape
# processing off) to every LIKE that has no ESCAPE clause so a typed backslash keeps meaning "a backslash" on both.
_LIKE_NO_ESCAPE = re.compile(r"\bLIKE\s+(\?|'(?:[^']|'')*')(?!\s*ESCAPE\b)", re.I)
# Anything below still present in the code part after translation is SQLite-only and must not reach PostgreSQL.
_SQLITE_ONLY = re.compile(
    r"\b(?:PRAGMA|AUTOINCREMENT|sqlite_master|sqlite_sequence|COLLATE\s+NOCASE|INSERT\s+OR\s+REPLACE|REPLACE\s+INTO)\b"
    r"|\b(?:strftime|julianday|datetime|date|time|IFNULL|GLOB|last_insert_rowid)\s*\(", re.I)


def _map_sql(sql: str, code_fn, literal_fn) -> str:
    """Apply code_fn to SQL outside string literals / quoted identifiers / comments, literal_fn to those."""
    out, last = [], 0
    for m in _LITERALS.finditer(sql):
        out.append(code_fn(sql[last:m.start()]))
        out.append(literal_fn(m.group(0)))
        last = m.end()
    out.append(code_fn(sql[last:]))
    return "".join(out)


@functools.lru_cache(maxsize=1024)
def translate(sql: str, id_tables: frozenset = frozenset(), has_params: bool = True):
    """Return (postgres_sql, wants_returning_id).

    With parameters, psycopg treats '%' as a placeholder marker, so every literal '%' (LIKE patterns written in
    the SQL text, for example) is doubled; without parameters psycopg leaves the text alone.
    """
    sql = _NOW_PLUS.sub("pl_now_plus(?)", _NOW.sub("pl_now()", sql))
    sql = _LIKE_NO_ESCAPE.sub(lambda m: f"LIKE {m.group(1)} ESCAPE ''", sql)
    on_conflict = False
    if _INSERT_OR_IGNORE.match(sql):
        sql = _INSERT_OR_IGNORE.sub("INSERT INTO", sql, count=1)
        on_conflict = True

    def code(part: str) -> str:
        if _SQLITE_ONLY.search(part):
            raise UnsupportedSQL(f"SQLite-only syntax is not supported on PostgreSQL: {part.strip()[:120]!r}")
        part = _LIKE.sub("ILIKE", part)
        if has_params:
            part = part.replace("%", "%%")
        return part.replace("?", "%s") if has_params else part

    literal = (lambda lit: lit.replace("%", "%%")) if has_params else (lambda lit: lit)
    body = _map_sql(sql, code, literal).rstrip().rstrip(";")
    wants_id = False
    table = _INSERT_TABLE.match(body)
    if table:
        if on_conflict:
            body += " ON CONFLICT DO NOTHING"
        if table.group(1).lower() in id_tables and not re.search(r"\bRETURNING\b", body, re.I):
            body += " RETURNING id"
            wants_id = True
    return body, wants_id


# --------------------------------------------------------------------------------------------------
# Rows and numbers: behave like sqlite3.Row / SQLite numerics
# --------------------------------------------------------------------------------------------------
class Row(tuple):
    """Tuple that also supports row["name"], row.keys() and dict(row), like sqlite3.Row."""

    def __new__(cls, names, values):
        row = tuple.__new__(cls, values)
        row._names = names
        return row

    def keys(self):
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            try:
                return tuple.__getitem__(self, self._names.index(key))
            except ValueError:
                raise IndexError(f"No item with that key: {key!r}") from None
        return tuple.__getitem__(self, key)


def _row_factory(cursor):
    names = [c.name for c in (cursor.description or [])]
    return lambda values: Row(names, values)


class _NumericLoader(Loader):
    """PostgreSQL NUMERIC (AVG, SUM of bigint, ROUND) arrives as int when whole, float otherwise, as in SQLite."""

    def load(self, data):
        text = bytes(data).decode()
        try:
            return int(text)
        except ValueError:
            return float(text)


# --------------------------------------------------------------------------------------------------
# Connection / cursor wrappers
# --------------------------------------------------------------------------------------------------
class PgCursor:
    def __init__(self, cursor, lastrowid=None):
        self._cur = cursor
        self.lastrowid = lastrowid

    rowcount = property(lambda self: self._cur.rowcount)
    description = property(lambda self: self._cur.description)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=1):
        return self._cur.fetchmany(size)

    def __iter__(self):
        return iter(self._cur)

    def close(self):
        self._cur.close()


class PgConnection:
    """sqlite3-style connection over a psycopg connection (usually borrowed from a pool)."""

    row_factory = None  # accepted and ignored: rows are always Row objects

    def __init__(self, raw, pool=None, schema_key="public"):
        self._raw, self._pool, self._schema = raw, pool, schema_key
        self._closed = False

    def _id_tables(self) -> frozenset:
        key = self._schema
        tables = _ID_TABLES.get(key)
        if tables is None:
            rows = self._raw.execute(
                "SELECT table_name FROM information_schema.columns WHERE table_schema = current_schema() "
                "AND column_name = 'id' AND is_identity = 'YES'").fetchall()
            tables = frozenset(r[0].lower() for r in rows)
            if tables:                         # do not remember "no tables": the schema may not exist yet
                _ID_TABLES[key] = tables
        return tables

    def execute(self, sql, params=None):
        params = tuple(params) if params is not None else None
        pg_sql, wants_id = translate(sql, self._id_tables() if sql.lstrip()[:6].upper() == "INSERT" else frozenset(),
                                     params is not None)
        cur = self._raw.cursor()
        cur.execute(pg_sql, params)
        lastrowid = None
        if wants_id:
            got = cur.fetchone()
            lastrowid = got[0] if got else None
        return PgCursor(cur, lastrowid)

    def executemany(self, sql, seq):
        """Run `sql` once per parameter set (like sqlite3). Returns a cursor (an empty one for an empty sequence)."""
        cursor = None
        for params in seq:
            cursor = self.execute(sql, params)
        return cursor if cursor is not None else PgCursor(self._raw.cursor())

    def executescript(self, sql):
        raise NotImplementedError("executescript is SQLite-only; PostgreSQL uses schema_postgres.sql via init_db()")

    def run_script(self, sql):
        """Run raw multi-statement PostgreSQL (schema file). No translation, no parameters."""
        self._raw.execute(sql)

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._pool is not None:
            # Read-only calls never commit. Roll back here (instead of letting the pool do it and log a warning for
            # every query); anything not committed by the service is discarded, same as closing a SQLite connection.
            try:
                if self._raw.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                    self._raw.rollback()
            except psycopg.Error:
                pass                            # broken connection: the pool discards it on putconn
            self._pool.putconn(self._raw)
        else:
            self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False


_ID_TABLES: dict[str, frozenset] = {}


# --------------------------------------------------------------------------------------------------
# Pool / connect
# --------------------------------------------------------------------------------------------------
_pools: dict[str, object] = {}
_pool_lock = threading.Lock()
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "")


def _configure(conn):
    conn.adapters.register_loader("numeric", _NumericLoader)
    conn.commit()          # configure() must leave the connection idle


def _connect_kwargs(url: str) -> dict:
    info = conninfo_to_dict(url)
    kwargs = {"prepare_threshold": None,      # REQUIRED for the Supabase transaction pooler (port 6543)
              "row_factory": _row_factory, "connect_timeout": 15}
    if "sslmode" not in info and (info.get("host") or "") not in _LOCAL_HOSTS:
        kwargs["sslmode"] = "require"
    return kwargs


def get_pool(url: str, max_size: int = 5):
    """One process-wide pool per DATABASE_URL (Streamlit reruns reuse it)."""
    with _pool_lock:
        pool = _pools.get(url)
        if pool is None:
            from psycopg_pool import ConnectionPool
            pool = ConnectionPool(
                conninfo=make_conninfo(url), kwargs=_connect_kwargs(url), min_size=1, max_size=max_size,
                max_idle=240, max_lifetime=1800, timeout=30, configure=_configure,
                check=ConnectionPool.check_connection, open=True)
            _pools[url] = pool
        return pool


class DatabaseUnavailable(RuntimeError):
    """Raised instead of the raw driver error so the message shown to visitors never contains connection details."""


def redact(text: str, url: str = "") -> str:
    """Remove the password and the whole URL from an error text before it is logged."""
    try:
        password = conninfo_to_dict(url).get("password") if url else None
    except Exception:
        password = None
    for secret in filter(None, (url, password)):
        text = text.replace(secret, "***")
    return text


def connect(url: str, max_size: int = 5) -> PgConnection:
    try:
        pool = get_pool(url, max_size)
        return PgConnection(pool.getconn(), pool)
    except Exception as exc:                      # psycopg.Error, PoolTimeout, malformed URL ...
        log.error("database connection failed: %s: %s", type(exc).__name__, redact(str(exc), url)[:300])
        raise DatabaseUnavailable(
            "Could not connect to the database. Check DATABASE_URL (Supabase Transaction Pooler, port 6543), "
            "the password, and that the project is not paused.") from None


def connect_isolated(url: str, schema: str) -> PgConnection:
    """Un-pooled connection pinned to one schema (used only by the test-suite)."""
    raw = psycopg.connect(make_conninfo(url), **_connect_kwargs(url))
    raw.adapters.register_loader("numeric", _NumericLoader)
    raw.execute(f'SET search_path TO "{schema}", public')
    raw.commit()
    return PgConnection(raw, None, schema_key=schema)


def close_all_pools():
    with _pool_lock:
        for pool in _pools.values():
            pool.close()
        _pools.clear()
    _ID_TABLES.clear()
