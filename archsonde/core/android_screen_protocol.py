# SPDX-License-Identifier: GPL-3.0-only
"""Validate attributed screen-call records from compiler helpers."""
import re

ACTIVITIES={'Landroid/app/Activity;','Landroidx/appcompat/app/AppCompatActivity;',
            'Landroidx/activity/ComponentActivity;'}
TX={'Landroid/app/FragmentTransaction;':'Landroid/app/Fragment;',
    'Landroidx/fragment/app/FragmentTransaction;':'Landroidx/fragment/app/Fragment;'}
R_OWNER=re.compile(r'L(?:[A-Za-z_$][A-Za-z0-9_$]*/)+R;\Z')
RESOURCE=re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,127}\Z')
CLASS=re.compile(r'L(?:[A-Za-z_$][A-Za-z0-9_$]*/)*[A-Za-z_$][A-Za-z0-9_$]*;\Z')


def screen_fields(owner,op,sig,kind,r_owner,resource,fragment,fragment_evidence,*,fir=False):
    """Resource field owner is a compiler symbol; AGP resource provenance is separate."""
    expected=None;transaction=False
    if owner in ACTIVITIES and op=='setContentView' and sig=='(I)V':
        expected='layout'
    elif owner=='Landroid/view/LayoutInflater;' and op=='inflate' and sig in {
            '(ILandroid/view/ViewGroup;)Landroid/view/View;',
            '(ILandroid/view/ViewGroup;Z)Landroid/view/View;'}:
        expected='layout'
    elif owner in TX:
        fd=TX[owner];transaction=True
        if op in {'add','replace'} and sig in {'(I'+fd+')'+owner,'(I'+fd+'Ljava/lang/String;)'+owner}:
            expected='id'
        elif (op=='add' and sig=='('+fd+'Ljava/lang/String;)'+owner
                or op in {'remove','show','hide','attach','detach'} and sig=='('+fd+')'+owner):
            expected=''
    if expected is None or kind!=expected:
        raise ValueError('Invalid screen API identity')
    if bool(r_owner)!=bool(resource) or (r_owner and (not kind or not R_OWNER.fullmatch(r_owner) or not RESOURCE.fullmatch(resource))):
        raise ValueError('Invalid screen resource symbol')
    if bool(fragment)!=bool(fragment_evidence) or (fragment and (not transaction or not CLASS.fullmatch(fragment)
            or fragment_evidence not in {'direct_new','static_type'})):
        raise ValueError('Invalid screen fragment type')
    result=dict(android_screen_api=op,android_screen_api_owner=owner,android_screen_api_signature=sig,
                android_screen_symbol_evidence='fir_android_api_shape' if fir else 'javac_exact_screen_call')
    if kind:
        result['android_screen_resource_kind']=kind
    if resource:
        result.update(android_screen_resource_owner=r_owner,android_screen_resource_name=resource)
    if fragment:
        result.update(android_screen_fragment_descriptor=fragment,android_screen_fragment_evidence=fragment_evidence)
    return ('android_fragment_operation' if transaction else 'android_semantic_layout_use'),result
