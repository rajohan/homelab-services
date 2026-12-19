#!/usr/bin/env python3
"""Guarded, mechanical source transform for one verified MediaFlow base image."""
import argparse
import ast
import hashlib
from pathlib import Path

BASE_IMAGE = 'mhdzumair/mediaflow-proxy@sha256:48baa7a425f5cb85733677505f417b2330784c12359de0f5c991b433bc280b87'
MODULE_PATH = '/mediaflow_proxy/mediaflow_proxy/routes/proxy.py'
ORIGINAL_SHA256 = 'e1365958745cc7686ae9ec31cf89be9696f6477b1feea945c13cd7d33963add9'
REPLACEMENT = '''async def _resolve_public_ip() -> str | None:
    """Resolve current egress using configured transport, without stale VPN-IP caching."""
    # Preserve an explicit operator override. Otherwise use the same proxy-aware
    # HTTP helper as MediaFlow requests, including ALL_PROXY / TRANSPORT_ROUTES.
    if settings.public_ip:
        return settings.public_ip
    try:
        result = await get_public_ip()
        address = result.get("ip")
        return str(ipaddress.ip_address(address)) if address else None
    except Exception:
        # Existing callers retain their existing None/503 handling. Never fall
        # back to a direct session if the configured proxy or lookup fails.
        return None
'''


def is_ip_route(node):
    return isinstance(node, ast.AsyncFunctionDef) and any(
        isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
        and d.func.attr == 'get' and isinstance(d.func.value, ast.Name)
        and d.func.value.id == 'proxy_router' and d.args
        and isinstance(d.args[0], ast.Constant) and d.args[0].value == '/ip'
        for d in node.decorator_list)


def transform(source, expected_sha256=ORIGINAL_SHA256):
    if hashlib.sha256(source.encode()).hexdigest() != expected_sha256:
        raise ValueError('Base module SHA-256 changed; review upstream instead of applying blindly')
    tree = ast.parse(source)
    functions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    routes = [n for n in tree.body if is_ip_route(n)]
    if [n.name for n in routes] != ['get_public_ip_endpoint', 'get_mediaflow_proxy_public_ip']:
        raise ValueError('Expected exactly the verified two public-IP routes in original order')
    resolver = functions['_resolve_public_ip']
    original_resolver = ast.get_source_segment(source, resolver)
    if 'aiohttp.ClientSession()' not in original_resolver or '_cached_public_ip' not in original_resolver:
        raise ValueError('Original public-IP resolver changed')
    lines = source.splitlines(keepends=True)
    edits = [(resolver.lineno - 1, resolver.end_lineno, REPLACEMENT)]
    duplicate = routes[1]
    edits.append((min(n.lineno for n in duplicate.decorator_list) - 1, duplicate.end_lineno, ''))
    globals_to_remove = {'_IP_DETECT_URLS', '_cached_public_ip', '_public_ip_lock'}
    found = set()
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        names = {target.id for target in targets if isinstance(target, ast.Name)}
        if names & globals_to_remove:
            if len(names) != 1: raise ValueError('Unexpected multi-target cache assignment')
            found |= names
            edits.append((node.lineno - 1, node.end_lineno, ''))
    if found != globals_to_remove: raise ValueError('Expected all three obsolete cache globals')
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement] if replacement else []
    candidate = ''.join(lines)
    updated = ast.parse(candidate)
    if [n.name for n in updated.body if is_ip_route(n)] != ['get_public_ip_endpoint']:
        raise ValueError('Patched public-IP route is not unique')
    if any(isinstance(n, ast.Name) and n.id in globals_to_remove for n in ast.walk(updated)):
        raise ValueError('Removed cache globals still referenced')
    # All other top-level nodes, including auth/query handling, are unchanged.
    def unaffected(nodes):
        result=[]
        for node in nodes:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in ('_resolve_public_ip','get_mediaflow_proxy_public_ip'):continue
            targets = node.targets if isinstance(node,ast.Assign) else [node.target] if isinstance(node,ast.AnnAssign) else []
            if any(isinstance(n,ast.Name) and n.id in globals_to_remove for n in targets):continue
            result.append(ast.dump(node,include_attributes=False))
        return result
    if unaffected(tree.body) != unaffected(updated.body): raise ValueError('Unrelated module code changed')
    compile(candidate, MODULE_PATH, 'exec')
    return candidate


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    if args.source.resolve()==args.destination.resolve() or args.destination.exists():
        raise SystemExit('Use a new output path; never patch a running/source module in place')
    result=transform(args.source.read_text(encoding='utf-8'))
    args.destination.write_text(result,encoding='utf-8',newline='\n')
    print('Patched module SHA-256: '+hashlib.sha256(result.encode()).hexdigest())


if __name__=='__main__':main()
