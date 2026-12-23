import xml.etree.ElementTree as ET

from dump_ui import dump_ui


def inspect_clickables(xml_path):
    """
    Показывает все кликабельные элементы текущего экрана.

    Это нужно, чтобы найти реальные контейнеры:
    - Start time
    - End Time
    - Save Dash
    """

    tree = ET.parse(xml_path)
    root = tree.getroot()

    index = 1

    for node in root.iter("node"):
        if node.attrib.get("clickable") != "true":
            continue

        text = node.attrib.get("text", "").strip()
        content_desc = node.attrib.get(
            "content-desc",
            "",
        ).strip()

        bounds = node.attrib.get("bounds", "")
        class_name = node.attrib.get("class", "")

        print(f"[CLICKABLE {index}]")
        print(f"Text:         {text}")
        print(f"Content-desc: {content_desc}")
        print(f"Bounds:       {bounds}")
        print(f"Class:        {class_name}")
        print()

        index += 1


if __name__ == "__main__":
    xml_path = dump_ui()
    inspect_clickables(xml_path)