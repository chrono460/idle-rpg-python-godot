import random
import hashlib
from typing import Any, List, TypeVar, Sequence

T = TypeVar('T')

class SeededRNG:
    """
    A wrapper around Python's random.Random to ensure deterministic behavior based on a seed.
    Strictly forbids using the global random module.
    """
    def __init__(self, seed: Any):
        """
        Initialize the RNG with a seed.

        Args:
            seed: Can be int, str, bytes, etc.
        """
        self._seed = seed
        self._rng = random.Random(seed)

    @property
    def seed(self) -> Any:
        return self._seed

    def random(self) -> float:
        """Returns the next random floating point number in the range [0.0, 1.0)."""
        return self._rng.random()

    def uniform(self, a: float, b: float) -> float:
        """Return a random floating point number N such that a <= N <= b for a <= b and b <= N <= a for b < a."""
        return self._rng.uniform(a, b)

    def randint(self, a: int, b: int) -> int:
        """Return a random integer N such that a <= N <= b."""
        return self._rng.randint(a, b)

    def choice(self, seq: Sequence[T]) -> T:
        """Return a random element from the non-empty sequence seq."""
        return self._rng.choice(seq)

    def shuffle(self, x: List[Any]) -> None:
        """Shuffle list x in place, and return None."""
        self._rng.shuffle(x)

    def sample(self, population: Sequence[T], k: int) -> List[T]:
        """Return a k length list of unique elements chosen from the population sequence."""
        return self._rng.sample(population, k)

def generate_battle_seed(player_uid: str, battle_id: str = "") -> str:
    """
    Generates a deterministic seed string from a player UID and optional battle ID.

    Args:
        player_uid (str): The player's unique identifier.
        battle_id (str, optional): An optional battle identifier. Defaults to "".

    Returns:
        str: A SHA256 hash string serving as the seed.
    """
    # Simple combination, can be more complex hashing if needed.
    # Using SHA256 to ensure it's mixed well.
    raw = f"{player_uid}:{battle_id}"
    return hashlib.sha256(raw.encode()).hexdigest()
