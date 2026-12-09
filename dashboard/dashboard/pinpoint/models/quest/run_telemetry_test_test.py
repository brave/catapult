# Copyright 2018 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

from __future__ import print_function
from __future__ import division
from __future__ import absolute_import

import unittest
from unittest import mock

from dashboard.pinpoint.models.change import change as change_module
from dashboard.pinpoint.models.change import commit
from dashboard.pinpoint.models.quest import run_performance_test
from dashboard.pinpoint.models.quest import run_telemetry_test
from dashboard.pinpoint.models.quest import run_test_test

_BASE_ARGUMENTS = {
    'swarming_server': 'server',
    'dimensions': run_test_test.DIMENSIONS,
    'benchmark': 'speedometer',
    'browser': 'release',
}
_COMBINED_DEFAULT_EXTRA_ARGS = (
    run_telemetry_test._DEFAULT_EXTRA_ARGS +
    run_performance_test._DEFAULT_EXTRA_ARGS)
_BASE_EXTRA_ARGS = [
    '-d',
    '--benchmarks',
    'speedometer',
    '--pageset-repeat',
    '1',
    '--browser',
    'release',
] + _COMBINED_DEFAULT_EXTRA_ARGS
_TELEMETRY_COMMAND = [
    'luci-auth', 'context', '--', 'vpython3', '../../testing/test_env.py',
    '../../testing/scripts/run_performance_tests.py',
    '../../tools/perf/run_benchmark'
]
_BASE_SWARMING_TAGS = {}


class StartTest(unittest.TestCase):

  def testStart(self):
    quest = run_telemetry_test.RunTelemetryTest('server',
                                                run_test_test.DIMENSIONS,
                                                ['arg'], _BASE_SWARMING_TAGS,
                                                _TELEMETRY_COMMAND,
                                                'out/Release')
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    change.base_commit.AsDict = mock.MagicMock(
        return_value={'commit_position': 999999})
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(execution._extra_args,
                     ['arg', '--results-label', mock.ANY])
    self.assertIn('vpython3', execution.command)

  def testSwarmingTags(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    change.base_commit.AsDict = mock.MagicMock(
        return_value={'commit_position': 675460})
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(execution._swarming_tags, {
        'benchmark': 'speedometer',
        'change': str(change),
        'hasfilter': '0'
    })

  def testSwarmingTagsWithStoryFilter(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    arguments['story'] = 'sfilter'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    change.base_commit.AsDict = mock.MagicMock(
        return_value={'commit_position': 675460})
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(
        execution._swarming_tags, {
            'benchmark': 'speedometer',
            'change': str(change),
            'hasfilter': '1',
            'storyfilter': 'sfilter'
        })

  def testExtraArgsInChange(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    arguments['story'] = 'sfilter'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    change.base_commit.AsDict = mock.MagicMock(
        return_value={'commit_position': 675460})
    change.change_label = mock.MagicMock(return_value='base')
    type(change).change_args = mock.PropertyMock(
        return_value=['--extra-browser-args'])
    with mock.patch(
        'dashboard.pinpoint.models.quest.run_test.RunTest._Start',
        wraps=quest._Start) as internal_start:
      execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
      call_args = internal_start.call_args[0][3]
      self.assertIn('--extra-browser-args', call_args)
    self.assertEqual(
        execution._swarming_tags, {
            'benchmark': 'speedometer',
            'change': str(change),
            'hasfilter': '1',
            'storyfilter': 'sfilter'
        })

  def testSwarmingTagsWithStoryFilter_RevMissingCommitPosition(self):
    """Reproduce crbug/1051943."""
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    arguments['story'] = 'sfilter'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    # No 'commit_position' property in base_commit.
    change.base_commit.AsDict = mock.MagicMock(return_value={})
    with mock.patch(
        'dashboard.pinpoint.models.quest.run_test.RunTest._Start',
        wraps=quest._Start):
      quest.Start(change, 'https://isolate.server', 'isolate hash')

  def testSwarmingTagsWithStoryTagFilter(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    arguments['story_tags'] = 'tfilter'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.base_commit = mock.MagicMock(spec=commit.Commit)
    change.base_commit.AsDict = mock.MagicMock(
        return_value={'commit_position': 675460})
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(
        execution._swarming_tags, {
            'benchmark': 'speedometer',
            'change': str(change),
            'hasfilter': '1',
            'tagfilter': 'tfilter'
        })

  def testNotificationEmbedderCrossbench(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'notification.embedder.crossbench'
    arguments['browser'] = 'android-webview-standalone-google-bundle'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.commits = ()
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(execution._extra_args, [
        '--benchmark-display-name=notification.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=android-webview-standalone-google-bundle',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS + [
        '--results-label',
        str(change),
        '--wpr=crossbench_android_embedder_000.wprgo',
        '--skip-wpr-script-injection',
        '--embedder=../../clank/android_webview/tools/crossbench_config/'
        'cipd/arm64/Velvet_arm64.apk',
        '--splashscreen=skip',
        '--cuj-config=../../third_party/crossbench/config/team/woa/'
        'notification_cuj_config.hjson',
        '--probe-config=../../clank/android_webview/tools/'
        'crossbench_config/agsa_probe_config.hjson',
        '--repetitions=50',
        '--cool-down-threshold=moderate',
        '--http-request-timeout=2s',
        '--ignore-partial-failures',
        '--embedder-process-name=googleapp',
        '--embedder-setup-command-config=../../clank/android_webview/'
        'tools/crossbench_config/agsa_setup_config.hjson',
        '--embedder-drop-caches',
        '--android-action=android.intent.action.WEB_SEARCH',
        '--android-extras=query=weather',
    ])
    self.assertEqual(execution.execution_timeout_secs, 5400)

  def testJsBridgeEmbedderCrossbench(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'js_bridge.embedder.crossbench'
    arguments['browser'] = 'android-webview-standalone-google-bundle'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.commits = ()
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(execution._extra_args, [
        '--benchmark-display-name=js_bridge.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=android-webview-standalone-google-bundle',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS + [
        '--results-label',
        str(change),
        '--embedder=webview_embedder',
        '--splashscreen=skip',
        '--probe-config=../../third_party/crossbench/config/team/woa/'
        'wv_shell_memory.probe.config.hjson',
        '--cuj-config=../../third_party/crossbench/config/team/woa/'
        'js_bridge_cuj_config.hjson',
        '--android-activity=JsBridgeActivity',
        '--repetitions=25',
        '--cool-down-threshold=moderate',
    ])
    self.assertEqual(execution.execution_timeout_secs, 5400)

  def testP90EmbedderCrossbench(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'p90.embedder.crossbench'
    arguments['browser'] = 'android-webview-standalone-google-bundle'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)
    change = mock.MagicMock(spec=change_module.Change)
    change.commits = ()
    execution = quest.Start(change, 'https://isolate.server', 'isolate hash')
    self.assertEqual(execution._extra_args, [
        '--benchmark-display-name=p90.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=android-webview-standalone-google-bundle',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS + [
        '--results-label',
        str(change),
        '--wpr=crossbench_android_embedder_002.wprgo',
        '--wpr-network-speed=3G-slow',
        '--skip-wpr-script-injection',
        '--embedder=../../clank/android_webview/tools/crossbench_config/'
        'cipd/arm64/Velvet_arm64.apk',
        '--splashscreen=skip',
        '--cuj-config=../../third_party/crossbench/config/team/woa/'
        'embedder_cuj_config.hjson',
        '--probe-config=../../clank/android_webview/tools/'
        'crossbench_config/agsa_probe_config.hjson',
        '--repetitions=50',
        '--cool-down-threshold=moderate',
        '--http-request-timeout=2s',
        '--ignore-partial-failures',
        '--embedder-process-name=googleapp',
        '--embedder-setup-command-config=../../clank/android_webview/'
        'tools/crossbench_config/agsa_p90_setup_config.hjson',
        '--embedder-teardown-command-config=../../third_party/crossbench/'
        'config/team/woa/teardown_memeater.hjson',
        '--embedder-drop-caches',
    ])
    self.assertEqual(execution.execution_timeout_secs, 5400)


class FromDictTest(unittest.TestCase):

  def testMinimumArguments(self):
    quest = run_telemetry_test.RunTelemetryTest.FromDict(_BASE_ARGUMENTS)
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, _BASE_EXTRA_ARGS,
        _BASE_SWARMING_TAGS, _TELEMETRY_COMMAND, 'out/Release')
    self.assertEqual(quest, expected)

  def testAllArguments(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['story'] = 'http://www.fifa.com/'
    arguments['story_tags'] = 'tag1,tag2'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmarks',
        'speedometer',
        '--story-filter',
        '^http...www.fifa.com.$',
        '--story-tag-filter',
        'tag1,tag2',
        '--pageset-repeat',
        '1',
        '--browser',
        'release',
    ] + _COMBINED_DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, _BASE_SWARMING_TAGS,
        _TELEMETRY_COMMAND, 'out/Release')
    self.assertEqual(quest, expected)

  def testMissingBenchmark(self):
    arguments = dict(_BASE_ARGUMENTS)
    del arguments['benchmark']
    with self.assertRaises(TypeError):
      run_telemetry_test.RunTelemetryTest.FromDict(arguments)

  def testMissingBrowser(self):
    arguments = dict(_BASE_ARGUMENTS)
    del arguments['browser']
    with self.assertRaises(TypeError):
      run_telemetry_test.RunTelemetryTest.FromDict(arguments)

  def testWebview(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['browser'] = 'android-webview'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '-d',
        '--benchmarks',
        'speedometer',
        '--pageset-repeat',
        '1',
        '--browser',
        'android-webview',
    ] + _COMBINED_DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, _BASE_SWARMING_TAGS,
        _TELEMETRY_COMMAND, 'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbench(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'speedometer3.crossbench'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=speedometer3.crossbench',
        '--benchmarks=speedometer_3',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, _BASE_SWARMING_TAGS,
        _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchNotificationEmbedder(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'notification.embedder.crossbench'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=notification.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'notification.embedder.crossbench',
            'hasfilter': '0'
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchDefaultStory(self):
    # Single-story crossbench benchmarks upload their story as 'default'.
    # Pinpoint must not pass --stories=default because non-SubStoryBenchmark
    # suites do not register --stories, and Press benchmarks rely on Story:
    # default while passing --stories=<SubStory> via extra_test_args.
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'speedometer3.crossbench'
    arguments['story'] = 'default'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=speedometer3.crossbench',
        '--benchmarks=speedometer_3',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args,
        {'benchmark': 'speedometer3.crossbench',
         'hasfilter': '1',
         'storyfilter': 'default'},
        _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchPrefixedStory(self):
    # web_power labels its stories '<crossbench benchmark name>-<story>' on
    # the dashboard; cb.py's --stories wants the unprefixed name.
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'web_power.crossbench'
    arguments['story'] = 'web-power-page-load-cnn'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=web_power.crossbench',
        '--benchmarks=web-power',
        '--repetitions=1',
        '--stories=page-load-cnn',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args,
        {'benchmark': 'web_power.crossbench',
         'hasfilter': '1',
         'storyfilter': 'web-power-page-load-cnn'},
        _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchWebPowerRequiresSpecificStory(self):
    for story in (None, '', 'default'):
      arguments = dict(_BASE_ARGUMENTS)
      arguments['benchmark'] = 'web_power.crossbench'
      if story is not None:
        arguments['story'] = story
      with self.assertRaises(ValueError):
        run_telemetry_test.RunTelemetryTest.FromDict(arguments)

  def testCrossbenchEmbedderSkipsStoriesArg(self):
    # *.embedder.crossbench trace_processor metrics carry per-CUJ story names on
    # the dashboard, which ReadValue needs in arguments['story'], but cb.py
    # embedder configures its scenario via --cuj-config and rejects --stories.
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'embedder.crossbench'
    arguments['story'] = 'agsa-simple'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-simple',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-simple',
        })
    self.assertEqual(arguments['story'], 'agsa-simple')

  def testCrossbenchGmaEmbedderSkipsStoriesArg(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'gma.embedder.crossbench'
    arguments['story'] = 'gma-test-app-init-and-load-interstitial-again'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=gma.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'gma.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'gma-test-app-init-and-load-interstitial-again',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'gma.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'gma-test-app-init-and-load-interstitial-again',
        })
    self.assertEqual(arguments['story'],
                     'gma-test-app-init-and-load-interstitial-again')

  def testCrossbenchShellEmbedderSkipsStoriesArg(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'shell.embedder.crossbench'
    arguments['story'] = 'staggered-wv-startup'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=shell.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'shell.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'staggered-wv-startup',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'shell.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'staggered-wv-startup',
        })
    self.assertEqual(arguments['story'], 'staggered-wv-startup')

  def testCrossbenchNotificationEmbedderSkipsStoriesArg(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'notification.embedder.crossbench'
    arguments['story'] = 'agsa-notification'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=notification.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'notification.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-notification',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'notification.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-notification',
        })
    self.assertEqual(arguments['story'], 'agsa-notification')

  def testCrossbenchJsBridgeEmbedder(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'js_bridge.embedder.crossbench'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=js_bridge.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'js_bridge.embedder.crossbench',
            'hasfilter': '0',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchJsBridgeEmbedderSkipsStoriesArg(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'js_bridge.embedder.crossbench'
    arguments['story'] = 'js-bridge-memory'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=js_bridge.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'js_bridge.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'js-bridge-memory',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'js_bridge.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'js-bridge-memory',
        })
    self.assertEqual(arguments['story'], 'js-bridge-memory')

  def testCrossbenchP90Embedder(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'p90.embedder.crossbench'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=p90.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'p90.embedder.crossbench',
            'hasfilter': '0',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchP90EmbedderSkipsStoriesArg(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'p90.embedder.crossbench'
    arguments['story'] = 'agsa-simple'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=p90.embedder.crossbench',
        '--benchmarks=embedder',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'p90.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-simple',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
    self.assertEqual(
        quest._swarming_tags, {
            'benchmark': 'p90.embedder.crossbench',
            'hasfilter': '1',
            'storyfilter': 'agsa-simple',
        })
    self.assertEqual(arguments['story'], 'agsa-simple')

  def testCrossbenchBrowserStartupWithStory(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'browser_startup.crossbench'
    arguments['story'] = 'newtab_startup'

    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=browser_startup.crossbench',
        '--benchmarks=browser-startup',
        '--stories=newtab_startup',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'browser_startup.crossbench',
            'hasfilter': '1',
            'storyfilter': 'newtab_startup',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchScrolling(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'scrolling.crossbench'
    arguments['story'] = 'default'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=scrolling.crossbench',
        '--benchmarks=web-power-scroll',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'scrolling.crossbench',
            'hasfilter': '1',
            'storyfilter': 'default',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)

  def testCrossbenchScrollingPrefixedStory(self):
    arguments = dict(_BASE_ARGUMENTS)
    arguments['benchmark'] = 'scrolling.crossbench'
    arguments['story'] = 'web-power-scroll-cnn'
    quest = run_telemetry_test.RunTelemetryTest.FromDict(arguments)

    extra_args = [
        '--benchmark-display-name=scrolling.crossbench',
        '--benchmarks=web-power-scroll',
        '--stories=cnn',
        '--browser=release',
    ] + run_performance_test._DEFAULT_EXTRA_ARGS
    expected = run_telemetry_test.RunTelemetryTest(
        'server', run_test_test.DIMENSIONS, extra_args, {
            'benchmark': 'scrolling.crossbench',
            'hasfilter': '1',
            'storyfilter': 'web-power-scroll-cnn',
        }, _TELEMETRY_COMMAND[:-1] + ['../../third_party/crossbench/cb.py'],
        'out/Release')
    self.assertEqual(quest, expected)
