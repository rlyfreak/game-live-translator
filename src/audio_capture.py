import argparse
from pathlib import Path
import wave

import pyaudiowpatch as pyaudio
from audio_devices import AudioSourceError, choose_source, source_arguments


ROOT = Path(__file__).resolve().parent.parent
OUTPUT_FILE = ROOT / "samples" / "live_test.wav"

RECORD_SECONDS = 8
CHUNK = 1024


def record_system_audio(args=None):
    if args is None:
        args = argparse.Namespace(device=None, select=False)
    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with pyaudio.PyAudio() as p:
        device = choose_source(p, args)

        print("=" * 60)
        print("SYSTEM AUDIO CAPTURE")
        print("=" * 60)

        print(f"Device:   {device['name']}")
        print(f"Index:    {device['index']}")
        print(f"Rate:     {device['defaultSampleRate']}")
        print(f"Channels: {device['maxInputChannels']}")

        rate = int(device["defaultSampleRate"])
        channels = int(device["maxInputChannels"])

        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=int(device["index"]),
            frames_per_buffer=CHUNK,
        )

        print()
        print(
            f"Recording for {RECORD_SECONDS} seconds..."
        )
        print("Play some English speech now.")

        frames = []

        try:
            for _ in range(
                int(rate / CHUNK * RECORD_SECONDS)
            ):
                data = stream.read(
                    CHUNK,
                    exception_on_overflow=False,
                )

                frames.append(data)

        finally:
            stream.stop_stream()
            stream.close()

        sample_width = p.get_sample_size(
            pyaudio.paInt16
        )

    with wave.open(str(OUTPUT_FILE), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(b"".join(frames))

    print()
    print("=" * 60)
    print("DONE")
    print("=" * 60)
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Record 8 seconds from selected loopback")
    source_arguments(parser)
    try:
        record_system_audio(parser.parse_args())
    except (AudioSourceError, OSError) as exc:
        print(f"[AUDIO ERROR] {exc}")
        raise SystemExit(2)
    except KeyboardInterrupt:
        raise SystemExit(130)
