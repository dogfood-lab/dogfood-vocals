"""Tests for dogfood_vocals.study_runner (Sprint 26)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import wave

import numpy as np
import pytest

from dogfood_vocals.cli import main as dv_main
from dogfood_vocals.study_runner import (
    _compute_dynamic_swell_db,
    _compute_pitch_stability_and_scoop,
    _detect_breath_markers,
    _segment_phrases,
    profile_wav_to_contour_summary,
    run_reference_study,
)
from vocal_critic.pattern_db import PatternDatabase


def _write_synth_vocal_wav(
    path: Path,
    *,
    sr: int = 16000,
    base_hz: float = 220.0,
    vib_cents: float = 32.0,
    vib_rate_hz: float = 5.4,
    n_phrases: int = 4,
    phrase_sec: float = 1.2,
    gap_sec: float = 0.25,
) -> Path:
    """Synthesize a clean multi-phrase vocal-like WAV with vibrato and swell."""
    chunks: list[np.ndarray] = []
    for i in range(n_phrases):
        n_samp = int(round(phrase_sec * sr))
        t = np.arange(n_samp, dtype=np.float64) / float(sr)
        # Gradual vibrato bloom after 30% of phrase + gentle dynamic swell.
        bloom = np.clip((t - 0.25 * phrase_sec) / (0.3 * phrase_sec), 0.0, 1.0)
        freq = base_hz * (1.0 + 0.02 * i) * np.power(
            2.0, (vib_cents * bloom * np.sin(2.0 * np.pi * vib_rate_hz * t)) / 1200.0
        )
        phase = 2.0 * np.pi * np.cumsum(freq) / float(sr)
        env = np.sin(np.pi * np.linspace(0.0, 1.0, n_samp)) ** 0.7
        sig = 0.45 * env * (np.sin(phase) + 0.35 * np.sin(2.0 * phase) + 0.15 * np.sin(3.0 * phase))
        chunks.append(sig)
        if gap_sec > 0.0 and i < n_phrases - 1:
            n_gap = int(round(gap_sec * sr))
            chunks.append(np.zeros(n_gap, dtype=np.float64))

    full = np.concatenate(chunks)
    pcm = np.clip(full * 32767.0, -32768.0, 32767.0).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def test_profile_wav_to_contour_summary_and_helpers(tmp_path: Path) -> None:
    wav_path = _write_synth_vocal_wav(tmp_path / "rec1.wav", base_hz=220.0, vib_cents=34.0)
    summary = profile_wav_to_contour_summary(
        wav_path,
        recording_id="rec_01",
        title="Wayfaring Stranger",
        license_tag="Public Domain",
        n_phrases=4,
        performer="Singer A",
    )
    assert summary.recording_id == "rec_01"
    assert summary.performer == "Singer A"
    assert len(summary.phrases) == 4
    assert all(p.phrase_index == i for i, p in enumerate(summary.phrases))
    assert any(p.rms_swell_db >= 0.0 for p in summary.phrases)

    # Edge-case helper coverage
    assert _segment_phrases(np.array([], dtype=np.float64), 16000, 2) == [(0, 0), (0, 0)]
    assert _segment_phrases(np.ones(1000, dtype=np.float64), 16000, 1) == [(0, 1000)]
    with pytest.raises(ValueError, match="n_phrases"):
        _segment_phrases(np.ones(100, dtype=np.float64), 16000, 0)

    # Equal-slice fallback when there are no silence gaps
    continuous = np.sin(2.0 * np.pi * 220.0 * np.arange(32000) / 16000.0)
    eq_spans = _segment_phrases(continuous, 16000, 4)
    assert len(eq_spans) == 4

    assert _compute_pitch_stability_and_scoop(np.array([0.0, np.nan])) == (0.0, 0.0)
    assert _compute_dynamic_swell_db(np.zeros(100, dtype=np.float64), 16000)[1] == 0.0
    assert _compute_dynamic_swell_db(np.zeros(8000, dtype=np.float64), 16000)[1] == 0.0
    assert _detect_breath_markers(np.zeros(100, dtype=np.float64), 16000) == (0, ())
    assert _detect_breath_markers(np.zeros(8000, dtype=np.float64), 16000) == (0, ())

    # Synthetic breath pocket between two active regions
    sr = 16000
    loud = np.ones(int(0.4 * sr), dtype=np.float64) * 0.4
    breath = np.ones(int(0.16 * sr), dtype=np.float64) * 0.012
    tail = np.ones(int(0.16 * sr), dtype=np.float64) * 0.012
    with_breath = np.concatenate([loud, breath, loud, tail])
    b_count, b_times = _detect_breath_markers(with_breath, sr)
    assert b_count >= 1
    assert all(0.0 <= t <= 1.0 for t in b_times)


def test_run_reference_study_two_and_three_wavs_with_db_import(tmp_path: Path) -> None:
    w1 = _write_synth_vocal_wav(tmp_path / "r1.wav", base_hz=220.0, vib_cents=28.0)
    w2 = _write_synth_vocal_wav(tmp_path / "r2.wav", base_hz=233.0, vib_cents=34.0)
    w3 = _write_synth_vocal_wav(tmp_path / "r3.wav", base_hz=247.0, vib_cents=38.0)

    # Reject < 2 recordings
    with pytest.raises(ValueError, match="at least 2"):
        run_reference_study(
            "REF-003",
            [{"wav_path": str(w1), "recording_id": "r1", "title": "Singer A"}],
            tmp_path / "out_bad",
        )

    # Reject invalid recording entry type
    with pytest.raises(ValueError, match="RecordingContourSummary"):
        run_reference_study("REF-003", ["bad", "entry"], tmp_path / "out_bad2")  # type: ignore[list-item]

    # 2-WAV run without DB
    res2 = run_reference_study(
        "REF-003",
        [
            {"wav_path": str(w1), "recording_id": "r1", "title": "Singer A"},
            {"wav_path": str(w2), "recording_id": "r2", "title": "Singer B"},
        ],
        tmp_path / "out2",
        song_title="Wayfaring Stranger",
    )
    assert res2["n_recordings"] == 2
    assert res2["n_candidates"] >= 1
    assert res2["imported_count"] == 0
    assert Path(res2["contours_path"]).exists()
    assert Path(res2["candidates_path"]).exists()
    assert Path(res2["report_path"]).exists()

    # 3-WAV run with SQLite Pattern DB import
    db_path = tmp_path / "patterns.db"
    s1 = profile_wav_to_contour_summary(w1, recording_id="r1", title="Singer A")
    res3 = run_reference_study(
        "REF-003",
        [
            s1,
            {"wav_path": str(w2), "recording_id": "r2", "title": "Singer B"},
            {"wav_path": str(w3), "recording_id": "r3", "title": "Singer C"},
        ],
        tmp_path / "out3",
        db_path=db_path,
        song_title="Wayfaring Stranger",
    )
    assert res3["n_recordings"] == 3
    assert res3["imported_count"] == res3["n_candidates"]
    db = PatternDatabase(db_path)
    try:
        rows = db.list_patterns(status="CANDIDATE")
        assert len(rows) == res3["n_candidates"]
    finally:
        db.close()

    report_text = Path(res3["report_path"]).read_text(encoding="utf-8")
    assert "Wayfaring Stranger" in report_text
    assert "Cross-Version Summary Metrics" in report_text


def test_cli_studies_analyze_and_originals_stays_zero_numpy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    w1 = _write_synth_vocal_wav(tmp_path / "a.wav", base_hz=220.0, vib_cents=30.0)
    w2 = _write_synth_vocal_wav(tmp_path / "b.wav", base_hz=240.0, vib_cents=36.0)
    manifest = tmp_path / "manifest.json"
    db_path = tmp_path / "cli_patterns.db"
    out_dir = tmp_path / "cli_out"
    manifest.write_text(
        json.dumps(
            {
                "song_title": "Wayfaring Stranger",
                "license_class": "Public Domain",
                "recordings": [
                    {"wav_path": str(w1), "recording_id": "a", "title": "Singer A"},
                    {"wav_path": str(w2), "recording_id": "b", "title": "Singer B"},
                ],
            }
        ),
        encoding="utf-8",
    )

    rc = dv_main(
        [
            "studies",
            "analyze",
            "--study-id",
            "REF-003",
            "--manifest",
            str(manifest),
            "--out-dir",
            str(out_dir),
            "--db",
            str(db_path),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["study_id"] == "REF-003"
    assert payload["n_recordings"] == 2
    assert payload["imported_count"] == payload["n_candidates"]

    # Plain-text output + list-style manifest
    manifest_list = tmp_path / "manifest_list.json"
    manifest_list.write_text(
        json.dumps(
            [
                {"wav_path": str(w1), "recording_id": "a", "title": "Singer A"},
                {"wav_path": str(w2), "recording_id": "b", "title": "Singer B"},
            ]
        ),
        encoding="utf-8",
    )
    rc_txt = dv_main(
        [
            "studies",
            "analyze",
            "--study-id",
            "REF-003",
            "--manifest",
            str(manifest_list),
            "--out-dir",
            str(tmp_path / "cli_out_txt"),
        ]
    )
    assert rc_txt == 0
    txt = capsys.readouterr().out
    assert "Reference Study: REF-003" in txt
    assert "Report MD:" in txt

    # Ensure originals compile stays 100% zero-NumPy/SciPy.
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(
        json.dumps(
            {
                "song_id": "zero_np_check",
                "title": "Zero NP",
                "key": "F",
                "bpm": 60,
                "meter": "4/4",
                "phrases": [
                    {
                        "pid": "v0_p0",
                        "verse": 0,
                        "start_beat": 0,
                        "cadence": True,
                        "syllables": [{"text": "Home", "midi": 53, "beats": 2}],
                    }
                ],
                "chords": [{"symbol": "F", "start_beat": 0, "beats": 4, "bass_midi": 41, "voicing_midis": [53, 57, 60]}],
            }
        ),
        encoding="utf-8",
    )
    code = (
        "import sys; "
        "from dogfood_vocals.cli import main; "
        f"assert main(['originals', 'compile', {str(spec_path)!r}, '--json']) == 0; "
        "assert 'numpy' not in sys.modules; "
        "assert 'scipy' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"stderr: {proc.stderr}"


def test_sprint28_adaptive_phrase_clustering_and_rubato(tmp_path: Path) -> None:
    sr = 16000
    # 6 uneven voiced spans separated by 3 large phrase gaps (0.60s) and 2 small breath gaps (0.10s).
    # Last phrase is intentionally elongated to trigger rubato_stretch_ratio > 1.15x.
    seg_durs = [0.6, 0.5, 0.5, 0.6, 0.5, 2.6]
    gap_durs = [0.10, 0.60, 0.10, 0.60, 0.60]
    parts: list[np.ndarray] = []
    for i, dur in enumerate(seg_durs):
        t = np.arange(int(round(dur * sr)), dtype=np.float64) / float(sr)
        parts.append(0.45 * np.sin(2.0 * np.pi * 220.0 * t))
        if i < len(gap_durs):
            parts.append(np.zeros(int(round(gap_durs[i] * sr)), dtype=np.float64))
    mono = np.concatenate(parts)

    spans = _segment_phrases(mono, sr, n_phrases=4)
    assert len(spans) == 4
    durs = [(s1 - s0) / float(sr) for s0, s1 in spans]
    mean_dur = len(mono) / float(sr) / 4.0
    final_rubato = durs[-1] / mean_dur
    assert final_rubato > 1.15, f"expected final cadence rubato > 1.15x, got {final_rubato:.2f}x"


def test_sprint28_plateau_relative_pitch_stability_and_scoop() -> None:
    # Multi-note melody jumping 220 -> 330 -> 440 Hz, each note starting with a -25c scoop.
    def _note_with_scoop(target_hz: float, n_frames: int = 25, scoop_cents: float = -25.0) -> np.ndarray:
        out = np.full(n_frames, target_hz, dtype=np.float64)
        out[:5] = target_hz * (2.0 ** (scoop_cents / 1200.0))
        return out

    f0_melody = np.concatenate(
        [
            _note_with_scoop(220.0),
            np.zeros(6, dtype=np.float64),  # 60ms unvoiced gap
            _note_with_scoop(330.0),
            _note_with_scoop(440.0),
        ]
    )
    scoop_cents, mae_cents = _compute_pitch_stability_and_scoop(f0_melody)
    assert mae_cents < 25.0, f"expected within-note MAE < 25c, got {mae_cents:.2f}c"
    assert -60.0 <= scoop_cents < -10.0, f"expected negative onset scoop near -25c, got {scoop_cents:.2f}c"


def test_sprint28_auto_resolve_catalog_study_title(tmp_path: Path) -> None:
    from dogfood_vocals.study_runner import _resolve_catalog_study_title

    assert _resolve_catalog_study_title("REF-004") == "Shenandoah"
    assert _resolve_catalog_study_title("ref-004") == "Shenandoah"
    assert _resolve_catalog_study_title("REF-999") is None

    w1 = _write_synth_vocal_wav(tmp_path / "s1.wav", base_hz=220.0, vib_cents=28.0)
    w2 = _write_synth_vocal_wav(tmp_path / "s2.wav", base_hz=233.0, vib_cents=34.0)
    res = run_reference_study(
        "REF-004",
        [
            {"wav_path": str(w1), "recording_id": "s1", "title": "Singer A"},
            {"wav_path": str(w2), "recording_id": "s2", "title": "Singer B"},
        ],
        tmp_path / "out_ref004",
        song_title=None,
    )
    assert res["song_title"] == "Shenandoah"
    assert res["n_candidates"] >= 1
    assert all(c["title"].startswith("Shenandoah —") for c in res["candidates"])


def test_packaged_reference_studies_matches_repo_catalog_and_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import importlib.resources
    from dogfood_vocals.study_runner import _resolve_catalog_study_title

    repo_root = Path(__file__).resolve().parents[1]
    repo_catalog = repo_root / "catalog" / "reference_studies.json"
    packaged_catalog = repo_root / "src" / "dogfood_vocals" / "data" / "reference_studies.json"
    assert packaged_catalog.exists()
    assert json.loads(packaged_catalog.read_text(encoding="utf-8")) == json.loads(
        repo_catalog.read_text(encoding="utf-8")
    )

    # Custom importlib.resources location (simulating non-editable wheel install).
    wheel_pkg = tmp_path / "site_packages_dogfood_vocals"
    wheel_data = wheel_pkg / "data" / "reference_studies.json"
    wheel_data.parent.mkdir(parents=True)
    wheel_data.write_text(
        json.dumps({"studies": [{"study_id": "REF-901", "title": "Packaged Study Title"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(importlib.resources, "files", lambda _pkg: wheel_pkg)
    assert _resolve_catalog_study_title("REF-901") == "Packaged Study Title"

    # Missing packaged resource falls back to repository catalog/reference_studies.json.
    empty_pkg = tmp_path / "empty_pkg"
    empty_pkg.mkdir()
    monkeypatch.setattr(importlib.resources, "files", lambda _pkg: empty_pkg)
    assert _resolve_catalog_study_title("REF-004") == "Shenandoah"


def test_cli_studies_analyze_resolves_manifest_relative_paths_from_other_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bundle_dir = tmp_path / "study_bundle"
    rel_wav = _write_synth_vocal_wav(bundle_dir / "audio" / "a.wav", base_hz=220.0, vib_cents=30.0)
    abs_wav = _write_synth_vocal_wav(tmp_path / "elsewhere" / "b.wav", base_hz=240.0, vib_cents=36.0)
    assert rel_wav.exists() and abs_wav.exists()

    manifest = bundle_dir / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "license_class": "Public Domain",
                "recordings": [
                    {"wav_path": "audio/a.wav", "recording_id": "a", "title": "Singer A"},
                    {"wav_path": str(abs_wav), "recording_id": "b", "title": "Singer B"},
                ],
            }
        ),
        encoding="utf-8",
    )

    other_cwd = tmp_path / "other_cwd"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)

    out_dir = tmp_path / "out_rel"
    rc = dv_main(
        [
            "studies",
            "analyze",
            "--study-id",
            "REF-004",
            "--manifest",
            str(manifest),
            "--out-dir",
            str(out_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["study_id"] == "REF-004"
    assert payload["song_title"] == "Shenandoah"
    assert payload["n_recordings"] == 2


