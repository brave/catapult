# Copyright 2016 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

import codecs
import json
import unittest
import os
import tempfile

from tracing_build import render_histograms_viewer
from six.moves import range


class ResultsRendererTest(unittest.TestCase):

  # Renamed between Python 2 and Python 3.
  try:
    assertCountEqual = unittest.TestCase.assertItemsEqual
  except AttributeError:
    pass

  def setUp(self):
    tmp = tempfile.NamedTemporaryFile(delete=False)
    tmp.close()
    self.output_file = tmp.name
    self.output_stream = codecs.open(self.output_file,
                                     mode='r+',
                                     encoding='utf-8')

  def GetOutputFileContent(self):
    self.output_stream.seek(0)
    return self.output_stream.read()

  def tearDown(self):
    self.output_stream.close()
    os.remove(self.output_file)

  def testBasic(self):
    value0 = {'foo': 0}
    value0_json = json.dumps(value0, separators=(',', ':'))

    render_histograms_viewer.RenderHistogramsViewer(
        [], self.output_stream, False)
    self.output_stream.seek(0)
    self.assertCountEqual([], render_histograms_viewer.ReadExistingResults(
        self.output_stream.read()))
    render_histograms_viewer.RenderHistogramsViewer(
        [value0], self.output_stream, False)
    self.output_stream.seek(0)
    self.assertCountEqual(
        [value0],
        render_histograms_viewer.ReadExistingResults(self.output_stream.read()))
    self.assertIn(value0_json, self.GetOutputFileContent())

  def testBasicWithSeparatorOften(self):
    data_list = [{'foo': i} for i in range(11)]
    render_histograms_viewer.RenderHistogramsViewer(
        [], self.output_stream, False)
    self.output_stream.seek(0)
    self.assertCountEqual([], render_histograms_viewer.ReadExistingResults(
        self.output_stream.read()))
    # Write payload, forcing a new chunk after ever single item
    render_histograms_viewer.RenderHistogramsViewer(
        data_list, self.output_stream, False, max_chunk_size_hint_bytes=1)
    self.output_stream.seek(0)
    self.assertCountEqual(
        data_list,
        render_histograms_viewer.ReadExistingResults(
            self.output_stream.read()))

    for data in data_list:
      data_json = json.dumps(data, separators=(',', ':'))
      self.assertIn(data_json, self.GetOutputFileContent())

  def testBasicWithSeparator(self):
    data_list = [{'foo': i} for i in range(11)]
    render_histograms_viewer.RenderHistogramsViewer(
        [], self.output_stream, False)
    self.output_stream.seek(0)
    self.assertCountEqual([], render_histograms_viewer.ReadExistingResults(
        self.output_stream.read()))
    # Write payload, forcing a new chunk after a few items
    item_json = json.dumps(data_list[2], separators=(',', ':'))
    render_histograms_viewer.RenderHistogramsViewer(
        data_list,
        self.output_stream,
        False,
        max_chunk_size_hint_bytes=len(item_json) * 3)
    self.output_stream.seek(0)
    self.assertCountEqual(
        data_list,
        render_histograms_viewer.ReadExistingResults(
            self.output_stream.read()))
    for data in data_list:
      data_json = json.dumps(data, separators=(',', ':'))
      self.assertIn(data_json, self.GetOutputFileContent())

  def testExistingResults(self):
    value0 = {'foo': 0}
    value0_json = json.dumps(value0, separators=(',', ':'))

    value1 = {'bar': 1}
    value1_json = json.dumps(value1, separators=(',', ':'))

    render_histograms_viewer.RenderHistogramsViewer(
        [value0], self.output_stream, False)
    render_histograms_viewer.RenderHistogramsViewer(
        [value1], self.output_stream, False)
    self.output_stream.seek(0)
    self.assertCountEqual(
        [value0, value1],
        render_histograms_viewer.ReadExistingResults(self.output_stream.read()))
    self.assertIn(value0_json, self.GetOutputFileContent())
    self.assertIn(value1_json, self.GetOutputFileContent())

  def testExistingResultsReset(self):
    value0 = {'foo': 0}
    value0_json = json.dumps(value0, separators=(',', ':'))

    value1 = {'bar': 1}
    value1_json = json.dumps(value1, separators=(',', ':'))

    render_histograms_viewer.RenderHistogramsViewer(
        [value0], self.output_stream, False)
    render_histograms_viewer.RenderHistogramsViewer(
        [value1], self.output_stream, True)
    self.output_stream.seek(0)
    self.assertCountEqual(
        [value1],
        render_histograms_viewer.ReadExistingResults(self.output_stream.read()))
    self.assertNotIn(value0_json, self.GetOutputFileContent())
    self.assertIn(value1_json, self.GetOutputFileContent())

  def testHtmlEscape(self):
    histogram = {'name': '<a><b>&c'}
    render_histograms_viewer.RenderHistogramsViewer(
        [histogram], self.output_stream, False)
    content = self.GetOutputFileContent()
    self.assertNotIn('<a><b>', content)
    self.assertIn(r'\u003ca\u003e\u003cb\u003e\u0026c', content)
    self.assertCountEqual(
        [histogram], render_histograms_viewer.ReadExistingResults(content))

  def testHtmlCommentDelimitersEscaped(self):
    first_batch = [
        {
            'name': 'metric_a',
            'diagnostics': {
                'labels': [
                    '--story-filter=x--></div>'
                    '<script>console.log(1)</script><!--'
                ],
            },
        },
        {'label': 'alt-close--!></div><span>text</span><!--'},
        {'label': 'abrupt-delimiter--><!-->end'},
        {'label': 'escaped-backslash\\-->end'},
    ]
    second_batch = [
        {'label': 'nested<!--comment-->value'},
    ]
    viewer_prefix = '<script>const viewerLoaded = true;</script>\n'
    render_histograms_viewer.RenderHistogramsViewer(
        list(first_batch),
        self.output_stream,
        False,
        vulcanized_html=viewer_prefix,
        max_chunk_size_hint_bytes=1)
    render_histograms_viewer.RenderHistogramsViewer(
        list(second_batch),
        self.output_stream,
        False,
        vulcanized_html=viewer_prefix)

    content = self.GetOutputFileContent()
    self.assertTrue(content.startswith(viewer_prefix))
    data_block = content[len(viewer_prefix):]
    self.assertNotIn('<script>', data_block)
    self.assertNotIn('--!>', data_block)
    self.assertNotIn('x-->', data_block)
    self.assertNotIn(r'\-->', data_block)
    self.assertNotIn('<!--comment', data_block)
    self.assertEqual(1, data_block.count('-->'))
    self.assertCountEqual(
        first_batch + second_batch,
        render_histograms_viewer.ReadExistingResults(content))

  def testEscapeHistogramDataInHtml(self):
    viewer_prefix = '<script>const viewerLoaded = true;</script>\n'
    item0 = {'name': 'item_0', 'label': 'a--></div><script>1</script><!--'}
    item1 = {'name': 'item_1', 'label': 'b--!>c--><!-->d&e'}

    render_histograms_viewer.RenderHistogramsViewer(
        [], self.output_stream, True, vulcanized_html=viewer_prefix)
    empty_escaped = self.GetOutputFileContent()
    self.assertIs(
        empty_escaped,
        render_histograms_viewer.EscapeHistogramDataInHtml(empty_escaped))

    render_histograms_viewer.RenderHistogramsViewer(
        [item0, item1],
        self.output_stream,
        True,
        vulcanized_html=viewer_prefix,
        max_chunk_size_hint_bytes=1)
    already_escaped = self.GetOutputFileContent()
    self.assertIs(
        already_escaped,
        render_histograms_viewer.EscapeHistogramDataInHtml(already_escaped))
    already_escaped_bytes = already_escaped.encode('utf-8')
    self.assertIs(
        already_escaped_bytes,
        render_histograms_viewer.EscapeHistogramDataInHtml(
            already_escaped_bytes))

    legacy_html = (
        viewer_prefix +
        '<div id="histogram-json-data" style="display:none;"><!--\n' +
        json.dumps(item0, separators=(',', ':')) +
        '\n--><!--\n' +
        json.dumps(item1, separators=(',', ':')) +
        '\n--></div>\n')
    escaped_str = render_histograms_viewer.EscapeHistogramDataInHtml(
        legacy_html)
    self.assertTrue(escaped_str.startswith(viewer_prefix))
    escaped_block = escaped_str[len(viewer_prefix):]
    self.assertNotIn('<script>', escaped_block)
    self.assertNotIn('--!>', escaped_block)
    self.assertIn('\n--><!--\n', escaped_block)
    self.assertCountEqual(
        [item0, item1],
        render_histograms_viewer.ReadExistingResults(escaped_str))

    escaped_bytes = render_histograms_viewer.EscapeHistogramDataInHtml(
        legacy_html.encode('utf-8'))
    self.assertEqual(escaped_str.encode('utf-8'), escaped_bytes)

    trailing_markup_html = legacy_html + '<script>console.log(2)</script>'
    escaped_trailing = render_histograms_viewer.EscapeHistogramDataInHtml(
        trailing_markup_html)
    self.assertNotIn('<script>', escaped_trailing[len(viewer_prefix):])
    self.assertTrue(escaped_trailing.endswith('\n--></div>\n'))

    truncated_html = (
        viewer_prefix +
        '<div id="histogram-json-data" style="display:none;"><!--\n' +
        json.dumps(item0, separators=(',', ':')))
    escaped_truncated = render_histograms_viewer.EscapeHistogramDataInHtml(
        truncated_html)
    self.assertNotIn('<script>', escaped_truncated[len(viewer_prefix):])
    self.assertTrue(escaped_truncated.endswith('\n--></div>\n'))
    self.assertCountEqual(
        [item0],
        render_histograms_viewer.ReadExistingResults(escaped_truncated))

    old_end_html = (
        viewer_prefix +
        '<div id="histogram-json-data" style="display:none;"><!--\n' +
        json.dumps(item0, separators=(',', ':')) +
        '\n--!></div>\n')
    escaped_old_end = render_histograms_viewer.EscapeHistogramDataInHtml(
        old_end_html)
    self.assertTrue(escaped_old_end.endswith('\n--!></div>\n'))
    self.assertCountEqual(
        [item0],
        render_histograms_viewer.ReadExistingResults(escaped_old_end))

    self.assertIs(
        viewer_prefix,
        render_histograms_viewer.EscapeHistogramDataInHtml(viewer_prefix))
