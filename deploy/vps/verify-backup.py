"""Restore a custom dump into a disposable DB; compare questions without printing them."""
from pathlib import Path
import secrets
import subprocess
import sys

compose = '/usr/local/bin/teza-compose'


def db(*args, **kwargs):
    return subprocess.run([compose, 'exec', '-T', 'db', *args], check=True, **kwargs)


def fingerprint(database):
    result = []
    for table in ('questions', 'analysis_cases', 'arguments', 'argument_relations'):
        exists = db('psql', '-U', 'postgres', '-d', database, '-Atc',
                    f"select to_regclass('public.{table}') is not null", capture_output=True, text=True).stdout.strip()
        if exists == 't':
            value = db('psql', '-U', 'postgres', '-d', database, '-Atc',
                       f"select count(*) || ':' || md5(coalesce(jsonb_agg(to_jsonb(q) order by id)::text, '[]')) from {table} q",
                       capture_output=True, text=True).stdout.strip()
            result.append((table, value))
    return result


def verify(dump):
    name = 'teza_verify_' + secrets.token_hex(6)
    expected = fingerprint('teza')
    db('createdb', '-U', 'postgres', '-O', 'teza', name)
    try:
        with dump.open('rb') as stream:
            db('pg_restore', '-U', 'postgres', '--role=teza', '-d', name,
               '--no-owner', '--no-acl', '--exit-on-error', stdin=stream)
        if fingerprint(name) != expected:
            raise RuntimeError('Restored questions differ; check for concurrent edits and retry')
        print('PASS: independent database restored; question, analysis and graph counts/full row digests match')
    finally:
        db('dropdb', '-U', 'postgres', name)


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
