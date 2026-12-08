# Copyright 2018 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

from __future__ import print_function
from __future__ import division
from __future__ import absolute_import

from dashboard import update_test_suites
from dashboard.api import api_request_handler

# Suites that no longer exist in tools/perf but are still in the cached list.
# The cache only drops a suite after its TestMetadata is marked deprecated and
# /update_test_suites runs, and that cron job keeps timing out
# (crbug.com/352565578). Remove an entry once the cache no longer has it.
_RETIRED_TEST_SUITES = frozenset([
    # MinorMS/MinorMC variants (crbug.com/592555255).
    'jetstream2-minormc',
    'jetstream2-minorms',
    'jetstream2-nominorms',
    'octane-minormc',
    'octane-minorms',
    'octane-nominorms',
    'speedometer2-minormc',
    'speedometer2-minorms',
    'speedometer2-nominorms',
    'speedometer3-minorms',
    'speedometer3-nominorms',
])


def _CheckUser():
  pass


@api_request_handler.RequestHandlerDecoratorFactory(_CheckUser)
def TestSuitesPost():
  test_suites = update_test_suites.FetchCachedTestSuites2()
  if not test_suites:
    return test_suites
  return [s for s in test_suites if s not in _RETIRED_TEST_SUITES]
