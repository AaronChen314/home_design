"""Unit tests for progressive Schema disclosure (`hd schema [topic]`)."""

from __future__ import annotations

import json
import pytest

from hd.cli import main as cli_main
from hd.schema_inspect import TOPIC_SUMMARIES, inspect_schema_topic


def test_progressive_schema_outline_and_all_topics(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli_main(["schema"])
    assert rc == 0
    raw = capsys.readouterr().out
    assert len(raw.strip().splitlines()) < 25
    doc = json.loads(raw)
    assert doc["ok"] is True
    assert doc["topic"] == "outline"
    assert set(doc["topics"]) == set(TOPIC_SUMMARIES)

    for topic in TOPIC_SUMMARIES:
        rc_t = cli_main(["schema", topic])
        assert rc_t == 0
        t_out = capsys.readouterr().out
        assert len(t_out.strip().splitlines()) < 25, f"Topic '{topic}' exceeded 25-line stdout limit"
        t_doc = json.loads(t_out)
        assert t_doc["ok"] is True
        assert t_doc["topic"] == topic
        if topic == "style_channels":
            assert set(t_doc["channels"]) == {"wall", "ceiling", "floor", "wood", "stone", "metal", "fabric"}
            assert "neutral_studio" in t_doc["builtin_palettes"]
        else:
            assert len(t_doc["models"]) >= 1
            if topic == "millwork_lod200":
                assert "wall_cabinet" in t_doc["item_symbols"]


def test_schema_unknown_topic_fails_loud() -> None:
    with pytest.raises(ValueError, match="Unknown schema topic"):
        inspect_schema_topic("nonexistent_topic_xyz")
