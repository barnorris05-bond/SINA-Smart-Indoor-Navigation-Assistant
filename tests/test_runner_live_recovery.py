from app.pipeline import FrameResult
from app.runner import run_loop
from camera.device import Frame
from navigation.navigator import NavigationDecision
from navigation.navigation_types import NavigationAction


class IntermittentLiveSource:
    is_live = True
    fps = 30.0

    def __init__(self):
        self.reads = iter((None, Frame(
            image=__import__("numpy").zeros((2, 2, 3), dtype="uint8"),
            index=0, timestamp=1.0,
        )))

    def read(self):
        return next(self.reads, None)


class OneFramePipeline:
    def __init__(self):
        self.frames = 0

    def process(self, frame):
        self.frames += 1
        return FrameResult(
            frame.index, frame.timestamp, [],
            NavigationDecision(NavigationAction.CONTINUE, "test"),
        )


def test_live_runner_waits_through_temporary_missing_frame():
    pipeline = OneFramePipeline()

    stats = run_loop(IntermittentLiveSource(), pipeline, max_frames=1)

    assert stats.frames == 1
    assert pipeline.frames == 1
