from qcodes.instrument import Instrument
from qcodes.parameters.parameter import ManualParameter

import numpy as np
import numpy.random as rng


class Device(Instrument):
    """A dummy instrument."""

    def __init__(self, name: str) -> None:  # noqa: D107
        super().__init__(name=name)

        self.add_parameter(name="amp_0", unit="A", parameter_class=ManualParameter)
        self.add_parameter(name="amp_1", unit="A", parameter_class=ManualParameter)
        self.add_parameter(name="offset", unit="A", parameter_class=ManualParameter)

        self.add_parameter(
            name="adc", label="ADC input", unit="V", get_cmd=self._get_dac_value
        )
        self.add_parameter(
            name="cda", label="DAC output", unit="V", set_cmd=self._get_value
            )

    def _get_dac_value(self):  # noqa: ANN202
        s1 = np.exp(-3 * self.amp_0()) * np.sin(self.amp_0() * 2 * np.pi * 3)
        s2 = np.cos(self.amp_1() * 2 * np.pi * 2)
        return s1 + s2 + rng.uniform(0, 0.2)

    def _get_value(self):  # noqa: ANN202
        s1 = np.cos(self.amp_0() * 2 * np.pi * 3)
        s2 = np.sin(self.amp_1() * 2 * np.pi * 2)
        return s1 + s2 + rng.uniform(0, 0.2)


