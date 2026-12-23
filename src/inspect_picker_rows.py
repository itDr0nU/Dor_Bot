import xml.etree.ElementTree as ET

from dump_ui import dump_ui


def inspect_picker_rows(xml_path):
    """
    Показывает текстовые строки внутри области picker.

    Нужно определить координаты:
    - колеса даты;
    - колеса времени;
    - выбранной центральной строки.
    """

    tree = ET.parse(xml_path)
    root = tree.getroot()

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()

        if not text:
            continue

        bounds = node.attrib.get("bounds", "")

        # Нас интересует только нижняя часть экрана,
        # где открыт Choose start time.
        if not bounds:
            continue

        print(
            f"Text: {text:<20} "
            f"Bounds: {bounds}"
        )


if __name__ == "__main__":
    xml_path = dump_ui()
    inspect_picker_rows(xml_path)