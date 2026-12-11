"""Vérifie le parcours webcam sans matériel audio ni caméra physiques."""
import sys
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

from app.core.video_guestbook import VideoGuestbookRecorder


def test_webcam_recording_produces_playable_video_and_audio(tmp_path: Path):
    class Microphone:
        def __init__(self, *, callback, **_kwargs):
            self.callback = callback

        def start(self):
            self.callback(np.zeros((4800, 1), dtype=np.int16), 4800, None, None)

        def stop(self):
            pass

        def close(self):
            pass

    class SoundDevice:
        InputStream = Microphone

    frames = []
    destination = tmp_path / "message.mp4"
    recorder = None

    def frame_source():
        frames.append(1)
        if len(frames) >= 6:
            recorder.stop_recording()
        return np.full((90, 160, 3), 100, dtype=np.uint8)

    recorder = VideoGuestbookRecorder(frame_source, destination)
    completed, failures = [], []
    recorder.completed.connect(completed.append)
    recorder.failed.connect(failures.append)
    with patch.dict(sys.modules, {"sounddevice": SoundDevice()}):
        recorder.run()

    assert failures == []
    assert completed == [str(destination)]
    with av.open(str(destination)) as container:
        assert len(container.streams.video) == 1
        assert len(container.streams.audio) == 1
        assert (container.streams.video[0].width, container.streams.video[0].height) == (160, 90)
        assert len(list(container.decode(video=0))) > 0
