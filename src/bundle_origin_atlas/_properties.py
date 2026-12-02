"""Locale candidates and Java .properties data. Never loads a Java class."""
import re


class AuditError(ValueError):
    def __init__(self, code, message, **details):
        self.code, self.details = code, details
        super().__init__(message)

    def to_dict(self):
        return {"code": self.code, "message": str(self), **self.details}


_LOCALE = re.compile(r"([a-z]{2,3})(?:-([A-Z][a-z]{3}))?(?:-([A-Z]{2}|[0-9]{3}))?\Z")
# Norwegian variants have special interleaving. Java legacy ISO codes have
# changed defaults between JDK releases. Do not pretend to model either.
_SPECIAL = {"nb", "nn", "no", "iw", "he", "ji", "yi", "in", "id", "und"}


def parts(tag):
    if tag == "root":
        return "", "", ""
    m = _LOCALE.fullmatch(tag) if isinstance(tag, str) else None
    if not m or m[1] in _SPECIAL:
        raise AuditError("unsupported_locale",
                         "Use canonical language[-Script][-REGION] tags or root. Variants, extensions, "
                         "Norwegian and Java legacy language aliases are outside this profile.")
    return m[1], m[2] or "", m[3] or ""


def candidates(tag):
    lang, scr, reg = parts(tag)
    if not lang:
        return ["root"]
    explicit_region = bool(reg)
    if lang == "zh":
        if not scr:
            scr = {"CN":"Hans", "SG":"Hans", "HK":"Hant", "MO":"Hant", "TW":"Hant"}.get(reg, "")
        elif not reg:
            reg = {"Hans":"CN", "Hant":"TW"}.get(scr, "")
    seq = []
    if scr and explicit_region:
        seq.append(f"{lang}-{scr}-{reg}")
    if scr:
        seq.append(f"{lang}-{scr}")
    if reg:
        seq.append(f"{lang}-{reg}")
    return [*seq, lang, "root"]


def _unescape(s):
    chars, pos = [], 0
    while pos < len(s):
        i = s.find("\\", pos)
        if i < 0:
            chars.append(s[pos:])
            break
        chars.append(s[pos:i])
        if i + 1 >= len(s):
            raise AuditError("invalid_property", "Incomplete property escape.")
        c = s[i+1]
        pos = i + 2
        if c == "u":
            digits = s[pos:pos+4]
            if not re.fullmatch(r"[0-9A-Fa-f]{4}", digits):
                raise AuditError("invalid_property_escape", "Invalid Unicode escape in a selected bundle.")
            chars.append(chr(int(digits,16)))
            pos += 4
        else:
            chars.append({"n":"\n", "r":"\r", "t":"\t", "f":"\f"}.get(c,c))
    result = "".join(chars)
    if any(0xd800 <= ord(c) <= 0xdfff for c in result):
        try:
            return result.encode("utf-16-le", "surrogatepass").decode("utf-16-le")
        except UnicodeError:
            raise AuditError("unsupported_surrogate", "Unpaired UTF-16 surrogate in a selected bundle.") from None
    return result


def properties(raw, mode):
    codec = "iso-8859-1" if mode == "iso-8859-1" else "utf-8"
    try:
        text = raw.decode(codec)
    except UnicodeDecodeError:
        if mode != "jdk":
            raise AuditError("invalid_utf8", "A selected bundle is not valid strict UTF-8.") from None
        codec = "iso-8859-1"
        text = raw.decode(codec)
    whitespace = " \t\f"
    pairs, chunks = {}, []
    buffered = 0

    def add(line):
        # The first unescaped separator ends the key; whitespace before and
        # after one optional '=' or ':' is not part of the property value.
        i, delim = 0, len(line)
        while i < len(line):
            if line[i] in "=:" + whitespace:
                delim = i
                break
            i += 2 if line[i] == "\\" else 1
        pos = delim
        while pos < len(line) and line[pos] in whitespace:
            pos += 1
        if pos < len(line) and line[pos] in "=:":
            pos += 1
        while pos < len(line) and line[pos] in whitespace:
            pos += 1
        key, value = _unescape(line[:delim]), _unescape(line[pos:])
        if key in pairs:
            raise AuditError("duplicate_property", "Duplicate decoded key; no last-write-wins certification.")
        if len(pairs) >= 65536:
            raise AuditError("property_limit", "Too many properties in a single bundle.")
        pairs[key] = value

    # Do not use splitlines(): NEL, VT, Unicode line separators etc. are data
    # in the Java format. Do not strip a UTF-8 BOM (the JDK does not).
    for match in re.finditer(r"([^\r\n]*)(\r\n|\r|\n|$)", text):
        if match.start() == len(text):
            break
        raw_line, newline = match.groups()
        body = raw_line.lstrip(whitespace)
        if not buffered and (not body or body[0] in "#!"):
            chunks = []
            continue
        slash_count = len(body) - len(body.rstrip("\\"))
        if slash_count % 2:
            chunks.append(body[:-1])
            buffered += len(body)-1
            if match.end() == len(text):
                # An unmatched trailing escape is discarded. With a lone
                # escape and a one-char EOL/EOF the JDK emits an empty key;
                # CRLF has a second physical byte and no remaining key.
                if buffered or newline != "\r\n":
                    add("".join(chunks))
            continue
        chunks.append(body)
        add("".join(chunks))
        chunks, buffered = [], 0
    return pairs, codec
