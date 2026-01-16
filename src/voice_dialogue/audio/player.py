import pyaudio
import numpy as np


def play_audio(audio_data, sample_rate=16000):
    """
    Plays audio data directly from memory using PyAudio, avoiding temporary files.
    """
    # PyAudio works with bytes. If the data is a numpy array, convert it.
    # The synthesizer returns a float array, so we need to convert to 16-bit PCM.
    if isinstance(audio_data, np.ndarray):
        if audio_data.dtype != np.int16:
            audio_data = (audio_data * 32767).astype(np.int16)
        audio_bytes = audio_data.tobytes()
    else:
        # If it's already bytes, use it directly
        audio_bytes = audio_data

    p = pyaudio.PyAudio()

    stream = p.open(format=pyaudio.paInt16,
                    channels=1,
                    rate=sample_rate,
                    output=True)

    stream.write(audio_bytes)

    stream.stop_stream()
    stream.close()

    p.terminate()
