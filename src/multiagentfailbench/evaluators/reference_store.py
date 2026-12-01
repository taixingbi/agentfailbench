from __future__ import annotations

import json
from pathlib import Path

from multiagentfailbench.schemas.task import Reference


class ReferenceStore:
    def __init__(self, references: dict[str, Reference]) -> None:
        self._refs = dict(references)

    @classmethod
    def load(cls, path: str | Path) -> ReferenceStore:
        refs: dict[str, Reference] = {}
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                if not line.strip():
                    continue
                ref = Reference.model_validate(json.loads(line))
                if ref.reference_id in refs:
                    raise ValueError(f"{path}:{lineno}: duplicate reference_id {ref.reference_id}")
                refs[ref.reference_id] = ref
        return cls(refs)

    def __contains__(self, reference_id: str) -> bool:
        return reference_id in self._refs

    def __len__(self) -> int:
        return len(self._refs)

    def get(self, reference_id: str) -> Reference:
        try:
            return self._refs[reference_id]
        except KeyError:
            raise KeyError(f"unknown reference_id {reference_id!r}") from None
