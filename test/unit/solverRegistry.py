"""
test/unit/solverRegistry.py — INT-04 solver registry + SimulationManager wiring.

Pins: quasi-steady always registered; external solvers register by
name; discovery is best-effort (never raises, quasi-steady survives);
SimulationManager resolves the active solver from Preferences with
quasi-steady fallback and surfaces solver exceptions as a failed
result instead of hanging.
"""

import sys
import types
import unittest
from types import SimpleNamespace

try:
    from .qtTestBase import HAS_QT, QtTestCase
except ImportError:  # direct-module execution fallback
    from qtTestBase import HAS_QT, QtTestCase

from motorlib import solvers


class FakeSolver(solvers.SolverPlugin):
    name = "fake-test-solver"
    capabilities = {"transient": True}

    def __init__(self, result=None, raises=None):
        self.result = result
        self.raises = raises
        self.calls = []

    def simulate(self, motor, config=None, callback=None):
        self.calls.append((motor, config, callback))
        if self.raises is not None:
            raise self.raises
        return self.result


def register_fake(fake):
    solvers._SOLVERS[fake.name] = fake
    return fake


def unregister(name):
    solvers._SOLVERS.pop(name, None)


class TestSolverRegistry(unittest.TestCase):
    def test_quasi_steady_registered_by_default(self):
        self.assertIsNotNone(solvers.get_solver(solvers.QUASI_STEADY))
        self.assertIn(solvers.QUASI_STEADY, solvers.list_solvers())

    def test_unknown_solver_is_none(self):
        self.assertIsNone(solvers.get_solver("no-such-solver"))

    def test_register_and_get(self):
        fake = register_fake(FakeSolver())
        try:
            self.assertIs(solvers.get_solver(fake.name), fake)
        finally:
            unregister(fake.name)

    def test_quasi_steady_wraps_motor_run_simulation(self):
        sentinel = object()
        motor = SimpleNamespace(runSimulation=lambda callback=None: sentinel)
        solver = solvers.get_solver(solvers.QUASI_STEADY)
        self.assertIs(solver.simulate(motor, callback=lambda p: None), sentinel)

    def test_discover_never_raises_and_keeps_quasi_steady(self):
        names = solvers.discover_external_solvers()
        self.assertIn(solvers.QUASI_STEADY, names)

    def test_discover_imports_registering_plugin_module(self):
        fake = FakeSolver()
        module = types.ModuleType("srm_1d.srm1d_plugin")
        solvers.register_solver(fake)
        sys.modules["srm_1d.srm1d_plugin"] = module
        try:
            names = solvers.discover_external_solvers()
            self.assertIn(fake.name, names)
        finally:
            unregister(fake.name)
            del sys.modules["srm_1d.srm1d_plugin"]


@unittest.skipUnless(HAS_QT, "PyQt6 unavailable")
class TestPreferencesActiveSolver(QtTestCase):
    def test_default_is_quasi_steady_and_roundtrips(self):
        from uilib.preferencesManager import Preferences

        prefs = Preferences()
        self.assertEqual(prefs.activeSolver, solvers.QUASI_STEADY)
        prefs.activeSolver = "some-solver"
        clone = Preferences()
        clone.applyDict(prefs.getDict())
        self.assertEqual(clone.activeSolver, "some-solver")

    def test_apply_dict_without_key_keeps_current(self):
        # Older preferences files predate the activeSolver key.
        from uilib.preferencesManager import Preferences

        prefs = Preferences()
        legacy = prefs.getDict()
        del legacy["activeSolver"]
        prefs.activeSolver = "kept"
        prefs.applyDict(legacy)
        self.assertEqual(prefs.activeSolver, "kept")

    def test_set_active_solver_emits_and_persists(self):
        from uilib.preferencesManager import PreferencesManager

        manager = PreferencesManager(makeMenu=False)
        manager.savePreferences = lambda: None  # no file side effects
        seen = []
        manager.activeSolverChanged.connect(seen.append)
        try:
            manager.setActiveSolver("other-solver")
            self.assertEqual(manager.preferences.activeSolver, "other-solver")
            self.assertEqual(seen, ["other-solver"])
            manager.setActiveSolver("other-solver")  # no-op, no re-emit
            self.assertEqual(seen, ["other-solver"])
        finally:
            manager.preferences.activeSolver = solvers.QUASI_STEADY


@unittest.skipUnless(HAS_QT, "PyQt6 unavailable")
class TestSimulationManagerSolverResolution(QtTestCase):
    def _make_manager(self):
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication

        from uilib.simulationManager import SimulationManager

        # Dialogs assume the App QApplication subclass (.icon).
        app = QApplication.instance()
        if app is not None and not hasattr(app, "icon"):
            app.icon = QIcon()
        manager = SimulationManager()
        # Silence dialog slots; tests drive _simThread synchronously.
        for slot in (manager.progDialog.hide, manager.alertsDialog.displayAlerts):
            try:
                manager.simulationDone.disconnect(slot)
            except TypeError:
                pass
        return manager

    def test_active_solver_name_fallbacks(self):
        manager = self._make_manager()
        self.assertEqual(manager.activeSolverName(), solvers.QUASI_STEADY)
        manager.setPreferences(SimpleNamespace(activeSolver="unregistered"))
        self.assertEqual(manager.activeSolverName(), solvers.QUASI_STEADY)
        manager.setPreferences(SimpleNamespace())  # no attribute at all
        self.assertEqual(manager.activeSolverName(), solvers.QUASI_STEADY)

    def test_active_solver_name_registered(self):
        fake = register_fake(FakeSolver())
        try:
            manager = self._make_manager()
            manager.setPreferences(SimpleNamespace(activeSolver=fake.name))
            self.assertEqual(manager.activeSolverName(), fake.name)
        finally:
            unregister(fake.name)

    def test_sim_thread_uses_registered_solver(self):
        sentinel = SimpleNamespace(success=False, alerts=[])
        fake = register_fake(FakeSolver(result=sentinel))
        try:
            manager = self._make_manager()
            manager.motor = SimpleNamespace(runSimulation=lambda cb=None: None)
            manager.setPreferences(SimpleNamespace(activeSolver=fake.name))
            manager._simThread(False)
            self.assertEqual(len(fake.calls), 1)
            self.assertIs(fake.calls[0][0], manager.motor)
        finally:
            unregister(fake.name)

    def test_sim_thread_defaults_to_quasi_steady(self):
        sentinel = SimpleNamespace(success=False, alerts=[])
        manager = self._make_manager()
        manager.motor = SimpleNamespace(runSimulation=lambda cb=None: sentinel)
        manager._simThread(False)  # no preferences -> quasi-steady wrapper

    def test_sim_thread_solver_exception_becomes_failed_result(self):
        fake = register_fake(FakeSolver(raises=RuntimeError("boom")))
        try:
            from motorlib.simResult import SimAlertLevel

            manager = self._make_manager()
            results = []
            manager.simulationDone.connect(results.append)
            manager.motor = SimpleNamespace()
            manager.setPreferences(SimpleNamespace(activeSolver=fake.name))
            manager._simThread(False)
            self.assertEqual(len(results), 1)
            self.assertFalse(results[0].success)
            self.assertEqual(len(results[0].alerts), 1)
            self.assertEqual(results[0].alerts[0].level, SimAlertLevel.ERROR)
            self.assertIn("boom", results[0].alerts[0].description)
        finally:
            unregister(fake.name)
