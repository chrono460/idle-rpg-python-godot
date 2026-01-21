import pytest
from app.models.config_models import GameConfig, AttributeDef, FormulaDef
from app.components.attribute_component import AttributeComponent
from app.systems.attribute_system import AttributeCalculationSystem
from app.ecs.world import World

@pytest.fixture
def modifier_config():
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

def test_modifiers_on_primary_attribute(modifier_config):
    world = World()
    system = AttributeCalculationSystem(modifier_config)
    world.add_system(system)

    # Base STR 10, Modifier +5. Final STR should be 15.
    # HP should be 15 * 10 = 150.
    attr_comp = AttributeComponent(
        base_values={"str": 10},
        modifiers={"str": 5}
    )
    world.create_entity(attr_comp)

    system.process(0.1)

    assert attr_comp.final_values["str"] == 15.0, f"Expected 15.0, got {attr_comp.final_values.get('str')}"
    assert attr_comp.final_values["hp"] == 150.0, f"Expected 150.0, got {attr_comp.final_values.get('hp')}"

def test_modifiers_on_secondary_attribute(modifier_config):
    world = World()
    system = AttributeCalculationSystem(modifier_config)
    world.add_system(system)

    # Base STR 10. HP Formula = STR * 10 = 100.
    # Modifier on HP +50. Final HP should be 150.
    attr_comp = AttributeComponent(
        base_values={"str": 10},
        modifiers={"hp": 50}
    )
    world.create_entity(attr_comp)

    system.process(0.1)

    assert attr_comp.final_values["str"] == 10.0
    assert attr_comp.final_values["hp"] == 150.0, f"Expected 150.0, got {attr_comp.final_values.get('hp')}"
