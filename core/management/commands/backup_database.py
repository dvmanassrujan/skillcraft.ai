from django.core.management.base import BaseCommand
from core.backup_service import BackupService


class Command(BaseCommand):
    help = 'Creates and checksum-verifies a database backup into backups/ and logs DatabaseBackupRecord.'

    def add_arguments(self, parser):
        parser.add_argument('--notes', type=str, default='Scheduled CLI backup', help='Optional audit note')
        parser.add_argument('--retention-days', type=int, default=14, help='Delete backups older than N days (0 disables pruning)')

    def handle(self, *args, **options):
        rec = BackupService.create_backup(notes=options.get('notes', 'Scheduled CLI backup'))
        pruned = BackupService.prune_old_backups(retention_days=options.get('retention_days', 14))
        self.stdout.write(
            self.style.SUCCESS(
                f"Backup created: {rec.file_path} ({rec.file_size_bytes} bytes, verified={rec.verified}, sha256={rec.sha256_checksum[:12]}..., pruned={pruned})"
            )
        )
