# -*- coding: utf-8 -*-
"""
application.py - SAP2000 application connection manager.

Design inspired by `dlubal.api`.

Usage:
    from PySap2000 import Application
    from PySap2000.structure_core import Point, Frame
    
    with Application() as app:
        # Create points
        app.create_object(Point(no=1, x=0, y=0, z=0))
        app.create_object(Point(no=2, x=10, y=0, z=0))
        
        # Create a frame
        app.create_object(Frame(no=1, start_point=1, end_point=2, section="W14X30"))
        
        # Run analysis
        app.calculate()
"""

from typing import Union
from PySap2000.com_helper import com_ret, required_fields, required_values, valid_name, valid_numbers

import gc
from threading import get_ident
from contextlib import contextmanager
import importlib
import comtypes.client
from PySap2000.exceptions import SAPConnectionError
from PySap2000.logger import get_logger
from PySap2000._object_operations import ObjectOperations
from PySap2000._mutation import invalidate_table_metadata
from PySap2000._creation import invalidate_creation_names

_logger = get_logger("application")

# Minimum supported SAP2000 version
MIN_SAP2000_VERSION = 24.0


class Application(ObjectOperations):
    """
    SAP2000 application connection manager.

    Design inspired by `dlubal.api.rfem.Application`:
    - uses a context manager to manage the connection lifecycle
    - provides a unified CRUD interface
    - supports batch operations

    Note:
        This class is not thread-safe. The SAP2000 COM interface expects all
        calls to run on the same thread. Do not share one `Application`
        instance across multiple threads.
    
    Raises:
        SAPConnectionError: Raised when SAP2000 cannot be attached or started
    """
    
    def __init__(
        self,
        attach_to_instance: Union[bool, None] = None,
        program_path: Union[str, None] = None,
        model_file: str = "",
        *,
        process_id: Union[int, None] = None
    ):
        """
        Initialize the SAP2000 connection.

        Args:
            attach_to_instance: If True, attach to a running instance; otherwise
                start a new one
            program_path: SAP2000 executable path when starting a new instance
            model_file: Model filename used to validate that the expected model
                is open
            process_id: Positive SAP2000 process ID when attaching to a specific
                running instance; omitted to retain active-instance behavior

        Example:
            # Option 1: attach to any already-open model
            with Application() as app:
                pass

            # Option 2: attach to a specific open model by filename
            with Application(model_file="bridge.sdb") as app:
                # Raises if the current model is not bridge.sdb
                app.calculate()
        """
        from PySap2000.config import config
        if attach_to_instance is None:
            attach_to_instance = config.connection.attach_to_instance
        if program_path is None:
            program_path = config.connection.program_path
        if process_id is not None and (type(process_id) is not int or process_id <= 0):
            raise ValueError("process_id must be a positive integer")
        if process_id is not None and not attach_to_instance:
            raise ValueError("process_id requires attach_to_instance=True")
        self.process_id = process_id
        # Connection-local invalidation for model replacements requested through this SDK.
        self._model_generation = 0
        self._sap_object = None
        self._model = None
        self._in_modification = False
        self._owns_instance = not attach_to_instance
        self._thread_id = get_ident()

        try:
            if attach_to_instance:
                self._attach_to_instance()
            else:
                self._start_application(program_path)
            self._check_version()
            if model_file:
                self._verify_model_file(model_file)
        except BaseException:
            self.disconnect()
            raise

    def _ensure_connected(self):
        """
        Ensure the COM connection is still valid.

        All public methods that use `self._model` should call this first.

        Raises:
            SAPConnectionError: Raised when the COM connection is no longer valid
        """
        self._ensure_thread()
        if self._model is None:
            raise SAPConnectionError(
                "SAP2000 connection is closed. Create a new Application instance or "
                "verify that SAP2000 is still running."
            )

    def _ensure_thread(self):
        if get_ident() != getattr(self, "_thread_id", get_ident()):
            raise SAPConnectionError(
                "SAP2000 connection must be used on its creating thread. "
                "Create a separate Application on the calling thread."
            )

    def _check_version(self):
        """Require a valid response and the minimum supported SAP2000 version."""
        try:
            _, version_number = self.get_version()
        except SAPConnectionError:
            raise
        except Exception as exc:
            raise SAPConnectionError("Unable to verify SAP2000 version", details={
                **getattr(exc, "details", {}), "error": str(exc),
            }) from exc
        if version_number < MIN_SAP2000_VERSION:
            raise SAPConnectionError(
                f"SAP2000 v{version_number} is not supported. "
                f"Minimum required version: v{MIN_SAP2000_VERSION}"
            )

    def _verify_model_file(self, expected_file: str):
        """
        Validate the filename of the currently open model.

        Args:
            expected_file: Expected file path or filename

        Raises:
            SAPConnectionError: Raised when the currently open model does not match
        """
        import os
        expected = os.fspath(expected_file)
        full = bool(os.path.dirname(expected))
        current_file = self.get_model_filename(include_path=full)

        def canonical(path):
            return os.path.normcase(os.path.abspath(path) if full else path)

        if (not isinstance(current_file, str) or not current_file.strip()
                or (full and not os.path.isabs(current_file))
                or canonical(current_file) != canonical(expected)):
            raise SAPConnectionError(
                "Model file does not match.",
                details={"expected": expected, "actual": current_file,
                         "suggestion": f"Open {expected} in SAP2000."},
            )

    def is_alive(self) -> bool:
        """
        Check whether the COM connection is still alive.

        Returns:
            `True` if the connection is valid, `False` otherwise
        """
        try:
            self.get_version()
            return True
        except Exception:
            return False

    def __del__(self):
        """
        Destructor safety net for resource cleanup.

        This helps when the user forgets to call `disconnect()`.
        """
        try:
            self.disconnect()
        except Exception:
            pass
    
    def _attach_to_instance(self):
        """Attach to a running SAP2000 instance, retrying up to three times."""
        from PySap2000.utils.retry import retry_on_com_error

        from PySap2000.config import config

        @retry_on_com_error(max_retries=config.connection.max_retries,
                            delay=config.connection.retry_delay, backoff=2.0)
        def _connect():
            sap2000_type_library = getattr(
                getattr(comtypes, "gen", None),
                "SAP2000v1",
                None,
            )
            if sap2000_type_library is None:
                try:
                    sap2000_type_library = importlib.import_module(
                        "comtypes.gen.SAP2000v1"
                    )
                except (ImportError, AttributeError, OSError):
                    sap2000_type_library = None

            if getattr(self, "process_id", None) is not None:
                helper = comtypes.client.CreateObject("SAP2000v1.Helper")
                c_helper = getattr(sap2000_type_library, "cHelper", None)
                if c_helper is not None:
                    helper = helper.QueryInterface(c_helper)
                self._sap_object = helper.GetObjectProcess(
                    "CSI.SAP2000.API.SapObject", self.process_id
                )
                self._model = self._sap_object.SapModel
                return

            c_oapi = getattr(sap2000_type_library, "cOAPI", None)
            if c_oapi is None:
                _logger.warning(
                    "SAP2000 type library is unavailable; falling back to "
                    "dynamic COM dispatch."
                )
                self._sap_object = comtypes.client.GetActiveObject(
                    "CSI.SAP2000.API.SapObject"
                )
            else:
                self._sap_object = comtypes.client.GetActiveObject(
                    "CSI.SAP2000.API.SapObject",
                    interface=c_oapi,
                )
            self._model = self._sap_object.SapModel

        try:
            _connect()
            self._print_connection_info()
        except Exception as e:
            from PySap2000.exceptions import SAP2000NotRunningError
            raise SAP2000NotRunningError(
                "Could not connect to SAP2000. Ensure SAP2000 is running.",
                details={'error': str(e)}
            )
    
    def _start_application(self, program_path: str = ""):
        """Start a new SAP2000 instance."""
        try:
            helper = comtypes.client.CreateObject('SAP2000v1.Helper')
            try:
                helper = helper.QueryInterface(comtypes.gen.SAP2000v1.cHelper)
            except AttributeError:
                _logger.warning(
                    "comtypes.gen.SAP2000v1 is not available; trying the default "
                    "Helper interface. If this fails, run "
                    "comtypes.client.GetModule('SAP2000v1.tlb') once manually."
                )
            if program_path:
                self._sap_object = helper.CreateObject(program_path)
            else:
                self._sap_object = helper.CreateObjectProgID('CSI.SAP2000.API.SapObject')
            code = com_ret(self._sap_object.ApplicationStart(), context="ApplicationStart")
            if code != 0:
                raise SAPConnectionError("Cannot start SAP2000", details={"return_code": code})
            self._model = self._sap_object.SapModel
            self._print_connection_info()
        except SAPConnectionError:
            raise
        except Exception as e:
            raise SAPConnectionError(f"Cannot start SAP2000: {e}") from e
    
    def _print_connection_info(self):
        """Log connection details through the caller's logging configuration."""
        version, _ = self.get_version()
        filename = self._model.GetModelFilename(False) or "Untitled"
        _logger.info("Connected to SAP2000 v%s | %s", version, filename)

    def __enter__(self):
        """Context manager entry point."""
        self._ensure_connected()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        Context manager exit handler.

        Ensures that:
        1. modification mode is finished
        2. COM handles are released
        3. owned SAP2000 instances are closed
        """
        self.disconnect()
        return False
    
    def disconnect(self):
        """
        Explicitly disconnect and release COM resources.

        This can be called manually when not using a context manager.
        Repeated calls are safe and idempotent.
        """
        sap_object = getattr(self, "_sap_object", None)
        model = getattr(self, "_model", None)
        if sap_object is None and model is None:
            return
        self._ensure_thread()
        if getattr(self, "_in_modification", False) and model is not None:
            try:
                self.finish_modification()
            except Exception:
                _logger.warning("Could not refresh the view during disconnect", exc_info=True)
        self._in_modification = False
        from .database_tables import DatabaseTables
        DatabaseTables.clear_table_cache(model)
        self._model = None
        try:
            if getattr(self, "_owns_instance", False) and sap_object is not None:
                com_ret(sap_object.ApplicationExit(False), context="ApplicationExit")
        except Exception:
            _logger.warning("Could not close the owned SAP2000 instance", exc_info=True)
        finally:
            self._sap_object = None
            gc.collect()

    @property
    def model(self):
        """Return the raw `SapModel` object for advanced or legacy usage."""
        self._ensure_connected()
        return self._model

    # ==================== Modification Mode ====================
    
    def begin_modification(self):
        """Begin a scope that refreshes the view once when finished.

        This does not unlock the model or suspend COM calls and is not a
        transaction. Repeated explicit calls are idempotent.
        """
        self._ensure_connected()
        self._in_modification = True

    def finish_modification(self):
        """End the scope and refresh once, clearing state even on failure."""
        self._ensure_connected()
        if self._in_modification:
            self._in_modification = False
            return com_ret(self._model.View.RefreshView(0, True), context="View.RefreshView")
        return 0

    @contextmanager
    def modification(self):
        """Nestable modification scope; completed edits are never rolled back."""
        self._ensure_connected()
        owns_scope = not self._in_modification
        if owns_scope:
            self.begin_modification()
        try:
            yield self
        except BaseException:
            if owns_scope:
                try:
                    self.finish_modification()
                except Exception:
                    _logger.warning("View refresh failed while handling an operation error", exc_info=True)
            raise
        else:
            if owns_scope:
                self.finish_modification()

    # ==================== Unified CRUD Interface ====================
    
    # ==================== Model Operations ====================
    
    def new_model(self, units: Union[int, None] = None) -> int:
        """
        Create a new model.
        
        Args:
            units: Unit system code
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        from .database_tables import DatabaseTables
        DatabaseTables.clear_table_cache(self._model)
        from PySap2000.config import config
        from PySap2000.global_parameters.units import UnitSystem
        units = config.connection.default_units if units is None else units
        if isinstance(units, bool):
            raise ValueError("units must be a UnitSystem value")
        invalidate_table_metadata(self._model)
        invalidate_creation_names(self._model)
        result = com_ret(self._model.InitializeNewModel(int(UnitSystem(units))), context="InitializeNewModel")
        if result == 0:
            self._model_generation = getattr(self, "_model_generation", 0) + 1
        return result
    
    def open_model(self, path: str) -> int:
        """
        Open a model file.
        
        Args:
            path: Model file path
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        from .database_tables import DatabaseTables
        DatabaseTables.clear_table_cache(self._model)
        invalidate_table_metadata(self._model)
        invalidate_creation_names(self._model)
        result = com_ret(self._model.File.OpenFile(path), context="File.OpenFile")
        if result == 0:
            self._model_generation = getattr(self, "_model_generation", 0) + 1
        return result
    
    def save_model(self, path: str = "") -> int:
        """
        Save the current model.
        
        Args:
            path: Save path; empty string saves to the current location
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        if path:
            return com_ret(self._model.File.Save(path))
        return com_ret(self._model.File.Save())
    
    def close_model(self, save_changes: bool = False) -> int:
        """
        Close the current model.
        
        Args:
            save_changes: Whether to save changes first
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        if save_changes:
            code = self.save_model()
            if code != 0:
                return code
        # SAP2000 does not expose a dedicated close-model API, so reset instead.
        return self.new_model()
    
    # ==================== Analysis Operations ====================
    
    def calculate(self, case_names=None, *, verify: bool = True) -> int:
        """Analyze cases using current flags, or temporarily select explicit names.

        Verifies completion by default. Save the model first. The previous run
        selection is restored after an explicit case selection.
        """
        from PySap2000.analyze import run_analysis
        self._ensure_connected()
        return run_analysis(self._model, case_names, verify=verify)

    def delete_results(self) -> int:
        """
        Delete analysis results.
        
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.Analyze.DeleteResults("", True))
    
    # ==================== Result Retrieval ====================
    
    def get_results(self, result_type: str, load_case: str = "", load_combo: str = "", *, name: str = "ALL", item_type=2):
        """Read displacement, reaction, frame_force, base_reaction or modal_period rows.

        Object readers default to the ALL group (item_type=2). Case/combo
        selection is temporary; omitted selections preserve the current state.
        Units and coordinate systems match the corresponding results function.
        """
        from PySap2000 import results
        from PySap2000.results.setup import result_output_selection
        readers = {
            "displacement": (results.get_joint_displ, True),
            "reaction": (results.get_joint_react, True),
            "frame_force": (results.get_frame_force, True),
            "base_reaction": (results.get_base_react, False),
            "modal_period": (results.get_modal_period, False),
        }
        self._ensure_connected()
        if result_type not in readers:
            raise ValueError(f"Unsupported result_type: {result_type!r}; choose {', '.join(readers)}")
        reader, object_query = readers[result_type]
        with result_output_selection(
            self._model,
            load_cases=[load_case] if load_case else None,
            load_combos=[load_combo] if load_combo else None,
        ):
            return reader(self._model, name, item_type) if object_query else reader(self._model)

    # ==================== Helpers ====================
    
    def set_units(self, units) -> int:
        """
        Set the current unit system.
        
        Args:
            units: A `UnitSystem` enum value or integer code
                
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.units import Units
        self._ensure_connected()
        return Units.set_present_units(self._model, units)
    
    def temporary_units(self, units):
        """Return a context manager that restores the model's previous units."""
        from PySap2000.global_parameters.units import Units
        return Units.temporary(self.model, units)

    def get_units(self):
        """
        Return the current unit system.
        
        Returns:
            A `UnitSystem` enum value
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.units import Units
        self._ensure_connected()
        return Units.get_present_units(self._model)
    
    def get_units_name(self) -> str:
        """
        Return a human-readable description of the current unit system.
        
        Returns:
            Description such as `"kN-m-C"` or `"N-mm-C"`
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.units import Units as _Units
        return _Units.get_unit_description(self.get_units())
    
    def get_database_units(self):
        """
        Return the database unit system.

        All model data is stored internally using database units and converted
        to the active display units when needed.
        
        Returns:
            A `UnitSystem` enum value
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.units import UnitSystem
        self._ensure_connected()
        return UnitSystem(self._model.GetDatabaseUnits())
    
    def get_database_units_name(self) -> str:
        """
        Return a human-readable description of the database unit system.
        
        Returns:
            Description such as `"kN-m-C"` or `"N-mm-C"`
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.units import Units as _Units
        return _Units.get_unit_description(self.get_database_units())
    
    def refresh_view(self):
        """
        Refresh the model view.
        
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        com_ret(self._model.View.RefreshView(0, True), context="View.RefreshView")

    # ==================== Model Information ====================
    
    def get_model_filename(self, include_path: bool = True) -> str:
        """
        Return the active model filename.
        
        Args:
            include_path: Whether to include the full path
            
        Returns:
            The model filename
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        return self._model.GetModelFilename(include_path)
    
    def get_model_filepath(self) -> str:
        """
        Return the active model directory path.
        
        Returns:
            Directory containing the model file
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        return self._model.GetModelFilepath()
    
    def get_model_is_locked(self) -> bool:
        """
        Return the model lock state.

        When the model is locked, most definitions and assignments cannot be edited.
        
        Returns:
            `True` if the model is locked
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        return self._model.GetModelIsLocked()
    
    def set_model_is_locked(self, lock_it: bool) -> int:
        """
        Set the model lock state.
        
        Args:
            lock_it: `True` to lock the model, `False` to unlock it
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.SetModelIsLocked(lock_it))
    
    # ==================== Merge Tolerance ====================
    
    def get_merge_tol(self) -> float:
        """
        Return the automatic merge tolerance.

        Returns:
            Merge tolerance in model length units
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        return float(required_fields(
            "GetMergeTol", "SapModel", lambda: self._model.GetMergeTol(), 1,
            validate=valid_numbers,
        )[0])

    
    def set_merge_tol(self, merge_tol: float) -> int:
        """
        Set the automatic merge tolerance.
        
        Args:
            merge_tol: Merge tolerance in model length units
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.SetMergeTol(merge_tol))
    
    # ==================== Coordinate Systems ====================
    
    def get_present_coord_system(self) -> str:
        """
        Return the current coordinate system name.

        Returns:
            Coordinate system name
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        result = self._model.GetPresentCoordSystem()
        if isinstance(result, str):
            if result.upper() == "GLOBAL":
                return "Global"
        return result

    
    def set_present_coord_system(self, csys: str) -> int:
        """
        Set the current coordinate system.
        
        Args:
            csys: Coordinate system name
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.SetPresentCoordSystem(csys))
    
    # ==================== Project Information ====================
    
    def get_project_info(self) -> dict:
        """
        Return project information.
        
        Returns:
            Dictionary of project info items: `{item_name: data}`
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.project_info import read_project_items
        self._ensure_connected()
        return read_project_items(self._model)
    
    def set_project_info(self, item: str, data: str) -> int:
        """
        Set a project information item.
        
        Args:
            item: Project info item name, for example `"Company Name"`
            data: Project info value
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.SetProjectInfo(item, data))
    
    # ==================== User Comments ====================
    
    def get_user_comment(self) -> str:
        """
        Return the user comment text.
        
        Returns:
            User comment content
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        from PySap2000.global_parameters.project_info import ProjectInfo
        self._ensure_connected()
        return ProjectInfo.get_user_comment(self._model)
    
    def set_user_comment(
        self, 
        comment: str, 
        num_lines: int = 1, 
        replace: bool = False
    ) -> int:
        """
        Set the user comment text.
        
        Args:
            comment: Comment text
            num_lines: Number of blank lines to insert before the comment
            replace: If `True`, replace existing comments; otherwise append
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        invalidate_table_metadata(self._model)
        return com_ret(self._model.SetUserComment(comment, num_lines, replace))
    
    # ==================== Version Information ====================
    
    def get_version(self) -> tuple:
        """
        Return SAP2000 version information.
        
        Returns:
            Tuple `(version_string, version_number)`, for example `("26.3.0", 26.3)`
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
        """
        self._ensure_connected()
        return required_values("SapModel.GetVersion", "application", self._model.GetVersion, valid_name, valid_numbers)
