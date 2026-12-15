from os import replace
from os.path import join

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from motorlib import solvers
from motorlib.motor import MotorConfig
from motorlib.properties import EnumProperty, PropertyCollection
from motorlib.units import getAllConversions, unitLabels

from .defaults import DEFAULT_PREFERENCES
from .fileIO import fileTypes, getConfigPath, loadFile, saveFile
from .logger import logger
from .widgets import preferencesMenu


class Preferences():
    def __init__(self, propDict=None):
        self.general = MotorConfig()
        # INT-04: active solver name (single source of truth for
        # SimulationManager). Defaults to quasi-steady; external
        # plugins register additional names in motorlib.solvers.
        self.activeSolver = solvers.QUASI_STEADY
        self.units = PropertyCollection()
        for unit in unitLabels:
            self.units.props[unit] = EnumProperty(unitLabels[unit], getAllConversions(unit))

        if propDict is not None:
            self.applyDict(propDict)

    def getDict(self):
        prefDict = {}
        prefDict['general'] = self.general.getProperties()
        prefDict['units'] = self.units.getProperties()
        prefDict['activeSolver'] = self.activeSolver
        return prefDict

    def applyDict(self, dictionary):
        self.general.setProperties(dictionary['general'])
        self.units.setProperties(dictionary['units'])
        # Older preferences files have no activeSolver key: keep current.
        self.activeSolver = dictionary.get(
            'activeSolver', getattr(self, 'activeSolver', solvers.QUASI_STEADY))

    def getUnit(self, fromUnit):
        if fromUnit in self.units.props:
            return self.units.getProperty(fromUnit)
        return fromUnit


class PreferencesManager(QObject):

    preferencesChanged = pyqtSignal(object)
    # INT-04: emitted when the active solver changes (e.g. from a
    # future solver picker UI) so listeners stay in sync.
    activeSolverChanged = pyqtSignal(str)

    def __init__(self, makeMenu=True):
        super().__init__()
        self.preferences = Preferences(DEFAULT_PREFERENCES)
        if makeMenu:
            self.menu = preferencesMenu.PreferencesMenu()
            self.menu.preferencesApplied.connect(self.newPreferences)
        self.loadPreferences()

    def setActiveSolver(self, name):
        """Set the active solver, persist it, and notify listeners."""
        if name == self.preferences.activeSolver:
            return
        self.preferences.activeSolver = name
        self.savePreferences()
        self.activeSolverChanged.emit(name)

    def newPreferences(self, prefDict):
        logger.log('Updating preferences')
        self.preferences.applyDict(prefDict)
        self.savePreferences()
        self.publishPreferences()

    def loadPreferences(self):
        preferencesPath = join(getConfigPath(), 'preferences.yaml')
        try:
            prefDict = loadFile(preferencesPath, fileTypes.PREFERENCES)
            self.preferences.applyDict(prefDict)
            self.publishPreferences()
        except FileNotFoundError:
            logger.warn('Preferences file does not exist, creating new file')
            self.savePreferences()
        except Exception as error:
            backupPath = join(getConfigPath(), 'preferences_backup.yaml')
            logger.warn('Error loading preferences: {}'.format(error))
            QApplication.instance().outputException(error, "Failed to load preferences. Backing up file to '{}' and starting fresh.".format(backupPath))
            replace(preferencesPath, backupPath)
            self.savePreferences()

    def savePreferences(self):
        try:
            destinationPath = getConfigPath() + 'preferences.yaml'
            logger.log('Saving preferences to "{}"'.format(destinationPath))
            saveFile(destinationPath, self.preferences.getDict(), fileTypes.PREFERENCES)
        except:
            logger.warn('Unable to save preferences')

    def showMenu(self):
        logger.log('Showing preferences menu')
        self.menu.load(self.preferences)
        self.menu.show()

    def publishPreferences(self):
        self.preferencesChanged.emit(self.preferences)
