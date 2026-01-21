import pytest
from uuid import UUID
from app.ecs.entity import Entity
from app.ecs.component import Component
from app.ecs.world import World, ComponentNotFoundError, EntityNotFoundError

class MockComponent(Component):
    pass

class AnotherComponent(Component):
    pass

def test_entity_creation():
    world = World()
    entity = world.create_entity()
    assert isinstance(entity, Entity)
    assert isinstance(entity.uid, UUID)
    assert world.get_entity(entity.uid) == entity

def test_component_management():
    world = World()
    comp = MockComponent()
    entity = world.create_entity(comp)

    assert world.has_component(entity.uid, MockComponent)
    assert world.get_component(entity.uid, MockComponent) == comp

    # Test strict error
    with pytest.raises(ComponentNotFoundError):
        world.get_component(entity.uid, AnotherComponent)

def test_entity_deletion():
    world = World()
    entity = world.create_entity(MockComponent())
    uid = entity.uid

    world.delete_entity(uid)

    with pytest.raises(EntityNotFoundError):
        world.get_entity(uid)

    assert not world.has_component(uid, MockComponent)

def test_get_components_query():
    world = World()
    c1 = MockComponent()
    c2 = AnotherComponent()

    e1 = world.create_entity(c1)
    e2 = world.create_entity(c1, c2)
    e3 = world.create_entity(c2)

    results = list(world.get_components(MockComponent))
    assert len(results) == 2
    assert any(e.uid == e1.uid for e, _ in results)
    assert any(e.uid == e2.uid for e, _ in results)

    results_both = list(world.get_components(MockComponent, AnotherComponent))
    assert len(results_both) == 1
    assert results_both[0][0].uid == e2.uid
