import xml.etree.ElementTree as ET

from dump_ui import dump_ui


def inspect_picker_rows(xml_path):
    """
    Displays text rows inside the picker area.

    It is used to determine the coordinates of:
    - the date wheel;
    - the time wheel;
    - the selected row in the center.
    """

    tree = ET.parse(xml_path)
    root = tree.getroot()

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()

        if not text:
            continue

        bounds = node.attrib.get("bounds", "")

        # We only need the lower portion of the screen,
        # where Choose Start Time is open.
        if not bounds:
            continue

        print(
            f"Text: {text:<20} "
            f"Bounds: {bounds}"
        )


if __name__ == "__main__":
    xml_path = dump_ui()
    inspect_picker_rows(xml_path)