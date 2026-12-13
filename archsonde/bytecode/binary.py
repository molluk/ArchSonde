# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный read-only граф Android-артефакта; не верификатор и не декомпилятор."""
import hashlib
import re
import struct
import zipfile
from pathlib import Path
from archsonde.bytecode.dex_calls import invocation_sites, read_code
from archsonde.bytecode.artifact_snapshot import archive_snapshot
from archsonde.bytecode.source_positions import dex_rows, position_lookup, position_fields

MAX_DEX = 32 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_SYMBOLS = 100000
MAX_CODE_TOTAL = 2_000_000
MAX_CALL_SITES = 50_000
MAX_CALL_TEXT = 8 * 1024 * 1024
DEX_NAME = re.compile(r'classes(?:[2-9]|[1-9][0-9]+)?\.dex\Z')


class Dex:
    """Читатель таблиц DEX с проверкой размеров, смещений и лимитов символов."""
    def __init__(self, data):
        self.data = data
        if len(data) < 112 or data[:8] not in [b'dex\n%03d\0' % n for n in (35, 37, 38, 39, 40)]:
            raise ValueError('Unsupported DEX format')
        if self.u32(32) != len(data) or self.u32(36) != 112 or self.u32(40) != 0x12345678:
            raise ValueError('Invalid DEX header')
        self.tables = [self.table(h, w) for h, w in ((56, 4), (64, 4), (72, 12), (80, 8), (88, 8), (96, 32))]
        self.cache = {}

    def u32(self, pos):
        return struct.unpack_from('<I', self.data, pos)[0]

    def u16(self, pos):
        return struct.unpack_from('<H', self.data, pos)[0]

    def table(self, header, width):
        count, off = self.u32(header), self.u32(header + 4)
        if count > MAX_SYMBOLS or (count and (off < 112 or off + count * width > len(self.data))):
            raise ValueError('Invalid or oversized DEX table')
        return count, off, width

    def item(self, table, index):
        count, off, width = self.tables[table]
        if not 0 <= index < count:
            raise ValueError('Invalid DEX index')
        return off + index * width

    def uleb(self, pos):
        result = 0
        for shift in range(0, 35, 7):
            byte = self.data[pos]
            pos += 1
            result |= (byte & 127) << shift
            if byte < 128:
                if result > 0xffffffff:
                    break
                return result, pos
        raise ValueError('Invalid ULEB128')

    def string(self, index):
        if index not in self.cache:
            off = self.u32(self.item(0, index))
            if not 112 <= off < len(self.data):
                raise ValueError('Invalid DEX string offset')
            _, start = self.uleb(off)
            end = self.data.find(b'\0', start, start + 4096)
            if end < 0:
                raise ValueError('Unterminated or oversized DEX string')
            raw = self.data[start:end].replace(b'\xc0\x80', b'\0')
            value = raw.decode('utf-8', 'surrogatepass')
            self.cache[index] = value.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace')
        return self.cache[index]

    def typename(self, index):
        return self.string(self.u32(self.item(1, index)))

    def types(self, off):
        if not off:
            return []
        count = self.u32(off)
        if off < 112 or count > 1024 or off + 4 + 2 * count > len(self.data):
            raise ValueError('Invalid DEX type list')
        return [self.typename(self.u16(off + 4 + 2 * i)) for i in range(count)]

    def method(self, index):
        p = self.item(4, index)
        owner = self.typename(self.u16(p))
        proto = self.item(2, self.u16(p + 2))
        name = self.string(self.u32(p + 4))
        sig = '(' + ''.join(self.types(self.u32(proto + 8))) + ')' + self.typename(self.u32(proto + 4))
        return owner, name, sig

    def classes(self, include_code=False):
        """Извлекаем объявления классов, наследования и методов из class_data_item."""
        budget = MAX_SYMBOLS
        type_budget = MAX_SYMBOLS
        signature_budget = 4 * 1024 * 1024
        for i in range(self.tables[5][0]):
            p = self.item(5, i)
            owner = self.typename(self.u32(p))
            superclass = self.u32(p + 8)
            parent = None if superclass == 0xffffffff else self.typename(superclass)
            interfaces = self.types(self.u32(p + 12))
            type_budget -= len(interfaces)
            if type_budget < 0:
                raise ValueError('DEX interface budget exceeded')
            off = self.u32(p + 24)
            methods = []
            if off:
                if off < 112:
                    raise ValueError('Invalid class data')
                counts = []
                for _ in range(4):
                    n, off = self.uleb(off)
                    counts.append(n)
                budget -= sum(counts)
                if budget < 0:
                    raise ValueError('DEX member budget exceeded')
                for _ in range(counts[0] + counts[1]):
                    _, off = self.uleb(off)
                    _, off = self.uleb(off)
                for count in counts[2:]:
                    index = 0
                    for _ in range(count):
                        delta, off = self.uleb(off)
                        index += delta
                        access, off = self.uleb(off)
                        code_off, off = self.uleb(off)
                        actual_owner, name, sig = self.method(index)
                        if actual_owner != owner:
                            raise ValueError('Method owner mismatch')
                        signature_budget -= len(name) + len(sig)
                        if signature_budget < 0:
                            raise ValueError('DEX signature budget exceeded')
                        methods.append((name, sig, code_off, access) if include_code else (name, sig, access))
            yield owner, parent, interfaces, methods, self.u32(p + 16)


def binary_graph(path: Path, include_calls=False):
    """Строим граф из байтов DEX или временного снимка ZIP, без распаковки и исполнения."""
    path = path.resolve(strict=True)
    suffix = path.suffix.lower()
    if suffix not in {'.apk', '.aab', '.dex'} or not path.is_file():
        raise ValueError('Expected APK, AAB or DEX file')
    nodes, edges, diagnostics = [], [], []
    seen = set()
    classes, relations = {}, []
    definitions, pending = {}, []
    code_left, text_left = MAX_CODE_TOTAL, MAX_CALL_TEXT
    debug_budget = [2 * 1024 * 1024]
    debug_skipped = 0
    counts = dict(scanned_methods=0, skipped_methods=0, symbolic=0, external=0, ambiguous=0, dynamic=0)
    def record_skip(origin, method):
        counts['skipped_methods'] += 1
        if counts['skipped_methods'] <= 1000:
            diagnostics.append(dict(kind='code_skipped', path=origin, node=method))

    def node(key, kind, name, origin, **extra):
        if key not in seen:
            if len(nodes) >= MAX_SYMBOLS:
                raise ValueError('Graph node budget exceeded')
            seen.add(key)
            nodes.append(dict(id=key, kind=kind, name=name, path=origin, evidence='declared', analyzer='android_binary', **extra))
        return key

    def edge(source, target, kind, origin, evidence='declared', **extra):
        if len(edges) >= MAX_SYMBOLS * 2:
            raise ValueError('Graph edge budget exceeded')
        edges.append(dict(source=source, target=target, kind=kind, path=origin, evidence=evidence, analyzer='android_binary', **extra))

    node('project', 'binary_artifact', path.name, '.', format=suffix[1:])

    def dex(data, origin, owner):
        nonlocal code_left, text_left, debug_skipped
        did = node('dex:' + origin, 'dex', origin, origin, sha256=hashlib.sha256(data).hexdigest())
        edge(owner, did, 'contains', origin)
        # Сначала разбираем DEX целиком, чтобы ошибка не оставила частичные декларации.
        try:
            reader = Dex(data)
            parsed = list(reader.classes(include_calls))
            if len({item[0] for item in parsed}) != len(parsed) or any(
                len({(m[0], m[1]) for m in item[3]}) != len(item[3]) for item in parsed):
                raise ValueError('Duplicate DEX declaration')
        except (ValueError, IndexError, struct.error, UnicodeError):
            diagnostics.append(dict(kind='dex_skipped', path=origin))
            return
        for desc, parent, interfaces, methods, file_index in parsed:
            cid = node(did + '#' + desc, 'class', desc, origin, descriptor=desc, jvm_descriptor=desc)
            classes.setdefault(desc, set()).add(cid)
            edge(did, cid, 'contains', origin)
            for target, kind in [(parent, 'inherits')] + [(t, 'implements') for t in interfaces]:
                if target:
                    relations.append((cid, target, kind, origin))
            for method in methods:
                name, sig = method[:2]
                mid = node(cid + '->' + name + sig, 'method', name, origin, signature=sig, access=method[-1])
                edge(cid, mid, 'contains', origin)
                if not include_calls:
                    continue
                definitions.setdefault((desc, name, sig), set()).add(mid)
                code_off = method[2]
                if not code_off:
                    continue
                # Только после полного успешного разбора метода публикуем его вызовы.
                try:
                    code, units = read_code(data, code_off, code_left)
                    code_left -= units
                    found = []
                    lookup = position_lookup([])
                    debug_off = reader.u32(code_off + 8)
                    if debug_off:
                        try:
                            default_file = None if file_index == 0xffffffff else reader.string(file_index)
                            lookup = position_lookup(dex_rows(data, debug_off, units, default_file, reader.string, debug_budget))
                        except (ValueError, IndexError, struct.error, UnicodeError):
                            debug_skipped += 1
                            if debug_skipped <= 1000:
                                diagnostics.append(dict(kind='debug_metadata_skipped', path=origin, node=mid))
                    for offset, opcode, index in invocation_sites(code, int(data[4:7])):
                        if len(pending)+len(found) >= MAX_CALL_SITES:
                            raise ValueError('DEX call budget exceeded')
                        target = None if opcode >= 0xfa else reader.method(index)
                        position = lookup(offset)
                        text_left -= len(mid)+len(origin)+sum(map(len, target or ()))+len((position[1] or '') if position else '')
                        if text_left < 0:
                            raise ValueError('DEX call text budget exceeded')
                        found.append((mid, origin, code_off+16+offset*2, offset, opcode, index, target, position))
                except (ValueError, IndexError, struct.error, UnicodeError):
                    record_skip(origin, mid)
                    continue
                counts['scanned_methods'] += 1
                pending.extend(found)

    if suffix == '.dex':
        with path.open('rb') as stream:
            data = stream.read(MAX_DEX + 1)
        if len(data) > MAX_DEX:
            raise ValueError('DEX size budget exceeded')
        artifact_sha256 = hashlib.sha256(data).hexdigest()
        dex(data, path.name, 'project')
    else:
        with archive_snapshot(path) as (snapshot, artifact_sha256), zipfile.ZipFile(snapshot) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ENTRIES:
                raise ValueError('Archive entry budget exceeded')
            total = 0
            names = set()
            for info in sorted(entries, key=lambda x: x.filename):
                name = info.filename
                if info.is_dir():
                    continue
                parts = name.split('/')
                if any(p in {'', '.', '..'} for p in parts) or '\\' in name or ':' in name or any(ord(c) < 32 for c in name) or name in names:
                    raise ValueError('Unsafe or duplicate archive entry')
                names.add(name)
                is_dex = (len(parts) == 1 and DEX_NAME.fullmatch(parts[0])) if suffix == '.apk' else (len(parts) == 3 and parts[1] == 'dex' and DEX_NAME.fullmatch(parts[2]))
                owner = 'project'
                if suffix == '.aab' and len(parts) >= 3 and parts[1] in {'dex', 'manifest', 'res', 'lib', 'assets', 'root'}:
                    module = 'bundle:' + parts[0]
                    if module not in seen:
                        node(module, 'bundle_module_candidate', parts[0], parts[0])
                        edge('project', module, 'contains', parts[0])
                    owner = module
                if is_dex:
                    if info.file_size > MAX_DEX or total + info.file_size > MAX_TOTAL:
                        diagnostics.append(dict(kind='dex_budget_exceeded', path=name))
                        continue
                    total += info.file_size
                    with archive.open(info) as stream:
                        data = stream.read(MAX_DEX + 1)
                    if len(data) > MAX_DEX or len(data) != info.file_size:
                        raise ValueError('Invalid DEX entry size')
                    dex(data, name, owner)
                elif parts[-1] in {'AndroidManifest.xml', 'resources.arsc', 'resources.pb'} or name.endswith('.so'):
                    fid = node('entry:' + name, 'archive_entry', name, name, size=info.file_size)
                    edge(owner, fid, 'contains', name)
    for cid, target, kind, origin in relations:
        candidates = classes.get(target, set())
        if len(candidates) == 1:
            tid = next(iter(candidates))
        else:
            tid = 'type-ref:' + target
            node(tid, 'type_reference', target, '.', resolution='ambiguous' if candidates else 'unresolved')
        edge(cid, tid, kind, origin)
    for source, origin, file_offset, offset, opcode, index, target, position in pending:
        extra = dict(offset=offset, offset_unit='dex_code_unit', dex_offset=file_offset, opcode=opcode, reference_index=index, **position_fields(position, 'dex_debug_info'))
        if target is None:
            resolution = 'invoke_polymorphic' if opcode in (0xfa, 0xfb) else 'invoke_custom'
            tid = node('dynamic:'+source+':'+str(offset), 'method_reference', resolution, origin)
            edge(source, tid, 'unresolved_call', origin, 'unresolved', resolution=resolution, **extra)
            counts['dynamic'] += 1
            continue
        desc, name, sig = target
        candidates = definitions.get(target, set())
        ambiguous = len(classes.get(desc, set())) > 1 or len(candidates) > 1
        if len(candidates) == 1 and not ambiguous:
            edge(source, next(iter(candidates)), 'calls', origin, resolution='bytecode_symbolic', **extra)
            counts['symbolic'] += 1
        else:
            identity = desc+'->'+name+sig
            tid = node('external:'+identity, 'method_reference', identity, '.')
            edge(source, tid, 'candidate_call', origin, 'inferred', resolution='ambiguous' if ambiguous else 'inferred_external', **extra)
            counts['ambiguous' if ambiguous else 'external'] += 1
    return dict(schema_version=1, analysis='android_binary', complete=False, artifact_sha256=artifact_sha256,
                nodes=nodes, edges=edges, diagnostics=diagnostics,
                call_analysis=dict(enabled=include_calls, debug_skipped=debug_skipped, **counts),
                limitations=['DEX 035, 037-040 declarations and optional symbolic invoke operands; no runtime dispatch or reachability',
                             'Only instruction framing checked, not a verifier; unsupported or over-budget methods skipped',
                             'Dynamic invoke targets and exception control flow not resolved; debug lines are unverified source metadata', 
                             'Bundle directories are not original Gradle modules',
                             'Artifact SHA-256 identifies analyzed bytes, not source/build correspondence or package authenticity',
                             'No signature verification, mapping, native analysis or decompilation'])
