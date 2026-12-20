"""Tag identity and the built-in YAML vocabulary."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Tag:
    """An expanded global or local tag, compared verbatim (YAML §3.2.1.3)."""

    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("A tag cannot be empty")


STR = Tag("tag:yaml.org,2002:str")
SEQ = Tag("tag:yaml.org,2002:seq")
MAP = Tag("tag:yaml.org,2002:map")
NULL = Tag("tag:yaml.org,2002:null")
BOOL = Tag("tag:yaml.org,2002:bool")
INT = Tag("tag:yaml.org,2002:int")
FLOAT = Tag("tag:yaml.org,2002:float")
