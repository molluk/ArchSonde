# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный read-only граф Android-артефакта; не верификатор и не декомпилятор."""
import re
import struct
import zipfile
from pathlib import Path

MAX_DEX = 32 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_SYMBOLS = 100000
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

    def classes(self):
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
                        _, off = self.uleb(off)
                        _, off = self.uleb(off)
                        actual_owner, name, sig = self.method(index)
                        if actual_owner != owner:
                            raise ValueError('Method owner mismatch')
                        signature_budget -= len(name) + len(sig)
                        if signature_budget < 0:
                            raise ValueError('DEX signature budget exceeded')
                        methods.append((name, sig))
            yield owner, parent, interfaces, methods


def binary_graph(path: Path):
    """Строим граф артефакта без распаковки на диск и выполнения приложения."""
    path = path.resolve(strict=True)
    suffix = path.suffix.lower()
    if suffix not in {'.apk', '.aab', '.dex'} or not path.is_file():
        raise ValueError('Expected APK, AAB or DEX file')
    nodes, edges, diagnostics = [], [], []
    seen = set()
    classes, relations = {}, []

    def node(key, kind, name, origin, **extra):
        if key not in seen:
            if len(nodes) >= MAX_SYMBOLS:
                raise ValueError('Graph node budget exceeded')
            seen.add(key)
            nodes.append(dict(id=key, kind=kind, name=name, path=origin, evidence='declared', analyzer='android_binary', **extra))
        return key

    def edge(source, target, kind, origin):
        if len(edges) >= MAX_SYMBOLS * 2:
            raise ValueError('Graph edge budget exceeded')
        edges.append(dict(source=source, target=target, kind=kind, path=origin, evidence='declared', analyzer='android_binary'))

    node('project', 'binary_artifact', path.name, '.', format=suffix[1:])

    def dex(data, origin, owner):
        did = node('dex:' + origin, 'dex', origin, origin)
        edge(owner, did, 'contains', origin)
        # Сначала разбираем DEX целиком, чтобы ошибка не оставила частичные декларации.
        try:
            parsed = list(Dex(data).classes())
        except (ValueError, IndexError, struct.error, UnicodeError):
            diagnostics.append(dict(kind='dex_skipped', path=origin))
            return
        for desc, parent, interfaces, methods in parsed:
            cid = node(did + '#' + desc, 'class', desc, origin, descriptor=desc)
            classes.setdefault(desc, set()).add(cid)
            edge(did, cid, 'contains', origin)
            for target, kind in [(parent, 'inherits')] + [(t, 'implements') for t in interfaces]:
                if target:
                    relations.append((cid, target, kind, origin))
            for name, sig in methods:
                mid = node(cid + '->' + name + sig, 'method', name, origin, signature=sig)
                edge(cid, mid, 'contains', origin)

    if suffix == '.dex':
        with path.open('rb') as stream:
            data = stream.read(MAX_DEX + 1)
        if len(data) > MAX_DEX:
            raise ValueError('DEX size budget exceeded')
        dex(data, path.name, 'project')
    else:
        if path.stat().st_size > 512 * 1024 * 1024:
            raise ValueError('Archive size budget exceeded')
        with zipfile.ZipFile(path) as archive:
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
                    if len(data) > MAX_DEX:
                        raise ValueError('DEX size budget exceeded')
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
    return dict(schema_version=1, analysis='android_binary', nodes=nodes, edges=edges, diagnostics=diagnostics,
                limitations=['DEX 035, 037-040 declarations only; no instruction-level call graph',
                             'Bundle directories are not original Gradle modules',
                             'No signature verification, mapping, native analysis or decompilation'])
