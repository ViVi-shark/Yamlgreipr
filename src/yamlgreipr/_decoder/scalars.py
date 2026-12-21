"""YAML 1.2.2 scalar scanning, folding and chomping."""

from string import hexdigits

from ..errors import YAMLDecodeError
from .captures import Detail, Recorder
from .reader import Reader
from .syntax import Chomping, ScalarStyle

SPACE = (" ", "\t")
SEPARATION = ("", " ", "\t", "\n")
FLOW = (",", "[", "]", "{", "}")
ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\x85",
    "_": "\xa0",
    "L": "\u2028",
    "P": "\u2029",
}


def comment(r: Reader, recorder: Recorder | None) -> None:
    """Consume a comment, leaving its line break to the caller."""
    if recorder is not None:
        start = r.mark.pos
    while r.peek() not in ("", "\n"):
        r.read()
    if recorder is not None:
        recorder.add(Detail.COMMENT, start, r.mark.pos)


def marker(r: Reader, offset: int = 0) -> bool:
    """Check a potential column-one document marker [206]."""
    return (
        r.peek(offset) in ("-", ".")
        and r.peek(offset) == r.peek(offset + 1) == r.peek(offset + 2)
        and r.peek(offset + 3) in SEPARATION
    )


def _escape(r: Reader) -> str:
    """Decode an escape after its leading backslash [41–62]."""
    start = r.mark
    code = r.read(quoted=True)
    if code in ESCAPES:
        return ESCAPES[code]
    digits = {"x": 2, "u": 4, "U": 8}.get(code)
    if not digits:
        raise start.error("Unknown escape sequence", "syntax")
    token = r.prefix(digits)
    if len(token) != digits or not all(c in hexdigits for c in token):
        raise start.error("Invalid hexadecimal escape", "syntax")
    for _ in token:
        r.read()
    value = int(token, 16)
    # JSON may spell a supplementary character as two UTF-16 escapes.
    if 0xD800 <= value <= 0xDBFF and code == "u" and r.prefix(2) == "\\u":
        tail = r.prefix(6)[2:]
        if len(tail) == 4 and all(c in hexdigits for c in tail):
            low = int(tail, 16)
            if 0xDC00 <= low <= 0xDFFF:
                for _ in range(6):
                    r.read()
                value = 0x10000 + ((value - 0xD800) << 10) + low - 0xDC00
    if 0xD800 <= value <= 0xDFFF or value > 0x10FFFF:
        raise start.error("Invalid Unicode escape", "syntax")
    return chr(value)


def _continuation(
    r: Reader, offset: int, indent: int, *, quoted: bool = False
) -> tuple[int, int] | None:
    """Look past line breaks without swallowing the next block or document."""
    breaks = 0
    while r.peek(offset) == "\n":
        breaks += 1
        offset += 1
        if marker(r, offset) or (not quoted and r.peek(offset) == "\ufeff"):
            return None
        start = offset
        while r.peek(offset) == " ":
            offset += 1
        spaces = offset - start
        while r.peek(offset) in SPACE:
            offset += 1
        if r.peek(offset) != "\n" and spaces < indent:
            return None
    return offset, breaks


def _fold(breaks: int) -> str:
    return " " if breaks == 1 else "\n" * (breaks - 1)


def quoted(r: Reader, indent: int, recorder: Recorder | None = None) -> str:
    """Scan single or double quotes [107–125], preserving escaped spaces."""
    quote = r.read()
    if recorder is not None:
        style = ScalarStyle(quote)
        line_start = r.mark.pos
        recorder.add(Detail.QUOTE, line_start - 1, line_start)
    out: list[str] = []
    while not r.eof:
        c = r.peek()
        if c == quote:
            r.read()
            if quote == "'" and r.peek() == "'":
                out.append(r.read())
                if recorder is not None:
                    end = r.mark.pos
                    recorder.add(Detail.ESCAPE, end - 2, end)
                continue
            if recorder is not None:
                end = r.mark.pos
                recorder.add(style, line_start, end - 1)
                recorder.add(Detail.QUOTE, end - 1, end)
            return "".join(out)
        if c in SPACE:
            whitespace_start = len(out)
            while r.peek() in SPACE:
                space = r.read()
                out.append(space)
            if r.peek() == "\n":
                # Only literal whitespace before a folded break is discarded.
                del out[whitespace_start:]
            continue
        escaped = quote == '"' and c == "\\"
        if escaped:
            if recorder is not None:
                escape_start = r.mark.pos
            r.read()
            continued = r.peek() == "\n"
            if not continued:
                try:
                    out.append(_escape(r))
                except YAMLDecodeError:
                    if recorder is not None:
                        recorder.add(style, line_start, escape_start)
                    raise
            if recorder is not None:
                recorder.add(Detail.ESCAPE, escape_start, r.mark.pos)
            if not continued:
                continue
        if r.peek() == "\n":
            if recorder is not None:
                recorder.add(style, line_start, r.mark.pos)
            continuation = _continuation(r, 0, indent, quoted=True)
            if continuation is None:
                raise r.mark.error("Invalid quoted scalar continuation", "syntax")
            count, breaks = continuation
            for _ in range(count):
                r.read()
            if recorder is not None:
                line_start = r.mark.pos
            out.append("\n" * (breaks - 1) if escaped else _fold(breaks))
        else:
            out.append(r.read(quoted=True))
    if recorder is not None:
        recorder.add(style, line_start, r.mark.pos)
    raise r.mark.error("Unterminated quoted scalar", "syntax")


def _plain_end(r: Reader, i: int, flow: bool) -> bool:
    c = r.peek(i)
    if c == "" or flow and c in FLOW:
        return True
    following = r.peek(i + 1)
    return c == ":" and (following in SEPARATION or flow and following in FLOW)


def plain(
    r: Reader, indent: int, *, flow: bool, key: bool, recorder: Recorder | None = None
) -> str:
    """Read a plain scalar [126–135]. Spaces belong only between its words."""
    first = r.peek()
    if (
        first in ("", "#", "%", "@", "'", '"', "&", "*", "!", "|", ">", *FLOW)
        or first == "`"
    ):
        raise r.mark.error("Expected a plain scalar", "syntax")
    if first in ("-", "?", ":") and (
        r.peek(1) in SEPARATION or flow and r.peek(1) in FLOW
    ):
        raise r.mark.error("Unexpected indicator", "syntax")
    # An invalid implicit key may start at a break after its properties.
    # Leave the existing diagnosis to the parser and skip the unconfirmed text.
    if first == "\n":
        recorder = None
    if recorder is not None:
        line_start = r.mark.pos
    out = [r.read()]
    while not _plain_end(r, 0, flow):
        if r.peek() not in SEPARATION:
            out.append(r.read())
            continue
        count = 0
        while r.peek(count) in SPACE:
            count += 1
        breaks = 0
        if r.peek(count) == "\n":
            if key:
                break
            continuation = _continuation(r, count, indent)
            if continuation is None:
                break
            count, breaks = continuation
        if r.peek(count) == "#" or _plain_end(r, count, flow):
            break
        out.append(_fold(breaks) if breaks else r.prefix(count))
        if recorder is not None and breaks:
            recorder.add(ScalarStyle.PLAIN, line_start, r.mark.pos)
        for _ in range(count):
            r.read()
        if recorder is not None and breaks:
            line_start = r.mark.pos
    if recorder is not None:
        recorder.add(ScalarStyle.PLAIN, line_start, r.mark.pos)
    return "".join(out)


def _header(r: Reader, recorder: Recorder | None) -> tuple[Chomping, int | None]:
    """Block scalar header [162–164]. Either indicator may come first."""
    chomp = Chomping.CLIP
    if recorder is not None:
        start = r.mark.pos - 1
    width = None
    for _ in range(2):
        c = r.peek()
        if c in ("+", "-") and chomp == Chomping.CLIP:
            chomp = Chomping(r.read())
        elif "1" <= c <= "9" and width is None:
            width = int(r.read())
        else:
            break
    if r.peek() not in SEPARATION:
        raise r.mark.error("Invalid block scalar header", "syntax")
    if recorder is not None:
        recorder.add(Detail.BLOCK_HEADER, start, r.mark.pos)
    while r.peek() in SPACE:
        r.read()
    if r.peek() == "#":
        comment(r, recorder)
    if r.peek() not in ("", "\n"):
        raise r.mark.error("Expected end of block scalar header", "syntax")
    r.read()
    return chomp, width


def block(r: Reader, parent: int, recorder: Recorder | None = None) -> str:
    """Read literal or folded lines [165–182], leaving dedented input unread."""
    folded = r.read() == ">"
    chomp, width = _header(r, recorder)
    indent = max(parent, 0) + width if width else None
    leading = 0
    breaks = 0
    out: list[str] = []
    previous_spaced = False
    while not r.eof and not marker(r) and r.peek() != "\ufeff":
        spaces = 0
        while r.peek(spaces) == " ":
            spaces += 1
        empty = r.peek(spaces) in ("", "\n")
        if r.peek(spaces) == "\t" and spaces < (
            indent if indent is not None else parent + 1
        ):
            raise r.mark.error("Tab in block scalar indentation", "syntax")
        if indent is None and not empty:
            if spaces <= parent:
                break
            if leading > spaces:
                raise r.mark.error("Over-indented leading blank line", "syntax")
            indent = spaces
        if empty and (indent is None or spaces <= indent):
            leading = max(leading, spaces)
            for _ in range(spaces):
                r.read()
            # Like PyYAML, count only real breaks at EOF (yaml/yaml-test-suite#118).
            breaks += int(r.read() == "\n")
            continue
        assert indent is not None
        if spaces < indent:
            break
        for _ in range(indent):
            r.read()
        spaced = r.peek() in SPACE
        if folded and out and not spaced and not previous_spaced:
            out.append(_fold(breaks))
        else:
            out.append("\n" * breaks)
        previous_spaced = spaced
        if recorder is not None:
            line_start = r.mark.pos
        while r.peek() not in ("", "\n"):
            out.append(r.read())
        if recorder is not None:
            style = ScalarStyle.FOLDED if folded else ScalarStyle.LITERAL
            recorder.add(style, line_start, r.mark.pos)
        breaks = int(r.read() == "\n")
    if chomp == Chomping.KEEP:
        out.append("\n" * breaks)
    elif chomp == Chomping.CLIP and out and breaks:
        out.append("\n")
    return "".join(out)
