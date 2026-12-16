"""Check parsing of structured responses and malformed JSON."""

import pytest

from core.production.content.text_generation.json_parser import (
    extract_json_array,
    extract_json_object,
    parse_json_response,
)


def test_parse_json_response_valid_object():
    data = parse_json_response('{"title": "Outline", "sections": []}')

    assert data == {"title": "Outline", "sections": []}


def test_parse_json_response_valid_array():
    data = parse_json_response('[{"id": "scene_001"}, {"id": "scene_002"}]')

    assert data == [{"id": "scene_001"}, {"id": "scene_002"}]


def test_parse_json_response_inside_markdown_fence():
    data = parse_json_response(
        """```json
{"title": "Outline"}
```"""
    )

    assert data == {"title": "Outline"}


def test_extract_json_object_with_text_before_and_after():
    data = extract_json_object('Here is the JSON: {"title": "Outline"} Thanks.')

    assert data == {"title": "Outline"}


def test_invalid_json_raises_value_error():
    with pytest.raises(ValueError, match="Preview:"):
        extract_json_array("[not valid json]")


def test_empty_text_raises_value_error():
    with pytest.raises(ValueError, match="empty"):
        parse_json_response("   ")
