# SPDX-License-Identifier: GPL-3.0-only
"""Локальные ELF-экспорты и предполагаемые связи с native-методами JVM."""
from collections import defaultdict
import hashlib
from pathlib import Path
import re
import struct

MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_LIBS = 16
MAX_SYMBOLS = 100000
MAX_NODES = 50000
MAX_EDGES = 100000
ABI = {'arm64-v8a': (183, 64), 'armeabi-v7a': (40, 32), 'x86': (3, 32), 'x86_64': (62, 64)}
SYMBOL = re.compile(r'(?:Java_[A-Za-z0-9_]+|JNI_OnLoad|JNI_OnUnload)\Z')
TYPE = r'\[*(?:[BCDFIJSZ]|L[^.;\[()/]+(?:/[^.;\[()/]+)*;)'
METHOD = re.compile(r'\((' + TYPE + r')*\)(?:V|' + TYPE + r')\Z')


def elf_exports(data):
    """Читаем только определённые видимые функции из SHT_DYNSYM, без загрузки ELF."""
    if len(data) > MAX_FILE or len(data) < 16 or data[:4] != b'\x7fELF' or data[4] not in (1, 2) or data[5] not in (1, 2) or data[6] != 1:
        raise ValueError('Unsupported ELF header')
    wide = data[4] == 2
    endian = '<' if data[5] == 1 else '>'

    def unpack(fmt, off):
        size = struct.calcsize(endian + fmt)
        if off < 0 or off + size > len(data):
            raise ValueError('Truncated ELF structure')
        return struct.unpack_from(endian + fmt, data, off)

    def region(off, size):
        if off < 0 or size < 0 or off + size > len(data):
            raise ValueError('Invalid ELF section bounds')
        return data[off:off + size]

    header = unpack('HHIQQQIHHHHHH' if wide else 'HHIIIIIHHHHHH', 16)
    typ, machine, version, _, _, shoff, _, ehsize, _, _, shentsize, shnum, _ = header
    shfmt = 'IIQQQQIIQQ' if wide else 'IIIIIIIIII'
    symfmt = 'IBBHQQ' if wide else 'IIIBBH'
    symsize = struct.calcsize(endian + symfmt)
    if typ != 3 or version != 1 or ehsize != (64 if wide else 52) or not 1 <= shnum <= 8192 or shoff < ehsize or shentsize != struct.calcsize(endian + shfmt) or shoff + shnum * shentsize > len(data):
        raise ValueError('Unsupported ELF shared object section table')
    sections = [unpack(shfmt, shoff + i * shentsize) for i in range(shnum)]
    tables = [s for s in sections if s[1] == 11]
    if len(tables) != 1:
        raise ValueError('Expected one ELF dynamic symbol table')
    _, _, _, _, off, size, link, _, _, entsize = tables[0]
    if not 0 < link < shnum or sections[link][1] != 3 or entsize != symsize or size % entsize or size // entsize > MAX_SYMBOLS:
        raise ValueError('Invalid ELF dynamic symbol table')
    region(off, size)
    strings = region(sections[link][4], sections[link][5])
    names = set()
    for pos in range(off, off + size, entsize):
        row = unpack(symfmt, pos)
        name, info, other, index = row[:4] if wide else (row[0], row[3], row[4], row[5])
        if not (info >> 4 in (1, 2) and info & 15 == 2 and other & 3 in (0, 3) and 0 < index < shnum and sections[index][2] & 4):
            continue
        if name >= len(strings):
            raise ValueError('Invalid ELF symbol name offset')
        end = strings.find(b'\0', name, min(len(strings), name + 4097))
        if end < 0:
            raise ValueError('Invalid or excessive ELF symbol name')
        if strings[name:end].isascii():
            text = strings[name:end].decode('ascii')
            if SYMBOL.fullmatch(text):
                names.add(text)
    return machine, 64 if wide else 32, sorted(names)


def escape_jni(value):
    """JNI экранирует кодовые единицы UTF-16, а не Unicode code points."""
    raw = value.encode('utf-16-le', 'surrogatepass')
    parts = []
    for i in range(0, len(raw), 2):
        ch = chr(int.from_bytes(raw[i:i+2], 'little'))
        if ch.isascii() and ch.isalnum():
            if ch in '0123' and (not parts or parts[-1].endswith('_')):
                raise ValueError('Ambiguous JNI escaping')
            parts.append(ch)
        else:
            parts.append({'/': '_', '_': '_1', ';': '_2', '[': '_3'}.get(ch, f'_0{ord(ch):04x}'))
    return ''.join(parts)


def jni_names(owner, name, signature):
    if not all(isinstance(v, str) and 0 < len(v) <= 4096 for v in (owner, name, signature)) or not re.fullmatch(r'L[^.;\[()/]+(?:/[^.;\[()/]+)*;', owner) or not re.fullmatch(r'[^.;\[/<>]+', name) or not METHOD.fullmatch(signature):
        raise ValueError('Unsupported JNI declaration identity')
    short = 'Java_' + escape_jni(owner[1:-1]) + '_' + escape_jni(name)
    return short, short + '__' + escape_jni(signature[1:signature.index(')')])


def native_graph(graph, libraries=(), *, packaged=None, abi=None):
    """Сохраняем граф JVM; совпадение имён не доказывает загрузку или вызов."""
    if graph.get('schema_version') != 1 or graph.get('analysis') not in {'jvm_binary', 'android_binary'}:
        raise ValueError('Expected JVM or DEX bytecode graph')
    nodes = {n['id']: n for n in graph['nodes']}
    edges = list(graph['edges'])
    if len(nodes) != len(graph['nodes']) or len(nodes) > MAX_NODES or len(edges) > MAX_EDGES or nodes.get('project', {}).get('kind') != 'binary_artifact' or any(e['source'] not in nodes or e['target'] not in nodes for e in edges):
        raise ValueError('Invalid JVM graph')
    declarations = defaultdict(set)
    methods = {k for k, n in nodes.items() if n['kind'] == 'method' and type(n.get('access')) is int and n['access'] & 0x100}
    for e in edges:
        if e['kind'] == 'contains' and e['target'] in methods and nodes[e['source']]['kind'] == 'class':
            declarations[e['target']].add(e['source'])
    identities, short_owners, long_owners = {}, defaultdict(set), defaultdict(set)
    for key in sorted(methods):
        if len(declarations[key]) != 1:
            continue
        owner = nodes[next(iter(declarations[key]))].get('jvm_descriptor')
        n = nodes[key]
        try:
            names = jni_names(owner, n.get('name'), n.get('signature'))
        except ValueError:
            continue
        identities[key] = names
        short_owners[names[0]].add(key)
        long_owners[names[1]].add(key)
    paths = list(libraries or ())
    if packaged is not None and (paths or abi not in ABI):
        raise ValueError('Select one packaged ABI or local libraries')
    if packaged is None and (abi is not None or not 1 <= len(paths) <= MAX_LIBS):
        raise ValueError('Expected selected native libraries')
    exports = defaultdict(list)
    seen, total = set(), 0

    def add(n):
        if n['id'] in nodes or len(nodes) >= MAX_NODES:
            raise ValueError('Native graph node budget or collision')
        nodes[n['id']] = n

    def edge(a, b, kind, evidence, **extra):
        if len(edges) >= MAX_EDGES:
            raise ValueError('Native graph edge budget exceeded')
        edges.append(dict(source=a, target=b, kind=kind, evidence=evidence, analyzer='jni_exports', **extra))

    def local_inputs():
        for path in paths:
            path = Path(path).resolve(strict=True)
            if path in seen or path.suffix != '.so' or not path.is_file():
                raise ValueError('Expected distinct local ELF .so files')
            seen.add(path)
            with path.open('rb') as stream:
                data = stream.read(min(MAX_FILE, MAX_TOTAL - total) + 1)
            yield path.name, data, 'project'

    count = 0
    for i, (origin, data, parent) in enumerate(packaged if packaged is not None else local_inputs()):
        count += 1
        total += len(data)
        if count > MAX_LIBS or total > MAX_TOTAL or len(data) > MAX_FILE:
            raise ValueError('Native library budget exceeded')
        machine, bits, names = elf_exports(data)
        if abi is not None and ((machine, bits) != ABI[abi] or data[5] != 1):
            raise ValueError('ELF does not match selected Android ABI')
        if parent not in nodes:
            raise ValueError('Missing native archive entry')
        lib = f'native_library:{i}'
        extra = dict(path=origin, native_abi=abi) if abi is not None else {}
        add(dict(id=lib, kind='native_library', name=Path(origin).name, sha256=hashlib.sha256(data).hexdigest(), elf_machine=machine, elf_bits=bits, evidence='declared', **extra))
        edge(parent, lib, 'contains' if abi is not None else 'candidate_native_library', 'declared' if abi is not None else 'inferred')
        for name in names:
            key = lib + ':' + name
            add(dict(id=key, kind='native_export', name=name, elf_machine=machine, elf_bits=bits, evidence='declared'))
            edge(lib, key, 'contains', 'declared')
            exports[name].append(key)
    if not count:
        raise ValueError('No native libraries for selected ABI')
    matched = ambiguous = unmatched = 0
    for key in sorted(methods):
        short, long = identities.get(key, ('', ''))
        candidates = [(n, 'jni_short_name') for n in exports.get(short, ())] + [(n, 'jni_long_name') for n in exports.get(long, ())]
        if not candidates:
            unmatched += 1
        elif len(candidates) != 1 or (exports.get(short) and len(short_owners[short]) != 1) or (exports.get(long) and len(long_owners[long]) != 1):
            ambiguous += 1
        else:
            matched += 1
            target, status = candidates[0]
            edge(key, target, 'candidate_jni_binding', 'inferred', resolution=status)
    return dict(graph, analysis='jni_exports', complete=False, nodes=list(nodes.values()), edges=edges,
                native_method_count=len(methods), native_library_count=count, native_export_count=sum(map(len, exports.values())),
                jni_candidate_count=matched, jni_ambiguous_count=ambiguous, jni_unmatched_count=unmatched,
                limitations=[*graph.get('limitations', []), 'Only name-based JNI candidates from JVM native declarations and selected ELF dynamic exports',
                             'Library loading, runtime ABI compatibility, symbol versioning, RegisterNatives, native call graphs and runtime dispatch not verified',
                             'Multiple possible exports or overloaded short names remain ambiguous; unmatched does not imply a broken binding'])
