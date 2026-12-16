"""Pluggable Local Open-Source Ear & Eye Critic Backends (100% Apache-2.0 / MIT).

Benchmarked on 22 human Director-graded studio tracks (Run 9, 9B, 9C, 10, 10B, Bonus, Jubilee v1):
  - qwen25_omni_lo (Qwen/Qwen2.5-Omni-7B Thinker-only, Apache-2.0): exact next-token log-odds
    + order-swapped Pairwise A/B (eliminates 8.5 RLHF sycophancy collapse -> AUC 0.661 naturalness,
    0.625 pairwise; flags 100% of Martian/metallic rubberband & robotic takes in 1.4 s/track).
  - qwen2_audio_lo (Qwen/Qwen2-Audio-7B-Instruct, Apache-2.0): 0.9 s/track log-odds (AUC 0.635).
  - clap_artifact (laion/larger_clap_music_and_speech, Apache-2.0): 0.78 GB metallic/martian outlier guard.
  - ollama_vision_eye (local Ollama qwen3-vl:8b-instruct): 0.9 s/PNG visual Pitch-vs-Harmony reader
    (AUC 0.609; flagged out-of-tune Jubilee v1 at 2.5/10).

All backends degrade gracefully with clear status metadata when optional GPU weights or Ollama
are absent so CPU-only open-source consumers and CI pipelines work out of the box!
"""

from __future__ import annotations

import ast
import base64
import json
import os
import re
from pathlib import Path
from typing import Any
import urllib.request

import numpy as np

DEFECT_QS = {
    "q_intune": "Listen carefully to the singer against the piano chords. Is the singer cleanly in tune with the harmony, with no flat or clashing notes? Answer strictly Yes or No.",
    "q_melody": "Listen to the vocal melody and phrasing. Does it flow smoothly and expressively, rather than sounding monotone, cramped, or choppy? Answer strictly Yes or No.",
    "q_natural": "Listen to the singing voice. Does it sound like an authentic, natural human singer rather than robotic, synthetic, or spoken? Answer strictly Yes or No.",
    "q_clean": "Listen carefully for audio artifacts in the voice. Is the vocal completely free of metallic ringing, martian/vocoder distortion, or lyric stutters? Answer strictly Yes or No.",
}

PAIR_PROMPT = (
    "You are a strict jazz vocal mastering engineer comparing two studio clips: Clip A (first audio) and Clip B (second audio). "
    "Which clip has BETTER overall vocal quality — cleaner intonation in tune with the piano, smoother more musical melody flow, "
    "more natural human singing, and zero metallic or robotic artifacts? Answer strictly with a single letter: A or B."
)

VISION_EYE_PROMPT = (
    "You are a strict vocal acoustics inspector reading a Pitch-vs-Harmony Piano-Roll visual audit chart. "
    "Top panel: Yellow line = realized sung pitch contour; blue boxes = target melody notes. "
    "Bottom panel: Vertical stems = UNCORRECTED absolute pitch error in cents vs piano "
    "(green band = ±25c in tune; yellow = ±25..50c; red stems beyond ±50c = clearly out of tune). "
    "Rate 1.0 to 10.0 on intonation and melody_flow (smooth horizontal vibrato ribbons vs jagged EKG spikes or flat monotone). "
    'Return ONLY valid JSON: {"intonation": <1-10>, "melody_flow": <1-10>, "overall": <1-10>, "verdict": "PASS" or "FAIL", "issues": ["..."], "summary": "..."}'
)


def _token_logodds(logits_1d: Any, tok: Any, pos_str: str, neg_str: str) -> float:
    import torch
    lsm = torch.log_softmax(logits_1d.float(), dim=-1)
    p_ids = list({tok.encode(s, add_special_tokens=False)[0] for s in (pos_str, " " + pos_str, pos_str.lower())})
    n_ids = list({tok.encode(s, add_special_tokens=False)[0] for s in (neg_str, " " + neg_str, neg_str.lower())})
    return round(float(torch.logsumexp(lsm[p_ids], dim=0).item() - torch.logsumexp(lsm[n_ids], dim=0).item()), 4)


def run_qwen25_omni_ear(
    mix_wav: Path,
    vocal_wav: Path | None = None,
    reference_mix_wav: Path | None = None,
    repo_id: str = "Qwen/Qwen2.5-Omni-7B",
) -> dict[str, Any]:
    """Run Apache-2.0 Qwen2.5-Omni-7B exact log-odds + optional order-swapped Pairwise A/B."""
    try:
        import torch
        from transformers import Qwen2_5OmniProcessor, Qwen2_5OmniThinkerForConditionalGeneration
        from qwen_omni_utils import process_mm_info
    except ImportError as exc:
        return {"available": False, "backend": "qwen25_omni_lo", "reason": f"optional dep missing: {exc}"}

    if not torch.cuda.is_available():
        return {"available": False, "backend": "qwen25_omni_lo", "reason": "CUDA GPU required for 7B Omni Ear"}

    proc = Qwen2_5OmniProcessor.from_pretrained(repo_id)
    model = Qwen2_5OmniThinkerForConditionalGeneration.from_pretrained(
        repo_id, dtype=torch.bfloat16, device_map="cuda:0", use_kernels=False,
    ).eval()
    tok = proc.tokenizer

    def _logits(audio_paths: list[str], prompt: str):
        content = [{"type": "audio", "audio": p} for p in audio_paths] + [{"type": "text", "text": prompt}]
        conv = [
            {"role": "system", "content": [{"type": "text", "text": "You are a brutally honest jazz vocal producer."}]},
            {"role": "user", "content": content},
        ]
        txt = proc.apply_chat_template(conv, add_generation_prompt=True, tokenize=False)
        audios, images, videos = process_mm_info(conv, use_audio_in_video=False)
        inp = proc(text=txt, audio=audios, images=images, videos=videos, return_tensors="pt", padding=True, use_audio_in_video=False)
        inp = {k: v.to("cuda:0") for k, v in inp.items()}
        with torch.inference_mode():
            return model(**inp).logits[0, -1, :]

    out: dict[str, Any] = {"available": True, "backend": "qwen25_omni_lo", "model": repo_id}
    for qk, qtxt in DEFECT_QS.items():
        ap = str(vocal_wav) if (vocal_wav is not None and qk == "q_clean") else str(mix_wav)
        out[qk] = _token_logodds(_logits([ap], qtxt), tok, "Yes", "No")

    if reference_mix_wav is not None and reference_mix_wav.exists():
        lg_ab = _logits([str(reference_mix_wav), str(mix_wav)], PAIR_PROMPT)
        lg_ba = _logits([str(mix_wav), str(reference_mix_wav)], PAIR_PROMPT)
        out["pair_logodds"] = round(0.5 * (_token_logodds(lg_ab, tok, "B", "A") + _token_logodds(lg_ba, tok, "A", "B")), 4)
    else:
        out["pair_logodds"] = 0.0

    out["q_mean"] = round(float(np.mean([out[k] for k in DEFECT_QS])), 4)
    del model
    torch.cuda.empty_cache()
    return out


def run_clap_artifact_guard(
    vocal_wav: Path,
    repo_id: str = "laion/larger_clap_music_and_speech",
) -> dict[str, Any]:
    """Run Apache-2.0 LAION-CLAP zero-shot metallic/martian artifact detector."""
    try:
        import librosa
        import torch
        from transformers import ClapModel, ClapProcessor
    except ImportError as exc:
        return {"available": False, "backend": "clap_artifact", "reason": f"optional dep missing: {exc}"}

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    proc = ClapProcessor.from_pretrained(repo_id)
    model = ClapModel.from_pretrained(repo_id, use_kernels=False).to(device).eval()

    def _ten(x: Any):
        return x.pooler_output if hasattr(x, "pooler_output") else x

    pos = [
        "warm expressive soulful human jazz singing cleanly in tune over acoustic piano",
        "studio quality natural blues jazz vocal performance with rich vibrato and smooth phrasing",
    ]
    neg = [
        "metallic robotic phase vocoder martian distorted synthesized singing voice",
        "amateur off-key singing with stutters, wrong notes, and jarring vocal artifacts",
    ]
    w, _ = librosa.load(str(vocal_wav), sr=48_000, mono=True)
    win = 48_000 * 10
    slices = [w[s : s + win] for s in range(0, max(1, len(w) - win + 1), 48_000 * 7)][:4] or [w]
    with torch.inference_mode():
        ep = _ten(model.get_text_features(**proc(text=pos, return_tensors="pt", padding=True).to(device)))
        ep = ep / ep.norm(dim=-1, keepdim=True)
        en = _ten(model.get_text_features(**proc(text=neg, return_tensors="pt", padding=True).to(device)))
        en = en / en.norm(dim=-1, keepdim=True)
        embs = []
        for sl in slices:
            fe = _ten(model.get_audio_features(**proc(audio=sl, sampling_rate=48_000, return_tensors="pt").to(device)))
            embs.append(fe / fe.norm(dim=-1, keepdim=True))
        me = torch.stack(embs, dim=0).mean(dim=0)
        me = me / me.norm(dim=-1, keepdim=True)
        zs = round(float((me @ ep.T).mean().item() - (me @ en.T).mean().item()), 4)
    del model
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return {"available": True, "backend": "clap_artifact", "model": repo_id, "zs_voc": zs}


def run_ollama_vision_eye(
    sheet_png: Path,
    model_tag: str = "qwen3-vl:8b-instruct",
    ollama_url: str | None = None,
) -> dict[str, Any]:
    """Query local Ollama Vision Eye (never cloud!) on the Visual Pitch-vs-Harmony PNG."""
    url = (ollama_url or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")).rstrip("/")
    if not url.startswith("http"):
        url = "http://" + url
    if "ollama.com" in url or ":cloud" in model_tag:
        return {"available": False, "backend": "ollama_vision_eye", "reason": "local Ollama only"}
    if not sheet_png.exists():
        return {"available": False, "backend": "ollama_vision_eye", "reason": f"PNG not found: {sheet_png}"}

    payload = json.dumps({
        "model": model_tag,
        "prompt": VISION_EYE_PROMPT,
        "images": [base64.b64encode(sheet_png.read_bytes()).decode("ascii")],
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 260},
    }).encode("utf-8")
    req = urllib.request.Request(f"{url}/api/generate", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = json.loads(resp.read().decode("utf-8")).get("response", "")
    except Exception as exc:
        return {"available": False, "backend": "ollama_vision_eye", "reason": f"Ollama unreachable: {exc}"}

    clean = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", raw, flags=re.DOTALL | re.IGNORECASE).replace('\\"', '"')
    m = re.search(r"\{.*\}", clean, flags=re.DOTALL)
    parsed: dict[str, Any] | None = None
    if m:
        for fn in (json.loads, ast.literal_eval):
            try:
                cand = fn(m.group(0))
                if isinstance(cand, dict):
                    parsed = cand
                    break
            except Exception:
                pass
    if parsed is None:
        return {"available": True, "backend": "ollama_vision_eye", "model": model_tag, "overall": 5.0, "parsed": False, "raw": raw[:300]}
    ov = float(parsed.get("overall", 5.0))
    return {
        "available": True,
        "backend": "ollama_vision_eye",
        "model": model_tag,
        "parsed": True,
        "overall": ov,
        "intonation": float(parsed.get("intonation", ov)),
        "melody_flow": float(parsed.get("melody_flow", ov)),
        "verdict": str(parsed.get("verdict", "PASS" if ov >= 5.0 else "FAIL")).upper(),
        "issues": parsed.get("issues", []),
        "summary": str(parsed.get("summary", ""))[:240],
    }
