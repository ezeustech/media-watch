"""Regression tests isolated from the installed monitor and media library.

All server files/state are loaded from a disposable directory. Download-client
calls are mocked; no real torrent, configuration, or media file is modified.
"""
import copy
import importlib.util
import http.client
import json
import pathlib
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch


_sandbox = tempfile.TemporaryDirectory(prefix='media-watch-tests-')
_root = pathlib.Path(_sandbox.name)
_source = pathlib.Path(__file__).resolve().parent
for _name in ('server.py', 'configuration.py', 'config.json', 'themes.json'):
    shutil.copyfile(_source / _name, _root / _name)
_spec = importlib.util.spec_from_file_location('media_watch_isolated', _root / 'server.py')
m = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = m
_spec.loader.exec_module(m)


def tearDownModule():
    for handler in list(m.logger.handlers):
        handler.close()
        m.logger.removeHandler(handler)
    _sandbox.cleanup()


class IsolatedState(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=_root)
        self.old_data = m.DATA
        self.old_config = copy.deepcopy(m.CONFIG)
        self.old_guard = copy.deepcopy(m.guard)
        self.old_preferences = copy.deepcopy(m.preferences)
        self.old_events = copy.deepcopy(m.events)
        self.old_results = copy.deepcopy(m.results)
        m.DATA = pathlib.Path(self.tmp.name)
        m.guard.clear()
        m.CONFIG.update(reserveGB=20, criticalGB=10)
        m.preferences.update(mediaRoots=[self.tmp.name], theme='Dark')

    def tearDown(self):
        m.DATA = self.old_data
        m.CONFIG.clear()
        m.CONFIG.update(self.old_config)
        m.guard.clear()
        m.guard.update(self.old_guard)
        m.preferences.clear()
        m.preferences.update(self.old_preferences)
        m.events[:] = self.old_events
        m.results.clear()
        m.results.update(self.old_results)
        m.scan_event.clear()
        self.tmp.cleanup()

    def torrent(self, key='job', left=5, state='downloading', priority=1, **extra):
        return dict(hash=key, name=key, download_path='E:\\downloads',
                    amount_left=left*m.GIB, state=state, priority=priority,
                    force_start=False) | extra


class StorageRegressionTests(IsolatedState):
    def test_active_downloads_reserve_space_before_guard_resume(self):
        active = self.torrent('active', left=15)
        paused = self.torrent('paused', left=10, state='stoppedDL')
        m.guard['paused'] = {'reason': 'low disk'}
        with patch.object(m, 'qb') as api:
            m.protect_storage([active, paused], {'E:': {'free': 40*m.GIB}})
        api.assert_not_called()  # 15 + 10 + 20 GB reserve exceeds 40 GB.
        self.assertIn('paused', m.guard)

    def test_guard_resumes_higher_queue_priority_first(self):
        later = self.torrent('later', left=10, state='stoppedDL', priority=2)
        first = self.torrent('first', left=10, state='stoppedDL', priority=1)
        m.guard.update(first={'reason': 'low disk'}, later={'reason': 'low disk'})
        with patch.object(m, 'qb') as api:
            m.protect_storage([later, first], {'E:': {'free': 30*m.GIB}})
        api.assert_called_once_with('torrents/start', {'hashes': 'first'})

    def test_resume_does_not_overcommit_two_guarded_jobs(self):
        jobs = [self.torrent(k, left=10, state='stoppedDL', priority=i)
                for i, k in enumerate(('one', 'two'), 1)]
        m.guard.update(one={'reason': 'low disk'}, two={'reason': 'low disk'})
        with patch.object(m, 'qb') as api:
            m.protect_storage(jobs, {'E:': {'free': 35*m.GIB}})
        self.assertEqual(api.call_count, 1)
        self.assertEqual(len(m.guard), 1)

    def test_failed_stop_does_not_claim_ownership(self):
        with patch.object(m, 'qb', side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):
                m.protect_storage([self.torrent()], {'E:': {'free': 9*m.GIB}})
        self.assertNotIn('job', m.guard)

    def test_failed_resume_retains_guard_ownership(self):
        m.guard['job'] = {'reason': 'low disk'}
        with patch.object(m, 'qb', side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):
                m.protect_storage([self.torrent(state='stoppedDL')],
                                  {'E:': {'free': 30*m.GIB}})
        self.assertIn('job', m.guard)

    def test_unavailable_drive_never_changes_torrent(self):
        with patch.object(m, 'qb') as api:
            m.protect_storage([self.torrent()], {})
        api.assert_not_called()

    def test_removed_job_clears_guard_record(self):
        m.guard['removed'] = {'reason': 'low disk'}
        with patch.object(m, 'qb') as api:
            m.protect_storage([], {'E:': {'free': 30*m.GIB}})
        self.assertNotIn('removed', m.guard)
        api.assert_not_called()

    def test_projection_distinguishes_headroom_from_disk_exhaustion(self):
        projection = m.storage_projection(40*m.GIB, 25*m.GIB, 20*m.GIB)
        self.assertEqual(projection['projectedFree'], 15*m.GIB)
        self.assertEqual(projection['overBudget'], 5*m.GIB)


class SubtitleRegressionTests(IsolatedState):
    def setUp(self):
        super().setUp()
        self.media = m.DATA / '[Group] Example.S01E01.mkv'
        self.media.write_bytes(b'fixture')
        self.info = {
            'format': {'duration': '8.0', 'bit_rate': '1000000'},
            'streams': [
                {'index': 0, 'codec_type': 'video', 'codec_name': 'h264', 'height': 1080},
                {'index': 1, 'codec_type': 'audio', 'codec_name': 'aac',
                 'tags': {'language': 'jpn'}},
            ],
        }

    def inspect(self):
        with patch.object(m, 'run', return_value=json.dumps(self.info).encode()):
            return m.inspect_file(self.media)

    def sidecar(self, suffix):
        p = self.media.with_name(self.media.stem + suffix)
        p.write_text('1\n00:00:01,000 --> 00:00:02,000\nExample\n')
        return p

    def test_bracketed_name_matches_full_english_sidecar(self):
        self.sidecar('.eng.srt')
        result = self.inspect()
        self.assertTrue(result['englishSubtitles'])
        self.assertEqual(result['status'], 'passed')

    def test_forced_only_sidecar_does_not_satisfy_dialogue_requirement(self):
        self.sidecar('.eng.forced.srt')
        result = self.inspect()
        self.assertFalse(result['englishSubtitles'])
        self.assertEqual(result['status'], 'attention')

    def test_directory_with_subtitle_extension_is_not_a_subtitle(self):
        self.media.with_name(self.media.stem + '.eng.srt').mkdir()
        self.assertFalse(self.inspect()['englishSubtitles'])

    def test_unrelated_episode_sidecar_does_not_satisfy_requirement(self):
        self.media.with_name('Other.episode.eng.srt').write_text('not this episode')
        self.assertFalse(self.inspect()['englishSubtitles'])

    def test_forced_embedded_subtitles_do_not_satisfy_dialogue_requirement(self):
        self.info['streams'].append({'index': 2, 'codec_type': 'subtitle',
                                     'tags': {'language': 'eng'}, 'disposition': {'forced': 1}})
        self.assertFalse(self.inspect()['englishSubtitles'])

    def test_english_audio_satisfies_language_requirement(self):
        self.info['streams'][1]['tags']['language'] = 'eng'
        self.assertEqual(self.inspect()['status'], 'passed')

    def test_sidecar_addition_and_removal_invalidate_fingerprint(self):
        first = m.fingerprint(self.media, self.media.stat())
        side = self.sidecar('.eng.srt')
        second = m.fingerprint(self.media, self.media.stat())
        side.unlink()
        third = m.fingerprint(self.media, self.media.stat())
        self.assertNotEqual(first, second)
        self.assertEqual(first, third)

    def test_thumbnail_changes_do_not_invalidate_media_validation(self):
        first = m.fingerprint(self.media, self.media.stat())
        self.media.with_name(self.media.stem + '-thumb.jpg').write_bytes(b'image')
        self.assertEqual(first, m.fingerprint(self.media, self.media.stat()))

    def test_season_folder_disagreement_is_reported(self):
        season = m.DATA/'Season 2'
        season.mkdir()
        new_path = season/self.media.name
        self.media.rename(new_path)
        self.media = new_path
        self.assertIn('Filename season differs from its season folder', self.inspect()['issues'])


class StateRegressionTests(IsolatedState):
    def test_jellyfin_auth_includes_client_identity_and_quotes_token(self):
        with patch.object(m,'service',return_value=('http://127.0.0.1:8096',{'apiKey':'example"token'})),patch.object(m,'request') as request:
            m.jelly('Sessions')
        url,headers=request.call_args.args
        self.assertEqual(url,'http://127.0.0.1:8096/Sessions')
        self.assertIn('Client="Media Watch"',headers['Authorization'])
        self.assertIn('DeviceId="media-watch"',headers['Authorization'])
        self.assertTrue(headers['Authorization'].endswith('Token='+json.dumps('example"token')))
    def test_gaming_state_parse_failure_pauses_work(self):
        home=m.DATA/'framewell'
        (home/'state').mkdir(parents=True)
        (home/'state/session.json').write_text('{broken')
        with patch.object(m,'framewell_home',return_value=home):self.assertTrue(m.gaming())

    def test_initial_snapshot_has_required_empty_collections(self):
        for key in ('services', 'downloads', 'storage', 'streams', 'errors', 'imports'):
            self.assertIn(key, m.snapshot)

    def test_failed_atomic_replace_preserves_previous_state(self):
        path = m.DATA/'cache.json'
        path.write_text('{"old": true}')
        with patch.object(m.os, 'replace', side_effect=OSError('locked')):
            with self.assertRaises(OSError):
                m.save(path, {'new': True})
        self.assertEqual(json.loads(path.read_text()), {'old': True})


class PreferenceRegressionTests(IsolatedState):
    def test_valid_partial_preference_preserves_other_fields(self):
        result = m.validate_preferences({'reserveGB': 40, 'criticalGB': 12})
        self.assertEqual(result['reserveGB'], 40)
        self.assertEqual(len(result['mediaRoots']), 1)
        self.assertTrue(pathlib.Path(result['mediaRoots'][0]).samefile(self.tmp.name))
        self.assertEqual(result['density'], m.preferences['density'])

    def test_rejects_unknown_fields_and_non_object(self):
        for value in ({'executable': 'cmd.exe'}, [], None, 'settings'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.validate_preferences(value)

    def test_rejects_nonfinite_and_boolean_numbers(self):
        for key in ('reserveGB', 'criticalGB', 'pollSeconds', 'scanIntervalSeconds'):
            for value in (float('nan'), float('inf'), float('-inf'), True, False):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    m.validate_preferences({key: value})

    def test_threshold_order_is_enforced(self):
        for patch_value in ({'reserveGB': 10, 'criticalGB': 10},
                            {'reserveGB': 5, 'criticalGB': 10}):
            with self.subTest(value=patch_value), self.assertRaises(ValueError):
                m.validate_preferences(patch_value)

    def test_rejects_unsupported_theme_and_widget_injection(self):
        for value in ({'theme': 'not-a-theme'}, {'widgets': {'extra': True}},
                      {'widgets': dict(m.defaults['widgets'], storage='yes')}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.validate_preferences(value)

    def test_rejects_relative_network_missing_and_whole_drive_roots(self):
        for root in ('relative/media', '\\\\remote\\share', 'Z:/missing-test-folder',
                     pathlib.Path(self.tmp.name).anchor):
            with self.subTest(root=root), self.assertRaises(ValueError):
                m.validate_preferences({'mediaRoots': [root]})

    def test_nonexistent_theme_catalog_falls_back_to_dark(self):
        with patch.object(m, 'themes', []):
            self.assertEqual(m.validate_preferences({'theme': 'Dark'})['theme'], 'Dark')


class HttpSecurityTests(IsolatedState):
    def setUp(self):
        super().setUp()
        self.framewell_patch = patch.object(m, 'framewell', return_value={
            'installed': False, 'theme': 'Dark', 'mode': 'Normal'})
        self.framewell_patch.start()
        self.server = m.http.server.ThreadingHTTPServer(('127.0.0.1', 0), m.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.framewell_patch.stop()
        super().tearDown()

    def request(self, method='GET', path='/api/status', value=None, headers=None,
                body=None):
        headers = {'Host': '127.0.0.1:8787', **(headers or {})}
        if body is None and value is not None:
            body = json.dumps(value).encode()
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            try: payload = json.loads(payload)
            except ValueError: pass
            return response.status, payload
        finally:
            conn.close()

    def auth_headers(self, **extra):
        return {'Origin': 'http://127.0.0.1:8787', 'X-CSRF-Token': m.CSRF,
                'Content-Type': 'application/json', **extra}

    def test_initial_status_has_readable_complete_contract(self):
        status, body = self.request()
        self.assertEqual(status, 200)
        for field in ('imports', 'csrf', 'preferences', 'validation', 'worker', 'framewell'):
            self.assertIn(field, body)
        self.assertEqual(body['csrf'], m.CSRF)

    def test_read_rejects_foreign_host(self):
        status, _ = self.request(headers={'Host': 'attacker.example'})
        self.assertEqual(status, 403)

    def test_post_rejects_missing_csrf_without_mutation(self):
        before = copy.deepcopy(m.preferences)
        status, _ = self.request('POST', '/api/preferences', {'reserveGB': 40},
                                 headers={'Origin': 'http://127.0.0.1:8787'})
        self.assertEqual(status, 403)
        self.assertEqual(m.preferences, before)

    def test_post_rejects_foreign_origin_even_with_token(self):
        status, _ = self.request('POST', '/api/preferences', {'reserveGB': 40},
                                 headers=self.auth_headers(Origin='https://attacker.example'))
        self.assertEqual(status, 403)

    def test_post_rejects_foreign_host_even_with_token(self):
        status, _ = self.request('POST', '/api/preferences', {'reserveGB': 40},
                                 headers=self.auth_headers(Host='attacker.example'))
        self.assertEqual(status, 403)

    def test_post_rejects_oversized_body(self):
        status, _ = self.request('POST', '/api/preferences', headers=self.auth_headers(),
                                 body=b' ' * 16385)
        self.assertEqual(status, 400)

    def test_post_rejects_invalid_json_without_mutation(self):
        before = copy.deepcopy(m.preferences)
        status, _ = self.request('POST', '/api/preferences', headers=self.auth_headers(),
                                 body=b'{broken')
        self.assertEqual(status, 400)
        self.assertEqual(m.preferences, before)

    def test_post_rejects_wrong_content_type(self):
        status, _ = self.request('POST', '/api/preferences', {'reserveGB': 40},
                                 headers=self.auth_headers(**{'Content-Type': 'text/plain'}))
        self.assertIn(status, (400, 415))

    def test_preference_save_is_persistent_and_wakes_scanner(self):
        status, result = self.request('POST', '/api/preferences', {'reserveGB': 40},
                                      headers=self.auth_headers())
        self.assertEqual(status, 200)
        self.assertEqual(result['reserveGB'], 40)
        self.assertEqual(m.CONFIG['reserveGB'], 40)
        self.assertEqual(json.loads((m.DATA/'preferences.json').read_text())['reserveGB'], 40)
        self.assertTrue(m.scan_event.is_set())

    def test_invalid_preference_leaves_previous_settings_unchanged(self):
        before = copy.deepcopy(m.preferences)
        status, _ = self.request('POST', '/api/preferences', {'criticalGB': 500},
                                 headers=self.auth_headers())
        self.assertEqual(status, 400)
        self.assertEqual(m.preferences, before)

    def test_non_object_action_returns_client_error(self):
        status, _ = self.request('POST', '/api/actions', ['rescan'],
                                 headers=self.auth_headers())
        self.assertEqual(status, 400)

    def test_unknown_action_cannot_launch_process(self):
        with patch.object(m.subprocess, 'Popen') as process:
            status, _ = self.request('POST', '/api/actions', {'action': 'cmd.exe'},
                                     headers=self.auth_headers())
        self.assertEqual(status, 400)
        process.assert_not_called()

    def test_report_omits_paths_fingerprints_and_csrf(self):
        m.results['private'] = {'name': 'Example', 'path': 'E:/private',
                                'fingerprint': 'secret-marker', 'status': 'passed'}
        status, body = self.request('POST', '/api/actions', {'action': 'export-report'},
                                    headers=self.auth_headers())
        self.assertEqual(status, 200)
        self.assertEqual(body['validation']['checked'],1)
        self.assertNotIn('Example',json.dumps(body))
        self.assertNotIn('E:/private',json.dumps(body))
        self.assertNotIn('secret-marker',json.dumps(body))
        self.assertNotIn('csrf', body)

    def test_stop_monitor_records_manual_intent_before_shutdown(self):
        stopped=threading.Event()
        with patch.object(self.server,'shutdown',side_effect=stopped.set):
            status,body=self.request('POST','/api/actions',{'action':'stop-monitor'},headers=self.auth_headers())
            self.assertEqual(status,200)
            self.assertTrue(stopped.wait(1))
            self.assertEqual(json.loads((m.DATA/'monitor-stop.json').read_text()),{'stopped':True})


if __name__ == '__main__':
    unittest.main()
