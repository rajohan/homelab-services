"""Offline regression tests; no MediaFlow imports, network calls, or server writes."""
import ast
import copy
import hashlib
import ipaddress
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock
import patch_module

BASE=Path(__file__).parent
ORIGINAL=(BASE/'upstream-proxy.py').read_text(encoding='utf-8')
PATCHED=(BASE/'proxy.py').read_text(encoding='utf-8')
PATCHED_SHA256='84e0765a50d640479b74d70890bff0cf0416343127033d072a78f654dee8af5b'

class HTTPError(Exception):
    def __init__(self,status_code,detail):self.status_code=status_code;self.detail=detail

def resolver_namespace():
    tree=ast.parse(PATCHED)
    nodes=[]
    for node in tree.body:
        if isinstance(node,ast.AsyncFunctionDef) and node.name in ('_resolve_public_ip','get_public_ip_endpoint'):
            node=copy.deepcopy(node);node.decorator_list=[];nodes.append(node)
    subset=ast.Module(body=nodes,type_ignores=[])
    namespace={'settings':SimpleNamespace(public_ip=None),'get_public_ip':AsyncMock(return_value={'ip':'1.1.1.1'}),'ipaddress':ipaddress,'HTTPException':HTTPError}
    exec(compile(subset,'<isolated-patched-resolver-test>','exec'),namespace)
    return namespace

class SourceTests(unittest.TestCase):
    def test_verified_base_and_deterministic_exact_output(self):
        self.assertEqual(hashlib.sha256(ORIGINAL.encode()).hexdigest(),patch_module.ORIGINAL_SHA256)
        self.assertEqual(patch_module.transform(ORIGINAL),PATCHED)
        self.assertEqual(hashlib.sha256(PATCHED.encode()).hexdigest(),PATCHED_SHA256)

    def test_changed_base_fails_closed(self):
        with self.assertRaisesRegex(ValueError,'SHA-256 changed'):
            patch_module.transform(ORIGINAL+'\n')

    def test_unique_ip_endpoint_and_no_old_cache_globals(self):
        tree=ast.parse(PATCHED)
        self.assertEqual([n.name for n in tree.body if patch_module.is_ip_route(n)],['get_public_ip_endpoint'])
        self.assertFalse(any(isinstance(n,ast.Name) and n.id in ('_cached_public_ip','_public_ip_lock','_IP_DETECT_URLS') for n in ast.walk(tree)))

    def test_auth_and_all_other_top_level_code_preserved(self):
        # transform performs an AST equality check of every unaffected node;
        # this also tests route decorators, auth dependencies and query parsing.
        patch_module.transform(ORIGINAL)
        function=next(n for n in ast.parse(PATCHED).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_resolve_public_ip')
        source=ast.get_source_segment(PATCHED,function)
        self.assertNotIn('ClientSession',source)
        self.assertNotIn('settings.transport_config =',source)
        self.assertIn('await get_public_ip()',source)

class ResolverTests(unittest.IsolatedAsyncioTestCase):
    async def test_configured_public_ip_is_preserved_without_lookup(self):
        ns=resolver_namespace();ns['settings'].public_ip='9.9.9.9'
        self.assertEqual(await ns['_resolve_public_ip'](),'9.9.9.9')
        ns['get_public_ip'].assert_not_called()

    async def test_configured_proxy_helper_produces_same_response_schema(self):
        ns=resolver_namespace()
        self.assertEqual(await ns['get_public_ip_endpoint'](),{'ip':'1.1.1.1'})
        ns['get_public_ip'].assert_awaited_once_with()

    async def test_vpn_ip_change_is_not_cached_indefinitely(self):
        ns=resolver_namespace();ns['get_public_ip'].side_effect=[{'ip':'1.1.1.1'},{'ip':'9.9.9.9'}]
        self.assertEqual(await ns['_resolve_public_ip'](),'1.1.1.1')
        self.assertEqual(await ns['_resolve_public_ip'](),'9.9.9.9')
        self.assertEqual(ns['get_public_ip'].await_count,2)

    async def test_proxy_failure_has_no_direct_network_fallback(self):
        ns=resolver_namespace();ns['get_public_ip'].side_effect=TimeoutError('unit-test failure')
        self.assertIsNone(await ns['_resolve_public_ip']())
        with self.assertRaises(HTTPError) as error:await ns['get_public_ip_endpoint']()
        self.assertEqual(error.exception.status_code,503)

    async def test_empty_or_invalid_results_fail_closed(self):
        for value in ({},{'ip':''},{'ip':'not-an-address'}):
            ns=resolver_namespace();ns['get_public_ip'].return_value=value
            self.assertIsNone(await ns['_resolve_public_ip']())

    async def test_ipv6_public_ip_supported(self):
        ns=resolver_namespace();ns['get_public_ip'].return_value={'ip':'2606:4700:4700::1111'}
        self.assertEqual(await ns['_resolve_public_ip'](),'2606:4700:4700::1111')

if __name__=='__main__':unittest.main()
