"""Approved-root index; exact resolution, conservative numeric exclusions, explicit choices."""
import hashlib
import os
import re
from difflib import SequenceMatcher
from pathlib import Path

SAFE_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".png", ".jpg", ".jpeg", ".mp4", ".mkv", ".mp3", ".wav"}
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}


def normalize(text):
    text = text.casefold().strip()
    text = re.sub(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\b", lambda m: WORDS[m[0]], text)
    text = re.sub(r"season[ _]+(\d+)[ ,_]+episode[ _]+(\d+)", lambda m: f"s{int(m[1]):02}e{int(m[2]):02}", text)
    return re.sub(r"[\s_-]+", " ", text).strip()


def numeric(text):
    return re.findall(r"-?\d+(?:\.\d+)*", normalize(text))


def permitted(path, roots):
    resolved = Path(path).resolve(strict=True)
    if not any(resolved == Path(root).resolve() or Path(root).resolve() in resolved.parents for root in roots):
        raise PermissionError("Target is outside an approved root (including links/junctions)")
    if resolved.name.casefold().startswith(".env") or resolved.name.casefold() in {"credentials", "id_rsa", "id_ed25519"}:
        raise PermissionError("Credential files are excluded")
    if not resolved.is_dir() and resolved.suffix.lower() not in SAFE_EXTENSIONS:
        raise PermissionError("File type is not enabled for document opening")
    return resolved


class Resolver:
    def __init__(self, store):
        self.store = store

    def roots(self):
        return self.store.get("preference", "roots", [])

    def add_root(self, path):
        path = str(Path(path).resolve(strict=True))
        if not Path(path).is_dir():
            raise ValueError("Select a directory")
        roots = self.roots()
        if path not in roots:
            roots.append(path)
            self.store.put("preference", "roots", roots)

    def index(self, limit=10000):
        resources = []
        for root in self.roots():
            for directory, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"node_modules", "__pycache__"}
                           and not Path(directory, d).is_symlink() and not Path(directory, d).is_junction()]
                for name in dirs + files:
                    try:
                        path = permitted(Path(directory, name), self.roots())
                        stat = path.stat()
                        resources.append({"id": hashlib.sha256(str(path).casefold().encode()).hexdigest()[:24],
                                          "path": str(path), "name": path.name, "stem": path.stem,
                                          "identity": [stat.st_dev, stat.st_ino], "root": root})
                    except (OSError, PermissionError):
                        continue
                    if len(resources) >= limit:
                        break
                if len(resources) >= limit:
                    break
            if len(resources) >= limit:
                break
        self.store.put("index", "resources", resources)
        return resources

    def validate(self, resource):
        path = permitted(resource["path"], self.roots())
        stat = path.stat()
        if [stat.st_dev, stat.st_ino] != resource["identity"]:
            raise PermissionError("Target identity changed; reindex and select it again")
        return path

    def resolve(self, query):
        q = normalize(query)
        resources = self.store.get("index", "resources", [])
        aliases = [a for a in self.store.all("alias") if a["text"] == q]
        if aliases:
            ids = {a["target"] for a in aliases}
            exact = [r for r in resources if r["id"] in ids]
            # A stale alias must never fall through to fuzzy substitution.
            return self._result(exact)
        exact = [r for r in resources if q in {normalize(r["name"]), normalize(r["stem"])}]
        if exact:
            return self._result(exact)
        if re.search(r"\bpoint\b|\b(two|2) (oh|o)\b", q):
            return {"status": "needs_selection", "candidates": [], "message": "Clarify the decimal/episode number"}
        ranked = []
        for resource in resources:
            if numeric(q) and numeric(q) != numeric(resource["stem"]):
                continue
            score = SequenceMatcher(None, q, normalize(resource["stem"])).ratio() * 100
            if score >= 75:
                ranked.append(dict(resource, score=round(score, 1)))
        ranked.sort(key=lambda r: r["score"], reverse=True)
        ranked = [r for r in ranked if r["score"] >= ranked[0]["score"] - 10][:3] if ranked else []
        return {"status": "needs_selection" if ranked else "not_found", "candidates": ranked,
                "message": "Select a target; similarity is not confidence" if ranked else "No suitable match"}

    def _result(self, candidates):
        valid = []
        for resource in candidates:
            try:
                self.validate(resource)
                valid.append(resource)
            except OSError:
                pass
        return {"status": "success" if len(valid) == 1 else "needs_selection" if valid else "not_found",
                "candidates": valid[:3], "message": "Exact match" if len(valid) == 1 else "Choose a target" if valid else "Target missing or changed"}

    def alias(self, text, target, scope=""):
        self.validate(target)
        key = normalize(text) + "|" + scope
        self.store.put("alias", key, {"id": key, "text": normalize(text), "target": target["id"], "scope": scope, "confirmed": True})
