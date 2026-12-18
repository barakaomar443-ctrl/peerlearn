#!/usr/bin/env python
"""
Copy a PeerLearn SQLite database into PostgreSQL (Supabase), keeping every id, NULL and timestamp.

    py scripts/migrate_sqlite_to_postgres.py --source C:\\restored\\peerlearn.db --dry-run
    py scripts/migrate_sqlite_to_postgres.py --source C:\\restored\\peerlearn.db --yes-i-have-a-verified-backup

Safety rules built into this script
  * The target is DATABASE_URL (environment or your local .env). It is never printed (only host/port/database name).
  * --source must be a RESTORED COPY of a verified backup. The live database file is refused.
  * The source file is only READ. It is copied to a temporary folder first and its SHA-256 is compared before/after.
  * --dry-run runs the whole migration inside ONE transaction and always ROLLS BACK. Nothing is kept.
  * A real run needs --yes-i-have-a-verified-backup and refuses a non-empty target unless --resume is given.
  * Rows are inserted with ON CONFLICT DO NOTHING, so running it again (or --resume after an interruption)
    never duplicates anything. After the copy it verifies row counts, per-row checksums, foreign keys and sequences.
  * Reports show table names, counts and row ids only. Never row contents (password hashes, messages, emails).

Exit codes: 0 = everything verified (PASS) | 1 = data problem / verification failed | 2 = refused (unsafe or wrong usage)
            3 = could not connect or prepare the target.
"""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database  # noqa: E402  (loads the local .env without overriding real environment variables)

EXIT_OK, EXIT_FAIL, EXIT_REFUSED, EXIT_CONNECT = 0, 1, 2, 3
INT4_MIN, INT4_MAX = -2 ** 31, 2 ** 31 - 1
MAX_FAILURES_LISTED = 50


class MigrationAbort(Exception):
    """Stop the run with a clear message and an exit code."""

    def __init__(self, message, code=EXIT_FAIL):
        super().__init__(message)
        self.code = code


class Undecodable:
    """Marks SQLite TEXT that is not valid UTF-8 (reported, never silently altered)."""


def _text_factory(raw: bytes):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return Undecodable()


def log(msg=""):
    print(msg, flush=True)


# ------------------------------------------------------------------------------------------------
# Source: a private, read-only snapshot of the restored copy
# ------------------------------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stat_signature(path: Path):
    out = {}
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        out[suffix] = (p.stat().st_size, p.stat().st_mtime_ns) if p.exists() else None
    return out


def check_source_path(source: Path):
    if not source.is_file():
        raise MigrationAbort(f"Source file not found: {source}", EXIT_REFUSED)
    resolved = source.resolve()
    live = {database.DB_PATH.resolve(), (ROOT / "data" / "peerlearn.db").resolve()}
    if resolved in live:
        raise MigrationAbort(
            "Refusing to read the live database file. Restore your verified backup into a NEW empty folder "
            "(scripts/backup_full.py restore ...) and pass that copy as --source.", EXIT_REFUSED)
    with open(resolved, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise MigrationAbort("The source is not a SQLite database file.", EXIT_REFUSED)


class Source:
    """Private snapshot of the source database. Never writes to the original file or its folder."""

    def __init__(self, path: Path):
        self.original = path
        self.sig_before = _stat_signature(path)
        self.sha_before = _sha256(path)
        self.workdir = tempfile.mkdtemp(prefix="peerlearn_migrate_")
        self.snap_path = Path(self.workdir) / "snapshot.db"
        shutil.copyfile(path, self.snap_path)
        wal = Path(str(path) + "-wal")
        self.had_wal = wal.exists() and wal.stat().st_size > 0
        if self.had_wal:                       # include unmerged changes so the snapshot is complete
            shutil.copyfile(wal, str(self.snap_path) + "-wal")
        self.conn = sqlite3.connect(str(self.snap_path))
        self.conn.text_factory = _text_factory
        self.conn.execute("PRAGMA query_only = ON")

    def source_unchanged(self) -> bool:
        return _sha256(self.original) == self.sha_before and _stat_signature(self.original) == self.sig_before

    def close(self):
        try:
            self.conn.close()
        finally:
            shutil.rmtree(self.workdir, ignore_errors=True)

    # --- schema discovery (nothing hard-coded) ---
    def tables(self):
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return [r[0] for r in rows]

    def columns(self, table):
        return [r[1] for r in self.conn.execute(f'PRAGMA table_info("{table}")')]

    def primary_key(self, table):
        pk = sorted((r[5], r[1]) for r in self.conn.execute(f'PRAGMA table_info("{table}")') if r[5])
        return [name for _, name in pk]

    def foreign_keys(self, table):
        """[(parent_table, child_column, parent_column)]"""
        return [(r[2], r[3], r[4]) for r in self.conn.execute(f'PRAGMA foreign_key_list("{table}")')]

    def count(self, table):
        return self.conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]


# ------------------------------------------------------------------------------------------------
# Value conversion (SQLite is loosely typed, PostgreSQL is not)
# ------------------------------------------------------------------------------------------------
def kind_of(pg_type: dict) -> str:
    dt, udt = pg_type["data_type"], pg_type["udt_name"]
    if dt in ("integer", "smallint", "bigint"):
        return "int"
    if dt in ("double precision", "real", "numeric"):
        return "float"
    if dt in ("text", "character varying", "character") or udt == "citext":
        return "text"
    return "other"


def convert(value, kind, strip_nul=False):
    """Return (ok, converted_value_or_reason_code). Reason codes never contain the value itself."""
    if value is None:
        return True, None
    if isinstance(value, Undecodable):
        return False, "invalid_utf8"
    if kind == "int":
        if isinstance(value, bool):
            return True, int(value)
        if isinstance(value, int):
            out = value
        elif isinstance(value, float) and value == int(value):
            out = int(value)
        elif isinstance(value, str) and value.strip().lstrip("+-").isdigit():
            out = int(value.strip())
        else:
            return False, "not_an_integer"
        return (True, out) if INT4_MIN <= out <= INT4_MAX else (False, "integer_out_of_range")
    if kind == "float":
        try:
            return True, float(value)
        except (TypeError, ValueError):
            return False, "not_a_number"
    if kind == "text":
        if isinstance(value, (bytes, bytearray, memoryview)):
            try:
                value = bytes(value).decode("utf-8")
            except UnicodeDecodeError:
                return False, "invalid_utf8"
        elif not isinstance(value, str):
            value = str(value)
        if "\x00" in value:
            if not strip_nul:
                return False, "contains_nul_character"
            value = value.replace("\x00", "")
        return True, value
    return True, value


def row_digest(values) -> str:
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def safe_diag(exc) -> str:
    """Describe a PostgreSQL error WITHOUT the message text (it can contain the row's data)."""
    d = getattr(exc, "diag", None)
    bits = [type(exc).__name__, f"sqlstate={getattr(exc, 'sqlstate', None)}"]
    if d is not None:
        if d.constraint_name:
            bits.append(f"constraint={d.constraint_name}")
        if d.column_name:
            bits.append(f"column={d.column_name}")
    return " ".join(bits)


# ------------------------------------------------------------------------------------------------
# Planning
# ------------------------------------------------------------------------------------------------
def order_tables(tables, fks_by_table):
    """Parents before children (Kahn). Self-references are handled row by row, not here."""
    deps = {t: {p for p, _, _ in fks_by_table.get(t, []) if p != t and p in tables} for t in tables}
    ordered, ready = [], sorted(t for t in tables if not deps[t])
    while ready:
        t = ready.pop(0)
        ordered.append(t)
        for other in sorted(tables):
            if t in deps[other]:
                deps[other].discard(t)
                if not deps[other] and other not in ordered and other not in ready:
                    ready.append(other)
    if len(ordered) != len(tables):
        raise MigrationAbort("Foreign keys form a cycle between tables: " + ", ".join(sorted(set(tables) - set(ordered))))
    return ordered


def source_preflight(src: Source, strip_nul):
    """Checks that need no target. Returns (problems, per-table counts)."""
    problems = []
    result = src.conn.execute("PRAGMA integrity_check").fetchall()
    if [r[0] for r in result] != ["ok"]:
        msgs = "; ".join(str(r[0])[:120] for r in result[:5])
        problems.append("The source database failed SQLite's integrity_check (damaged file, or rows that break the table's "
                        f"own rules such as a CHECK constraint). First messages: {msgs}. Restore a clean backup, or decide "
                        "with the owner how to repair the data; nothing was changed.")
    orphans = src.conn.execute("PRAGMA foreign_key_check").fetchall()
    if orphans:
        listed = ", ".join(f"{r[0]}#{r[1]}->{r[2]}" for r in orphans[:MAX_FAILURES_LISTED])
        problems.append(f"{len(orphans)} orphan row(s) in the source (a row points to a parent that does not exist): "
                        f"{listed}. Not migrated automatically: skipping them would lose data. Decide with the owner.")
    for table in src.tables():
        cols, pk = src.columns(table), src.primary_key(table)
        label_sql = ", ".join(f'"{c}"' for c in pk) if pk else "rowid"
        sel = ", ".join(f'"{c}"' for c in cols)
        seen = {}
        for raw in src.conn.execute(f'SELECT {label_sql}, {sel} FROM "{table}"'):
            n_label = len(pk) or 1
            label = tuple(raw[:n_label])
            for col, value in zip(cols, raw[n_label:]):
                reason = None
                if isinstance(value, Undecodable):
                    reason = "is not valid UTF-8 text"
                elif isinstance(value, str) and "\x00" in value and not strip_nul:
                    reason = "contains a NUL character (PostgreSQL cannot store it; use --strip-nul to remove them)"
                if reason:
                    key = (col, reason)
                    seen.setdefault(key, []).append(label)
        for (col, reason), labels in seen.items():
            problems.append(f"{table}.{col}: {len(labels)} row(s) {reason}. Row ids: {[list(l) for l in labels[:10]]}")
    return problems


def load_pg_schema(cur):
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() "
                "AND table_type = 'BASE TABLE'")
    tables = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT table_name, column_name, data_type, udt_name, is_nullable, column_default, is_identity "
                "FROM information_schema.columns WHERE table_schema = current_schema() ORDER BY table_name, ordinal_position")
    cols = {}
    for t, c, dt, udt, nullable, default, ident in cur.fetchall():
        cols.setdefault(t, {})[c] = {"data_type": dt, "udt_name": udt, "nullable": nullable == "YES",
                                     "has_default": default is not None or ident == "YES", "identity": ident == "YES"}
    return tables, cols


def build_plan(src: Source, pg_tables, pg_cols):
    """Compare source and target structure. Returns (plans, problems)."""
    problems, plans = [], {}
    src_tables = src.tables()
    fks = {t: src.foreign_keys(t) for t in src_tables}
    for table in src_tables:
        rows = src.count(table)
        if table not in pg_tables:
            if rows:
                problems.append(f"Table '{table}' has {rows} row(s) in the source but does not exist in PostgreSQL.")
            continue
        src_cols, dst = src.columns(table), pg_cols[table]
        common = [c for c in src_cols if c in dst]
        for c in src_cols:
            if c not in dst and src.conn.execute(f'SELECT 1 FROM "{table}" WHERE "{c}" IS NOT NULL LIMIT 1').fetchone():
                problems.append(f"Column '{table}.{c}' holds data in the source but does not exist in PostgreSQL.")
        for c, meta in dst.items():
            if c not in src_cols and not meta["nullable"] and not meta["has_default"]:
                problems.append(f"Column '{table}.{c}' is NOT NULL without a default in PostgreSQL and is missing in the source.")
        pk = src.primary_key(table)
        plans[table] = {"table": table, "rows": rows, "cols": common, "kinds": {c: kind_of(dst[c]) for c in common},
                        "nullable": {c: dst[c]["nullable"] for c in common}, "pk": pk,
                        "identity": [c for c in common if dst[c]["identity"]],
                        "self_fk": [(ch, pa) for p, ch, pa in fks[table] if p == table]}
    order = order_tables(set(plans), {t: [(p, c, pa) for p, c, pa in v if p in plans] for t, v in fks.items() if t in plans})
    return plans, order, fks, problems


# ------------------------------------------------------------------------------------------------
# Copy
# ------------------------------------------------------------------------------------------------
def read_source_rows(src: Source, plan, strip_nul):
    """Yield (label, values, failures) with converted values. Parents come before children for self-references."""
    cols, kinds = plan["cols"], plan["kinds"]
    pk = plan["pk"]
    sel = ", ".join(f'"{c}"' for c in cols)
    order = ", ".join(f'"{c}"' for c in pk) if pk else "rowid"
    label_sql = ", ".join(f'"{c}"' for c in pk) if pk else "rowid"
    out = []
    for raw in src.conn.execute(f'SELECT {label_sql}, {sel} FROM "{plan["table"]}" ORDER BY {order}'):
        label = tuple(raw[: len(pk) or 1])
        values, fails = [], []
        for col, value in zip(cols, raw[len(pk) or 1:]):
            ok, res = convert(value, kinds[col], strip_nul)
            if not ok:
                fails.append((col, res))
                values.append(None)
            elif res is None and not plan["nullable"][col]:
                fails.append((col, "null_in_not_null_column"))
                values.append(None)
            else:
                values.append(res)
        out.append((label, values, fails))
    if plan["self_fk"]:
        out = order_self_references(out, plan)
    return out


def order_self_references(rows, plan):
    """Put a row after the row it references (e.g. a reply after its parent comment)."""
    cols = plan["cols"]
    child_col, parent_col = plan["self_fk"][0]
    ci, pi = cols.index(child_col), cols.index(parent_col)
    by_key = {r[1][pi]: r for r in rows}
    done, ordered = set(), []

    def visit(row, stack=()):
        key = id(row)
        if key in done:
            return
        parent = by_key.get(row[1][ci]) if row[1][ci] is not None else None
        if parent is not None and parent is not row and id(parent) not in stack:
            visit(parent, stack + (key,))
        if key not in done:
            done.add(key)
            ordered.append(row)

    for r in rows:
        visit(r)
    return ordered


def insert_batch(cur, insert_sql, batch):
    """Insert a batch. On failure find the exact failing rows. Returns [(label, diag)]."""
    cur.execute("SAVEPOINT pl_batch")
    try:
        cur.executemany(insert_sql, [values for _, values in batch])
        cur.execute("RELEASE SAVEPOINT pl_batch")
        return []
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT pl_batch")
        cur.execute("RELEASE SAVEPOINT pl_batch")
    failed = []
    for label, values in batch:
        cur.execute("SAVEPOINT pl_row")
        try:
            cur.execute(insert_sql, values)
            cur.execute("RELEASE SAVEPOINT pl_row")
        except Exception as exc:
            cur.execute("ROLLBACK TO SAVEPOINT pl_row")
            cur.execute("RELEASE SAVEPOINT pl_row")
            failed.append((label, safe_diag(exc)))
    return failed


def copy_table(cur, src: Source, plan, batch_size, strip_nul):
    from psycopg import sql
    table = plan["table"]
    stats = {"source": plan["rows"], "inserted": 0, "skipped": 0, "failed": 0, "failures": []}
    rows = read_source_rows(src, plan, strip_nul)

    def add_failure(label, column, reason):
        stats["failed"] += 1
        if len(stats["failures"]) < MAX_FAILURES_LISTED:
            stats["failures"].append({"row": list(label), "column": column, "reason": reason})

    good = []
    for label, values, fails in rows:
        if fails:
            for col, reason in fails:
                add_failure(label, col, reason)
        else:
            good.append((label, values))
    cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
    before = cur.fetchone()[0]
    insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, plan["cols"])),
        sql.SQL(", ").join(sql.Placeholder() * len(plan["cols"])))
    for i in range(0, len(good), batch_size):
        for label, diag in insert_batch(cur, insert_sql, good[i:i + batch_size]):
            add_failure(label, "-", diag)
    cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
    after = cur.fetchone()[0]
    stats["inserted"] = after - before
    stats["skipped"] = max(0, len(good) - stats["inserted"])      # rows that were already present
    return stats


# ------------------------------------------------------------------------------------------------
# After the copy: sequences, verification
# ------------------------------------------------------------------------------------------------
def identity_sequences(cur, plans):
    """{table: (column, sequence_name)} for tables with an identity id."""
    from psycopg import sql
    seqs = {}
    for table, plan in plans.items():
        for col in plan["identity"]:
            cur.execute("SELECT pg_get_serial_sequence(%s, %s)",
                        (sql.Identifier(table).as_string(cur), col))
            name = cur.fetchone()[0]
            if name:
                seqs[table] = (col, name)
    return seqs


def reset_sequences(cur, seqs):
    from psycopg import sql
    done = {}
    for table, (col, seq) in seqs.items():
        cur.execute(sql.SQL("SELECT setval(%s, COALESCE((SELECT MAX({c}) FROM {t}), 1), "
                            "(SELECT MAX({c}) FROM {t}) IS NOT NULL)").format(
            c=sql.Identifier(col), t=sql.Identifier(table)), (seq,))
        done[table] = cur.fetchone()[0]
    return done


def verify_sequences(cur, seqs):
    from psycopg import sql
    problems = []
    for table, (col, seq) in seqs.items():
        cur.execute(sql.SQL("SELECT MAX({c}) FROM {t}").format(c=sql.Identifier(col), t=sql.Identifier(table)))
        mx = cur.fetchone()[0]
        cur.execute(sql.SQL("SELECT last_value, is_called FROM {}").format(sql.SQL(seq)))
        last, called = cur.fetchone()
        next_value = last + 1 if called else last
        if mx is not None and next_value <= mx:
            problems.append(f"{table}: the next id ({next_value}) would collide with existing id {mx}.")
    return problems


def table_checksums(src: Source, cur, plan, strip_nul):
    """Compare every row (by primary key) between source and destination. Returns (ok, details)."""
    from psycopg import sql
    cols, pk = plan["cols"], plan["pk"]
    pk_idx = [cols.index(c) for c in pk] if pk else []
    src_map = {}
    for label, values, fails in read_source_rows(src, plan, strip_nul):
        if not fails:
            key = tuple(values[i] for i in pk_idx) if pk else row_digest(values)
            src_map[key] = row_digest(values)
    cur.execute(sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(map(sql.Identifier, cols)),
                                                   sql.Identifier(plan["table"])))
    dst_map = {}
    for row in cur.fetchall():
        values = list(row)
        key = tuple(values[i] for i in pk_idx) if pk else row_digest(values)
        dst_map[key] = row_digest(values)
    missing = [k for k in src_map if k not in dst_map]
    extra = [k for k in dst_map if k not in src_map]
    different = [k for k in src_map if k in dst_map and src_map[k] != dst_map[k]]
    agg = hashlib.sha256("".join(src_map[k] for k in sorted(src_map, key=repr)).encode()).hexdigest()[:16]
    agg_dst = hashlib.sha256("".join(dst_map[k] for k in sorted(dst_map, key=repr)).encode()).hexdigest()[:16]
    ok = not (missing or extra or different)
    return ok, {"checksum_source": agg, "checksum_destination": agg_dst, "missing": len(missing),
                "extra": len(extra), "different": len(different),
                "examples": [list(k) if isinstance(k, tuple) else k for k in (different + missing + extra)[:10]]}


def check_foreign_keys(cur):
    """Count orphans for every foreign key that exists in the target (read from the catalog)."""
    from psycopg import sql
    cur.execute("""
        SELECT c.conname, cl.relname AS child, pl.relname AS parent,
               (SELECT array_agg(a.attname ORDER BY k.ord) FROM unnest(c.conkey) WITH ORDINALITY k(n, ord)
                  JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n) AS child_cols,
               (SELECT array_agg(a.attname ORDER BY k.ord) FROM unnest(c.confkey) WITH ORDINALITY k(n, ord)
                  JOIN pg_attribute a ON a.attrelid = c.confrelid AND a.attnum = k.n) AS parent_cols
        FROM pg_constraint c JOIN pg_class cl ON cl.oid = c.conrelid JOIN pg_class pl ON pl.oid = c.confrelid
        WHERE c.contype = 'f' AND cl.relnamespace = current_schema()::regnamespace
        ORDER BY cl.relname, c.conname""")
    fks, problems = cur.fetchall(), []
    for name, child, parent, ccols, pcols in fks:
        join = sql.SQL(" AND ").join(sql.SQL("c.{} = p.{}").format(sql.Identifier(a), sql.Identifier(b))
                                     for a, b in zip(ccols, pcols))
        notnull = sql.SQL(" AND ").join(sql.SQL("c.{} IS NOT NULL").format(sql.Identifier(a)) for a in ccols)
        cur.execute(sql.SQL("SELECT COUNT(*) FROM {c} c LEFT JOIN {p} p ON {j} WHERE {nn} AND p.{pc} IS NULL").format(
            c=sql.Identifier(child), p=sql.Identifier(parent), j=join, nn=notnull, pc=sql.Identifier(pcols[0])))
        n = cur.fetchone()[0]
        if n:
            problems.append(f"{child}: {n} row(s) violate foreign key {name} (parent table {parent}).")
    return len(fks), problems


# ------------------------------------------------------------------------------------------------
# Main routine (importable for tests)
# ------------------------------------------------------------------------------------------------
def migrate(source_path, target_url, *, dry_run=False, resume=False, verified_backup=False, batch_size=500,
            all_or_nothing=False, strip_nul=False, pg_schema=None, out=log):
    """Run the migration. Returns a report dict; report['ok'] is True only if everything verified."""
    import psycopg
    from psycopg import sql
    import pg_compat

    started = time.time()
    report = {"ok": False, "dry_run": dry_run, "tables": {}, "problems": [], "checks": {}}

    def fail(message, code=EXIT_FAIL):
        report["problems"].append(message)
        report["exit_code"] = code
        return report

    if not dry_run and not verified_backup:
        return fail("A real run needs --yes-i-have-a-verified-backup (take and verify a full backup first; "
                    "see DATA_PRESERVATION.md). Use --dry-run to rehearse safely.", EXIT_REFUSED)
    from psycopg.conninfo import conninfo_to_dict
    host = (conninfo_to_dict(target_url).get("host") or "") if target_url else ""
    if os.environ.get("PYTEST_CURRENT_TEST") and host not in ("localhost", "127.0.0.1", "::1", "") \
            and os.environ.get("PEERLEARN_TEST_ALLOW_REMOTE") != "1":
        return fail("Refusing to migrate to a non-local database from inside the test-suite.", EXIT_REFUSED)
    source_path = Path(source_path)
    try:
        check_source_path(source_path)
    except MigrationAbort as exc:
        return fail(str(exc), exc.code)

    src = Source(source_path)
    conn = None
    try:
        out(f"Source : {source_path.name} (read-only snapshot; SHA-256 {src.sha_before[:12]}...)")
        problems = source_preflight(src, strip_nul)
        if problems:
            for p in problems:
                report["problems"].append(p)
            report["exit_code"] = EXIT_FAIL
            return report
        out("Source checks: integrity OK, no orphan rows, no NUL characters, all text is valid UTF-8.")

        info = conninfo_to_dict(target_url)
        out(f"Target : PostgreSQL {info.get('host', '?')}:{info.get('port', '5432')}/{info.get('dbname', '?')}"
            f"{' (schema ' + pg_schema + ')' if pg_schema else ''} - {'DRY RUN, will ROLL BACK' if dry_run else 'REAL RUN'}")
        try:
            conn = psycopg.connect(pg_compat.make_conninfo(target_url), **{
                k: v for k, v in pg_compat._connect_kwargs(target_url).items() if k != "row_factory"})
        except Exception as exc:
            report["problems"].append("Could not connect to the target: " + type(exc).__name__ + ": "
                                      + pg_compat.redact(str(exc), target_url)[:200])
            report["exit_code"] = EXIT_CONNECT
            return report
        cur = conn.cursor()
        if pg_schema:
            cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(pg_schema)))
            cur.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(pg_schema)))

        # 1. refuse a non-empty target (before touching anything)
        tables_before, _ = load_pg_schema(cur)
        filled = []
        for t in sorted(tables_before):
            cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(t)))
            if cur.fetchone()[0]:
                filled.append(t)
        if filled and not resume:
            conn.rollback()
            return fail("The target database already contains data (" + ", ".join(filled[:6]) + ("..." if len(filled) > 6 else "")
                        + "). Nothing was changed. If a previous run was interrupted, run again with --resume; "
                        "otherwise use an empty database.", EXIT_REFUSED)

        # 2. schema only (idempotent; the same file the app's init_db() runs)
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (pg_compat.SCHEMA_LOCK_KEY,))
        cur.execute(database.POSTGRES_SCHEMA_FILE.read_text(encoding="utf-8"))
        if pg_schema:
            cur.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(pg_schema)))
        if not dry_run:
            conn.commit()
            if pg_schema:
                cur.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(pg_schema)))
        out("Schema : ready (created or already present).")

        pg_tables, pg_cols = load_pg_schema(cur)
        plans, order, fks, problems = build_plan(src, pg_tables, pg_cols)
        if problems:
            conn.rollback()
            report["problems"].extend(problems)
            report["exit_code"] = EXIT_FAIL
            return report
        out(f"Plan   : {len(order)} tables in foreign-key order; {sum(p['rows'] for p in plans.values())} rows to copy.")
        out("")
        out(f"{'table':22} {'source':>7} {'inserted':>9} {'skipped':>8} {'failed':>7} {'dest':>7}  checksum")

        # 3. copy, table by table (savepoint per table; commit per table in a real run)
        seqs = identity_sequences(cur, plans)
        for table in order:
            plan = plans[table]
            cur.execute("SAVEPOINT pl_table")
            stats = copy_table(cur, src, plan, batch_size, strip_nul)
            report["tables"][table] = stats
            if stats["failed"]:
                cur.execute("ROLLBACK TO SAVEPOINT pl_table")
                out(f"{table:22} {stats['source']:>7} {'-':>9} {'-':>8} {stats['failed']:>7} {'-':>7}  FAILED (table rolled back)")
                report["problems"].append(f"Table '{table}': {stats['failed']} row(s) could not be copied; the table was rolled back "
                                          "and the run stopped (see the 'failures' list: table, row id, column, reason).")
                report["exit_code"] = EXIT_FAIL
                if dry_run or all_or_nothing:
                    conn.rollback()
                return report
            cur.execute("RELEASE SAVEPOINT pl_table")
            if not (dry_run or all_or_nothing):
                conn.commit()
                if pg_schema:
                    cur.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(pg_schema)))
            out(f"{table:22} {stats['source']:>7} {stats['inserted']:>9} {stats['skipped']:>8} {stats['failed']:>7} {'':>7}  ...")

        # 4. sequences
        if dry_run:
            report["checks"]["sequences"] = "NOT RUN in dry-run (setval is not transactional); would reset " + str(len(seqs)) + " sequences"
        else:
            reset_sequences(cur, seqs)

        # 5. verification
        out("")
        out("Verifying (counts, every row, foreign keys, sequences)...")
        verify_problems = []
        for table in order:
            plan, stats = plans[table], report["tables"][table]
            cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
            dest = cur.fetchone()[0]
            ok_rows, detail = table_checksums(src, cur, plan, strip_nul)
            stats.update({"destination": dest, "checksum_ok": ok_rows, **detail})
            if dest != plan["rows"]:
                verify_problems.append(f"{table}: row count differs (source {plan['rows']}, destination {dest}).")
            if not ok_rows:
                verify_problems.append(f"{table}: row contents differ (different={detail['different']}, missing={detail['missing']}, "
                                       f"extra={detail['extra']}; example keys {detail['examples'][:5]}).")
            out(f"{table:22} {stats['source']:>7} {stats['inserted']:>9} {stats['skipped']:>8} {stats['failed']:>7} {dest:>7}  "
                f"{'OK ' + detail['checksum_destination'] if ok_rows else 'MISMATCH'}")
        fk_count, fk_problems = check_foreign_keys(cur)
        verify_problems += fk_problems
        report["checks"]["foreign_keys"] = f"{fk_count} constraints checked, {len(fk_problems)} violated"
        if not dry_run:
            seq_problems = verify_sequences(cur, seqs)
            verify_problems += seq_problems
            report["checks"]["sequences"] = f"{len(seqs)} sequences checked, {len(seq_problems)} problems"

        if verify_problems:
            if dry_run or all_or_nothing:
                conn.rollback()
            report["problems"].extend(verify_problems)
            report["exit_code"] = EXIT_FAIL
            return report

        if dry_run:
            conn.rollback()
            out("Dry run finished: everything was rolled back, the target is unchanged.")
        else:
            conn.commit()
        report["ok"] = True
        report["exit_code"] = EXIT_OK
        return report
    finally:
        try:
            if conn is not None:
                conn.rollback()      # anything not committed is discarded
                conn.close()
        finally:
            report["source_unchanged"] = src.source_unchanged()
            report["seconds"] = round(time.time() - started, 1)
            src.close()
            if not report["source_unchanged"]:
                report["ok"] = False
                report["problems"].append("The source file changed while the script was running (unexpected).")


def print_summary(report, out=log):
    out("")
    if "source_unchanged" not in report:
        out("Source file unchanged : not checked (the run stopped before the source was opened)")
    else:
        out("Source file unchanged : " + ("YES (SHA-256 and file times identical before/after)" if report["source_unchanged"]
                                          else "NO - THE SOURCE CHANGED, investigate before trusting this run"))
    for name, text in report.get("checks", {}).items():
        out(f"Check {name:16}: {text}")
    for t, s in report.get("tables", {}).items():
        for f in s.get("failures", []):
            out(f"  FAILURE {t} row {f['row']} column {f['column']}: {f['reason']}")
    for p in report.get("problems", []):
        out("PROBLEM: " + p)
    out("")
    if report["ok"]:
        out("RESULT: PASS" + (" (dry run, nothing was written)" if report.get("dry_run") else ""))
    elif report.get("exit_code") == EXIT_REFUSED:
        out("RESULT: REFUSED (nothing was changed)")
    else:
        out("RESULT: FAIL")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Copy a restored PeerLearn SQLite backup into PostgreSQL (Supabase).")
    ap.add_argument("--source", required=True, help="path to a RESTORED COPY of the backup's peerlearn.db (never the live file)")
    ap.add_argument("--dry-run", action="store_true", help="run everything, then ROLL BACK (writes nothing)")
    ap.add_argument("--resume", action="store_true", help="continue after an interruption (target may already contain migrated rows)")
    ap.add_argument("--yes-i-have-a-verified-backup", dest="verified", action="store_true",
                    help="required for a real run: confirms you took and verified a full backup")
    ap.add_argument("--batch-size", type=int, default=500)
    ap.add_argument("--all-or-nothing", action="store_true", help="one transaction for all tables (default: one per table)")
    ap.add_argument("--strip-nul", action="store_true", help="remove NUL characters from text instead of stopping")
    ap.add_argument("--report", help="write a JSON report (counts only, no row data) to this path")
    ap.add_argument("--pg-schema", help=argparse.SUPPRESS)  # tests only
    args = ap.parse_args(argv)

    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("DATABASE_URL is not set. Put it in your local .env or set it in this terminal. It is never printed.")
        return EXIT_REFUSED
    report = migrate(args.source, url, dry_run=args.dry_run, resume=args.resume, verified_backup=args.verified,
                     batch_size=max(1, args.batch_size), all_or_nothing=args.all_or_nothing, strip_nul=args.strip_nul,
                     pg_schema=args.pg_schema)
    print_summary(report)
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return report.get("exit_code", EXIT_FAIL if not report["ok"] else EXIT_OK)


if __name__ == "__main__":
    sys.exit(main())
