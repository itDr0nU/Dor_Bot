import xml.etree.ElementTree as ET

from dump_ui import dump_ui


def inspect_time_options(xml_path):
    """
    Показывает параметры элементов выбора времени.

    Нам важно понять, чем доступные варианты времени
    отличаются от недоступных.
    """

    tree = ET.parse(xml_path)
    root = tree.getroot()

    for node in root.iter("node"):
        text = node.attrib.get("text", "").strip()

        if not text:
            continue

        if (
            "AM" not in text
            and "PM" not in text
            and text not in {"Done", "Cancel", "Today", "Tomorrow"}
        ):
            continue

        print(f"[OPTION] {text}")
        print(f"Class:     {node.attrib.get('class', '')}")
        print(f"Enabled:   {node.attrib.get('enabled', '')}")
        print(f"Clickable: {node.attrib.get('clickable', '')}")
        print(f"Checked:   {node.attrib.get('checked', '')}")
        print(f"Selected:  {node.attrib.get('selected', '')}")
        print(f"Bounds:    {node.attrib.get('bounds', '')}")
        print()


if __name__ == "__main__":
    xml_path = dump_ui()
    inspect_time_options(xml_path)