# SPDX-License-Identifier: GPL-3.0-only
"""Decode the compiler-attributed Binder protocol without claiming exact JVM identity."""


def apply_binder_record(values, nodes, allowed, edge):
    kind=values[0]
    if kind=='binder_handler':
        _,source,path,line=values
        node=nodes.get(source,{})
        if (path not in allowed or node.get('kind')!='method' or node.get('name')!='onBind'
                or node.get('path')!=path or node.get('line')!=int(line)
                or node.get('kotlin_symbol_evidence')!='fir_qualified_name'
                or node.get('jvm_identity_evidence') or node.get('android_binder_handler_evidence')):
            raise ValueError('Invalid FIR Binder handler node')
        node['android_binder_handler_evidence']='fir_direct_service_override'
    elif kind=='binder_return':
        _,source,target,path,line,offset,value=values
        node=nodes.get(source,{})
        cls=nodes.get(target,{})
        if (path not in allowed or node.get('path')!=path
                or node.get('android_binder_handler_evidence')!='fir_direct_service_override'
                or 'android_binder_return_evidence' in node or int(line)<node['line']
                or (value!='null_literal' and (cls.get('kind')!='class'
                    or cls.get('kotlin_class_shape')!='reference' or not cls.get('kotlin_class_id')
                    or cls.get('analyzer')!=node.get('analyzer') or cls.get('jvm_identity_evidence')))):
            raise ValueError('Invalid FIR Binder return node')
        node.update(android_binder_return_evidence=value,android_binder_return_line=int(line))
        if target:
            edge(source,target,'android_binder_return_type',path,'inferred',line=int(line),offset=int(offset),
                 offset_unit='utf16_source',android_binder_return_evidence=value)
    else:
        raise ValueError('Unexpected Binder record')
