# SPDX-License-Identifier: GPL-3.0-only
"""Статический граф JVM: объявления и операнды инструкций вызова, без исполнения."""
from collections import defaultdict
import hashlib
from pathlib import Path
import struct
import tempfile

from archsonde.jvm.libraries import MAX_CLASS, stage_libraries
from archsonde.bytecode.source_positions import jvm_rows, position_lookup, position_fields

MAX_NODES = 50000
MAX_EDGES = 100000
MAX_SYMBOL_TEXT = 16 * 1024 * 1024


class Cursor:
    """Чтение big-endian полей с проверкой границ."""
    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, size):
        if size < 0 or self.pos + size > len(self.data):
            raise ValueError('Truncated JVM class')
        start = self.pos
        self.pos += size
        return self.data[start:self.pos]

    def u1(self):
        return self.take(1)[0]

    def u2(self):
        return int.from_bytes(self.take(2), 'big')

    def u4(self):
        return int.from_bytes(self.take(4), 'big')

    def finish(self):
        if self.pos != len(self.data):
            raise ValueError('Unexpected trailing JVM bytes')


def invocation_sites(code):
    """Обходим границы инструкций, включая wide и оба switch; не ищем байты наугад."""
    lengths = {0x10:2, 0x11:3, 0x12:2, 0x13:3, 0x14:3, 0x84:3, 0xa9:2,
               0xb9:5, 0xba:5, 0xbb:3, 0xbc:2, 0xbd:3, 0xc0:3, 0xc1:3,
               0xc5:4, 0xc6:3, 0xc7:3, 0xc8:5, 0xc9:5}
    lengths.update(dict.fromkeys(range(0x15,0x1a),2))
    lengths.update(dict.fromkeys(range(0x36,0x3b),2))
    lengths.update(dict.fromkeys(range(0x99,0xa9),3))
    lengths.update(dict.fromkeys(range(0xb2,0xb9),3))
    pos = 0
    while pos < len(code):
        op = code[pos]
        if op >= 0xca:
            raise ValueError('Unsupported JVM opcode')
        if op in (0xaa, 0xab):
            start = (pos+4) & ~3
            header = 12 if op == 0xaa else 8
            if start + header > len(code):
                raise ValueError('Truncated JVM switch')
            if op == 0xaa:
                low, high = struct.unpack_from('>ii',code,start+4)
                count, stride = high-low+1, 4
                if count <= 0:
                    raise ValueError('Invalid tableswitch range')
            else:
                count = struct.unpack_from('>i',code,start+4)[0]
                stride = 8
                if count < 0:
                    raise ValueError('Invalid lookupswitch count')
            size = start-pos+header+count*stride
        elif op == 0xc4:
            if pos+1 >= len(code) or code[pos+1] not in (*range(0x15,0x1a), *range(0x36,0x3b), 0x84, 0xa9):
                raise ValueError('Invalid wide instruction')
            size = 6 if code[pos+1] == 0x84 else 4
        else:
            size = lengths.get(op, 1)
        if pos+size > len(code):
            raise ValueError('Truncated JVM instruction')
        if 0xb6 <= op <= 0xba:
            if (op == 0xb9 and (not code[pos+3] or code[pos+4])) or (op == 0xba and code[pos+3:pos+5] != b'\0\0'):
                raise ValueError('Invalid invoke operands')
            yield pos, op, int.from_bytes(code[pos+1:pos+3], 'big')
        pos += size


def parse_class(data):
    """Разбираем структуру class-файла; это не верификатор JVM и не декомпилятор."""
    c = Cursor(data)
    if c.u4() != 0xcafebabe:
        raise ValueError('Invalid JVM magic')
    minor, major = c.u2(), c.u2()
    if major < 45 or (major >= 56 and minor not in (0,65535)):
        raise ValueError('Unsupported JVM class version')
    count = c.u2()
    if not count:
        raise ValueError('Invalid constant pool')
    pool = [None]*count
    i = 1
    while i < count:
        tag = c.u1()
        if tag == 1:
            entry = (tag,c.take(c.u2()))
        elif tag in (3,4,5,6):
            entry = (tag,c.take(8 if tag in (5,6) else 4))
        elif tag in (7,8,16,19,20):
            entry = (tag,c.u2())
        elif tag in (9,10,11,12,17,18):
            entry = (tag,c.u2(),c.u2())
        elif tag == 15:
            entry = (tag,c.u1(),c.u2())
        else:
            raise ValueError('Unknown constant pool tag')
        pool[i] = entry
        i += 2 if tag in (5,6) else 1
        if i > count:
            raise ValueError('Invalid two-slot constant')

    def get(index, *tags):
        if not 0 < index < count or pool[index] is None or pool[index][0] not in tags:
            raise ValueError('Invalid constant pool reference')
        return pool[index]

    def utf(index):
        raw = get(index,1)[1]
        # MUTF-8 хранит дополнительные символы как пару суррогатов.
        value = raw.replace(b'\xc0\x80',b'\0').decode('utf-8','surrogatepass').encode('utf-16-le','surrogatepass').decode('utf-16-le')
        if not value or any(ord(ch)<32 for ch in value) or len(value)>4096:
            raise ValueError('Unsupported JVM symbol text')
        return value

    def clazz(index):
        name = utf(get(index,7)[1])
        return name if name.startswith('[') else 'L'+name+';'

    # Проверяем ссылки в пуле, не раскрывая строковые литералы в графе.
    for entry in pool[1:]:
        if entry is None:
            continue
        tag = entry[0]
        if tag in (7,8,16,19,20): get(entry[1],1)
        elif tag in (9,10,11): get(entry[1],7); get(entry[2],12)
        elif tag == 12: get(entry[1],1); get(entry[2],1)
        elif tag in (17,18): get(entry[2],12)
        elif tag == 15:
            kind=entry[1]
            allowed={1:(9,),2:(9,),3:(9,),4:(9,),5:(10,),6:(10,11) if major>=52 else (10,),7:(10,11) if major>=52 else (10,),8:(10,),9:(11,)}
            if kind not in allowed: raise ValueError('Invalid method handle')
            get(entry[2],*allowed[kind])
    access = c.u2()
    owner = clazz(c.u2())
    parent = c.u2()
    parents = [('inherits',clazz(parent))] if parent else []
    interfaces = c.u2()
    if interfaces > 4096: raise ValueError('Class interface budget exceeded')
    parents.extend(('implements',clazz(c.u2())) for _ in range(interfaces))
    calls_budget = 5000
    text_budget = 2*1024*1024 - sum(len(d) for _,d in parents)
    if text_budget<0: raise ValueError('Class symbol budget exceeded')

    source_file = None
    source_file_seen = False
    debug_errors = 0

    def attrs(cursor, code_allowed=False, class_level=False):
        nonlocal calls_budget, text_budget, source_file, source_file_seen, debug_errors
        calls=[]; has_code=False
        for _ in range(cursor.u2()):
            name=utf(cursor.u2()); raw=cursor.take(cursor.u4())
            if class_level and name == 'SourceFile':
                try:
                    if len(raw) != 2 or source_file_seen:
                        raise ValueError('Invalid SourceFile')
                    source_file = utf(int.from_bytes(raw, 'big'))
                except (ValueError, UnicodeError):
                    debug_errors += 1
                    source_file = None
                source_file_seen = True
                continue
            if name!='Code' or not code_allowed:
                continue
            if has_code: raise ValueError('Duplicate Code attribute')
            has_code=True
            sub=Cursor(raw); sub.u2(); sub.u2(); size=sub.u4()
            if not 0<size<=65535: raise ValueError('Invalid JVM code length')
            code=sub.take(size)
            for offset,op,index in invocation_sites(code):
                calls_budget-=1
                if calls_budget<0: raise ValueError('Class call budget exceeded')
                if op==0xba:
                    _, _, nt=get(index,18); _,name_id,sig_id=get(nt,12)
                    target=None
                else:
                    _, cls,nt=get(index,*((11,) if op==0xb9 else (10,) if op==0xb6 else (10,11)))
                    _,name_id,sig_id=get(nt,12); target=clazz(cls)
                name,sig=utf(name_id),utf(sig_id)
                text_budget-=len(name)+len(sig)+len(target or '')
                if text_budget<0: raise ValueError('Class symbol budget exceeded')
                calls.append((offset,op,target,name,sig))
            sub.take(sub.u2()*8)
            rows = []
            valid = True
            for _ in range(sub.u2()):
                attribute = utf(sub.u2()); value = sub.take(sub.u4())
                if attribute == 'LineNumberTable' and valid:
                    try:
                        rows.extend(jvm_rows(value, size))
                        if len(rows) > 65535:
                            raise ValueError('Line table budget exceeded')
                    except ValueError:
                        debug_errors += 1
                        rows = []
                        valid = False
            sub.finish()
            lookup = position_lookup(rows)
            calls = [(*call, lookup(call[0])) for call in calls]
        return calls

    members=[]
    for kind in ('field','method'):
        seen=set()
        for _ in range(c.u2()):
            flags=c.u2(); name,sig=utf(c.u2()),utf(c.u2())
            text_budget-=len(name)+len(sig)
            if text_budget<0 or (name,sig) in seen: raise ValueError('Duplicate or excessive JVM members')
            seen.add((name,sig))
            members.append((kind,flags,name,sig,attrs(c,kind=='method')))
    attrs(c, class_level=True); c.finish()
    return dict(owner=owner, major=major, minor=minor, access=access, parents=parents, members=members, source_file=source_file, debug_errors=debug_errors)


def jvm_binary_graph(path):
    """Формируем отдельный снимок .class/JAR/AAR; хеш фиксирует выбранный артефакт."""
    path=Path(path)
    suffix=path.suffix.lower()
    if suffix not in {'.class','.jar','.aar'}: raise ValueError('Expected CLASS, JAR or AAR')
    nodes=[]; edges=[]; pending=[]; diagnostics=[]; by_class=defaultdict(list); by_method=defaultdict(list)
    ids=set(); text_budget=MAX_SYMBOL_TEXT
    def node(key,kind,name,origin,**extra):
        nonlocal text_budget
        if key not in ids:
            text_budget-=len(key)+len(name)+len(origin)+sum(len(v) for v in extra.values() if isinstance(v,str))
            if len(nodes)>=MAX_NODES or text_budget<0: raise ValueError('JVM graph node budget exceeded')
            ids.add(key); nodes.append(dict(id=key,kind=kind,name=name,path=origin,evidence='declared',analyzer='jvm_binary',**extra))
        return key
    def edge(a,b,kind,origin,**extra):
        if len(edges)>=MAX_EDGES: raise ValueError('JVM graph edge budget exceeded')
        edges.append(dict(source=a,target=b,kind=kind,path=origin,analyzer='jvm_binary',**extra))
    def relation(value):
        nonlocal text_budget
        text_budget-=sum(len(v) for v in value if isinstance(v,str))
        if len(pending)>=MAX_EDGES or text_budget<0: raise ValueError('JVM relation budget exceeded')
        pending.append(value)
    def consume(data,origin,container):
        try:
            info=parse_class(data)
        except (ValueError, UnicodeError) as exc:
            diagnostics.append(dict(kind='class_skipped',path=origin,reason=str(exc)))
            return
        desc=info['owner']; cid=node('class:'+origin+'#'+desc,'class',desc,origin,descriptor=desc,jvm_descriptor=desc,class_major=info['major'],class_minor=info['minor'],access=info['access'])
        by_class[desc].append(cid); edge(container,cid,'contains',origin,evidence='declared')
        if info['debug_errors']:
            diagnostics.append(dict(kind='debug_metadata_skipped', path=origin, count=info['debug_errors']))
        for kind,target in info['parents']:
            relation((cid,origin,kind,target,None,None,None,None,None,None))
        for kind,flags,name,sig,calls in info['members']:
            mid=node(cid+'->'+kind+':'+name+sig,kind,name,origin,signature=sig,access=flags)
            edge(cid,mid,'contains',origin,evidence='declared')
            if kind=='method': by_method[(desc,name,sig)].append(mid)
            for offset,op,target,mname,msig,position in calls:
                line, file = position or (None, None)
                relation((mid,origin,'call',target,mname,msig,offset,op,line,info['source_file']))
    node('project','binary_artifact',path.name,'.',format=suffix[1:])
    with tempfile.TemporaryDirectory(prefix='archsonde-jvm-') as tmp:
        if suffix=='.class':
            with path.open('rb') as stream: data=stream.read(MAX_CLASS+1)
            if len(data)>MAX_CLASS: raise ValueError('Class size budget exceeded')
            digest=hashlib.sha256(data).hexdigest(); consume(data,path.name,'project')
        else:
            dirs,records=stage_libraries([path],Path(tmp)/'classes'); digest=records[0]['sha256']
            for directory in dirs:
                container=node('jar:'+directory.name,'jvm_archive_member','JAR '+directory.name,directory.name)
                edge('project',container,'contains',directory.name,evidence='declared')
                for p in sorted(directory.rglob('*.class')):
                    consume(p.read_bytes(),directory.name+'/'+p.relative_to(directory).as_posix(),container)
    if not by_class: raise ValueError('No supported JVM class declarations')
    for a,origin,kind,target,name,sig,offset,op,line,file in pending:
        if kind!='call':
            matches=by_class.get(target,[])
            b=matches[0] if len(matches)==1 else node('type:'+target,'type_reference',target,'.',descriptor=target)
            edge(a,b,kind,origin,evidence='declared',resolution='symbolic_type')
            continue
        location = position_fields((line, file) if line is not None else None, 'jvm_line_table')
        if target is None:
            b=node('dynamic:'+a+':'+str(offset),'method_reference',name+sig,origin)
            edge(a,b,'unresolved_call',origin,evidence='unresolved',offset=offset,opcode=op,resolution='invokedynamic',offset_unit='jvm_byte',**location)
            continue
        matches=by_method.get((target,name,sig),[])
        if len(by_class.get(target,[]))==1 and len(matches)==1:
            edge(a,matches[0],'calls',origin,evidence='declared',offset=offset,opcode=op,resolution='bytecode_symbolic',offset_unit='jvm_byte',**location)
        else:
            identity=target+'->'+name+sig
            b=node('external:'+identity,'method_reference',identity,'.')
            edge(a,b,'candidate_call',origin,evidence='inferred',offset=offset,opcode=op,resolution='inferred_external',offset_unit='jvm_byte',**location)
    return dict(schema_version=1,analysis='jvm_binary',complete=False,artifact_sha256=digest,nodes=nodes,edges=edges,diagnostics=diagnostics,
                limitations=['Static JVM declarations and symbolic invoke operands; no runtime dispatch or reachability', 'No verifier, decompilation, bootstrap target resolution, SMAP or Android resource analysis; line tables are unverified source metadata', 'Archive members numbered in staging order; unsupported classes may be skipped'])
