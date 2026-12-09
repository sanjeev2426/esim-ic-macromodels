"""Update only the copied project's subcircuit-directory preset; no simulator."""
from pathlib import Path
import xml.etree.ElementTree as ET

project=Path(__file__).resolve().parent
preset=project/'LTC6992_Demo_Previous_Values.xml'
model=project/'SubcircuitLibrary/LTC6992_1_R6'
assert (model/'LTC6992_1_R6.sub').is_file()
tree=ET.parse(preset)
tree.find('./subcircuit/x1/field').text=str(model)
tree.write(preset,encoding='utf-8',xml_declaration=True)
print('Project preset updated:',model)
print('Review Analysis, Source Details and Subcircuits in eSim before Convert.')
