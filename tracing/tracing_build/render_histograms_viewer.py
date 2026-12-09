# Copyright 2016 The Chromium Authors. All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file.

import json
import logging
import re

_DATA_START = '<div id="histogram-json-data" style="display:none;"><!--'
_DATA_SEPARATOR = '--><!--'
_DATA_END_OLD = '--!></div>'
_DATA_END = '--></div>'

DATA_START_BYTES = _DATA_START.encode('utf-8')
_DATA_SEPARATOR_BYTES = _DATA_SEPARATOR.encode('utf-8')
_DATA_END_OLD_BYTES = _DATA_END_OLD.encode('utf-8')
_DATA_END_BYTES = _DATA_END.encode('utf-8')
_ASCII_WHITESPACE = ' \t\r\n\f\v'
_ASCII_WHITESPACE_BYTES = b' \t\r\n\f\v'


def _EscapeJsonForHtmlComment(hist_json):
  """Escapes HTML-significant characters using standard JSON unicode escapes."""
  return (hist_json.replace('&', '\\u0026')
          .replace('<', '\\u003c')
          .replace('>', '\\u003e'))


def EscapeHistogramDataInHtml(results_html):
  """Ensures histogram JSON inside an HTML viewer cannot close its comment.

  Args:
    results_html: str or bytes of a rendered Histograms viewer.

  Returns:
    The same type as results_html with '&', '<' and '>' inside the histogram
    data block replaced by JSON unicode escapes. If nothing needs escaping,
    results_html itself is returned. A missing end tag is appended.
  """
  if not results_html:
    return results_html

  is_bytes = isinstance(results_html, bytes)
  if is_bytes:
    data_start = DATA_START_BYTES
    sep = b'\n' + _DATA_SEPARATOR_BYTES
    end_tag = b'\n' + _DATA_END_BYTES
    end_tag_old = b'\n' + _DATA_END_OLD_BYTES
    amp, lt, gt = b'&', b'<', b'>'
    amp_esc, lt_esc, gt_esc = b'\\u0026', b'\\u003c', b'\\u003e'
    newline = b'\n'
    whitespace = _ASCII_WHITESPACE_BYTES
  else:
    data_start = _DATA_START
    sep = '\n' + _DATA_SEPARATOR
    end_tag = '\n' + _DATA_END
    end_tag_old = '\n' + _DATA_END_OLD
    amp, lt, gt = '&', '<', '>'
    amp_esc, lt_esc, gt_esc = '\\u0026', '\\u003c', '\\u003e'
    newline = '\n'
    whitespace = _ASCII_WHITESPACE

  start = results_html.find(data_start)
  if start < 0:
    return results_html
  body_start = start + len(data_start)

  trimmed_end = len(results_html)
  while (trimmed_end > body_start and
         results_html[trimmed_end - 1:trimmed_end] in whitespace):
    trimmed_end -= 1

  end = -1
  if (trimmed_end - body_start >= len(end_tag) and
      results_html.endswith(end_tag, body_start, trimmed_end)):
    end = trimmed_end - len(end_tag)
  elif (trimmed_end - body_start >= len(end_tag_old) and
        results_html.endswith(end_tag_old, body_start, trimmed_end)):
    end = trimmed_end - len(end_tag_old)

  missing_end_tag = end < 0
  if missing_end_tag:
    end = len(results_html)

  sep_count = results_html.count(sep, body_start, end)
  if (not missing_end_tag and
      results_html.count(amp, body_start, end) == 0 and
      results_html.count(lt, body_start, end) == sep_count and
      results_html.count(gt, body_start, end) == sep_count):
    return results_html

  chunks = results_html[body_start:end].split(sep)
  escaped_chunks = [
      chunk.replace(amp, amp_esc).replace(lt, lt_esc).replace(gt, gt_esc)
      for chunk in chunks
  ]
  suffix = (end_tag + newline) if missing_end_tag else results_html[end:]
  return results_html[:body_start] + sep.join(escaped_chunks) + suffix


def ExtractJSON(results_html):
  results = []
  flags = re.MULTILINE | re.DOTALL
  start = re.search("^%s" % re.escape(_DATA_START), results_html, flags)
  if start is None:
    logging.warning('Could not find histogram data start: %s', _DATA_START)
    return []
  pattern = '^((%s|%s)|(.*?))$' % (re.escape(_DATA_END_OLD),
                                   re.escape(_DATA_END))
  # Find newlines and parse each line as separate JSON data.
  for match in re.compile(pattern, flags).finditer(results_html, start.end()+1):
    try:
      # Check if the end tag in group(2) got a match.
      if match.group(2):
        return results
      payload = match.group(3)
      if payload == _DATA_SEPARATOR:
        continue
      results.append(json.loads(payload))
    except ValueError:
      logging.warning(
          'Found existing results json, but failed to parse it: %s',
          match.group(1))
      return []
  return results


def ReadExistingResults(results_html):
  if not results_html:
    return []

  histogram_dicts = ExtractJSON(results_html)

  if not histogram_dicts:
    logging.warning('Failed to extract previous results from HTML output')
  return histogram_dicts


def RenderHistogramsViewer(histogram_dicts, output_stream, reset_results=False,
                           vulcanized_html='',
                           max_chunk_size_hint_bytes=100000000):
  """Renders a Histograms viewer to output_stream containing histogram_dicts.

  Requires a Histograms viewer to have already been vulcanized.
  The vulcanized viewer can be provided either as a string or a file.

  Args:
    histogram_dicts: list of dictionaries containing Histograms.
    output_stream: file-like stream to read existing results and write HTML.
    reset_results: whether to drop existing results.
    vulcanized_html: HTML string of vulcanized histograms viewer.
  """
  output_stream.seek(0)

  if not reset_results:
    results_html = output_stream.read()
    output_stream.seek(0)
    histogram_dicts += ReadExistingResults(results_html)

  output_stream.write(vulcanized_html)
  # Put all the serialized histograms nodes inside an html comment to avoid
  # unnecessary stress on html parsing and avoid creating throw-away dom nodes.
  output_stream.write(_DATA_START)

  chunk_size = 0
  for histogram in histogram_dicts:
    output_stream.write('\n')
    # Escape HTML-significant characters so serialized strings cannot terminate
    # the enclosing HTML comment while remaining valid JSON.
    hist_json = _EscapeJsonForHtmlComment(
        json.dumps(histogram, separators=(',', ':')))
    output_stream.write(hist_json)
    chunk_size += len(hist_json) + 1
    # Start a new comment after {max_chunk_size_hint_bytes} to avoid hitting
    # V8's max string length. Each comment can be read as individual string.
    if chunk_size > max_chunk_size_hint_bytes:
      output_stream.write('\n%s' % _DATA_SEPARATOR)
      chunk_size = 0
  output_stream.write('\n%s\n' % _DATA_END)

  # If the output file already existed and was longer than the new contents,
  # discard the old contents after this point.
  output_stream.truncate()
