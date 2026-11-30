"""Concrete, expiring file previews; no arbitrary shell and no overwrite operations."""
import shutil
import time
import uuid
from pathlib import Path


class FileActions:
    def __init__(self, resolver, gate, clock=time.monotonic):
        self.resolver, self.gate, self.clock = resolver, gate, clock
        self.previews = {}

    def preview(self, target, operation, destination=None):
        if operation not in {"copy", "move", "rename", "recycle"}:
            raise ValueError("Unsupported file operation")
        path = self.resolver.validate(target)
        if path.is_dir():
            raise ValueError("Bulk directory mutations are not enabled")
        final = None
        if operation != "recycle":
            final = Path(destination).absolute()
            parent = final.parent.resolve(strict=True)
            source_root = Path(target["root"]).resolve()
            if parent != source_root and source_root not in parent.parents:
                raise PermissionError("Destination must remain inside the same approved root")
            if final.exists() or final.is_symlink() or final.suffix.lower() != path.suffix.lower():
                raise ValueError("Destination must be new and retain the same file extension")
            if operation == "rename" and parent != path.parent:
                raise ValueError("Rename stays in the same directory; use move for another folder")
            final = parent / final.name
        stat = path.stat()
        token = uuid.uuid4().hex
        preview = {"token": token, "operation": operation, "source": str(path), "destination": str(final) if final else None,
                   "target": target, "fingerprint": (stat.st_size, stat.st_mtime_ns),
                   "generation": self.gate.generation, "expires": self.clock() + 30}
        self.previews[token] = preview
        return preview

    def approve(self, token):
        preview = self.previews.pop(token, None)
        if not preview or self.clock() > preview["expires"]:
            raise ValueError("Preview expired; prepare a new preview")
        self.gate.check(preview["generation"])
        source = self.resolver.validate(preview["target"])
        stat = source.stat()
        if (stat.st_size, stat.st_mtime_ns) != preview["fingerprint"]:
            raise ValueError("Source changed after preview")
        operation = preview["operation"]
        if operation == "recycle":
            from send2trash import send2trash
            send2trash(str(source))
            if source.exists():
                raise OSError("Recycle request did not remove the source")
        else:
            destination = Path(preview["destination"])
            # Revalidate destination ancestry/links immediately before mutation.
            rechecked = self.preview(preview["target"], operation, destination)
            self.previews.pop(rechecked["token"])
            if operation == "copy":
                created = False
                try:
                    with destination.open("xb") as output, source.open("rb") as input_file:
                        created = True
                        shutil.copyfileobj(input_file, output)
                    if destination.stat().st_size != source.stat().st_size:
                        raise OSError("Copy verification failed")
                except Exception:
                    if created:
                        destination.unlink(missing_ok=True)
                    raise
            else:
                # On Windows rename fails when destination exists. No replace/overwrite.
                import os
                if os.name != "nt":
                    raise OSError("Move/rename adapter is Windows-only")
                source.rename(destination)
                if source.exists() or not destination.is_file():
                    raise OSError("Move verification failed; reconcile source and destination")
        return {"status": "success", "message": f"{operation} verified", "source": str(source), "destination": preview["destination"]}


def run_plan(steps, gate, execute):
    """A bounded sequential runner. Caller must present the concrete plan first."""
    if not 1 <= len(steps) <= 10:
        raise ValueError("Plans require 1–10 steps")
    generation = gate.generation
    completed = []
    for step in steps:
        gate.check(generation)
        result = execute(step)
        completed.append(result)
        if result.status != "success":
            return {"status": "partial" if len(completed) > 1 else result.status, "results": completed}
    return {"status": "success", "results": completed}
