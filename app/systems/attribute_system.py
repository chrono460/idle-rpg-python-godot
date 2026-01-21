from typing import Dict, List, Set, Optional
from app.ecs.system import System
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.components.skill_state_component import SkillStateComponent
from app.models.config_models import GameConfig

class AttributeCalculationSystem(System):
    """
    System responsible for calculating final attribute values based on base values,
    modifiers, and configured formulas.
    Also aggregates stats from equipped items and skill trees.
    """

    def __init__(self, config: GameConfig):
        self.config = config
        # Optimization: O(1) lookup map for item definitions
        self._item_map = {i.id: i for i in config.items}
        self._topo_order = []
        self._init_formulas()

    def _init_formulas(self):
        """
        Pre-processes formulas to establish calculation order (topological sort)
        and compile expressions.
        """
        self._compiled_formulas = {}

        # 1. Build dependency graph
        adj = {f.target_attr: set(f.dependencies) for f in self.config.formulas}
        all_targets = set(adj.keys())

        # 2. Topological sort
        # Using Kahn's algorithm or DFS
        visited = set()
        temp_mark = set()
        order = []

        def visit(n):
            if n in temp_mark:
                raise ValueError(f"Circular dependency detected involving {n}")
            if n not in visited:
                temp_mark.add(n)
                for m in adj.get(n, []):
                    # We only care about dependencies that are also calculated targets (formulas)
                    # If a dependency is a primary attribute (no formula), it's a leaf.
                    if m in all_targets:
                        visit(m)
                temp_mark.remove(n)
                visited.add(n)
                order.append(n)

        for target in all_targets:
            if target not in visited:
                visit(target)

        self._topo_order = order

        # 3. Store formulas for quick access
        self._formula_map = {f.target_attr: f for f in self.config.formulas}

        # 4. Compile formulas for performance
        for f in self.config.formulas:
            try:
                # Compile expression to code object
                code_obj = compile(f.expression, f"<formula:{f.target_attr}>", "eval")
                self._compiled_formulas[f.target_attr] = code_obj
            except Exception as e:
                print(f"Error compiling formula for {f.target_attr}: {e}")
                self._compiled_formulas[f.target_attr] = None

    def process(self, dt: float):
        """
        Recalculates attributes for all entities with an AttributeComponent.
        """
        for entity, (attr_comp,) in self.world.get_components(AttributeComponent):
            # Optimization: Skip if not dirty
            if not getattr(attr_comp, "_is_dirty", True):
                continue

            # Check for EquipmentComponent
            eq_comp: Optional[EquipmentComponent] = None
            try:
                eq_comp = self.world.get_component(entity.uid, EquipmentComponent)
            except Exception as e:
                pass

            # Check for BattleStateComponent (for Buffs)
            battle_state: Optional[BattleStateComponent] = None
            try:
                battle_state = self.world.get_component(entity.uid, BattleStateComponent)
            except Exception as e:
                pass

            # Check for SkillStateComponent (for Passive Skills)
            skill_state: Optional[SkillStateComponent] = None
            try:
                skill_state = self.world.get_component(entity.uid, SkillStateComponent)
            except Exception as e:
                pass

            self.calculate_attributes(attr_comp, eq_comp, battle_state, skill_state)

            # Reset Dirty Flag
            attr_comp._is_dirty = False

    def _collect_equipment_stats(self, eq_comp: EquipmentComponent) -> Dict[str, float]:
        """
        Aggregates attributes from all equipped items.
        """
        total_stats = {}

        for slot, item_entity_id in eq_comp.slots.items():
            if not item_entity_id:
                continue

            # Re-do logic with item-scope aggregation
            item_stats = {}

            # Base
            try:
                item_attr = self.world.get_component(item_entity_id, AttributeComponent)
                for k, v in item_attr.base_values.items():
                    item_stats[k] = item_stats.get(k, 0.0) + v
            except:
                pass

            # Affixes
            try:
                item_affix = self.world.get_component(item_entity_id, AffixComponent)
                for k, v in item_affix.affixes.items():
                    item_stats[k] = item_stats.get(k, 0.0) + v
            except:
                pass

            # Apply Enhancement Multiplier
            try:
                item_enh = self.world.get_component(item_entity_id, ItemEnhancementComponent)
                if item_enh.level > 0:
                    mult = 1.0 + (item_enh.level * 0.1)
                    for k in item_stats:
                        item_stats[k] *= mult
            except:
                pass

            # Add to total
            for k, v in item_stats.items():
                total_stats[k] = total_stats.get(k, 0.0) + v

            # 4. Sockets (Gems)
            if self.world.has_component(item_entity_id, ItemEnhancementComponent):
                item_enh = self.world.get_component(item_entity_id, ItemEnhancementComponent)
                for gem_id in item_enh.sockets:
                    # Look up Gem Definition
                    gem_def = self._item_map.get(gem_id)
                    if gem_def and gem_def.base_stats:
                        for k, v in gem_def.base_stats.items():
                            total_stats[k] = total_stats.get(k, 0.0) + v

        return total_stats

    def _collect_buff_stats(self, battle_state: BattleStateComponent) -> (Dict[str, float], Dict[str, float]):
        """
        Aggregates attributes from active STAT_MOD status effects.
        Returns a tuple of (flat_modifiers, pct_modifiers).
        """
        flat_stats = {}
        pct_stats = {}
        for effect in battle_state.status_effects:
            if effect.effect_type == "STAT_MOD" and not effect.is_expired:
                val = effect.value * effect.stacks
                if effect.stat_id:
                    if getattr(effect, 'modifier_type', 'FLAT') == 'PCT':
                        pct_stats[effect.stat_id] = pct_stats.get(effect.stat_id, 0.0) + val
                    else:
                        flat_stats[effect.stat_id] = flat_stats.get(effect.stat_id, 0.0) + val
        return flat_stats, pct_stats

    def calculate_attributes(self, attr_comp: AttributeComponent, eq_comp: Optional[EquipmentComponent] = None, battle_state: Optional[BattleStateComponent] = None, skill_state: Optional[SkillStateComponent] = None):
        """
        Performs the calculation logic for a single component.
        """
        # 1. Copy base values to final values as a starting point
        attr_comp.final_values = attr_comp.base_values.copy()

        # 2. Collect Equipment Stats
        equipment_stats = {}
        if eq_comp:
            equipment_stats = self._collect_equipment_stats(eq_comp)

        # 3. Collect Buff Stats
        buff_flat = {}
        buff_pct = {}
        if battle_state:
            buff_flat, buff_pct = self._collect_buff_stats(battle_state)

        # 4. Collect Skill Stats
        # Logic: SkillBookSystem updates attr_comp.modifiers directly.
        # So we don't need to add them again here.
        # However, if we wanted this system to be stateless regarding skills, we would calculate here.
        # But we chose the stateful approach for performance/simplicity in SkillBookSystem.

        # 5. Apply Modifiers (Base + Equipment + Buffs + Skills)

        # Consolidate all FLAT modifiers
        effective_modifiers = attr_comp.modifiers.copy()

        for k, v in equipment_stats.items():
            effective_modifiers[k] = effective_modifiers.get(k, 0.0) + v

        for k, v in buff_flat.items():
            effective_modifiers[k] = effective_modifiers.get(k, 0.0) + v

        # Consolidate all PCT modifiers
        effective_pct = attr_comp.modifiers_pct.copy()
        for k, v in buff_pct.items():
            effective_pct[k] = effective_pct.get(k, 0.0) + v

        # 6. Apply modifiers to non-formula attributes (Primary/Base attributes)
        # Formula: Final = (Base + Flat) * (1 + Pct)
        for attr_id, flat_val in effective_modifiers.items():
            if attr_id not in self._formula_map:
                base = attr_comp.final_values.get(attr_id, 0.0)
                pct = effective_pct.get(attr_id, 0.0)
                attr_comp.final_values[attr_id] = (base + flat_val) * (1.0 + pct)

        # Ensure base values without flat modifiers also get percentage application
        for attr_id, pct_val in effective_pct.items():
             if attr_id not in self._formula_map and attr_id not in effective_modifiers:
                 base = attr_comp.final_values.get(attr_id, 0.0)
                 attr_comp.final_values[attr_id] = base * (1.0 + pct_val)

        # 7. Apply formulas in topological order
        context = attr_comp.final_values

        for target_id in self._topo_order:
            formula = self._formula_map[target_id]
            try:
                # Prepare context
                safe_context = {dep: context.get(dep, 0.0) for dep in formula.dependencies}

                # Evaluate expression
                # Optimization: Use pre-compiled code object if available
                code_obj = self._compiled_formulas.get(target_id)
                if code_obj:
                    base_calculated = eval(code_obj, {"__builtins__": None}, safe_context)
                else:
                    # Fallback to slow string eval
                    base_calculated = eval(formula.expression, {"__builtins__": None}, safe_context)

                # Apply modifiers
                flat_val = effective_modifiers.get(target_id, 0.0)
                pct_val = effective_pct.get(target_id, 0.0)

                final_val = (base_calculated + flat_val) * (1.0 + pct_val)

                attr_comp.final_values[target_id] = float(final_val)

            except Exception as e:
                attr_comp.final_values[target_id] = 0.0
