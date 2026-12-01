"""Dataset provenance configs and checksum-verified acquisition.

Each `configs/datasets/<name>.yaml` pins the source revision, file URLs and sha256 values.
`fetch` downloads into `data/raw/<name>/` and refuses any file whose checksum differs.
Downloaded files are treated as untrusted data: they are parsed, never executed (HumanEval code
runs only inside the sandbox).
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Literal

import httpx
import yaml
from pydantic import Field

from multiagentfailbench.schemas.common import ID_PATTERN, FrozenModel

DATASET_CONFIG_DIR = Path("configs/datasets")
RAW_ROOT = Path("data/raw")


class Revision(FrozenModel):
    kind: Literal["git_commit", "hf_revision"]
    value: str = Field(pattern=r"^[0-9a-f]{40}$")


class SourceFile(FrozenModel):
    url: str = Field(pattern=r"^https://")
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(gt=0)


class AuxiliaryFiles(FrozenModel):
    revision: Revision
    files: tuple[SourceFile, ...] = Field(min_length=1)


class DatasetSource(FrozenModel):
    name: str = Field(pattern=ID_PATTERN)
    title: str
    role: Literal["controlled", "observational"]
    official_source: str
    paper: str
    license: str
    license_evidence: str
    revision: Revision
    revision_note: str = ""
    files: tuple[SourceFile, ...] = Field(min_length=1)
    available_splits: dict[str, int]
    evaluation_split: str | None
    original_count: int = Field(gt=0)
    downloaded_at: str
    limitations: tuple[str, ...] = ()
    taxonomy_files: AuxiliaryFiles | None = None

    def all_files(self) -> tuple[SourceFile, ...]:
        aux = self.taxonomy_files.files if self.taxonomy_files else ()
        return (*self.files, *aux)

    def raw_dir(self, root: Path = RAW_ROOT) -> Path:
        return root / self.name

    def file_path(self, rel: str, root: Path = RAW_ROOT) -> Path:
        return self.raw_dir(root) / rel


class ChecksumError(RuntimeError):
    pass


def load_source(name: str, config_dir: Path = DATASET_CONFIG_DIR) -> DatasetSource:
    path = config_dir / f"{name}.yaml"
    return DatasetSource.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def list_sources(config_dir: Path = DATASET_CONFIG_DIR) -> list[DatasetSource]:
    return [load_source(p.stem, config_dir) for p in sorted(config_dir.glob("*.yaml"))]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_raw(source: DatasetSource, root: Path = RAW_ROOT) -> dict[str, str]:
    """Verify every pinned file. Returns {path: 'ok' | 'missing'}; raises on mismatch."""
    status = {}
    for f in source.all_files():
        p = source.file_path(f.path, root)
        if not p.exists():
            status[f.path] = "missing"
            continue
        actual = sha256_file(p)
        if actual != f.sha256:
            raise ChecksumError(f"{p}: sha256 {actual} != pinned {f.sha256}")
        status[f.path] = "ok"
    return status


def fetch(source: DatasetSource, root: Path = RAW_ROOT, client: httpx.Client | None = None) -> dict:
    """Download missing files and verify all checksums. Existing verified files are kept."""
    status = verify_raw(source, root)
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(600.0))
    try:
        for f in source.all_files():
            if status[f.path] == "ok":
                continue
            dest = source.file_path(f.path, root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            h = hashlib.sha256()
            with client.stream("GET", f.url) as r:
                r.raise_for_status()
                with open(tmp, "wb") as out:
                    for chunk in r.iter_bytes():
                        h.update(chunk)
                        out.write(chunk)
            if h.hexdigest() != f.sha256:
                tmp.unlink(missing_ok=True)
                raise ChecksumError(f"{f.url}: sha256 {h.hexdigest()} != pinned {f.sha256}")
            os.replace(tmp, dest)
            status[f.path] = "downloaded"
    finally:
        if own:
            client.close()
    return status
