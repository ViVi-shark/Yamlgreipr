"""Document-scoped directives and expansion of presentation tag handles."""

import re
import warnings
from dataclasses import dataclass, field

from .._model.tags import Tag
from .tokens import Token

_HANDLE = re.compile(r"!(?:[A-Za-z0-9-]*!)?")
_URI = re.compile(r"(?:[a-zA-Z0-9#;/?@&=+$,_.!~*'()\[\]:-]|%[0-9a-fA-F]{2})+")


def _valid_tag(value: str) -> bool:
    """Verbatim and expanded tags must be local names or absolute URIs."""
    return bool(_URI.fullmatch(value)) and (
        (value.startswith("!") and value != "!")
        or re.match(r"[A-Za-z][A-Za-z0-9+.\-]*:", value) is not None
    )


@dataclass
class Directives:
    version: tuple[int, int] | None = None
    handles: dict[str, str] = field(default_factory=dict)

    def add(self, token: Token) -> None:
        name, *args = re.split(r"[ \t]+", token.value)
        start = token.span.start
        if name == "%YAML":
            if self.version is not None:
                raise start.error("Duplicate YAML directive", "syntax")
            if len(args) != 1 or not re.fullmatch(r"[0-9]+\.[0-9]+", args[0]):
                raise start.error("Invalid YAML version", "syntax")
            try:
                major, minor = map(int, args[0].split("."))
            except ValueError as exc:
                raise start.error("Invalid YAML version", "syntax") from exc
            if major != 1 or minor < 1:
                raise start.error("Unsupported YAML version", "syntax")
            if minor > 2:
                warnings.warn("Newer YAML version, using YAML 1.2", stacklevel=2)
            self.version = (major, minor)
        elif name == "%TAG":
            if (
                len(args) != 2
                or not _HANDLE.fullmatch(args[0])
                or not _URI.fullmatch(args[1])
                or args[1][0] in ",[]"
            ):
                raise start.error("Invalid TAG directive", "syntax")
            handle, prefix = args
            if handle in self.handles:
                raise start.error("Duplicate tag handle", "syntax")
            self.handles[handle] = prefix
        elif name == "%":
            raise start.error("Expected directive name", "syntax")
        else:
            warnings.warn("Ignoring unknown YAML directive", stacklevel=2)

    def expand(self, token: Token) -> Tag:
        """Preserve percent escapes in tags as required by §5.6."""
        text = token.value
        start = token.span.start
        if text == "!":
            return Tag("!")
        if text.startswith("!<"):
            value = text[2:-1]
            if not _valid_tag(value):
                raise start.error("Invalid verbatim tag", "syntax")
            return Tag(value)
        match = _HANDLE.match(text)
        assert match is not None
        handle = match[0]
        suffix = text[len(handle) :]
        if "!" in suffix or not _URI.fullmatch(suffix):
            raise start.error("Invalid tag suffix", "syntax")
        prefix = self.handles.get(
            handle, {"!": "!", "!!": "tag:yaml.org,2002:"}.get(handle)
        )
        if prefix is None:
            raise start.error("Undeclared tag handle", "syntax")
        value = prefix + suffix
        if not _valid_tag(value):
            raise start.error("Invalid expanded tag", "syntax")
        return Tag(value)
