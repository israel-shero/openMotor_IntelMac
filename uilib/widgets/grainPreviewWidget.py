from threading import Thread

from PyQt6.QtCore import QSize, pyqtSignal
from PyQt6.QtWidgets import QWidget

import motorlib

from ..views.GrainPreview_ui import Ui_GrainPreview


class GrainPreviewWidget(QWidget):

    previewReady = pyqtSignal(tuple)
    previewFailed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.ui = Ui_GrainPreview()
        self.ui.setupUi(self)

        self.ui.tabFace.setupImagePlot()
        self.ui.tabRegression.setupImagePlot()
        self.ui.tabAreaGraph.setupGraphPlot()

        # Used to navigate back to the tab the user was on after they clear alerts
        self.lastNonAlertTab = 1

        self.ui.tabWidget.currentChanged.connect(self.onTabChanged)

        self.previewReady.connect(self.updateView)
        self.previewFailed.connect(self._onPreviewFailed)

    # INT-03 follow-up: grains are round, so the preview is square
    # (width == height) instead of a wide strip. The matplotlib
    # canvases report a large 662x533 size hint that would otherwise
    # dominate the layout, so report a square hint directly.
    # MotorEditor caps width at 330px and pins height at 330px
    # (Fixed vertical policy sizes to the explicit minimum), which
    # is what actually enforces the square at normal pane widths.
    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return max(175, min(int(width), 330))

    def sizeHint(self):
        side = max(175, min(self.width() or 330, 330))
        return QSize(side, side)

    def loadGrain(self, grain):
        geomAlerts = grain.getGeometryErrors()

        self.ui.tabAlerts.clear()
        for err in geomAlerts:
            self.ui.tabAlerts.addItem(err.description)

        for alert in geomAlerts:
            if alert.level == motorlib.simResult.SimAlertLevel.ERROR:
                # Go to alerts tab and clear up graph/images
                self.ui.tabWidget.setCurrentIndex(0)
                self.ui.tabFace.cleanup()
                self.ui.tabRegression.cleanup()
                self.ui.tabAreaGraph.cleanup()
                return

        # If they were on the alert tab, go to their last image/graph tab. Otherwise, let them stay
        if self.ui.tabWidget.currentIndex() == 0:
            self.ui.tabWidget.setCurrentIndex(self.lastNonAlertTab)

        # Generate the contents to show on the image/graph tabs
        dataThread = Thread(target=self._genData, args=[grain])
        dataThread.start()

    def _genData(self, grain):
        # Surface generation failures instead of dying silently in
        # the worker thread (blank preview tabs, no explanation).
        try:
            out = grain.getRegressionData(250, coreBlack=False)
        except Exception as exc:
            self.previewFailed.emit("{}: {}".format(type(exc).__name__, exc))
            return
        self.previewReady.emit(out)

    def _onPreviewFailed(self, message):
        self.ui.tabAlerts.addItem(
            "Preview generation failed: {}".format(message))
        self.ui.tabFace.cleanup()
        self.ui.tabRegression.cleanup()
        self.ui.tabAreaGraph.cleanup()
        self.ui.tabWidget.setCurrentIndex(0)

    def updateView(self, data):
        coreIm, regImage, contours, contourLengths = data

        self.ui.tabFace.cleanup()
        self.ui.tabFace.showImage(coreIm)

        if regImage is not None:
            self.ui.tabRegression.cleanup()
            self.ui.tabRegression.showImage(regImage)
            self.ui.tabRegression.showContours(contours)

            points = [[], []]

            for k in contourLengths.keys():
                points[0].append(k)
                points[1].append(contourLengths[k])

            self.ui.tabAreaGraph.cleanup()
            self.ui.tabAreaGraph.showGraph(points)

    def onTabChanged(self, tabIndex):
        if tabIndex != 0:
            self.lastNonAlertTab = tabIndex

    def cleanup(self):
        self.lastNonAlertTab = 1
        self.ui.tabAlerts.clear()
        self.ui.tabRegression.cleanup()
        self.ui.tabFace.cleanup()
        self.ui.tabAreaGraph.cleanup()
        self.ui.tabAreaGraph.resetGraphBounds()
