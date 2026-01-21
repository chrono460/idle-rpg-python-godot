import pytest
from app.utils.seeded_rng import SeededRNG, generate_battle_seed

def test_rng_determinism():
    seed = "test_seed_123"
    rng1 = SeededRNG(seed)
    rng2 = SeededRNG(seed)

    # Sequence of random numbers should be identical
    assert rng1.random() == rng2.random()
    assert rng1.randint(1, 100) == rng2.randint(1, 100)
    assert rng1.uniform(0.5, 2.5) == rng2.uniform(0.5, 2.5)

    list1 = [1, 2, 3, 4, 5]
    list2 = [1, 2, 3, 4, 5]
    rng1.shuffle(list1)
    rng2.shuffle(list2)
    assert list1 == list2

def test_rng_divergence():
    rng1 = SeededRNG("seed_a")
    rng2 = SeededRNG("seed_b")

    # Should be different (extremely high probability)
    assert rng1.random() != rng2.random()

def test_seed_generation():
    uid = "player_1"
    seed1 = generate_battle_seed(uid, "battle_1")
    seed2 = generate_battle_seed(uid, "battle_1")
    seed3 = generate_battle_seed(uid, "battle_2")

    assert seed1 == seed2
    assert seed1 != seed3
