from app.engines.pose.analyzers.base import BaseExerciseAnalyzer
from app.engines.pose.analyzers.squat import SquatAnalyzer
from app.engines.pose.analyzers.pushup import PushupAnalyzer
from app.engines.pose.analyzers.curl import CurlAnalyzer
from app.engines.pose.analyzers.jumping_jack import JumpingJackAnalyzer
from app.engines.pose.analyzers.plank import PlankAnalyzer


SUPPORTED_EXERCISES = ("squat", "pushup", "curl", "jumping_jack", "plank")


def create_analyzer(exercise_type: str) -> BaseExerciseAnalyzer:
    mapping = {
        "squat": SquatAnalyzer,
        "pushup": PushupAnalyzer,
        "curl": CurlAnalyzer,
        "jumping_jack": JumpingJackAnalyzer,
        "plank": PlankAnalyzer,
    }
    cls = mapping.get(exercise_type, SquatAnalyzer)
    return cls()
