"""Bounded, data-only JAR view. No extraction, class loading, or manifest traversal."""
from dataclasses import dataclass
import hashlib
import io
import re
import stat
import zipfile
import zlib

from ._properties import AuditError, candidates, parts, properties


MAX_ARCHIVE = 32 << 20
MAX_ENTRIES = 4096
MAX_RESOURCE = 1 << 20
MAX_TOTAL = 12 << 20
MAX_EXPANDED_METADATA = 256 << 20


@dataclass
class Resource:
    name: str
    tag: str
    values: dict
    sha256: str
    encoding: str


def bundle_path(base, tag):
    stem = base.replace(".", "/")
    return stem + ("_" + tag.replace("-", "_") if tag != "root" else "") + ".properties"


def _member_path(name):
    path = name[:-1] if name.endswith("/") else name
    if (len(name) > 512 or not path or not name.isprintable() or ":" in name or "\\" in name
            or any(p in ("", ".", "..") for p in path.split("/"))):
        raise AuditError("unsafe_member", "The archive contains an unsafe or ambiguous member name.")
    return path


def _read(archive, info, cap):
    if info.file_size > cap:
        raise AuditError("resource_limit", "A selected resource exceeds the supported size limit.")
    with archive.open(info) as f:
        data = f.read(cap+1)
    if len(data) != info.file_size or len(data) > cap:
        raise AuditError("invalid_archive", "Declared and observed resource sizes differ.")
    return data


def _manifest(data):
    # Manifest wrapping counts bytes, so a continuation can split a UTF-8
    # sequence. Unfold physical lines before decoding the logical attributes.
    lines = []
    for line in re.split(rb"\r\n|\r|\n", data):
        if line.startswith(b" ") and lines and lines[-1]:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    try:
        lines = [line.decode("utf-8") for line in lines]
    except UnicodeDecodeError:
        raise AuditError("invalid_manifest", "The JAR manifest is not valid UTF-8.") from None
    # Only main-section attributes affect this classpath model; package metadata
    # below the blank is irrelevant.
    attrs = {}
    for line in lines:
        if not line:
            break
        if line.startswith(" "):
            raise AuditError("invalid_manifest", "Invalid manifest continuation.")
        key, sep, value = line.partition(": ")
        if not sep or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*",key) or key.lower() in attrs:
            raise AuditError("invalid_manifest", "Malformed or duplicate main manifest attribute.")
        attrs[key.lower()] = value
    if attrs.get("multi-release", "").strip().lower() == "true":
        raise AuditError("multi_release", "Multi-release JAR semantics are not certified.")
    if attrs.get("class-path", "").strip():
        raise AuditError("external_classpath", "Manifest Class-Path requires external artifacts; never followed.")


def _tag(base, name):
    stem = base.replace(".","/")
    if name == stem+".properties":
        return "root"
    if not (name.startswith(stem+"_") and name.endswith(".properties")):
        return None
    tag = name[len(stem)+1:-len(".properties")].replace("_", "-")
    try:
        parts(tag)
    except AuditError:
        return None
    return tag if tag != "root" and name == bundle_path(base, tag) else None


def load_archive(data, side, contract):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_ARCHIVE:
        raise AuditError("archive_limit", "Expected nonempty JAR bytes, at most 32 MiB.", side=side)
    families = {f["base"]:{} for f in contract["families"]}
    request_tags = {tag for t in (*contract["requests"],*contract["hosts"]) for tag in candidates(t)}
    expected = {bundle_path(b,t).casefold():(b,t,bundle_path(b,t)) for b in families for t in request_tags}
    warnings, totals = [], 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_EXPANDED_METADATA:
                raise AuditError("archive_limit", "Too many ZIP entries or too much declared uncompressed data.")
            seen, regular, paths = set(), set(), set()
            for i in infos:
                name = i.orig_filename
                path = _member_path(name)
                if name != i.filename or i.flag_bits & 1:
                    raise AuditError("unsafe_member", "Truncated names or encrypted archive entries are unsupported.")
                if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise AuditError("unsupported_zip", "Expected stored or deflated ZIP members.")
                if (i.create_system == 3 and stat.S_IFMT(i.external_attr >> 16) not in
                        (0, stat.S_IFREG, stat.S_IFDIR)):
                    raise AuditError("unsafe_member", "Links and special ZIP members are unsupported.")
                ident = path.casefold()
                if ident in seen:
                    raise AuditError("ambiguous_member", "Duplicate or case-colliding ZIP member names.")
                seen.add(ident); paths.add(ident)
                if not i.is_dir():
                    regular.add(ident)
                if ident.startswith("meta-inf/versions/") or ident == "meta-inf/versions":
                    raise AuditError("multi_release", "Versioned JAR entries are outside the classpath profile.")
                if ident == "module-info.class":
                    raise AuditError("module_bundle", "A module descriptor requires separate JPMS analysis.")
                if ident.startswith(("boot-inf/","web-inf/")) or ident.endswith(".jar"):
                    raise AuditError("nested_layout", "Nested and launcher-specific classpaths are not supported.")
                if ident in ("meta-inf/services/java.util.spi.resourcebundlecontrolprovider",
                             "meta-inf/services/java.util.spi.resourcebundleprovider"):
                    raise AuditError("provider_bundle", "Custom bundle providers are outside the static profile.")
                if i.is_dir():
                    continue
                if ident == "meta-inf/manifest.mf":
                    _manifest(_read(z,i,65536))
                if ident.endswith(".class"):
                    for base in families:
                        prefix = base.replace(".","/").casefold()
                        if ident == prefix+".class" or ident.startswith(prefix+"_") and "/" not in ident[len(prefix):]:
                            raise AuditError("class_shadow", "This family has a class-based candidate; no classes are loaded.")
            if any("/".join(p.split("/")[:n]) in regular for p in paths for n in range(1,p.count("/")+1)):
                raise AuditError("ambiguous_member", "A ZIP path is both a file and the parent of a member.")
            for i in sorted(infos, key=lambda x:x.filename):
                name = i.filename
                if i.is_dir() or not name.casefold().endswith(".properties"):
                    continue
                exp = expected.get(name.casefold())
                if exp and name != exp[2]:
                    warnings.append({"side":side, "code":"case_mismatch", "base":exp[0], "path":name,
                                     "expected":exp[2], "locale":exp[1]})
                    continue
                for base, resources in families.items():
                    tag = _tag(base,name)
                    if tag is None:
                        continue
                    totals += i.file_size
                    if totals > MAX_TOTAL:
                        raise AuditError("resource_limit", "Selected resource data exceeds 12 MiB.")
                    try:
                        raw = _read(z,i,MAX_RESOURCE)
                        values, codec = properties(raw,contract["encoding"])
                    except AuditError as err:
                        raise AuditError(err.code, str(err), base=base, path=name) from None
                    resources[tag] = Resource(name,tag,values,hashlib.sha256(raw).hexdigest(),codec)
                    break
    except AuditError as err:
        raise AuditError(err.code, str(err), side=side, **err.details) from None
    except (zipfile.BadZipFile,zlib.error,EOFError,ValueError,NotImplementedError,OSError,RuntimeError):
        raise AuditError("invalid_archive", "Cannot read selected content from a valid, supported ZIP/JAR.", side=side) from None
    return families, warnings
