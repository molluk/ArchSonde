# SPDX-License-Identifier: GPL-3.0-only
"""Bounded lexical constant candidates, not compiler name resolution."""
from collections import defaultdict
from pathlib import PurePosixPath


def scope(path):
    parts = PurePosixPath(path).parts
    for i in range(len(parts)-3):
        if parts[i] == 'src' and parts[i+2] in {'java', 'kotlin'}:
            return parts[:i+2]
    return None


def dotted(ts, i):
    names = []
    while i < len(ts) and ts[i].kind == 'identifier':
        names.append(ts[i].value)
        i += 1
        if i+1 >= len(ts) or ts[i].value != '.' or ts[i+1].kind != 'identifier':
            break
        i += 1
    return tuple(names), i


def header(ts):
    package, imports = (), defaultdict(set)
    for i, t in enumerate(ts):
        if t.kind != 'identifier' or t.value not in {'package','import'}:
            continue
        j = i+1
        if j < len(ts) and ts[j].value == 'static':
            j += 1
        names, j = dotted(ts,j)
        if not names:
            continue
        alias = names[-1]
        if j+1 < len(ts) and ts[j].value == 'as' and ts[j+1].kind == 'identifier':
            alias = ts[j+1].value
            j += 2
        if j < len(ts) and ts[j].kind != 'newline' and ts[j].value != ';':
            continue
        if t.value == 'package':
            package = names
        else:
            imports[alias].add(names)
    return package, imports


def declarations(ts, path):
    """Only top-level Kotlin const val / direct object const / public Java static final String."""
    package, _ = header(ts)
    if not package or scope(path) is None:
        return [], []
    owners, constants = [], []
    depth, owner = 0, None
    kotlin = path.endswith('.kt')
    # Newlines are meaningful for Kotlin declaration boundaries.
    for i,t in enumerate(ts):
        if t.kind == 'symbol' and t.value == '{':
            depth += 1
        elif t.kind == 'symbol' and t.value == '}':
            depth -= 1
            if depth <= 0:
                owner = None
        elif depth == 0 and t.kind == 'identifier' and t.value in {'class','object','interface','enum','record'}:
            if i+1 < len(ts) and ts[i+1].kind == 'identifier':
                name = package + (ts[i+1].value,)
                owners.append(name)
                if i+2 < len(ts) and ts[i+2].value == '{':
                    owner = name if (kotlin and t.value == 'object') or (not kotlin and t.value == 'class') else None
        elif t.kind == 'identifier' and ((kotlin and t.value == 'const' and (depth == 0 or depth == 1 and owner)) or (not kotlin and depth == 1 and owner and t.value == 'public')):
            j = i+1
            if kotlin and i and ts[i-1].kind == 'identifier' and ts[i-1].value in {'private','internal','protected'}:
                continue
            if kotlin:
                if j >= len(ts) or ts[j].value != 'val':
                    continue
                j += 1
            else:
                if [v.value for v in ts[j:j+3]] != ['static','final','String']:
                    continue
                j += 3
            if j >= len(ts) or ts[j].kind != 'identifier':
                continue
            name = (owner if depth else package) + (ts[j].value,)
            j += 1
            if kotlin and [v.value for v in ts[j:j+2]] == [':','String']:
                j += 2
            value = None
            if [v.value for v in ts[j:j+1]] == ['='] and j+1 < len(ts) and ts[j+1].kind == 'string':
                k = j+2
                if k < len(ts) and ts[k].value == ';':
                    value = ts[j+1].value
                elif kotlin and (k == len(ts) or ts[k].kind == 'newline' or ts[k].value == '}'):
                    while k < len(ts) and ts[k].kind == 'newline':
                        k += 1
                    if k == len(ts) or ts[k].value not in {'+','.','?','[','('}:
                        value = ts[j+1].value
            constants.append((name, value, t.line, owner if depth else None))
    return owners, constants


class ConstantIndex:
    def __init__(self):
        self.values, self.owners = defaultdict(list), defaultdict(list)

    def add(self, path, ts):
        owners, constants = declarations(ts,path)
        for owner in owners:
            self.owners[(scope(path),owner)].append(path)
        for name,value,line,owner in constants:
            self.values[(scope(path),name)].append((value,path,line,owner))

    def resolver(self, path, ts):
        _, imports = header(ts)
        root = scope(path)
        def resolve(names):
            if root is None:
                return None
            candidates = {names} if len(names) >= 2 else set()
            candidates.update(prefix+names[1:] for prefix in imports.get(names[0],()))
            # No guessed short names, wildcard imports or other source sets.
            matches = []
            for candidate in candidates:
                matches.extend(self.values.get((root,candidate),()))
            if len(matches) != 1:
                return None
            value,source,line,owner = matches[0]
            if value is None or (owner and len(self.owners[(root,owner)]) != 1):
                return None
            return value, dict(android_constant_reference='.'.join(names),android_constant_path=source,android_constant_line=line)
        return resolve


def argument(ts,i,resolver=None):
    if i >= len(ts):
        return None
    if ts[i].kind == 'string':
        return ts[i].value,i+1,{}
    if resolver and ts[i].kind == 'identifier':
        names,end = dotted(ts,i)
        resolved = resolver(names)
        if resolved is not None:
            value,meta = resolved
            return value,end,meta
    return None
