# SPDX-License-Identifier: GPL-3.0-only
"""Индексация JVM-имён Kotlin для сопоставления со стеком, без подмены идентичности."""


def kotlin_stack_keys(node, owner_names):
    """Отделяем подтверждённую адаптером форму JVM от кандидатов исходного кода.

    owner_names — полные имена непосредственно содержащих классов; имя файла
    или простой суффикс Kt сами по себе не являются доказательством владельца.
    """
    owners = set(owner_names)
    descriptor = node.get('jvm_descriptor')
    name = node.get('jvm_name')
    exact = set()
    uncertain = set()
    if (node.get('jvm_identity_evidence') == 'k1_conservative'
            and isinstance(descriptor, str) and descriptor.startswith('L') and descriptor.endswith(';')
            and isinstance(name, str) and name and node.get('jvm_signature')):
        owner = descriptor[1:-1].replace('/', '.')
        if owner in owners:
            exact.add((owner, name))
    if not exact:
        source_name = node.get('name')
        if isinstance(source_name, str) and source_name:
            uncertain.update((owner, source_name) for owner in owners)
            facade = node.get('log_owner_candidate')
            if not owners and isinstance(facade, str) and facade:
                uncertain.add((facade, source_name))
    return exact, uncertain
