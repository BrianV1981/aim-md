"""TDD test suite for A.I.M. Ecosystem Media Bridge (aim-recorder Schema v2.1 + MMS + HTTP Range)."""

from __future__ import annotations

import hashlib
import json
import struct
import wave
from pathlib import Path
from fastapi.testclient import TestClient

from aim_md.main import create_app
from aim_md.media_bridge import MediaBridge
from aim_md.vault_fs import PathContainmentError, VaultFS


def _write_mini_wav(path: Path, duration_ms: int = 250) -> str:
    sample_rate = 8000
    num_frames = int(sample_rate * (duration_ms / 1000.0))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = b"".join(struct.pack("<h", (i % 64) * 200) for i in range(num_frames))
        wf.writeframes(frames)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_aim_recorder_v2_1_sidecar_bookmarks_photos_geotag_and_provenance(tmp_path: Path) -> None:
    vault = tmp_path / "media_vault"
    rec_dir = vault / "Recordings"
    props_dir = rec_dir / ".props"
    media_dir = props_dir / "media"
    media_dir.mkdir(parents=True)
    (vault / "mms").mkdir(parents=True)

    stem = "memo_20261228-143000_field_inspection"
    audio_path = rec_dir / f"{stem}.wav"
    audio_sha = _write_mini_wav(audio_path)

    # Evidence bookmark photo attachment + MMS photo strip image
    photo_1 = media_dir / f"{stem}_14200.jpg"
    photo_1.write_bytes(b"\xff\xd8\xff\xe0FAKE_JPEG_EVIDENCE\xff\xd9")
    (vault / "mms" / "mms_jobsite_01.jpg").write_bytes(b"\xff\xd8\xff\xe0MMS_1\xff\xd9")

    sidecar_payload = {
        "schema_version": "2.1",
        "recorder": "aim-recorder",
        "recorder_version": "1.1.0",
        "source_type": "memo",
        "direction": "memo",
        "contact_name": "Site Alpha",
        "started_at_iso": "2026-12-28T14:30:00Z",
        "duration_ms": 95000,
        "codec": "flac_lossless",
        "bitrate_bps": 512000,
        "sample_rate_hz": 32000,
        "audio_source": "VOICE_RECOGNITION",
        "dsp_agc_db": 14,
        "sha256": audio_sha,
        "location": {
            "lat": 42.3601,
            "lon": -71.0589,
            "accuracy_m": 6.2,
            "label": "Boston Substation",
        },
        "provenance": {
            "chain_seq": 7,
            "prev_sha256": "a" * 64,
            "chain_hash": "b" * 64,
        },
        "bookmarks": [
            {
                "offset_ms": 14200,
                "label": "Main panel thermal reading",
                "created_at_iso": "2026-12-28T14:30:14Z",
                "attachment": f".props/media/{stem}_14200.jpg",
            },
            {
                "offset_ms": 48500,
                "label": "Follow-up parts order",
            },
        ],
        "notes": "Breaker #4 requires replacement",
    }
    (props_dir / f"{stem}.json").write_text(json.dumps(sidecar_payload), encoding="utf-8")

    fs = VaultFS(vault)
    bridge = MediaBridge(fs)

    # Resolve by bare filename (Obsidian ![[memo_...wav]] style from Daily Notes/2026-12-28.md)
    info = bridge.inspect_media(f"{stem}.wav", source_note_path="Daily Notes/2026-12-28.md")
    assert info["kind"] == "audio"
    assert info["path"] == f"Recordings/{stem}.wav"
    assert info["sidecar"] is not None
    sc = info["sidecar"]
    assert sc["schema_version"] == "2.1"
    assert sc["integrity_verified"] is True
    assert sc["location"]["label"] == "Boston Substation"
    assert sc["provenance"]["chain_seq"] == 7
    assert len(sc["bookmarks"]) == 2
    assert sc["bookmarks"][0]["offset_ms"] == 14200
    assert sc["bookmarks"][0]["photo_path"] == f"Recordings/.props/media/{stem}_14200.jpg"

    # MMS image resolution
    mms_info = bridge.inspect_media("mms_jobsite_01.jpg")
    assert mms_info["kind"] == "image"
    assert mms_info["path"] == "mms/mms_jobsite_01.jpg"

    # Path traversal blocked strictly
    try:
        bridge.resolve_media_path("../../outside.wav")
        assert False, "Expected PathContainmentError"
    except PathContainmentError:
        pass


def test_http_range_byte_streaming_and_phase2_api_routes(tmp_path: Path) -> None:
    cfg_path = tmp_path / "aim-md.yaml"
    vault = tmp_path / "api_media_vault"
    rec_dir = vault / "Recordings"
    rec_dir.mkdir(parents=True)
    audio_file = rec_dir / "call_sample.wav"
    _write_mini_wav(audio_file, duration_ms=300)

    (vault / "Board.md").write_text(
        "---\nkanban-plugin: basic\n---\n## Todo\n- [ ] Task One\n\n## Done\n- [x] Task Zero\n",
        encoding="utf-8",
    )

    app = create_app(config_path=cfg_path, default_vault_path=vault)
    with TestClient(app, headers={"Authorization": f"Bearer {app.state.api_token}"}) as client:
        vid = client.get("/api/health").json()["active_vault_id"]

        # Verify HTTP 206 Partial Content Range streaming for instant <audio> bookmark seeking
        range_res = client.get(
            f"/api/vaults/{vid}/media/raw",
            params={"path": "call_sample.wav"},
            headers={"Range": "bytes=0-63"},
        )
        assert range_res.status_code == 206
        assert range_res.headers["Accept-Ranges"] == "bytes"
        assert range_res.headers["Content-Range"].startswith("bytes 0-63/")
        assert len(range_res.content) == 64

        # Verify Query endpoint
        q_res = client.post(
            f"/api/vaults/{vid}/query",
            json={"query": "view: table\nfields: [title, path]", "syntax": "aim-query"},
        )
        assert q_res.status_code == 200
        assert q_res.json()["rows"][0]["path"] == "Board.md"

        # Verify Kanban read + move endpoints
        kb = client.get(f"/api/vaults/{vid}/kanban", params={"path": "Board.md"})
        assert kb.status_code == 200
        card_line = kb.json()["columns"][0]["cards"][0]["line_number"]

        mv = client.post(
            f"/api/vaults/{vid}/kanban/move",
            json={
                "path": "Board.md",
                "card_line_number": card_line,
                "target_column_index": 1,
                "target_position": 0,
                "expected_etag": kb.json()["etag"],
            },
        )
        assert mv.status_code == 200
        assert len(mv.json()["columns"][0]["cards"]) == 0
        assert len(mv.json()["columns"][1]["cards"]) == 2
