from math import radians, tan

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QBrush, QPolygonF
from PyQt6.QtWidgets import QApplication, QGraphicsPolygonItem, QGraphicsScene, QWidget

import motorlib

from ..views.NozzlePreview_ui import Ui_NozzlePreview


class NozzlePreviewWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.ui = Ui_NozzlePreview()
        self.ui.setupUi(self)

        self.brush = QBrush()

        # isDarkMode() exists only on the App QApplication subclass;
        # guard with getattr so plain QApplication embedding works.
        app = QApplication.instance()
        if app is not None and getattr(app, "isDarkMode", lambda: False)():
            self.brush.setColor(Qt.GlobalColor.lightGray)

        self.brush.setStyle(Qt.BrushStyle.SolidPattern)
        self.scene = QGraphicsScene(self)
        self.upper = QGraphicsPolygonItem()
        self.lower = QGraphicsPolygonItem()
        self.upper.setBrush(self.brush)
        self.lower.setBrush(self.brush)
        self.scene.addItem(self.upper)
        self.scene.addItem(self.lower)
        self.ui.tabCrossSection.setScene(self.scene)

        self.ui.tabWidget.currentChanged.connect(self.rescale)

    def loadNozzle(self, nozzle):
        geomAlerts = nozzle.getGeometryErrors()

        self.ui.tabAlerts.clear()
        for err in geomAlerts:
            self.ui.tabAlerts.addItem(err.description)

        self.upper.setPolygon(QPolygonF([]))
        self.lower.setPolygon(QPolygonF([]))

        for alert in geomAlerts:
            if alert.level == motorlib.simResult.SimAlertLevel.ERROR:
                self.ui.tabWidget.setCurrentIndex(0)
                return

        convAngle = radians(nozzle.props['convAngle'].getValue())
        throatLen = nozzle.props['throatLength'].getValue()
        throatRad = nozzle.props['throat'].getValue() / 2
        divAngle = radians(nozzle.props['divAngle'].getValue())
        exitRad = nozzle.props['exit'].getValue() / 2

        # Guess a nozzle outer radius that's a bit bigger than the exit diameter
        outerRad = 1.25 * exitRad

        # If they have a grain diameter, base the nozzle radius on that instead
        # (fileManager exists only on the App QApplication subclass).
        app = QApplication.instance()
        file_manager = getattr(app, "fileManager", None) if app is not None else None
        if file_manager:
            motor = file_manager.getCurrentMotor()
            if len(motor.grains) > 0:
                outerRad = motor.grains[0].getProperty('diameter') / 2

        # Casing radius a bit larger than nozzle radius
        casingRad = outerRad * 1.1

        if divAngle != 0:
            divLen = (exitRad - throatRad) / tan(divAngle)
        else:
            divLen = 0
            
        if convAngle != 0:
            convLen = (outerRad - throatRad) / tan(convAngle)
        else:
            convLen = 0

        # We want a bit over a cal of casing sticking off the forward end
        casingLength = (outerRad * 1.25) + convLen + throatLen

        nozzleAftRad = max(exitRad * 1.1, casingRad)
            
        upperPoints = [
            [throatLen, throatRad], # Forward throat point
            [0, throatRad], # Aft throat point
            [-divLen, exitRad], # Exit point
            [-divLen, nozzleAftRad], # Aft-most OD point
            [0, casingRad],
            [casingLength, casingRad], # Casing OD point
            [casingLength, outerRad], # Casing ID point
            [throatLen + convLen, outerRad], # Convergence OD
        ]

        scale = 100 / nozzle.props['exit'].getValue()
        lower = QPolygonF([QPointF(p[0] * scale, p[1] * scale) for p in upperPoints])
        upper = QPolygonF([QPointF(p[0] * scale, -p[1] * scale) for p in upperPoints])

        self.upper.setPolygon(upper)
        self.lower.setPolygon(lower)

        self.ui.tabWidget.setCurrentIndex(1)

        QTimer.singleShot(0, self.rescale) # I really don't know why this "delay" is needed

    def rescale(self):
        rect = self.scene.itemsBoundingRect()
        if rect.isEmpty():
            return
        self.scene.setSceneRect(rect)
        self.ui.tabCrossSection.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        # Refit when the preview is resized (window/pane resize);
        # deferred so the graphics view has its new viewport size.
        super().resizeEvent(event)
        QTimer.singleShot(0, self.rescale)
