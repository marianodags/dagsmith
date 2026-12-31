# Data integrity and recovery

The fresh migration smoke check passed in a disposable home. Selected SDLC tests exercised upgrades on temporary databases. See [core output](results/backend-core.txt) and [migration output](results/migrations.txt).

[Backup and provider tests](results/backup-provider.txt) passed ten cases. [Recovery tests](results/backup-recovery.txt) passed four cases covering missing databases, failed space checks, damaged backups and consistency while copying. A previous Git-history restore failure was caused by the long sandbox path. It passed with a shorter path.

The [isolation regression](results/isolation-regression.txt) passed three tests with a disposable inherited database URL. The target file was not created. No real user database was opened for validation.

Interrupted processes and long-term recovery were not comprehensively tested. Application-level isolation does not establish OS-level isolation.
