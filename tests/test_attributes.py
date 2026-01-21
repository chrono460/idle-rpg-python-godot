import pytest
from app.models.config_models import GameConfig, AttributeDef, FormulaDef, EntityConfig
from app.components.attribute_component import AttributeComponent
from app.systems.attribute_system import AttributeCalculationSystem
from app.ecs.world import World

@pytest.fixture
def basic_config():
    return GameConfig(
        attributes=[
            AttributeDef(id="str", type="primary", name="Strength", default=10),
            AttributeDef(id="hp", type="secondary", name="HP", default=100)
        ],
        formulas=[
            FormulaDef(target_attr="hp", expression="str * 10", dependencies=["str"])
        ],
        entities=[]
    )

def test_attribute_calculation(basic_config):
    world = World()
    system = AttributeCalculationSystem(basic_config)
    world.add_system(system)

    attr_comp = AttributeComponent(base_values={"str": 15})
    entity = world.create_entity(attr_comp)

    # Run system
    system.process(0.1)

    # Check result: hp = 15 * 10 = 150
    assert attr_comp.final_values["hp"] == 150.0
    assert attr_comp.final_values["str"] == 15.0

def test_dependency_chain():
    # A -> B -> C
    config = GameConfig(
        attributes=[
            AttributeDef(id="a", type="primary", name="A", default=1),
            AttributeDef(id="b", type="secondary", name="B", default=0),
            AttributeDef(id="c", type="secondary", name="C", default=0)
        ],
        formulas=[
            FormulaDef(target_attr="c", expression="b * 2", dependencies=["b"]),
            FormulaDef(target_attr="b", expression="a + 5", dependencies=["a"])
        ],
        entities=[]
    )

    world = World()
    system = AttributeCalculationSystem(config)
    world.add_system(system)  # Register system so it gets the 'world' reference

    attr_comp = AttributeComponent(base_values={"a": 10})
    world.create_entity(attr_comp)

    system.process(0)

    # b = 10 + 5 = 15
    # c = 15 * 2 = 30
    assert attr_comp.final_values["b"] == 15.0
    assert attr_comp.final_values["c"] == 30.0

def test_circular_dependency_detection():
    # A -> B -> A
    config = GameConfig(
        attributes=[
            AttributeDef(id="a", type="secondary", name="A", default=0),
            AttributeDef(id="b", type="secondary", name="B", default=0)
        ],
        formulas=[
            FormulaDef(target_attr="a", expression="b", dependencies=["b"]),
            FormulaDef(target_attr="b", expression="a", dependencies=["a"])
        ],
        entities=[]
    )

    with pytest.raises(ValueError, match="Circular dependency"):
        AttributeCalculationSystem(config)
