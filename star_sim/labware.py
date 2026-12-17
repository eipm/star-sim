"""Labware taken from the lab's Hamilton Venus definitions (.rck + .ctr files).

PyLabRobot has no definition for these two, so they are built from the numbers
in Venus's own labware files, so that the app and Venus agree on where each well is.

How the Venus fields map to PyLabRobot:
  .rck Dim.Dx / Dy / Dz       -> plate size_x / size_y / size_z
  .rck Columns / Rows, Dx / Dy -> grid and well pitch
  .rck BndryX / BndryY        -> centre of the first column / row, measured from
                                 the plate's left / front edge. PyLabRobot's
                                 dx/dy are the well's *edge*: dx = BndryX - w / 2.
                                 Checked against the lab's saliva.lay, which
                                 records each plate's A1 position directly.
  .rck Cntr.1.base            -> height of the container above the plate base: dz
  .ctr BaseMM                 -> bottom thickness: material_z_thickness. The STAR
                                 backend aims at dz + material_z_thickness, so
                                 this keeps the tip at or above Venus's bottom.
  .ctr Dim.Dx, Shape          -> well opening; shape 0 = round, 1 = square
  .ctr Depth                  -> well depth (size_z)
  .ctr 1.EqnOfVol "h*k"       -> volume = k µL per mm of liquid height
"""

from pylabrobot.resources import Plate, Well
from pylabrobot.resources.utils import create_ordered_items_2d
from pylabrobot.resources.well import CrossSectionType, WellBottomType


def _venus_96_plate(
    name: str,
    model: str,
    size_z: float,
    bndry_x: float,
    bndry_y: float,
    base: float,
    well_width: float,
    cross_section: CrossSectionType,
    depth: float,
    bottom_mm: float,
    ul_per_mm: float,
) -> Plate:
    return Plate(
        name=name,
        size_x=127.0,
        size_y=86.0,
        size_z=size_z,
        lid=None,
        model=model,
        ordered_items=create_ordered_items_2d(
            Well,
            num_items_x=12,
            num_items_y=8,
            dx=bndry_x - well_width / 2,
            dy=bndry_y - well_width / 2,
            dz=base,
            item_dx=9.0,
            item_dy=9.0,
            size_x=well_width,
            size_y=well_width,
            size_z=depth,
            bottom_type=WellBottomType.UNKNOWN,
            material_z_thickness=bottom_mm,
            cross_section_type=cross_section,
            max_volume=round(depth * ul_per_mm, 1),
            compute_volume_from_height=lambda h: h * ul_per_mm,
            compute_height_from_volume=lambda v: v / ul_per_mm,
        ),
    )


def Nal_96_Res(name: str) -> Plate:
    """Venus `Nalgene\\Nal_96_Res.rck`: 96-position reagent reservoir, landscape.

    Container `nunc\\nun_300ml_96C_Rgt_L.ctr`: one 300 mL trough with 96 conical
    bottoms. Modelled as 96 separate 9 x 9 mm wells, so volume is tracked per
    position (3135 µL each, as Venus defines it), not for the shared trough.
    """
    return _venus_96_plate(
        name, "Nal_96_Res", size_z=42.0, bndry_x=13.0, bndry_y=11.5, base=1.4,
        well_width=9.0, cross_section=CrossSectionType.RECTANGLE,
        depth=38.7, bottom_mm=1.8, ul_per_mm=81.0,
    )


def Epind_96_PCR(name: str) -> Plate:
    """Venus `Corning-Costar\\Epind_96_PCR.rck`: 96-well PCR plate, landscape.

    Container `corning-costar\\epin_96_pcr.ctr`: 103 µL per well.
    """
    return _venus_96_plate(
        name, "Epind_96_PCR", size_z=15.55, bndry_x=14.0, bndry_y=11.5, base=2.5,
        well_width=5.25, cross_section=CrossSectionType.CIRCLE,
        depth=14.27, bottom_mm=0.5, ul_per_mm=7.2158,
    )
