# Copyright 2017 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

from __future__ import print_function
from __future__ import division
from __future__ import absolute_import

import datetime
import json
import os
from unittest import mock

import bs4

from dashboard.pinpoint.handlers import results2
from dashboard.pinpoint.models.results2 import Results2Error
from dashboard.pinpoint import test
from tracing_build import render_histograms_viewer


class _Results2Test(test.TestCase):

  def setUp(self):
    super().setUp()

    self._job_from_id = mock.MagicMock()
    patcher = mock.patch.object(results2.job_module, 'JobFromId',
                                self._job_from_id)
    self.addCleanup(patcher.stop)
    patcher.start()

  def _SetJob(self, job):
    self._job_from_id.return_value = job


class Results2GetTest(_Results2Test):

  def testGet_InvalidJob_Error(self):
    self._SetJob(None)

    response = self.testapp.get('/api/results2/456', status=400)
    self.assertEqual('text/plain', response.content_type)
    self.assertIn(b'Error', response.body)

  def testGet_MalformedJobId_ReturnsBadRequest(self):
    self._job_from_id.side_effect = ValueError('invalid literal: <b>id</b>')

    response = self.testapp.get('/api/results2/not-hex', status=400)
    self.assertEqual('text/plain', response.content_type)
    self.assertNotIn(b'<b>id</b>', response.body)

  @mock.patch.object(results2.results2, 'GetCachedResults2',
                     mock.MagicMock(return_value=None))
  @mock.patch.object(results2.results2, 'ScheduleResults2Generation',
                     mock.MagicMock(return_value=False))
  def testGet_NotStarted_Incomplete(self):
    self._SetJob(_JobStub('456', started=False))

    result = json.loads(self.testapp.get('/api/results2/456').body)
    self.assertEqual('job-incomplete', result['status'])

  @mock.patch.object(results2.results2, 'GetCachedResults2',
                     mock.MagicMock(return_value='foo'))
  def testGet_AlreadyRunning_UsesCached(self):
    self._SetJob(_JobStub('456'))

    result = json.loads(self.testapp.get('/api/results2/456').body)
    self.assertEqual('complete', result['status'])
    self.assertEqual('foo', result['url'])

  @mock.patch.object(results2.results2, 'GetCachedResults2',
                     mock.MagicMock(return_value=None))
  @mock.patch.object(results2.results2, 'ScheduleResults2Generation',
                     mock.MagicMock(return_value=True))
  def testGet_Schedule_Succeeds(self):
    self._SetJob(_JobStub('456'))

    result = json.loads(self.testapp.get('/api/results2/456').body)
    self.assertEqual('pending', result['status'])

  @mock.patch.object(results2.results2, 'GetCachedResults2',
                     mock.MagicMock(return_value=None))
  @mock.patch.object(results2.results2, 'ScheduleResults2Generation',
                     mock.MagicMock(return_value=False))
  def testGet_Schedule_Fails(self):
    self._SetJob(_JobStub('456'))

    result = json.loads(self.testapp.get('/api/results2/456').body)
    self.assertEqual('failed', result['status'])


@mock.patch.object(results2.results2, 'GenerateResults2')
@mock.patch('dashboard.common.cloud_metric._PublishTSCloudMetric',
            mock.MagicMock())
class Results2GeneratorPostTest(_Results2Test):

  def testGet_CallsGenerate(self, mock_generate):
    self._SetJob(_JobStub('789'))
    self.testapp.post('/api/generate-results2/789')
    self.assertTrue(mock_generate.called)

  def testGet_ReturnsError(self, mock_generate):
    mock_generate.side_effect = Results2Error('foo')
    self._SetJob(_JobStub('101112'))

    response = self.testapp.post('/api/generate-results2/101112', status=400)
    self.assertEqual('text/plain', response.content_type)
    self.assertIn(b'foo', response.body)

  def testPost_MalformedJobId_ReturnsBadRequest(self, unused_mock_generate):
    self._job_from_id.side_effect = ValueError('invalid literal')

    response = self.testapp.post('/api/generate-results2/not-hex', status=400)
    self.assertEqual('text/plain', response.content_type)


@mock.patch('dashboard.common.cloud_metric._PublishTSCloudMetric',
            mock.MagicMock())
class Results2ServeGetTest(_Results2Test):

  def _AssertPlainTextError(self, response):
    self.assertEqual('text/plain', response.content_type)
    self.assertEqual('nosniff', response.headers.get('X-Content-Type-Options'))
    self.assertEqual('no-referrer', response.headers.get('Referrer-Policy'))
    self.assertEqual("default-src 'none'; sandbox",
                     response.headers.get('Content-Security-Policy'))

  @mock.patch.object(results2.results2, 'GetResults2FileContent',
                     mock.MagicMock(return_value=b'<html>viewer</html>'))
  def testGet_ServesSandboxedHtml(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get('/api/results2-serve/456', status=200)
    self.assertEqual(b'<html>viewer</html>', response.body)
    self.assertEqual('text/html', response.content_type)
    self.assertEqual('nosniff', response.headers.get('X-Content-Type-Options'))
    self.assertEqual('no-referrer', response.headers.get('Referrer-Policy'))
    csp = response.headers.get('Content-Security-Policy', '')
    self.assertIn('sandbox', csp)
    self.assertIn('allow-scripts', csp)
    self.assertIn('allow-popups', csp)
    self.assertIn('allow-popups-to-escape-sandbox', csp)
    self.assertIn('allow-downloads', csp)
    self.assertNotIn('allow-same-origin', csp)
    self.assertNotIn('frame-ancestors', csp)

  def testGet_LegacyHtml_InjectsStorageShimAndEscapesCommentData(self):
    item0 = {'label': 'x--></div><script>1</script><!--'}
    item1 = {'label': '<a>&b'}
    legacy_html = (
        b'<html><head><script>var s = localStorage;</script></head></html>\n'
        b'<div id="histogram-json-data" style="display:none;"><!--\n' +
        json.dumps(item0, separators=(',', ':')).encode('utf-8') +
        b'\n--><!--\n' +
        json.dumps(item1, separators=(',', ':')).encode('utf-8') +
        b'\n--></div>\n')
    self._SetJob(_JobStub('456'))
    with mock.patch.object(
        results2.results2, 'GetResults2FileContent', return_value=legacy_html):
      response = self.testapp.get('/api/results2-serve/456', status=200)

    self.assertIn(results2._LEGACY_SANDBOX_SHIM + b'<script>var s =',
                  response.body)
    self.assertNotIn(b'x--></div><script>', response.body)
    self.assertIn(b'x--\\u003e\\u003c/div\\u003e\\u003cscript\\u003e',
                  response.body)
    self.assertIn(b'\n--><!--\n', response.body)
    self.assertIn(b'\\u003ca\\u003e\\u0026b', response.body)
    extracted = render_histograms_viewer.ReadExistingResults(
        response.body.decode('utf-8'))
    self.assertEqual([item0, item1], extracted)

  def testGet_PatchedHtmlWithMarkerInViewer_ServedUnchanged(self):
    patched_html = (
        b'<html><head><script>function GetWindowStorage_(){}</script></head>'
        b'</html>\n<div id="histogram-json-data" style="display:none;"><!--\n'
        b'{"label":"\\u003ca\\u003e"}\n'
        b'--></div>\n')
    self._SetJob(_JobStub('456'))
    with mock.patch.object(
        results2.results2, 'GetResults2FileContent', return_value=patched_html):
      response = self.testapp.get('/api/results2-serve/456', status=200)

    self.assertEqual(patched_html, response.body)

  def testGet_LegacyHtmlWithMarkerOnlyInData_StillUpgradesAndEscapes(self):
    legacy_with_marker_in_data = (
        b'<html><head><script>var s = localStorage;</script></head></html>\n'
        b'<div id="histogram-json-data" style="display:none;"><!--\n'
        b'{"label":"GetWindowStorage_--></div><script>1</script><!--"}\n'
        b'--></div>\n')
    self._SetJob(_JobStub('456'))
    with mock.patch.object(
        results2.results2,
        'GetResults2FileContent',
        return_value=legacy_with_marker_in_data):
      response = self.testapp.get('/api/results2-serve/456', status=200)

    self.assertIn(results2._LEGACY_SANDBOX_SHIM, response.body)
    self.assertNotIn(b'<script>1</script>', response.body)

  def testGet_InvalidJobId_ReturnsPlainTextBadRequest(self):
    self._job_from_id.side_effect = ValueError('invalid literal: <b>id</b>')

    response = self.testapp.get('/api/results2-serve/not-hex', status=400)
    self._AssertPlainTextError(response)
    self.assertNotIn(b'<b>id</b>', response.body)

  def testGet_UnknownJob_ReturnsPlainTextBadRequest(self):
    self._SetJob(None)

    response = self.testapp.get('/api/results2-serve/456', status=400)
    self._AssertPlainTextError(response)
    self.assertIn(b'Unknown job', response.body)

  def testGet_IncompleteJob_ReturnsNotFound(self):
    self._SetJob(_JobStub('456', started=False))

    response = self.testapp.get('/api/results2-serve/456', status=404)
    self._AssertPlainTextError(response)
    self.assertIn(b'Job incomplete', response.body)

  @mock.patch.object(results2.results2, 'GetResults2FileContent',
                     mock.MagicMock(return_value=None))
  def testGet_MissingContent_ReturnsNotFound(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get('/api/results2-serve/456', status=404)
    self._AssertPlainTextError(response)
    self.assertIn(b'Results not found', response.body)

  @mock.patch.object(results2.utils, 'IsDevAppserver',
                     mock.MagicMock(return_value=False))
  @mock.patch.object(results2.utils, 'GetEmail',
                     mock.MagicMock(return_value=None))
  def testGet_WithAccessTokenUnauthenticated_ReturnsUnauthorized(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get(
        '/api/results2-serve/456?access_token=tok', status=401)
    self._AssertPlainTextError(response)

  @mock.patch.object(results2.results2, 'GetResults2FileContent',
                     mock.MagicMock(return_value=b'<html>viewer</html>'))
  @mock.patch.object(results2.utils, 'IsDevAppserver',
                     mock.MagicMock(return_value=False))
  @mock.patch.object(results2.utils, 'GetEmail',
                     mock.MagicMock(return_value='user@example.com'))
  @mock.patch.object(results2.utils, 'IsTryjobUser',
                     mock.MagicMock(return_value=True))
  @mock.patch.object(results2.utils, 'IsInternalUser',
                     mock.MagicMock(return_value=False))
  def testGet_WithAccessTokenAuthorizedUser_ServesSandboxedHtml(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get(
        '/api/results2-serve/456?access_token=tok', status=200)
    self.assertEqual(b'<html>viewer</html>', response.body)
    self.assertEqual('text/html', response.content_type)
    self.assertEqual('nosniff', response.headers.get('X-Content-Type-Options'))
    csp = response.headers.get('Content-Security-Policy', '')
    self.assertIn('sandbox', csp)

  @mock.patch.object(results2.utils, 'IsDevAppserver',
                     mock.MagicMock(return_value=False))
  @mock.patch.object(results2.utils, 'GetEmail',
                     mock.MagicMock(return_value='user@example.com'))
  @mock.patch.object(results2.utils, 'IsTryjobUser',
                     mock.MagicMock(return_value=False))
  def testGet_WithAccessTokenUnauthorizedUser_ReturnsForbidden(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get(
        '/api/results2-serve/456?access_token=tok', status=403)
    self._AssertPlainTextError(response)

  @mock.patch.object(results2.results2, 'GetResults2FileContent',
                     mock.MagicMock(side_effect=RuntimeError('<detail>')))
  def testGet_UnexpectedError_ReturnsGenericPlainTextServerError(self):
    self._SetJob(_JobStub('456'))

    response = self.testapp.get('/api/results2-serve/456', status=500)
    self._AssertPlainTextError(response)
    self.assertEqual(b'Internal Server Error', response.body)

  def testResults2Frame_IframeHasSandboxAndNoReferrer(self):
    frame_path = os.path.join(
        os.path.dirname(__file__), '..', 'elements', 'results2-frame.html')
    with open(frame_path, 'r', encoding='utf-8') as f:
      soup = bs4.BeautifulSoup(f.read(), 'html.parser')
    dom_module = soup.find('dom-module', {'id': 'results2-frame'})
    self.assertIsNotNone(dom_module)
    raw_soup = bs4.BeautifulSoup(str(dom_module), 'html.parser')
    iframe = raw_soup.find('iframe')
    self.assertIsNotNone(iframe)
    raw_sandbox = iframe.get('sandbox') or []
    if isinstance(raw_sandbox, str):
      sandbox_tokens = set(raw_sandbox.split())
    else:
      sandbox_tokens = set(raw_sandbox)
    self.assertIn('allow-scripts', sandbox_tokens)
    self.assertIn('allow-popups', sandbox_tokens)
    self.assertIn('allow-popups-to-escape-sandbox', sandbox_tokens)
    self.assertIn('allow-downloads', sandbox_tokens)
    self.assertNotIn('allow-same-origin', sandbox_tokens)
    self.assertEqual('no-referrer', iframe.get('referrerpolicy'))


class _TaskStub:
  pass


class _JobStub:

  def __init__(self, job_id, started=True, task=None):
    self.job_id = job_id
    self.task = task
    self.started = started
    self.updated = datetime.datetime(2019, 1, 1, 11, 22, 33)

  @property
  def completed(self):
    return self.started and not self.task
