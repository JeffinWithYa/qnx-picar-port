"""Endpoint short live commands on PiCar and send them to its warm local models."""

from collections import deque
import io
import json
import os
import re
import statistics
import subprocess
import time
from urllib.request import Request, urlopen
import wave

PHRASES = {
    "patrol the orchard": 0, "patrol the forest": 0, "orchard patrol": 0,
    "inspect charizard": 1, "inspect the figure": 1, "inspect the figurine": 1,
    "call for backup": 1,
}


def select_skill(words, port, cache=None):
    phrase = " ".join(re.findall(r"[a-z]+", words.lower())).removeprefix("please ")
    expected = PHRASES.get(phrase)
    if expected is None:
        return None
    if cache is not None and phrase in cache:
        print("Using the plan Qwen prepared for this exact phrase.", flush=True)
        return cache[phrase]
    prompt = ("<|im_start|>system\nRoute a spoken command. 1=forest patrol. "
              "2=inspect a figure with backup. 3=hold. Output only a digit.<|im_end|>\n"
              f"<|im_start|>user\n{phrase.capitalize()}.<|im_end|>\n"
              "<|im_start|>assistant\n<think>\n\n</think>\n\n")
    body = dict(prompt=prompt, cache_prompt=True, n_predict=1, temperature=0, grammar="root ::= [123]")
    request = Request(f"http://127.0.0.1:{port}/completion", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=12) as response:
        token = json.loads(response.read(65536))["content"].strip()
    selected = {"1": 0, "2": 1}.get(token)
    if cache is not None and selected == expected:
        cache[phrase] = selected
    return selected if selected == expected else None


def utterance(pipe):
    import numpy as np
    # The USB helper emits a bounded 48 kHz mono WAV into the pipe.
    with wave.open(pipe, "rb") as source:
        if source.getparams()[:3] != (1, 2, 48000):
            raise ValueError("unexpected live microphone format")
        lead = deque(maxlen=12)
        noise = deque(maxlen=50)
        frames = []
        speech = quiet = voiced = 0
        while True:
            raw = source.readframes(960)
            if len(raw) != 1920:
                return None
            samples = np.frombuffer(raw, dtype="<i2")
            rms = float(samples.std())
            threshold = max(25, 3.5 * (statistics.median(noise) if noise else 8))
            if not frames:
                lead.append(samples)
                speech = speech + 1 if rms >= threshold else 0
                if rms < threshold:
                    noise.append(rms)
                if speech >= 3:
                    frames.extend(lead)
                    voiced = speech
            else:
                frames.append(samples)
                quiet = quiet + 1 if rms < threshold else 0
                voiced += int(rms >= threshold)
                if quiet >= 22:
                    if voiced < 9:
                        # Ignore brief clicks in the same open USB stream.
                        frames.clear()
                        lead.clear()
                        speech = quiet = voiced = 0
                        continue
                    break
                if len(frames) >= 250:
                    raise ValueError("command too long; use a short stage phrase")
    audio = np.concatenate(frames).astype(np.float32)
    audio -= audio.mean()
    # Average groups of three for the speech-band 48-to-16 kHz conversion.
    audio = audio.reshape(-1, 3).mean(axis=1)
    gain = min(20., 16384 / max(1., float(np.max(np.abs(audio)))))
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(np.clip(audio * gain, -32768, 32767).astype("<i2").tobytes())
    return data.getvalue()


def listen(helper, seconds):
    command = [str(helper), str(seconds), "-"]
    if os.geteuid() != 0:
        command = ["sudo", "-n", *command]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            try:
                clip = utterance(process.stdout)
            except (EOFError, wave.Error) as error:
                raise OSError("microphone helper did not stream a WAV header; check --mic") from error
            endpoint = time.monotonic()
        finally:
            process.stdout.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=3)
    if clip is None and process.returncode:
        raise OSError(f"microphone helper exited with {process.returncode}")
    return clip, endpoint


def recognize(wav, port):
    boundary = "picarStageWav"
    header = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
              'filename="command.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode()
    request = Request(f"http://127.0.0.1:{port}/inference",
                      header + wav + f"\r\n--{boundary}--\r\n".encode(),
                      {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urlopen(request, timeout=12) as response:
        text = json.loads(response.read(8192))["text"]
    if not isinstance(text, str):
        raise ValueError("invalid Whisper response")
    return text.strip()
