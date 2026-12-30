import xml.etree.ElementTree as ET

from dump_ui import dump_ui


TARGET_TEXTS = {
    "start time",
    "end time",
    "save dash",
}


def find_nearest_clickable(node, parent_map):
    """
    Moves upward from a text element through the XML hierarchy
    and returns the nearest clickable container.
    """

    current = node

    while current is not None:
        if current.attrib.get("clickable") == "true":
            return current

        current = parent_map.get(current)

    return None


def inspect_controls(xml_path):
    """
    Finds the Start Time, End Time, and Save Dash elements
    and displays their coordinates and nearest
    clickable container.
    """

    tree = ET.parse(xml_path)
    root = tree.getroot()

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()

        if text.lower() not in TARGET_TEXTS:
            continue

        print(f"[CONTROL] {text}")
        print(
            f"Text bounds: "
            f"{node.attrib.get('bounds', '')}"
        )

        clickable = find_nearest_clickable(
            node,
            parent_map,
        )

        if clickable is None:
            print("Clickable parent: NOT FOUND")
        else:
            print(
                f"Clickable bounds: "
                f"{clickable.attrib.get('bounds', '')}"
            )
            print(
                f"Clickable class: "
                f"{clickable.attrib.get('class', '')}"
            )

        print()


if __name__ == "__main__":
    xml_path = dump_ui()
    inspect_controls(xml_path)