# Copyright 2017 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.
"""Provides the web interface for displaying a results2 file."""
from __future__ import print_function
from __future__ import division
from __future__ import absolute_import

import json
import logging
import re
import six

from flask import make_response, Response, request

from dashboard.api import api_auth
from dashboard.api import api_request_handler
from dashboard.common import cloud_metric
from dashboard.common import datastore_hooks
from dashboard.common import utils
from dashboard.pinpoint.models import job as job_module
from dashboard.pinpoint.models import results2
from tracing_build import render_histograms_viewer

_RESULTS2_SERVE_CSP = (
    'sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox '
    "allow-downloads; object-src 'none'; base-uri 'none'")
_RESULTS2_ERROR_CSP = "default-src 'none'; sandbox"
_PATCHED_STORAGE_MARKER = b'GetWindowStorage_'
_SCRIPT_TAG_RE = re.compile(rb'<script\b', re.IGNORECASE)

# Pre-existing results2.html artifacts cached in GCS inline an older viewer
# bundle that accesses localStorage/sessionStorage and history.replaceState
# without catching SecurityError in opaque-origin sandboxes.
_LEGACY_SANDBOX_SHIM = (
    b"<script>\n'use strict';\n"
    b'(function(){\n'
    b'function m(){var s=Object.create(null);return{'
    b'get length(){return Object.keys(s).length;},'
    b'key:function(i){var k=Object.keys(s);'
    b'return i>=0&&i<k.length?k[i]:null;},'
    b'getItem:function(k){k=String(k);'
    b'return Object.prototype.hasOwnProperty.call(s,k)?s[k]:null;},'
    b'setItem:function(k,v){s[String(k)]=String(v);},'
    b'removeItem:function(k){delete s[String(k)];},'
    b'clear:function(){s=Object.create(null);}};}\n'
    b'["localStorage","sessionStorage"].forEach(function(p){'
    b'var ok=false;try{ok=Boolean(window[p]);}catch(e){ok=false;}'
    b'if(!ok){try{Object.defineProperty(window,p,'
    b'{configurable:true,enumerable:true,value:m()});}catch(e){}}'
    b'});\n'
    b'try{if(window.history){["replaceState","pushState"].forEach('
    b'function(fn){if(typeof window.history[fn]==="function"){'
    b'var o=window.history[fn];'
    b'window.history[fn]=function(){'
    b'try{return o.apply(this,arguments);}catch(e){}};'
    b'}});}}catch(e){}\n'
    b'})();\n'
    b'</script>\n')


def _EnsureSandboxCompatibleHtml(html_content):
  """Ensures cached Results2 HTML is safe and usable in a sandboxed iframe.

  Escapes unescaped comment delimiters in the histogram data block and always
  returns bytes. Checks for the `GetWindowStorage_` marker only in the viewer
  section (before the histogram data) and, if absent, inserts
  `_LEGACY_SANDBOX_SHIM` before the first `<script` tag.
  """
  html_bytes = six.ensure_binary(
      render_histograms_viewer.EscapeHistogramDataInHtml(html_content))
  data_start = html_bytes.find(render_histograms_viewer.DATA_START_BYTES)
  viewer_end = data_start if data_start != -1 else len(html_bytes)
  if html_bytes.find(_PATCHED_STORAGE_MARKER, 0, viewer_end) != -1:
    return html_bytes
  match = _SCRIPT_TAG_RE.search(html_bytes, 0, viewer_end)
  if not match:
    return html_bytes
  return (html_bytes[:match.start()] + _LEGACY_SANDBOX_SHIM +
          html_bytes[match.start():])


def _MakePlainTextResponse(message, status):
  return Response(
      message,
      status=status,
      mimetype='text/plain',
      headers={
          'Content-Security-Policy': _RESULTS2_ERROR_CSP,
          'Referrer-Policy': 'no-referrer',
          'X-Content-Type-Options': 'nosniff',
      })


def _CheckUser():
  if utils.IsDevAppserver():
    return

  # We shouldn't use api_auth.Authorize() here because strictly enforces OAuth
  # client IDs which might not match if we are using query-param tokens or
  # cookies. Instead, we just check that the user is logged in and authorized.
  try:
    email = utils.GetEmail()
    if not email:
      logging.info('No user email found for request to results2-serve.')
      raise api_auth.NotLoggedInError
  except utils.oauth.OAuthRequestError as e:
    # Transient errors when checking the token result should result in HTTP 500
    logging.exception(
        'OAuthRequestError when checking user for results2-serve.')
    raise api_auth.OAuthError from e

  logging.info('Authenticated user: %s for results2-serve.', email)
  if not utils.IsTryjobUser():
    logging.warning(
        'User %s is not authorized for results2-serve (not a tryjob user).',
        email)
    raise api_request_handler.ForbiddenError()

  if utils.IsInternalUser():
    datastore_hooks.SetPrivilegedRequest()


def Results2Handler(job_id):
  try:
    try:
      job = job_module.JobFromId(job_id)
    except ValueError:
      return _MakePlainTextResponse('Invalid job id', 400)
    if not job:
      raise results2.Results2Error('Error: Unknown job %s' % job_id)

    if not job.completed:
      return make_response(json.dumps({'status': 'job-incomplete'}))

    url = results2.GetCachedResults2(job)
    if url:
      logging.debug('Results2Handler: job %s complete, url: %s', job_id, url)
      return make_response(
          json.dumps({
              'status': 'complete',
              'url': url,
              'updated': job.updated.isoformat(),
          }))
    logging.debug('Results2Handler: job %s pending generation', job_id)
    if results2.ScheduleResults2Generation(job):
      return make_response(json.dumps({'status': 'pending'}))

    return make_response(json.dumps({'status': 'failed'}))

  except results2.Results2Error as e:
    return _MakePlainTextResponse(str(e), 400)


@cloud_metric.APIMetric("pinpoint", "/api/results2-serve")
def Results2ServeHandler(job_id):
  try:
    if request.args.get('access_token'):
      _CheckUser()
    try:
      job = job_module.JobFromId(job_id)
    except ValueError:
      return _MakePlainTextResponse('Invalid job id', 400)
    if not job:
      raise results2.Results2Error('Error: Unknown job %s' % job_id)

    if not job.completed:
      return _MakePlainTextResponse('Job incomplete', 404)

    html_content = results2.GetResults2FileContent(job)
    if not html_content:
      logging.error('Results2ServeHandler: content not found for job %s',
                    job_id)
      return _MakePlainTextResponse('Results not found', 404)

    html_bytes = _EnsureSandboxCompatibleHtml(html_content)
    logging.debug('Results2ServeHandler: serving %d bytes for job %s',
                  len(html_bytes), job_id)
    return Response(
        html_bytes,
        mimetype='text/html',
        headers={
            'Content-Security-Policy': _RESULTS2_SERVE_CSP,
            'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff',
        })

  except api_auth.NotLoggedInError as e:
    return _MakePlainTextResponse(str(e), 401)
  except api_auth.OAuthError as e:
    return _MakePlainTextResponse(str(e), 403)
  except api_request_handler.ForbiddenError as e:
    return _MakePlainTextResponse(str(e), 403)
  except results2.Results2Error as e:
    return _MakePlainTextResponse(str(e), 400)
  except Exception:  # pylint: disable=broad-except
    logging.exception('Unexpected error in Results2ServeHandler for job %s',
                      job_id)
    return _MakePlainTextResponse('Internal Server Error', 500)


@cloud_metric.APIMetric("pinpoint", "/api/generate-results2")
def Results2GeneratorHandler(job_id):
  try:
    try:
      job = job_module.JobFromId(job_id)
    except ValueError:
      return _MakePlainTextResponse('Invalid job id', 400)
    if not job:
      logging.debug('No job [%s]', job_id)
      raise results2.Results2Error('Error: Unknown job %s' % job_id)
    results2.GenerateResults2(job)
    return make_response('', 200)
  except results2.Results2Error as e:
    return _MakePlainTextResponse(str(e), 400)
