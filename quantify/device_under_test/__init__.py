"""
Module containing instruments that represent quantum devices and elements.

The elements and their components are intended to generate valid
:ref:`device configuration <sec-device-config>` files for compilation from the
:ref:`quantum-circuit layer <sec-user-guide-quantum-circuit>` to the
:ref:`quantum-device layer description<sec-user-guide-quantum-device>`.
"""

from .quantum_device import QuantumDevice
from .transmon_element import BasicTransmonElement
