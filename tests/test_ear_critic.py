"""CPU-only unit tests for vocal_critic.ear_critic (fallbacks, guards, parsing, and mocked inference)."""

from __future__ import annotations

import builtins
import io
import json
from pathlib import Path
import sys
import types
from typing import Any
import urllib.error

import numpy as np
import pytest

from vocal_critic import ear_critic


class _FakeTensor:
    """Minimal pure-NumPy tensor stand-in for testing torch-dependent paths on CPU-only CI."""

    def __init__(self, data: Any) -> None:
        self.arr = np.asarray(data, dtype=np.float64)

    def float(self) -> "_FakeTensor":
        return self

    def to(self, _device: str) -> "_FakeTensor":
        return self

    def item(self) -> float:
        return float(self.arr.reshape(-1)[0])

    def norm(self, dim: int = -1, keepdim: bool = False) -> "_FakeTensor":
        return _FakeTensor(np.linalg.norm(self.arr, axis=dim, keepdims=keepdim))

    def mean(self, dim: int | None = None) -> "_FakeTensor":
        if dim is None:
            return _FakeTensor(np.mean(self.arr))
        return _FakeTensor(np.mean(self.arr, axis=dim))

    @property
    def T(self) -> "_FakeTensor":
        return _FakeTensor(self.arr.T)

    def __getitem__(self, idx: Any) -> "_FakeTensor":
        return _FakeTensor(self.arr[idx])

    def __truediv__(self, other: "_FakeTensor") -> "_FakeTensor":
        return _FakeTensor(self.arr / other.arr)

    def __matmul__(self, other: "_FakeTensor") -> "_FakeTensor":
        return _FakeTensor(self.arr @ other.arr)


class _FakeBatch(dict):
    def to(self, _device: str) -> "_FakeBatch":
        return self


class _NoOpContext:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *args: Any) -> None:
        return None


def _make_fake_torch(*, cuda_available: bool) -> types.ModuleType:
    mod = types.ModuleType("torch")
    mod.bfloat16 = "bfloat16"
    empty_cache_calls: list[int] = []

    class _Cuda:
        @staticmethod
        def is_available() -> bool:
            return cuda_available

        @staticmethod
        def empty_cache() -> None:
            empty_cache_calls.append(1)

    mod.cuda = _Cuda()
    mod._empty_cache_calls = empty_cache_calls
    mod.inference_mode = lambda: _NoOpContext()

    def log_softmax(t: _FakeTensor, dim: int = -1) -> _FakeTensor:
        shifted = t.arr - np.max(t.arr, axis=dim, keepdims=True)
        lse = np.log(np.sum(np.exp(shifted), axis=dim, keepdims=True))
        return _FakeTensor(shifted - lse)

    def logsumexp(t: _FakeTensor, dim: int = 0) -> _FakeTensor:
        m = np.max(t.arr, axis=dim)
        return _FakeTensor(m + np.log(np.sum(np.exp(t.arr - np.expand_dims(m, dim)), axis=dim)))

    def stack(tensors: list[_FakeTensor], dim: int = 0) -> _FakeTensor:
        return _FakeTensor(np.stack([t.arr for t in tensors], axis=dim))

    mod.log_softmax = log_softmax
    mod.logsumexp = logsumexp
    mod.stack = stack
    return mod


def _block_imports(monkeypatch: pytest.MonkeyPatch, blocked: set[str]) -> None:
    real_import = builtins.__import__

    def guarded_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.split(".")[0] in blocked:
            raise ImportError(f"simulated missing package: {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)


def test_token_logodds_computes_positive_minus_negative(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_torch = _make_fake_torch(cuda_available=False)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)

    class _Tok:
        mapping = {"Yes": [0], " Yes": [1], "yes": [0], "No": [2], " No": [3], "no": [2]}

        def encode(self, s: str, add_special_tokens: bool = False) -> list[int]:
            return self.mapping[s]

    # Higher logits for Yes (indices 0,1) than No (indices 2,3)
    logits = _FakeTensor([3.0, 2.5, 0.5, 0.0])
    lo = ear_critic._token_logodds(logits, _Tok(), "Yes", "No")
    assert lo > 2.0


def test_run_qwen25_omni_ear_missing_dependency_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _block_imports(monkeypatch, {"torch", "transformers", "qwen_omni_utils"})
    res = ear_critic.run_qwen25_omni_ear(tmp_path / "mix.wav")
    assert res["available"] is False
    assert res["backend"] == "qwen25_omni_lo"
    assert "optional dep missing" in res["reason"]


def test_run_qwen25_omni_ear_non_cuda_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_torch = _make_fake_torch(cuda_available=False)
    fake_transformers = types.ModuleType("transformers")
    fake_transformers.Qwen2_5OmniProcessor = object
    fake_transformers.Qwen2_5OmniThinkerForConditionalGeneration = object
    fake_utils = types.ModuleType("qwen_omni_utils")
    fake_utils.process_mm_info = lambda *a, **kw: ([], [], [])

    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setitem(sys.modules, "qwen_omni_utils", fake_utils)

    res = ear_critic.run_qwen25_omni_ear(tmp_path / "mix.wav")
    assert res == {
        "available": False,
        "backend": "qwen25_omni_lo",
        "reason": "CUDA GPU required for 7B Omni Ear",
    }


def test_run_qwen25_omni_ear_mocked_inference_with_and_without_reference(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_torch = _make_fake_torch(cuda_available=True)
    seen_audio_calls: list[list[str]] = []

    class _Tok:
        mapping = {
            "Yes": [0], " Yes": [0], "yes": [0],
            "No": [1], " No": [1], "no": [1],
            "A": [2], " A": [2], "a": [2],
            "B": [3], " B": [3], "b": [3],
        }

        def encode(self, s: str, add_special_tokens: bool = False) -> list[int]:
            return self.mapping[s]

    class _FakeProc:
        tokenizer = _Tok()

        @classmethod
        def from_pretrained(cls, _repo_id: str) -> "_FakeProc":
            return cls()

        def apply_chat_template(self, conv: Any, **_kwargs: Any) -> str:
            audio_paths = [c["audio"] for c in conv[1]["content"] if c["type"] == "audio"]
            seen_audio_calls.append(audio_paths)
            return "prompt"

        def __call__(self, **_kwargs: Any) -> dict[str, _FakeTensor]:
            return {"input_ids": _FakeTensor([[1, 2]])}

    class _FakeModel:
        @classmethod
        def from_pretrained(cls, _repo_id: str, **_kwargs: Any) -> "_FakeModel":
            return cls()

        def eval(self) -> "_FakeModel":
            return self

        def __call__(self, **_kwargs: Any) -> Any:
            # Favor Yes over No (idx 0 > idx 1) and B over A (idx 3 > idx 2)
            logits = _FakeTensor([[[2.0, 0.0, 0.5, 1.5]]])
            return types.SimpleNamespace(logits=logits)

    fake_transformers = types.ModuleType("transformers")
    fake_transformers.Qwen2_5OmniProcessor = _FakeProc
    fake_transformers.Qwen2_5OmniThinkerForConditionalGeneration = _FakeModel
    fake_utils = types.ModuleType("qwen_omni_utils")
    fake_utils.process_mm_info = lambda *a, **kw: ([np.zeros(16)], None, None)

    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setitem(sys.modules, "qwen_omni_utils", fake_utils)

    mix = tmp_path / "mix.wav"
    voc = tmp_path / "voc.wav"
    ref = tmp_path / "ref.wav"
    mix.write_bytes(b"RIFF")
    voc.write_bytes(b"RIFF")
    ref.write_bytes(b"RIFF")

    # Without reference mix
    res_no_ref = ear_critic.run_qwen25_omni_ear(mix, vocal_wav=voc)
    assert res_no_ref["available"] is True
    assert res_no_ref["pair_logodds"] == 0.0
    assert res_no_ref["q_intune"] == 2.0
    assert res_no_ref["q_mean"] == 2.0
    # q_clean used vocal_wav while others used mix_wav
    assert [str(voc)] in seen_audio_calls
    assert [str(mix)] in seen_audio_calls

    # With reference mix (exercises order-swapped Pairwise A/B)
    seen_audio_calls.clear()
    res_ref = ear_critic.run_qwen25_omni_ear(mix, vocal_wav=voc, reference_mix_wav=ref)
    assert res_ref["available"] is True
    assert [str(ref), str(mix)] in seen_audio_calls
    assert [str(mix), str(ref)] in seen_audio_calls
    assert res_ref["pair_logodds"] == 0.0  # symmetric logits cancel in order swap
    assert len(fake_torch._empty_cache_calls) == 2


def test_run_clap_artifact_guard_missing_dep_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _block_imports(monkeypatch, {"librosa", "torch", "transformers"})
    res = ear_critic.run_clap_artifact_guard(tmp_path / "voc.wav")
    assert res["available"] is False
    assert res["backend"] == "clap_artifact"
    assert "optional dep missing" in res["reason"]


@pytest.mark.parametrize("cuda_available,use_pooler", [(False, True), (True, False)])
def test_run_clap_artifact_guard_mocked_inference(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cuda_available: bool, use_pooler: bool
) -> None:
    fake_torch = _make_fake_torch(cuda_available=cuda_available)
    fake_librosa = types.ModuleType("librosa")
    # 12 seconds at 48 kHz -> exercises slicing
    fake_librosa.load = lambda _path, sr=48_000, mono=True: (np.ones(sr * 12, dtype=np.float32), sr)

    class _FakeClapProc:
        @classmethod
        def from_pretrained(cls, _repo_id: str) -> "_FakeClapProc":
            return cls()

        def __call__(self, text: list[str] | None = None, audio: Any = None, **_kwargs: Any) -> _FakeBatch:
            if text is not None:
                is_pos = "warm expressive" in text[0]
                return _FakeBatch(kind="pos" if is_pos else "neg")
            return _FakeBatch(kind="audio")

    class _FakeClapModel:
        @classmethod
        def from_pretrained(cls, _repo_id: str, **_kwargs: Any) -> "_FakeClapModel":
            return cls()

        def to(self, _device: str) -> "_FakeClapModel":
            return self

        def eval(self) -> "_FakeClapModel":
            return self

        def _wrap(self, t: _FakeTensor) -> Any:
            return types.SimpleNamespace(pooler_output=t) if use_pooler else t

        def get_text_features(self, kind: str) -> Any:
            if kind == "pos":
                return self._wrap(_FakeTensor([[1.0, 0.0], [0.9, 0.1]]))
            return self._wrap(_FakeTensor([[0.0, 1.0], [0.1, 0.9]]))

        def get_audio_features(self, kind: str) -> Any:
            assert kind == "audio"
            return self._wrap(_FakeTensor([[1.0, 0.0]]))

    fake_transformers = types.ModuleType("transformers")
    fake_transformers.ClapModel = _FakeClapModel
    fake_transformers.ClapProcessor = _FakeClapProc

    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "librosa", fake_librosa)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)

    res = ear_critic.run_clap_artifact_guard(tmp_path / "voc.wav")
    assert res["available"] is True
    assert res["backend"] == "clap_artifact"
    assert res["zs_voc"] > 0.5
    assert len(fake_torch._empty_cache_calls) == (1 if cuda_available else 0)


def test_run_ollama_vision_eye_rejects_cloud_and_missing_png(tmp_path: Path) -> None:
    png = tmp_path / "sheet.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    res_cloud_url = ear_critic.run_ollama_vision_eye(png, ollama_url="https://api.ollama.com")
    assert res_cloud_url == {
        "available": False,
        "backend": "ollama_vision_eye",
        "reason": "local Ollama only",
    }

    res_cloud_tag = ear_critic.run_ollama_vision_eye(png, model_tag="qwen3-vl:cloud", ollama_url="http://127.0.0.1:11434")
    assert res_cloud_tag == {
        "available": False,
        "backend": "ollama_vision_eye",
        "reason": "local Ollama only",
    }

    missing = tmp_path / "does_not_exist.png"
    res_missing = ear_critic.run_ollama_vision_eye(missing, ollama_url="127.0.0.1:11434")
    assert res_missing["available"] is False
    assert "PNG not found" in res_missing["reason"]


def test_run_ollama_vision_eye_unreachable_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    png = tmp_path / "sheet.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    def boom(_req: Any, timeout: int = 90) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(ear_critic.urllib.request, "urlopen", boom)
    res = ear_critic.run_ollama_vision_eye(png, ollama_url="127.0.0.1:11434/")
    assert res["available"] is False
    assert res["backend"] == "ollama_vision_eye"
    assert "Ollama unreachable" in res["reason"]


def test_run_ollama_vision_eye_strips_thinking_tags_and_parses_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    png = tmp_path / "sheet.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    raw_response = (
        '<thinking>inspecting green band and red stems</thinking>\n'
        '```json\n'
        '{\\"intonation\\": 8.2, \\"melody_flow\\": 7.8, \\"overall\\": 8.0, '
        '\\"verdict\\": \\"pass\\", \\"issues\\": [\\"slight flat scoop\\"], '
        '\\"summary\\": \\"Clean intonation across chorus.\\"}\n'
        '```'
    )

    class _FakeResp(io.BytesIO):
        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *args: Any) -> None:
            self.close()

    def fake_urlopen(req: Any, timeout: int = 90) -> _FakeResp:
        assert req.full_url == "http://127.0.0.1:11434/api/generate"
        body = json.loads(req.data.decode("utf-8"))
        assert body["model"] == "qwen3-vl:8b-instruct"
        assert len(body["images"]) == 1
        return _FakeResp(json.dumps({"response": raw_response}).encode("utf-8"))

    monkeypatch.setattr(ear_critic.urllib.request, "urlopen", fake_urlopen)
    res = ear_critic.run_ollama_vision_eye(png, ollama_url="127.0.0.1:11434")
    assert res["available"] is True
    assert res["parsed"] is True
    assert res["overall"] == 8.0
    assert res["intonation"] == 8.2
    assert res["melody_flow"] == 7.8
    assert res["verdict"] == "PASS"
    assert res["issues"] == ["slight flat scoop"]
    assert res["summary"] == "Clean intonation across chorus."


def test_run_ollama_vision_eye_ast_literal_eval_and_malformed_fallbacks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    png = tmp_path / "sheet.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    class _FakeResp(io.BytesIO):
        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *args: Any) -> None:
            self.close()

    # Single-quoted Python dict -> fails json.loads, succeeds via ast.literal_eval
    py_dict_text = "<think>draft</think> {'overall': 3.5, 'issues': ['red stems'], 'summary': 'Flat'}"
    monkeypatch.setattr(
        ear_critic.urllib.request,
        "urlopen",
        lambda _req, timeout=90: _FakeResp(json.dumps({"response": py_dict_text}).encode("utf-8")),
    )
    res_py = ear_critic.run_ollama_vision_eye(png, ollama_url="http://127.0.0.1:11434")
    assert res_py["parsed"] is True
    assert res_py["overall"] == 3.5
    assert res_py["intonation"] == 3.5
    assert res_py["melody_flow"] == 3.5
    assert res_py["verdict"] == "FAIL"

    # Completely malformed non-JSON text -> graceful fallback
    monkeypatch.setattr(
        ear_critic.urllib.request,
        "urlopen",
        lambda _req, timeout=90: _FakeResp(json.dumps({"response": "not a dict {broken"}).encode("utf-8")),
    )
    res_bad = ear_critic.run_ollama_vision_eye(png, ollama_url="http://127.0.0.1:11434")
    assert res_bad["available"] is True
    assert res_bad["parsed"] is False
    assert res_bad["overall"] == 5.0
    assert "not a dict" in res_bad["raw"]
