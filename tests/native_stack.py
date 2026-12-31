"""Exercise the additional production libraries without credentials or owner files."""

import sys
from importlib.metadata import version
import numpy as np
import scipy.signal
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot
import cadquery as cq
import build123d
import vtk
from sklearn.linear_model import LinearRegression
import svgwrite, svgelements, svgpathtools, ezdxf
from fontTools.ttLib import TTFont
from PIL import Image

assert scipy.signal.find_peaks([0, 1, 0])[0].tolist() == [1]
assert np.isclose(cq.Workplane("XY").box(3, 4, 5).val().Volume(), 60)
assert np.isclose(build123d.Box(3, 4, 5).volume, 60)
assert np.isclose(LinearRegression().fit([[1], [2]], [2, 4]).predict([[4]])[0], 8)
assert svgpathtools.parse_path("M 0 0 L 3 4").length() == 5
assert "svg" in svgwrite.Drawing().tostring()
assert len(ezdxf.new().modelspace()) == 0
fig = pyplot.figure(figsize=(1, 1))
pyplot.plot([0, 1], [1, 0])
fig.canvas.draw()
assert Image.new("RGB", (8, 8)).size == (8, 8)
assert TTFont("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")["head"].unitsPerEm > 0
print(
    sys.version.split()[0],
    vtk.vtkVersion.GetVTKVersion(),
    version("numpy"),
    "production stack OK",
)
