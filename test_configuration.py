"""Public release tests; disposable state, mocked services, real current-user DPAPI."""
import copy,json,pathlib,tempfile,unittest
from unittest.mock import patch
from configuration import Store,DEFAULT,crypt

class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mediawatch-config-')
        self.folder=pathlib.Path(self.tmp.name);self.store=Store(self.folder)
    def tearDown(self):self.tmp.cleanup()
    def configured(self):
        value=copy.deepcopy(DEFAULT)
        value['services']['Jellyfin']={'enabled':True,'url':'http://127.0.0.1:8096','apiKey':'private-test-credential'}
        return value
    def test_defaults_do_not_enable_any_service(self):
        self.assertFalse(any(x['enabled'] for x in self.store.config['services'].values()))
        self.assertEqual(self.store.config['drives'],[])
    def test_dpapi_roundtrip(self):self.assertEqual(crypt(crypt(b'example secret'),True),b'example secret')
    def test_credentials_never_saved_as_plaintext(self):
        self.store.update(self.configured());raw=(self.folder/'configuration.json').read_text()
        self.assertNotIn('private-test-credential',raw)
        reopened=Store(self.folder)
        self.assertEqual(reopened.secrets['Jellyfin']['apiKey'],'private-test-credential')
    def test_public_settings_do_not_contain_credentials(self):
        self.store.update(self.configured())
        public=json.dumps(self.store.public())
        self.assertNotIn('private-test-credential',public)
        self.assertNotIn('protectedCredentials',public)
    def test_blank_credential_preserves_saved_value(self):
        value=self.configured();self.store.update(value);value['services']['Jellyfin']['apiKey']='';self.store.update(value)
        self.assertEqual(self.store.secrets['Jellyfin']['apiKey'],'private-test-credential')
    def test_clear_credentials_is_explicit(self):
        value=self.configured();self.store.update(value);value['services']['Jellyfin'].pop('apiKey');value['services']['Jellyfin']['clearCredentials']=True;self.store.update(value)
        self.assertEqual(self.store.secrets['Jellyfin'],{})
    def test_invalid_url_cannot_carry_a_secret(self):
        for url in ('file:///C:/Windows','http://user:pass@localhost','http://localhost/?token=secret','https://localhost/#secret'):
            with self.subTest(url=url):
                value=self.configured();value['services']['Jellyfin']['url']=url
                with self.assertRaises(ValueError):self.store.update(value)
    def test_atomic_failure_preserves_credentials_and_destination(self):
        value=self.configured();self.store.update(value);before=(self.folder/'configuration.json').read_bytes()
        value['services']['Jellyfin'].update(url='http://127.0.0.1:8097',apiKey='new-secret')
        with patch('configuration.os.replace',side_effect=OSError('locked')):
            with self.assertRaises(OSError):self.store.update(value)
        self.assertEqual((self.folder/'configuration.json').read_bytes(),before)
        reopened=Store(self.folder)
        self.assertEqual(reopened.config['services']['Jellyfin']['url'],'http://127.0.0.1:8096')
        self.assertEqual(reopened.secrets['Jellyfin']['apiKey'],'private-test-credential')
    def test_corrupt_settings_are_preserved_and_reported(self):
        path=self.folder/'configuration.json';path.write_text('[invalid')
        loaded=Store(self.folder)
        self.assertTrue(loaded.error);self.assertEqual(path.read_text(),'[invalid')
    def test_missing_optional_paths_do_not_erase_connections(self):
        value=self.configured();tool=self.folder/'ffmpeg.exe';tool.write_bytes(b'fixture');value['ffmpeg']=str(tool)
        self.store.update(value);tool.unlink();reopened=Store(self.folder)
        self.assertTrue(reopened.config['services']['Jellyfin']['enabled'])
    def test_unknown_and_wrong_type_fields_rejected(self):
        for value in ([],{'unknown':True},{'services':[]},{'drives':['whole computer']},{'version':2}):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):self.store.update(value)
    def test_header_control_characters_are_rejected_without_echo(self):
        value=self.configured();value['services']['Jellyfin']['apiKey']='secret\r\nvalue'
        with self.assertRaises(ValueError) as error:self.store.update(value)
        self.assertNotIn('secret',str(error.exception))

if __name__=='__main__':unittest.main()
