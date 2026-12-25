'''
Prepares the Windows certificate store so that jarsigner can sign with a key kept in Google Cloud KMS.

The certificate in WIN_CERTIFICATE_FILE is added to the current user's "My" store and linked to
the key in WIN_KMS_KEY_CONTAINER (handled by the "Google Cloud KMS Provider"). Java can then use it
through the "Windows-MY" keystore with the alias "pydev-kms-signing" (see the sign-release
profile in the root pom.xml).

Required environment variables:
    WIN_KMS_KEY_CONTAINER: full cryptoKeyVersions resource name.
    WIN_CERTIFICATE_FILE: public certificate (DER or PEM). The signing certificate must be the first
        one, optionally followed by the certificates in its chain.

Optional:
    WIN_KMS_CSP: defaults to "Google Cloud KMS Provider".
'''
import base64
import ctypes
import os
import re
import sys
from ctypes import wintypes

ALIAS = 'pydev-kms-signing'
DEFAULT_CSP = 'Google Cloud KMS Provider'

_SIGNING_STORE = 'My'
_CHAIN_STORE = 'CA'

_ENCODING = 0x00000001 | 0x00010000  # X509_ASN_ENCODING | PKCS_7_ASN_ENCODING
_CERT_STORE_PROV_SYSTEM_W = 10
_CERT_SYSTEM_STORE_CURRENT_USER = 0x00010000
_CERT_STORE_ADD_USE_EXISTING = 2
_CERT_STORE_ADD_REPLACE_EXISTING = 3
_CERT_KEY_PROV_INFO_PROP_ID = 2
_CERT_FRIENDLY_NAME_PROP_ID = 11
_AT_SIGNATURE = 2


class _CryptKeyProvInfo(ctypes.Structure):
    _fields_ = [
        ('pwszContainerName', wintypes.LPWSTR),
        ('pwszProvName', wintypes.LPWSTR),
        ('dwProvType', wintypes.DWORD),
        ('dwFlags', wintypes.DWORD),
        ('cProvParam', wintypes.DWORD),
        ('rgProvParam', ctypes.c_void_p),
        ('dwKeySpec', wintypes.DWORD),
    ]


class _CryptDataBlob(ctypes.Structure):
    _fields_ = [
        ('cbData', wintypes.DWORD),
        ('pbData', ctypes.c_void_p),
    ]


def _load_crypt32():
    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)

    def declare(name, restype, *argtypes):
        func = getattr(crypt32, name)
        func.restype = restype
        func.argtypes = argtypes

    handle = ctypes.c_void_p  # HCERTSTORE and PCCERT_CONTEXT
    declare('CertOpenStore', handle, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        wintypes.LPCWSTR)
    declare('CertCloseStore', wintypes.BOOL, handle, wintypes.DWORD)
    declare('CertCreateCertificateContext', handle, wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD)
    declare('CertFreeCertificateContext', wintypes.BOOL, handle)
    declare('CertDuplicateCertificateContext', handle, handle)
    declare('CertEnumCertificatesInStore', handle, handle, handle)
    declare('CertDeleteCertificateFromStore', wintypes.BOOL, handle)
    declare('CertAddCertificateContextToStore', wintypes.BOOL, handle, handle, wintypes.DWORD, ctypes.c_void_p)
    declare('CertSetCertificateContextProperty', wintypes.BOOL, handle, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p)
    declare('CertGetCertificateContextProperty', wintypes.BOOL, handle, wintypes.DWORD, ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD))
    return crypt32


def _fail(msg):
    sys.stderr.write(f'setup_kms_cert: {msg}\n')
    sys.exit(1)


def _check(result, function_name):
    if not result:
        error = ctypes.get_last_error()
        _fail(f'{function_name} failed: {ctypes.FormatError(error)} (0x{error & 0xFFFFFFFF:08X})')
    return result


def _required_env(name):
    value = os.environ.get(name, '').strip()
    if not value:
        _fail(f'{name} is required to sign with Google Cloud KMS.')
    return value


def _load_certificates(path):
    '''
    :return list(bytes): the DER contents of each certificate in the file.
    '''
    if not os.path.isfile(path):
        _fail(f'WIN_CERTIFICATE_FILE does not point to a file: {path}')

    with open(path, 'rb') as stream:
        contents = stream.read()

    if b'-----BEGIN' not in contents:
        return [contents]  # DER

    blocks = re.findall(b'-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----', contents, re.DOTALL)
    if not blocks:
        _fail(f'No certificate found in: {path}')
    return [base64.b64decode(block) for block in blocks]


def _open_store(crypt32, name):
    return _check(
        crypt32.CertOpenStore(
            _CERT_STORE_PROV_SYSTEM_W, 0, None, _CERT_SYSTEM_STORE_CURRENT_USER, name),
        f'CertOpenStore({name})')


def _create_context(crypt32, der):
    return _check(crypt32.CertCreateCertificateContext(_ENCODING, der, len(der)),
        'CertCreateCertificateContext (is WIN_CERTIFICATE_FILE a DER or PEM certificate?)')


def _get_friendly_name(crypt32, context):
    size = wintypes.DWORD(0)
    if not crypt32.CertGetCertificateContextProperty(context, _CERT_FRIENDLY_NAME_PROP_ID, None, ctypes.byref(size)):
        return ''
    buf = ctypes.create_string_buffer(size.value)
    _check(crypt32.CertGetCertificateContextProperty(context, _CERT_FRIENDLY_NAME_PROP_ID, buf, ctypes.byref(size)),
        'CertGetCertificateContextProperty')
    return buf.raw[:size.value].decode('utf-16-le').rstrip('\0')


def _remove_previous_entries(crypt32, store):
    '''
    Removes certificates previously added with our alias (i.e.: after a certificate renewal we don't
    want 2 certificates with the same alias).
    '''
    found = []
    context = crypt32.CertEnumCertificatesInStore(store, None)
    while context:
        if _get_friendly_name(crypt32, context) == ALIAS:
            found.append(crypt32.CertDuplicateCertificateContext(context))
        # Note: this frees the previous context.
        context = crypt32.CertEnumCertificatesInStore(store, context)

    for context in found:
        # Note: this also frees the context.
        _check(crypt32.CertDeleteCertificateFromStore(context), 'CertDeleteCertificateFromStore')


def _add_signing_certificate(crypt32, der, key_container, csp):
    store = _open_store(crypt32, _SIGNING_STORE)
    try:
        _remove_previous_entries(crypt32, store)
        context = _create_context(crypt32, der)
        try:
            # dwProvType=0 means that it's a CNG key storage provider. In this case dwKeySpec is passed as the
            # legacy key spec to NCryptOpenKey and the Google Cloud KMS Provider rejects 0 (it
            # requires AT_SIGNATURE).
            key_prov_info = _CryptKeyProvInfo(
                pwszContainerName=key_container, pwszProvName=csp, dwProvType=0, dwKeySpec=_AT_SIGNATURE)
            _check(
                crypt32.CertSetCertificateContextProperty(
                    context, _CERT_KEY_PROV_INFO_PROP_ID, 0, ctypes.byref(key_prov_info)),
                'CertSetCertificateContextProperty(key provider)')

            name_buf = ctypes.create_string_buffer((ALIAS + '\0').encode('utf-16-le'))
            name_blob = _CryptDataBlob(len(ALIAS + '\0') * 2, ctypes.cast(name_buf, ctypes.c_void_p))
            _check(
                crypt32.CertSetCertificateContextProperty(
                    context, _CERT_FRIENDLY_NAME_PROP_ID, 0, ctypes.byref(name_blob)),
                'CertSetCertificateContextProperty(friendly name)')

            _check(
                crypt32.CertAddCertificateContextToStore(store, context, _CERT_STORE_ADD_REPLACE_EXISTING, None),
                'CertAddCertificateContextToStore')
        finally:
            crypt32.CertFreeCertificateContext(context)
    finally:
        crypt32.CertCloseStore(store, 0)


def _add_chain_certificates(crypt32, certificates):
    if not certificates:
        return
    store = _open_store(crypt32, _CHAIN_STORE)
    try:
        for der in certificates:
            context = _create_context(crypt32, der)
            try:
                _check(
                    crypt32.CertAddCertificateContextToStore(store, context, _CERT_STORE_ADD_USE_EXISTING, None),
                    'CertAddCertificateContextToStore(chain)')
            finally:
                crypt32.CertFreeCertificateContext(context)
    finally:
        crypt32.CertCloseStore(store, 0)


def main():
    key_container = _required_env('WIN_KMS_KEY_CONTAINER')
    certificate_file = _required_env('WIN_CERTIFICATE_FILE')
    csp = os.environ.get('WIN_KMS_CSP', '').strip() or DEFAULT_CSP
    if sys.platform != 'win32':
        _fail('Signing with Google Cloud KMS is only supported on Windows.')

    certificates = _load_certificates(certificate_file)
    crypt32 = _load_crypt32()

    # USE_EXISTING is used for the chain so that certificates already in the store are kept as they are.
    _add_chain_certificates(crypt32, certificates[1:])
    _add_signing_certificate(crypt32, certificates[0], key_container, csp)

    print(f'setup_kms_cert: certificate from {certificate_file} available in Windows-MY as "{ALIAS}" (provider: {csp}).')


if __name__ == '__main__':
    main()
