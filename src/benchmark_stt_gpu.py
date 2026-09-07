"""Offline benchmark of the actual STT + Valorant translation path."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import threading
from time import perf_counter

from stt import SpeechRecognizer
from translator import RussianTranslator
from gaming_translator import GamingTranslator
from valorant_stt_corrector import ValorantSTTCorrector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path, default=Path("samples/language_smoke"))
    parser.add_argument("--output", type=Path, default=Path("samples/gpu_benchmark.json"))
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    paths = sorted(args.samples.glob("*.wav"))
    if not paths or args.repeat < 1:
        parser.error("Need WAV samples and repeat >= 1")

    gpu_samples = []
    stop = threading.Event()

    def monitor():
        while not stop.is_set():
            try:
                output = subprocess.check_output(
                    ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                     "--format=csv,noheader,nounits"],
                    text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=3,
                )
                gpu_samples.append([int(x.strip()) for x in output.splitlines()[0].split(",")])
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            stop.wait(.25)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    rows = []
    try:
        started = perf_counter()
        stt = SpeechRecognizer()
        startup = perf_counter() - started
        translator = GamingTranslator(RussianTranslator())
        corrector = ValorantSTTCorrector()
        for iteration in range(args.repeat):
            for path in paths:
                result = stt.transcribe(str(path))
                text = corrector.correct(result["text"], result["audio_duration"])
                started = perf_counter()
                translated = translator.translate(text) if result["accepted"] else ""
                row = {key: value for key, value in result.items() if key != "segments"}
                row.update(file=path.name, iteration=iteration, corrected=text,
                           translation=translated, translation_ms=(perf_counter()-started)*1000)
                rows.append(row)
                print(f"[BENCH] {path.name}: {result['time']*1000:.0f} ms; "
                      f"{text!r} -> {translated!r}", flush=True)
    finally:
        stop.set()
        thread.join(timeout=4)

    times = [r["time"]*1000 for r in rows if r["accepted"]]
    report = dict(startup_with_warmup_s=startup, rows=rows,
                  accepted=len(times), total=len(rows),
                  median_stt_ms=statistics.median(times) if times else None,
                  max_stt_ms=max(times) if times else None,
                  peak_system_vram_mib=max((x[0] for x in gpu_samples),default=None),
                  peak_system_gpu_percent=max((x[1] for x in gpu_samples),default=None),
                  gpu_samples=gpu_samples,
                  note="Synthetic SAPI samples; GPU metrics are system-wide. No game FPS measured.")
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("rows","gpu_samples")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

