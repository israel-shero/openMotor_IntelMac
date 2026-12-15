from threading import Thread

from PyQt6.QtCore import QObject, pyqtSignal

from motorlib import solvers
from motorlib.simResult import SimAlert, SimAlertLevel, SimAlertType, SimulationResult

from .logger import logger
from .widgets.simulationAlertsDialog import SimulationAlertsDialog
from .widgets.simulationProgressDialog import SimulationProgressDialog


class SimulationManager(QObject):

    simulationDone = pyqtSignal(object)
    newSimulationResult = pyqtSignal(object)
    simProgress = pyqtSignal(float)
    simCanceled = pyqtSignal()

    def __init__(self):
        super().__init__()

        self.progDialog = SimulationProgressDialog()
        self.simProgress.connect(self.progDialog.progressUpdate)
        self.simulationDone.connect(self.progDialog.hide)
        self.progDialog.simulationCanceled.connect(self.cancelSim)

        self.alertsDialog = SimulationAlertsDialog()
        self.simulationDone.connect(self.alertsDialog.displayAlerts)

        self.motor = None
        self.preferences = None

        self.currentSimThread = None
        self.threadStopped = False # Set to true to stop simulation thread after it finishes the iteration it is on

    def setPreferences(self, preferences):
        self.preferences = preferences

    def activeSolverName(self):
        """The active solver name (single source of truth: Preferences).
        Falls back to the quasi-steady solver when unset / unregistered."""
        name = (getattr(self.preferences, 'activeSolver', solvers.QUASI_STEADY)
                if self.preferences is not None else solvers.QUASI_STEADY)
        if solvers.get_solver(name) is None:
            name = solvers.QUASI_STEADY
        return name

    def runSimulation(self, motor, show=True): # Show sets if the results will be reported on newSimulationResult and shown in UI
        logger.log('Running simulation')
        self.motor = motor
        self.threadStopped = False
        self.progDialog.show()
        self.currentSimThread = Thread(target=self._simThread, args=[show])
        self.currentSimThread.start()

    def _simThread(self, show):
        # INT-04: resolve the active solver via the registry. Per-solver
        # run-config dicts (Preferences / per-motor pages) are a follow-up;
        # config stays None here, which the quasi-steady wrapper ignores
        # and plugin solvers treat as "use defaults".
        name = self.activeSolverName()
        solver = solvers.get_solver(name)
        try:
            if solver is None:
                simRes = self.motor.runSimulation(self.updateProgressBar)
            else:
                simRes = solver.simulate(
                    self.motor, config=None, callback=self.updateProgressBar)
        except Exception as exc:
            # A solver (e.g. the srm_1d transient backend) may raise — surface
            # it as a failed result with an alert rather than hanging the
            # progress dialog, which only hides on simulationDone.
            logger.error('Solver "{}" failed: {}'.format(name, exc))
            simRes = SimulationResult(self.motor)
            simRes.addAlert(SimAlert(
                SimAlertLevel.ERROR, SimAlertType.VALUE,
                'Solver "{}" failed: {}'.format(name, exc), 'Solver'))
        self.simulationDone.emit(simRes)
        if simRes.success and show:
            logger.log('Simulation succeeded')
            self.newSimulationResult.emit(simRes)

    def updateProgressBar(self, prog):
        self.simProgress.emit(prog)
        return self.threadStopped

    def cancelSim(self):
        logger.log('Canceling simulation')
        self.threadStopped = True
        self.simCanceled.emit()
