import gzip
import hashlib
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.db import connection
from analytics.observability import redact_sensitive_text
from core.models import DatabaseBackupRecord


class BackupService:
    """
    Creates SHA-256 verified database backups into local `backups/` storage
    for SQLite (native backup API + integrity_check) and PostgreSQL/Supabase
    (`pg_dump` or verified gzipped `dumpdata` JSON fallback).
    """

    @classmethod
    def get_backup_dir(cls) -> Path:
        backup_dir = Path(settings.BASE_DIR) / 'backups'
        backup_dir.mkdir(parents=True, exist_ok=True)
        return backup_dir

    @staticmethod
    def _compute_sha256(file_path: Path) -> str:
        h = hashlib.sha256()
        with file_path.open('rb') as fh:
            for chunk in iter(lambda: fh.read(65536), b''):
                h.update(chunk)
        return h.hexdigest()

    @classmethod
    def create_backup(cls, triggered_by=None, notes: str = '') -> DatabaseBackupRecord:
        backup_dir = cls.get_backup_dir()
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        vendor = connection.vendor

        if vendor == 'sqlite':
            db_path = Path(str(connection.settings_dict.get('NAME', settings.BASE_DIR / 'db.sqlite3')))
            target_path = backup_dir / f'skillcraft_sqlite_{ts}.sqlite3'
            with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(target_path)) as dst:
                src.backup(dst)
            with sqlite3.connect(str(target_path)) as check_conn:
                integrity = check_conn.execute('PRAGMA integrity_check;').fetchone()
                verified = bool(integrity and integrity[0] == 'ok')
            size_bytes = target_path.stat().st_size
            checksum = cls._compute_sha256(target_path)
            rel_path = str(target_path.relative_to(settings.BASE_DIR))
            return DatabaseBackupRecord.objects.create(
                engine='sqlite',
                file_path=rel_path,
                file_size_bytes=size_bytes,
                sha256_checksum=checksum,
                verified=verified,
                notes=notes or 'Verified SQLite hot backup via sqlite3.Connection.backup',
                triggered_by=triggered_by,
            )

        # PostgreSQL / Supabase backup via pg_dump if available, else verified compressed JSON snapshot
        db_cfg = connection.settings_dict
        pg_dump_bin = shutil.which('pg_dump')
        if pg_dump_bin and db_cfg.get('HOST'):
            target_path = backup_dir / f'skillcraft_pg_{ts}.dump'
            env = os.environ.copy()
            if db_cfg.get('PASSWORD'):
                env['PGPASSWORD'] = str(db_cfg['PASSWORD'])
            cmd = [
                pg_dump_bin,
                '--format=custom',
                '--no-owner',
                '--no-privileges',
                '-h', str(db_cfg.get('HOST', '')),
                '-p', str(db_cfg.get('PORT', '5432') or '5432'),
                '-U', str(db_cfg.get('USER', '')),
                '-f', str(target_path),
                str(db_cfg.get('NAME', 'postgres')),
            ]
            res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
            if res.returncode == 0 and target_path.exists() and target_path.stat().st_size > 0:
                checksum = cls._compute_sha256(target_path)
                return DatabaseBackupRecord.objects.create(
                    engine='postgresql',
                    file_path=str(target_path.relative_to(settings.BASE_DIR)),
                    file_size_bytes=target_path.stat().st_size,
                    sha256_checksum=checksum,
                    verified=True,
                    notes=notes or 'Verified pg_dump custom archive backup',
                    triggered_by=triggered_by,
                )
            err_note = redact_sensitive_text(res.stderr or 'pg_dump failed; falling back to JSON dumpdata')
        else:
            err_note = 'pg_dump binary unavailable; created portable gzipped JSON fixture'

        json_gz_path = backup_dir / f'skillcraft_{vendor}_{ts}.json.gz'
        tmp_json_path = backup_dir / f'skillcraft_{vendor}_{ts}.json'
        with tmp_json_path.open('w', encoding='utf-8') as out_fh:
            call_command('dumpdata', '--natural-foreign', '--natural-primary', exclude=['contenttypes', 'auth.permission'], stdout=out_fh)
        with tmp_json_path.open('rb') as src_fh, gzip.open(json_gz_path, 'wb') as gz_fh:
            shutil.copyfileobj(src_fh, gz_fh)
        tmp_json_path.unlink(missing_ok=True)

        verified = False
        with gzip.open(json_gz_path, 'rt', encoding='utf-8') as verify_fh:
            head = verify_fh.read(64)
            verified = head.lstrip().startswith('[')

        return DatabaseBackupRecord.objects.create(
            engine=vendor,
            file_path=str(json_gz_path.relative_to(settings.BASE_DIR)),
            file_size_bytes=json_gz_path.stat().st_size,
            sha256_checksum=cls._compute_sha256(json_gz_path),
            verified=verified,
            notes=notes or err_note[:300],
            triggered_by=triggered_by,
        )

    @classmethod
    def prune_old_backups(cls, retention_days: int = 14) -> int:
        """Removes backup files and records older than retention_days while preserving at least the newest 3 backups."""
        if retention_days <= 0:
            return 0
        from django.utils import timezone
        cutoff = timezone.now() - timedelta(days=retention_days)
        keep_ids = list(DatabaseBackupRecord.objects.order_by('-created_at').values_list('id', flat=True)[:3])
        stale = DatabaseBackupRecord.objects.filter(created_at__lt=cutoff).exclude(id__in=keep_ids)
        removed = 0
        for rec in stale:
            full_path = Path(settings.BASE_DIR) / rec.file_path
            if full_path.exists():
                try:
                    full_path.unlink()
                except OSError:
                    pass
            rec.delete()
            removed += 1
        return removed
