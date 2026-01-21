import math
from typing import Dict, Any, Optional
from app.ecs.entity import Entity
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent
from app.models.combat_models import CombatPayload, BattleConfig
from app.utils.seeded_rng import SeededRNG

class AttrWrapper:
    __slots__ = ('comp',)
    def __init__(self, comp):
        self.comp = comp
    def __getattr__(self, name):
        return self.comp.get_value(name)
    def get(self, name, default=0.0):
        return self.comp.get_value(name, default)

class CombatPipeline:
    """
    Executes the deep combat logic pipeline (9 nodes).
    Now supports HEAL logic.
    """

    def __init__(self, config: BattleConfig):
        self.config = config
        # Pre-compile formulas for performance
        self._compiled_formulas = {}
        self._compile_formulas()

    def _compile_formulas(self):
        """Pre-compiles formula strings into code objects."""
        formulas = {
            'hit_chance': self.config.hit_chance_formula,
            'crit_chance': self.config.crit_chance_formula,
            'damage': self.config.damage_formula,
            'healing': self.config.healing_formula,
            'mitigation_k': self.config.mitigation_k_formula,
            'defense': self.config.defense_formula,
        }

        for key, formula_str in formulas.items():
            if not formula_str: continue # Healing might be optional
            try:
                self._compiled_formulas[key] = compile(formula_str, f"<formula:{key}>", "eval")
            except Exception as e:
                print(f"Error compiling formula {key}: {e}")
                self._compiled_formulas[key] = None

    def _eval_formula(self, formula_key: str, attacker: AttributeComponent, target: AttributeComponent, **kwargs) -> float:
        """
        Evaluates a pre-compiled formula.
        """
        code_obj = self._compiled_formulas.get(formula_key)
        if not code_obj:
            return 0.0

        context = {
            "attacker": AttrWrapper(attacker),
            "target": AttrWrapper(target),
            "math": math,
            "base_hit_rate": self.config.base_hit_rate,
            "base_crit_rate": self.config.base_crit_rate,
        }

        if kwargs:
            context.update(kwargs)

        try:
            return float(eval(code_obj, {"__builtins__": {}}, context))
        except Exception as e:
            return 0.0

    def execute(self, payload: CombatPayload, att_attrs: AttributeComponent, tar_attrs: AttributeComponent, tar_state: BattleStateComponent, att_state: Optional[BattleStateComponent] = None) -> CombatPayload:
        rng = SeededRNG(payload.seed)

        if payload.skill_type == "HEAL":
            return self._execute_heal(rng, payload, att_attrs, tar_attrs, tar_state)
        elif payload.skill_type == "BUFF":
            # Buffs just hit (if they have target_type logic) or self-apply.
            # Usually they "Hit" to apply status effects.
            payload.is_hit = True
            return payload
        else:
            return self._execute_damage(rng, payload, att_attrs, tar_attrs, tar_state)

    def _execute_heal(self, rng: SeededRNG, payload: CombatPayload, att_attrs: AttributeComponent, tar_attrs: AttributeComponent, tar_state: BattleStateComponent) -> CombatPayload:
        # 1. Hit Check?
        # Healing usually doesn't miss allies.
        payload.is_hit = True

        # 2. Crit Check
        crit_chance = self._eval_formula('crit_chance', att_attrs, tar_attrs)
        is_crit = rng.random() < crit_chance
        payload.is_crit = is_crit
        if is_crit:
            payload.tags.append("CRIT")

        # 3. Base Heal Calculation
        base_heal = self._eval_formula('healing', att_attrs, tar_attrs)

        # Apply Skill Multiplier and Flat Bonus
        raw_heal = (base_heal * payload.skill_multiplier) + payload.skill_flat_bonus

        if is_crit:
            crit_dmg_mult = att_attrs.get_value("attr_crit_dmg")
            if crit_dmg_mult <= 0:
                crit_dmg_mult = self.config.base_crit_damage_multiplier
            raw_heal *= crit_dmg_mult

        # 4. Healing Modifiers (Optional)
        # E.g. Attacker Healing Power, Target Received Healing
        # heal_eff = att_attrs.get_value("attr_heal_eff")
        # recv_heal = tar_attrs.get_value("attr_recv_heal")
        # raw_heal *= (1.0 + heal_eff + recv_heal)

        payload.heal_amount = max(0.0, raw_heal)

        # Apply to Target
        tar_state.current_hp = min(tar_state.max_hp, tar_state.current_hp + payload.heal_amount)

        return payload

    def _execute_damage(self, rng: SeededRNG, payload: CombatPayload, att_attrs: AttributeComponent, tar_attrs: AttributeComponent, tar_state: BattleStateComponent) -> CombatPayload:
        # --- Node 1: Hit/Miss Check ---
        hit_chance = self._eval_formula('hit_chance', att_attrs, tar_attrs)

        # ROOT Check (Target)
        if tar_state.is_stunned or tar_state.is_frozen or getattr(tar_state, 'is_rooted', False):
             hit_chance = 1.0

        if rng.random() > hit_chance:
            payload.is_hit = False
            payload.tags.append("MISS")
            return payload
        payload.is_hit = True

        # --- Node 2: Crit Check ---
        crit_chance = self._eval_formula('crit_chance', att_attrs, tar_attrs)
        is_crit = rng.random() < crit_chance
        payload.is_crit = is_crit
        if is_crit:
            payload.tags.append("CRIT")

        # --- Node 3: Raw Damage Calculation ---
        base_dmg = self._eval_formula('damage', att_attrs, tar_attrs)

        # Apply Skill Multiplier and Flat Bonus
        raw_dmg = (base_dmg * payload.skill_multiplier) + payload.skill_flat_bonus

        if is_crit:
            crit_dmg_mult = att_attrs.get_value("attr_crit_dmg")
            if crit_dmg_mult <= 0:
                crit_dmg_mult = self.config.base_crit_damage_multiplier
            raw_dmg *= crit_dmg_mult

        payload.raw_damage = max(0.0, raw_dmg)

        # --- Node 4: Elemental/Attribute Modifiers ---
        ele_bonus = 0.0
        ele_res = 0.0

        target_element = "neutral"
        elements = ["metal", "wood", "water", "fire", "earth"]

        if payload.damage_type in elements:
            ele_bonus = att_attrs.get_value(f"attr_dmg_{payload.damage_type}")
            ele_res = tar_attrs.get_value(f"attr_res_{payload.damage_type}")

        ele_mod = 1.0 + ele_bonus - ele_res

        matrix_mult = 1.0
        for el in elements:
            if tar_attrs.get_value(f"attr_is_{el}") > 0:
                target_element = el
                break

        if self.config.elemental_matrix and payload.damage_type in self.config.elemental_matrix:
            matrix_mult = self.config.elemental_matrix[payload.damage_type].get(target_element, 1.0)

        final_ele_mod = ele_mod * matrix_mult
        dmg_after_ele = payload.raw_damage * max(0.0, final_ele_mod)

        # --- Node 5: Defense Mitigation ---
        pen_pct = 0.0

        if payload.damage_type == "physical":
             def_val = tar_attrs.get_value("attr_def")
             pen_flat = att_attrs.get_value("attr_pen_phy")
             pen_pct = att_attrs.get_value("attr_pen_phy_pct")
        else:
             def_val = tar_attrs.get_value("attr_def_mag")
             pen_flat = att_attrs.get_value("attr_pen_mag")
             pen_pct = att_attrs.get_value("attr_pen_mag_pct")

        effective_def = def_val * (1.0 - pen_pct) - pen_flat
        effective_def = max(0.0, effective_def)

        k_val = self._eval_formula('mitigation_k', att_attrs, tar_attrs)
        if k_val <= 0: k_val = 100.0

        mitigated_dmg = self._eval_formula(
            'defense',
            att_attrs,
            tar_attrs,
            damage=dmg_after_ele,
            K=k_val,
            defense=effective_def
        )
        payload.mitigated_damage = max(0.0, mitigated_dmg)

        # --- Node 6: Global & Tertiary Modifiers ---
        amp = att_attrs.get_value("attr_dmg_amp")
        red = tar_attrs.get_value("attr_dmg_red")

        boss_mod = 0.0
        if tar_attrs.get_value("attr_is_boss") > 0:
             boss_mod = att_attrs.get_value("attr_dmg_boss")

        pvp_mod = 0.0
        if tar_attrs.get_value("attr_is_player") > 0:
             pvp_mod = att_attrs.get_value("attr_dmg_pvp")

        dmg_after_global = payload.mitigated_damage * (1.0 + amp + boss_mod + pvp_mod) * (1.0 - red)
        dmg_after_global = max(0.0, dmg_after_global)

        # --- Node 7: Special Damage Types ---
        true_dmg = payload.true_damage_amount

        execute_threshold = payload.execute_threshold
        if execute_threshold <= 0:
            execute_threshold = att_attrs.get_value("attr_execute_line")

        execute_dmg = 0.0
        if execute_threshold > 0:
            hp_pct = 0.0
            if tar_state.max_hp > 0:
                hp_pct = tar_state.current_hp / tar_state.max_hp

            if hp_pct < execute_threshold:
                 execute_dmg = tar_state.max_hp * 10.0
                 payload.tags.append("EXECUTE")

        final_dmg_calc = dmg_after_global + true_dmg + execute_dmg

        # --- Node 8: Shield Absorption ---
        remaining_dmg = final_dmg_calc
        total_absorbed = 0.0

        shields = tar_state.get_shields()

        for shield in shields:
            if remaining_dmg <= 0: break

            absorb = min(shield.value, remaining_dmg)
            shield.value -= absorb
            remaining_dmg -= absorb
            total_absorbed += absorb

            if shield.value <= 0:
                shield.is_expired = True
                payload.tags.append("SHIELD_BREAK")

        payload.absorbed_by_shield = total_absorbed
        payload.final_damage = remaining_dmg

        # --- Node 9: Final Application ---
        tar_state.current_hp -= payload.final_damage

        # SLEEP Check (Target)
        if payload.final_damage > 0:
            for effect in tar_state.status_effects:
                if "SLEEP" in effect.id.upper() and not effect.is_expired:
                    effect.is_expired = True
                    payload.tags.append("WAKE_UP")

        # Lifesteal
        lifesteal_pct = att_attrs.get_value("attr_lifesteal")
        if lifesteal_pct > 0 and payload.final_damage > 0:
            payload.lifesteal_amount = payload.final_damage * lifesteal_pct

        # Reflect
        reflect_pct = tar_attrs.get_value("attr_reflect")
        if reflect_pct > 0 and payload.final_damage > 0:
            payload.reflect_amount = payload.final_damage * reflect_pct

        if tar_state.current_hp <= 0:
            tar_state.current_hp = 0
            tar_state.is_dead = True
            payload.tags.append("KILL")

        return payload
