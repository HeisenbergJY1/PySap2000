# -*- coding: utf-8 -*-
"""
material.py - Material properties.

Maps to SAP2000 `PropMaterial`.

Usage:
    from structure_core import Material, MaterialType
    
    # Fetch a material
    mat = Material.get_by_name(model, "4000Psi")
    print(f"Elastic modulus: {mat.e}, Poisson ratio: {mat.u}")
    
    # Create a steel material
    steel = Material(
        name="MySteel",
        type=MaterialType.STEEL,
        e=2.0e11,  # Elastic modulus [Pa]
        u=0.3,     # Poisson ratio
        a=1.2e-5,  # Thermal expansion coefficient
        w=76.98e3  # Weight density [N/m^3]
    )
    steel._create(model)
    
    # Add a material from the material library
    name = Material.add_from_library(
        model, MaterialType.REBAR, 
        "United States", "ASTM A706", "Grade 60"
    )
"""

import uuid
from dataclasses import dataclass
from enum import IntEnum
from typing import ClassVar, List, Optional, Tuple

from PySap2000._creation import invalidate_creation_names
from PySap2000._loaded import LoadedFields, fresh_read
from PySap2000._mutation import invalidate_table_metadata
from PySap2000._quantities import material_densities
from PySap2000.com_helper import (
    com_ret,
    commit_write,
    read_name_list,
    required_fields,
    required_values,
    valid_name,
    valid_numbers,
)
from PySap2000.contracts import model_operation
from PySap2000.exceptions import COMError


class MaterialType(IntEnum):
    """
    Material type.

    Matches the SAP2000 `eMatType` enum.
    """
    STEEL = 1           # eMatType_Steel
    CONCRETE = 2        # eMatType_Concrete
    NO_DESIGN = 3       # eMatType_NoDesign
    ALUMINUM = 4        # eMatType_Aluminum
    COLD_FORMED = 5     # eMatType_ColdFormed
    REBAR = 6           # eMatType_Rebar
    TENDON = 7          # eMatType_Tendon


class MaterialSymmetryType(IntEnum):
    """
    Material symmetry type.

    Matches SAP2000 `SymType`.
    """
    ISOTROPIC = 0      # Isotropic
    ORTHOTROPIC = 1    # Orthotropic
    ANISOTROPIC = 2    # Anisotropic
    UNIAXIAL = 3       # Uniaxial


class WeightMassOption(IntEnum):
    """
    `MyOption` values for `SetWeightAndMass`.
    """
    WEIGHT = 1  # Weight density [F/L^3]
    MASS = 2    # Mass density [M/L^3]


@dataclass
class MaterialDamping:
    """
    Material damping data.
    
    Attributes:
        name: Material name
        modal_ratio: Modal damping ratio
        viscous_mass_coeff: Viscous mass-proportional damping coefficient
        viscous_stiff_coeff: Viscous stiffness-proportional damping coefficient
        hysteretic_mass_coeff: Hysteretic mass-proportional damping coefficient
        hysteretic_stiff_coeff: Hysteretic stiffness-proportional damping coefficient
    """
    name: str = ""
    modal_ratio: float = 0.0
    viscous_mass_coeff: float = 0.0
    viscous_stiff_coeff: float = 0.0
    hysteretic_mass_coeff: float = 0.0
    hysteretic_stiff_coeff: float = 0.0


@dataclass
class Material(LoadedFields):
    """
    Material property object mapping to SAP2000 `PropMaterial`.
    
    Attributes:
        name: Material name
        type: Material type (`eMatType`)
        symmetry_type: Symmetry type
        e: Elastic modulus [F/L^2]
        u: Poisson ratio
        g: Shear modulus [F/L^2] (computed for isotropic materials)
        a: Thermal expansion coefficient [1/T]
        w: Weight density [F/L^3]
        m: Mass density [M/L^3]
        color: Display color (`-1` means auto-assign)
        notes: Notes
        guid: Globally unique identifier
    """
    
    # Identity
    name: str = ""
    
    # Type
    type: MaterialType = MaterialType.STEEL
    symmetry_type: MaterialSymmetryType = MaterialSymmetryType.ISOTROPIC
    
    # Mechanical properties
    e: float = 0.0      # Elastic modulus
    u: float = 0.0      # Poisson ratio
    g: float = 0.0      # Shear modulus (read-only, computed by SAP2000)
    a: float = 0.0      # Thermal expansion coefficient
    
    # Physical properties
    w: float = 0.0      # Weight density
    m: float = 0.0      # Mass density
    
    # Optional attributes
    color: int = -1
    notes: str = ""
    guid: Optional[str] = None
    
    # Class metadata
    _object_type: ClassVar[str] = "PropMaterial"
    _identity_field = "name"

    # ==================== Public Methods ====================
    
    @classmethod
    @model_operation(read_only=True)
    def get_by_name(cls, model, name: str) -> 'Material':
        """
        Fetch a material by name.
        
        Args:
            model: `SapModel` object
            name: Material name
            
        Returns:
            A populated `Material` object
            
        Example:
            mat = Material.get_by_name(model, "4000Psi")
            print(f"Elastic modulus: {mat.e}")
        """
        material = cls(name=name)
        material._get(model)
        return material
    
    @classmethod
    @model_operation(read_only=True)
    def get_all(cls, model) -> List['Material']:
        """
        Fetch all materials.
        
        Args:
            model: `SapModel` object
            
        Returns:
            List of `Material` objects
            
        Example:
            materials = Material.get_all(model)
            for m in materials:
                print(f"{m.name}: E={m.e}")
        """
        return [cls.get_by_name(model, name) for name in cls.get_name_list(model)]

    @staticmethod
    def get_count(model, mat_type: Optional[MaterialType] = None) -> int:
        """
        Return the total number of materials.
        
        Args:
            model: `SapModel` object
            mat_type: Optional material type filter
            
        Returns:
            Number of materials
            
        Example:
            # Get the total number of materials
            total = Material.get_count(model)
            
            # Get the number of steel materials
            steel_count = Material.get_count(model, MaterialType.STEEL)
        """
        if mat_type is not None:
            return model.PropMaterial.Count(mat_type.value)
        return model.PropMaterial.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model, mat_type: Optional[MaterialType] = None) -> List[str]:
        """
        Return the list of material names.
        
        Args:
            model: `SapModel` object
            mat_type: Optional material type filter
            
        Returns:
            List of material names
            
        Example:
            # Get all material names
            names = Material.get_name_list(model)
            
            # Get concrete material names
            concrete_names = Material.get_name_list(model, MaterialType.CONCRETE)
        """
        if mat_type is not None:
            return read_name_list(model, "PropMaterial", mat_type.value)
        return read_name_list(model, "PropMaterial")
    
    @staticmethod
    def add_from_library(
        model,
        mat_type: MaterialType,
        region: str,
        standard: str,
        grade: str,
        user_name: str = ""
    ) -> str:
        """
        Add a material from the built-in library.
        
        Args:
            model: `SapModel` object
            mat_type: Material type
            region: Region name such as `"United States"` or `"China"`
            standard: Standard name such as `"ASTM A706"`
            grade: Grade name such as `"Grade 60"` or `"C30"`
            user_name: Optional user-specified material name
            
        Returns:
            Material name assigned by SAP2000
            
        Example:
            name = Material.add_from_library(
                model, MaterialType.REBAR,
                "United States", "ASTM A706", "Grade 60"
            )
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        try:
            return required_values(
                "PropMaterial.AddMaterial", user_name,
                lambda: model.PropMaterial.AddMaterial("", mat_type.value, region, standard, grade, user_name),
                valid_name,
            )[0]
        except COMError as exc:
            exc.details.update(retryable=False, side_effects_possible=True,
                               write_completed=True if exc.details.get("native_return_code") == 0 else "unknown")
            raise

    def set_weight(self, model, weight: float) -> int:
        """
        Set weight density
        
        Args:
            model: SapModel object
            weight: Weight density [F/L³]
            
        Returns:
            `0` on success, nonzero on failure
        """
        if not valid_numbers(weight) or weight < 0:
            raise ValueError("Density must be finite and nonnegative")
        return self._commit_properties(
            model, "SetWeightAndMass", (WeightMassOption.WEIGHT, weight),
            lambda: dict(zip(("w", "m"), material_densities(model, self.name))),
            {"w": weight},
        )

    def set_mass(self, model, mass: float) -> int:
        """
        Set mass density
        
        Args:
            model: SapModel object
            mass: Mass density [M/L³]
            
        Returns:
            `0` on success, nonzero on failure
        """
        if not valid_numbers(mass) or mass < 0:
            raise ValueError("Density must be finite and nonnegative")
        return self._commit_properties(
            model, "SetWeightAndMass", (WeightMassOption.MASS, mass),
            lambda: dict(zip(("w", "m"), material_densities(model, self.name))),
            {"m": mass},
        )

    def set_isotropic(self, model, e: float, u: float, a: float = 0.0) -> int:
        """
        Set isotropic mechanical properties
        
        Args:
            model: SapModel object
            e: Elastic modulus [F/L²]
            u: Poisson's ratio
            a: Thermal expansion coefficient [1/T]
            
        Returns:
            `0` on success, nonzero on failure
        """
        if not valid_numbers(e, u, a) or e <= 0 or not -1 < u < .5:
            raise ValueError("Invalid isotropic properties")

        def refresh():
            values = required_fields("PropMaterial.GetMPIsotropic", self.name,
                                     lambda: model.PropMaterial.GetMPIsotropic(self.name), 4,
                                     validate=valid_numbers)
            return dict(zip(("e", "u", "a", "g"), values), symmetry_type=MaterialSymmetryType.ISOTROPIC)

        return self._commit_properties(model, "SetMPIsotropic", (e, u, a), refresh, {"e": e, "u": u, "a": a})

    def _set_uniaxial(self, model, e, a):
        def refresh():
            values = required_fields("PropMaterial.GetMPUniaxial", self.name,
                                     lambda: model.PropMaterial.GetMPUniaxial(self.name), 2,
                                     validate=valid_numbers)
            return dict(zip(("e", "a"), values), symmetry_type=MaterialSymmetryType.UNIAXIAL)

        return self._commit_properties(model, "SetMPUniaxial", (e, a), refresh, {"e": e, "a": a})

    def _commit_properties(self, model, method, args, refresh, expected):
        invalidate_table_metadata(model)
        state = {}

        def readback():
            state.update(refresh())
            return state

        ret = commit_write(self, lambda: getattr(model.PropMaterial, method)(self.name, *args),
                           readback, context="PropMaterial." + method, expected=expected)
        if state:
            self.__dict__.setdefault("_material_baseline", {}).update(state)
        return ret

    def change_name(self, model, new_name: str) -> int:
        """
        Change material name
        
        Args:
            model: SapModel object
            new_name: New name
            
        Returns:
            `0` on success, nonzero on failure
        """
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        ret = com_ret(model.PropMaterial.ChangeName(self.name, new_name), context="PropMaterial.ChangeName")
        if ret == 0:
            self.name = new_name
        return ret
    
    def get_damping(self, model, temp: float = 0.0) -> 'MaterialDamping':
        """
        Get material damping data
        
        Args:
            model: SapModel object
            temp: Temperature (for temperature-dependent materials only)
            
        Returns:
            `MaterialDamping` data object
        """
        values = required_values("PropMaterial.GetDamping", self.name,
                                 lambda: model.PropMaterial.GetDamping(self.name, 0.0, 0.0, 0.0, 0.0, 0.0, temp),
                                 *([valid_numbers] * 5))
        return MaterialDamping(self.name, *values)
    
    def set_damping(
        self,
        model,
        modal_ratio: float = 0.0,
        viscous_mass_coeff: float = 0.0,
        viscous_stiff_coeff: float = 0.0,
        hysteretic_mass_coeff: float = 0.0,
        hysteretic_stiff_coeff: float = 0.0,
        temp: float = 0.0
    ) -> int:
        """
        Set material damping data
        
        Args:
            model: SapModel object
            modal_ratio: Modal damping ratio
            viscous_mass_coeff: Mass coefficient for viscous proportional damping
            viscous_stiff_coeff: Stiffness coefficient for viscous proportional damping
            hysteretic_mass_coeff: Mass coefficient for hysteretic proportional damping
            hysteretic_stiff_coeff: Stiffness coefficient for hysteretic proportional damping
            temp: Temperature (for temperature-dependent materials only)
            
        Returns:
            `0` on success, nonzero on failure
        """
        invalidate_table_metadata(model)
        return com_ret(model.PropMaterial.SetDamping(
            self.name,
            modal_ratio,
            viscous_mass_coeff,
            viscous_stiff_coeff,
            hysteretic_mass_coeff,
            hysteretic_stiff_coeff,
            temp
        ), context="PropMaterial.SetDamping")

    # ==================== Internal methods ====================
    
    @fresh_read
    def _get(self, model) -> 'Material':
        """Fetch material data from SAP2000"""
        api = model.PropMaterial
        kind, symmetry = required_fields(
            "PropMaterial.GetTypeOAPI", self.name, lambda: api.GetTypeOAPI(self.name), 2,
            validate=lambda *values: all(type(v) is int for v in values)
            and values[0] in MaterialType._value2member_map_ and values[1] in MaterialSymmetryType._value2member_map_,
        )
        state = dict(type=MaterialType(kind), symmetry_type=MaterialSymmetryType(symmetry))
        if symmetry == MaterialSymmetryType.ISOTROPIC:
            values = required_fields("PropMaterial.GetMPIsotropic", self.name,
                                     lambda: api.GetMPIsotropic(self.name), 4, validate=valid_numbers)
            state.update(zip(("e", "u", "a", "g"), values))
        elif symmetry == MaterialSymmetryType.UNIAXIAL:
            e, a = required_fields("PropMaterial.GetMPUniaxial", self.name,
                                   lambda: api.GetMPUniaxial(self.name), 2, validate=valid_numbers)
            state.update(e=e, a=a)
        state["w"], state["m"] = material_densities(model, self.name)
        self._mark_loaded(*state)
        if symmetry == MaterialSymmetryType.UNIAXIAL:
            # Preserve legacy placeholders without reporting them as model values.
            state.update(u=0, g=0)
        vars(self).update(state)
        self._material_baseline = state.copy()
        return self
    
    def _create(self, model) -> int:
        """Create material in SAP2000."""
        from PySap2000.utils.validation import validate_object_name, validate_positive, validate_coordinate
        validate_object_name(self.name)
        validate_positive(self.e, "e")
        for key in ("u", "a", "w", "m"):
            validate_coordinate(getattr(self, key), key)
        if self.symmetry_type == MaterialSymmetryType.ISOTROPIC and not -1 < self.u < 0.5:
            raise ValueError("u must be between -1 and 0.5, exclusive")
        if self.w and self.m:
            raise ValueError("Specify only one of w or m")
        if self.w < 0 or self.m < 0:
            raise ValueError("Material densities must be nonnegative")
        if self.symmetry_type not in (MaterialSymmetryType.ISOTROPIC, MaterialSymmetryType.UNIAXIAL):
            raise ValueError("Material creation supports isotropic or uniaxial properties")
        from PySap2000.com_helper import run_write_steps, verify_write_readback
        invalidate_table_metadata(model)
        steps = [("SetMaterial", lambda: model.PropMaterial.SetMaterial(
            self.name, self.type.value, self.color, self.notes, self.guid or ""))]
        steps.extend(self._property_write_steps(model))
        code = run_write_steps(steps, context=f"Material({self.name}).create", create_interface="PropMaterial")
        if code:
            return code

        # Only compare the physical values sent to SAP2000. Omitted density
        # uses the native default; shear modulus is derived, not requested.
        expected = dict(type=self.type, symmetry_type=self.symmetry_type, e=self.e, a=self.a)
        if self.symmetry_type == MaterialSymmetryType.ISOTROPIC:
            expected["u"] = self.u
        if self.w or self.m:
            expected.update({"w": self.w} if self.w else {"m": self.m})

        def readback():
            current = Material.get_by_name(model, self.name)
            return {k: getattr(current, k) for k in expected}

        verify_write_readback(readback, operation="Material.create", object_name=self.name,
                              verification_operation="Material.get_by_name", object_type="Material",
                              expected=expected, absolute_tolerance=0.0)
        return 0

    def _property_write_steps(self, model):
        steps = []
        if self.symmetry_type == MaterialSymmetryType.ISOTROPIC:
            steps.append(("SetMPIsotropic", lambda: model.PropMaterial.SetMPIsotropic(self.name, self.e, self.u, self.a)))
        elif self.symmetry_type == MaterialSymmetryType.UNIAXIAL:
            steps.append(("SetMPUniaxial", lambda: model.PropMaterial.SetMPUniaxial(self.name, self.e, self.a)))
        if self.w > 0:
            steps.append(("SetWeightAndMass", lambda: model.PropMaterial.SetWeightAndMass(self.name, WeightMassOption.WEIGHT, self.w)))
        elif self.m > 0:
            steps.append(("SetWeightAndMass", lambda: model.PropMaterial.SetWeightAndMass(self.name, WeightMassOption.MASS, self.m)))
        return steps

    def _delete(self, model) -> int:
        """Delete material."""
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.PropMaterial.Delete(self.name), context="PropMaterial.Delete")
    
    def _update(self, model, *, fields=None) -> int:
        """Patch requested fields, preserving other stored values including zero."""
        from .._operations import update_result
        return update_result(model, self, fields=fields, verify=True).return_code

    # ==================== Convenience properties ====================
    
    @property
    def elastic_modulus(self) -> float:
        """Elastic modulus"""
        return self.e
    
    @property
    def poisson_ratio(self) -> float:
        """Poisson's ratio"""
        return self.u
    
    @property
    def shear_modulus(self) -> float:
        """Shear modulus"""
        return self.g
    
    @property
    def thermal_expansion(self) -> float:
        """Thermal expansion coefficient"""
        return self.a
    
    @property
    def weight_density(self) -> float:
        """Weight density"""
        return self.w
    
    @property
    def mass_density(self) -> float:
        """Mass density"""
        return self.m
