"""Shared WASAPI selection. Persist endpoint names, never PortAudio indices."""
import argparse
import json
from math import gcd
from pathlib import Path

import pyaudiowpatch as pyaudio

CONFIG_PATH = Path(__file__).resolve().parent.parent / "audio_source.json"


class AudioSourceError(RuntimeError):
    pass


def loopback_devices(p):
    return [dict(d) for d in p.get_loopback_device_info_generator()
            if d.get("isLoopbackDevice") and d["maxInputChannels"] > 0]


def print_devices(devices):
    print("WASAPI LOOPBACK DEVICES (indices are temporary)")
    for d in devices:
        print(f"[{int(d['index'])}] {d['name']} | "
              f"{int(d['defaultSampleRate'])} Hz | {int(d['maxInputChannels'])} channels")
    if not devices:
        print("No WASAPI loopback devices available.")


def resolve_name(devices, name):
    matches = [d for d in devices if d["name"] == name]
    if len(matches) != 1:
        reason = "missing" if not matches else "ambiguous (duplicate names)"
        raise AudioSourceError(f"Source {name!r} is {reason}. "
                               "Run src/list_audio_devices.py --select again. "
                               "Capture stopped; no automatic system-mix fallback.")
    return matches[0]


def load_source(path=CONFIG_PATH):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("version") != 1
                or not isinstance(data.get("loopback_name"), str)
                or not data["loopback_name"].strip()):
            raise ValueError("invalid source config")
        return data["loopback_name"]
    except (OSError, ValueError) as exc:
        raise AudioSourceError(f"Cannot read audio source from {path}: {exc}. "
                               "Run src/list_audio_devices.py --select first.") from exc


def save_source(device, path=CONFIG_PATH):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": 1, "loopback_name": device["name"]},
                                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    print(f"[AUDIO] Saved source to {path}")


def log_device(device):
    print(f"[AUDIO] WASAPI endpoint={device['name']!r}; "
          f"current_index={int(device['index'])}; host_api={int(device['hostApi'])}; "
          f"loopback={device['isLoopbackDevice']}; "
          f"rate={int(device['defaultSampleRate'])} Hz; "
          f"channels={int(device['maxInputChannels'])}")


def capture_format(device, target_rate=16000, vad_chunk=512):
    rate = int(device["defaultSampleRate"])
    channels = int(device["maxInputChannels"])
    if rate <= 0 or channels <= 0:
        raise AudioSourceError("Invalid endpoint format")
    divisor = gcd(rate, target_rate)
    up, down = target_rate // divisor, rate // divisor
    # Integral resampling per read avoids cumulative length drift.
    # 48 kHz: 1536 -> 512; 44.1 kHz: 1323 -> 480, buffered for Silero.
    frames = down * max(1, round(vad_chunk / up))
    return rate, channels, frames, up, down


def validate_format(p, device):
    rate, channels, *_ = capture_format(device)
    try:
        supported = p.is_format_supported(
            rate, input_device=int(device["index"]),
            input_channels=channels, input_format=pyaudio.paInt16)
        if not supported:
            raise ValueError("unsupported format")
    except ValueError as exc:
        raise AudioSourceError(f"Endpoint does not support INT16 capture: {exc}") from exc


def source_arguments(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--device", help="Exact loopback name (one run; does not save)")
    group.add_argument("--select", action="store_true", help="Choose and save source")


def choose_source(p, args):
    devices = loopback_devices(p)
    if args.select:
        print_devices(devices)
        if not devices:
            raise AudioSourceError("No source to select")
        try:
            index = int(input("Loopback index to save (Ctrl+C to cancel): "))
        except (ValueError, EOFError) as exc:
            raise AudioSourceError("Invalid selection; config unchanged") from exc
        candidates = [d for d in devices if int(d["index"]) == index]
        if len(candidates) != 1:
            raise AudioSourceError("Not a listed loopback index; config unchanged")
        device = resolve_name(devices, candidates[0]["name"])
        validate_format(p, device)
        save_source(device)
    else:
        name = args.device if args.device is not None else load_source()
        device = resolve_name(devices, name)
        validate_format(p, device)
    log_device(device)
    return device


def main():
    parser = argparse.ArgumentParser(description="List or select WASAPI loopback source")
    source_arguments(parser)
    args = parser.parse_args()
    try:
        with pyaudio.PyAudio() as p:
            if args.select or args.device is not None:
                choose_source(p, args)
            else:
                try:
                    default = p.get_default_wasapi_device(d_out=True)
                    print(f"DEFAULT WASAPI OUTPUT: {default['name']} "
                          f"| index={int(default['index'])} "
                          f"| {int(default['defaultSampleRate'])} Hz")
                except (OSError, ValueError) as exc:
                    print(f"[AUDIO] Default output unavailable: {exc}")
                print_devices(loopback_devices(p))
        return 0
    except (AudioSourceError, OSError) as exc:
        print(f"[AUDIO ERROR] {exc}")
        return 2
    except KeyboardInterrupt:
        return 130
