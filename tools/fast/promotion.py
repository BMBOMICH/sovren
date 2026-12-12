"""Validate and stage a complete update set, with rollback on live failures.

Each rename is atomic. Process or machine death during a batch is outside the
rollback guarantee; this is deliberately not a durable multi-file transaction.
"""
from contextlib import ExitStack
import os
from pathlib import Path
import stat
import tempfile


def publish(updates):
    """Apply (path, nonempty bytes, mode) only after every row is staged."""
    updates = [(Path(path).absolute(), data, mode) for path, data, mode in updates]
    if not updates or len({p for p, _, _ in updates}) != len(updates):
        raise ValueError('empty update set or duplicate destination')
    completed = []
    with ExitStack() as cleanup:
        staged = []
        for path, data, mode in updates:
            if not isinstance(data, bytes) or not data or mode not in (0o644, 0o755):
                raise ValueError('invalid update bytes or mode')
            if path.parent.resolve() != path.parent or not path.parent.is_dir():
                raise ValueError('missing or symlinked destination parent')
            previous = None
            try:
                info = path.lstat()
            except FileNotFoundError:
                pass
            else:
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError('destination is not a regular file: ' + str(path))
                previous = (path.read_bytes(), stat.S_IMODE(info.st_mode))
            folder = Path(cleanup.enter_context(tempfile.TemporaryDirectory(
                prefix='.modular-rebuild-', dir=path.parent)))
            candidate, backup = folder / 'new', folder / 'old'
            for target, payload, access in [(candidate, data, mode), *(
                    [(backup, *previous)] if previous is not None else [])]:
                with target.open('xb') as stream:
                    if stream.write(payload) != len(payload):
                        raise OSError('short staging write')
                    stream.flush()
                    os.fchmod(stream.fileno(), access)
                    os.fsync(stream.fileno())
            staged.append((path, candidate, backup if previous is not None else None))
        try:
            for path, candidate, backup in staged:
                completed.append((path, backup))
                os.replace(candidate, path)
        except BaseException as original:
            failures = []
            for path, backup in reversed(completed):
                try:
                    if backup is None:
                        path.unlink(missing_ok=True)
                    else:
                        os.replace(backup, path)
                except OSError as error:
                    failures.append((str(path), str(backup), str(error)))
            if failures:
                # Preserve the failing paths in the error; a caller must not
                # report successful rollback when filesystem recovery failed.
                cleanup.pop_all()  # Keep every staged backup for explicit recovery.
                raise RuntimeError('rollback failed; retained backups: ' + repr(failures)) from original
            raise
