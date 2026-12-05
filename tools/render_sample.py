"""Draws the picture of the README (docs/images/sample.jpg): builds a sample framed art with the app's own generator and renders its
STEP file with VTK, which comes with CadQuery.

    .venv\\Scripts\\python tools/render_sample.py [--step model.step] [--out picture.jpg]

--step renders a file made before instead of building the sample again.
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cadquery as cq  # noqa: E402
import vtk  # noqa: E402

from core import colors  # noqa: E402
from core.catalogue import get_part, paving_of  # noqa: E402
from core.runner import GENERATORS_DIR, run_part  # noqa: E402

SAMPLE = dict(width="300mm", height="240mm", border="16mm", depth="45mm",
              segments=8, coverage=66, randomness=35, seed=482913,
              cells=28, cell_segments=6, cell_randomness=30, cell_outline="smooth", fit=1.5, rotation=15, paving_seed=11,
              map_style="radial", map_order="neighbours close", height_min=18, height_max=48, height_steps=6, map_regions=7,
              map_smoothness=70, map_seed=9,
              top_shape="dish", top_dish_depth=8, top_rim=1.4,
              curving="on", curve_amount=28, curve_randomness=45, curve_seed=31,
              shaping="on", waist_level=45, waist_amount=30, shape_top=135, shape_randomness=30, shape_seed=12,
              frame_color="light wood", colors="on", color_count="4", color_vividness="any", color_finish="matte",
              color_by="color map", color_style="curved bands", color_regions=7, color_seed=5, backing_color="white")
SWATCH = "coral"                # the first swatch whose name holds this
BACKING = 2                     # which of the six backing paints
SIZE, SMOOTH = (1800, 1450), 2  # of the picture; it is drawn this many times larger and reduced


def sample_params() -> dict:
    library = colors.load_library(ROOT / "app" / "assets" / "filaments.csv")
    found = colors.swatches(library.filaments, int(SAMPLE["color_count"]), SAMPLE["color_vividness"], SAMPLE["color_finish"])
    pick = next((s for s in found.swatches if SWATCH in s.name.lower()), found.swatches[0])
    return dict(SAMPLE, swatch=pick.name, swatch_filaments=colors.encode_filaments(pick.filaments),
                backing_color=colors.BACKINGS[BACKING])


def build(target: Path) -> None:
    part = get_part("framed_art_model")
    params = part.normalise(sample_params())
    print("swatch %s, %d elements" % (params["swatch"], len(paving_of(params).cells)), flush=True)
    result = run_part(part, params, GENERATORS_DIR, on_line=lambda line: print(line, flush=True))
    if not result.ok:
        raise SystemExit(result.error + "\n" + result.tail())
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(result.outputs[0], target)
    result.cleanup()


def parts_of(step: Path):
    """(name, shape in its place, (r, g, b) in sRGB) of every solid of the STEP file."""
    assembly = cq.Assembly.importStep(str(step))
    for name, node in assembly.traverse():
        if not node.shapes:
            continue
        place, color, walk = cq.Location(), None, node
        while walk is not None:
            place = walk.loc * place
            color = color or walk.color
            walk = walk.parent
        rgb = color.toTuple()[:3] if color else (0.8, 0.8, 0.8)
        for shape in node.shapes:
            yield name, shape.moved(place), rgb


def actor_of(shape, rgb, wood: bool):
    points, triangles = shape.tessellate(0.012, 0.04)
    vertices, cells = vtk.vtkPoints(), vtk.vtkCellArray()
    for p in points:
        vertices.InsertNextPoint(p.x, p.z, -p.y)          # the model stands up: x right, z up, y 0 at the front
    for t in triangles:
        cells.InsertNextCell(3, t)
    mesh = vtk.vtkPolyData()
    mesh.SetPoints(vertices)
    mesh.SetPolys(cells)
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(mesh)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputConnection(clean.GetOutputPort())
    normals.SetFeatureAngle(38)                           # smooth surfaces, crisp edges
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    look = actor.GetProperty()
    look.SetColor(*rgb)
    look.SetInterpolationToPhong()
    look.SetAmbient(0.34)
    look.SetDiffuse(0.80)
    look.SetSpecular(0.12 if wood else 0.07)
    look.SetSpecularPower(25)
    return actor


def render(step: Path, out: Path) -> None:
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.80, 0.80, 0.79)
    renderer.SetBackground2(0.95, 0.94, 0.92)
    renderer.GradientBackgroundOn()
    for name, shape, rgb in parts_of(step):
        renderer.AddActor(actor_of(shape, rgb, name.startswith("Side")))
    x0, x1, y0, y1, z0, z1 = renderer.ComputeVisiblePropBounds()
    middle = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    size = max(x1 - x0, y1 - y0)

    renderer.RemoveAllLights()
    renderer.AutomaticLightCreationOff()
    for direction, strength, tint in (((-0.7, 0.9, 0.75), 0.95, (1.0, 0.96, 0.90)),
                                      ((0.9, 0.1, 0.6), 0.36, (0.90, 0.94, 1.0)),
                                      ((0.1, -0.8, 0.5), 0.22, (1.0, 1.0, 1.0))):
        light = vtk.vtkLight()
        light.SetLightTypeToSceneLight()
        light.SetPositional(False)
        light.SetFocalPoint(*middle)
        light.SetPosition(*(m + d * size * 3 for m, d in zip(middle, direction)))
        light.SetIntensity(strength)
        light.SetColor(*tint)
        renderer.AddLight(light)

    camera = renderer.GetActiveCamera()
    camera.SetFocalPoint(*middle)
    camera.SetPosition(middle[0] - size * 1.05, middle[1] + size * 0.50, middle[2] + size * 2.1)
    camera.SetViewUp(0, 1, 0)
    camera.SetViewAngle(24)
    renderer.ResetCamera()
    camera.Zoom(1.27)
    renderer.ResetCameraClippingRange()

    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(True)
    window.SetMultiSamples(0)
    window.SetSize(SIZE[0] * SMOOTH, SIZE[1] * SMOOTH)
    window.AddRenderer(renderer)

    # ambient occlusion: soft shade in the dishes and between the elements
    steps = vtk.vtkRenderStepsPass()
    occlusion = vtk.vtkSSAOPass()
    occlusion.SetRadius(size * 0.06)
    occlusion.SetBias(size * 0.004)
    occlusion.SetKernelSize(256)
    occlusion.BlurOn()
    occlusion.SetDelegatePass(steps)
    renderer.SetPass(occlusion)
    window.Render()

    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    grab.Update()
    image = grab.GetOutput()
    width, height, _ = image.GetDimensions()

    from PIL import Image
    from vtk.util.numpy_support import vtk_to_numpy
    pixels = vtk_to_numpy(image.GetPointData().GetScalars()).reshape(height, width, -1)[::-1, :, :3]
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels.copy()).resize(SIZE, Image.LANCZOS).save(out, quality=90, optimize=True, progressive=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--step", type=Path, help="a model made before")
    ap.add_argument("--keep", type=Path, default=ROOT / "examples" / "sample.step", help="where the built model is kept")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "images" / "sample.jpg")
    args = ap.parse_args()
    step = args.step
    if step is None:
        step = args.keep
        build(step)
    render(step, args.out)
    print("wrote %s" % args.out)


if __name__ == "__main__":
    main()
