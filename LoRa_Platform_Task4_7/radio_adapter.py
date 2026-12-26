"""Physical WB26 adapter backed by the existing Task 3 LMv2 gateway."""

from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys


@lru_cache(maxsize=1)
def load_gateway():
    path = Path(__file__).resolve().parent.parent / 'Ra01H_WB26_Gateway' / 'gateway.py'
    spec = spec_from_file_location('platform_wb26_gateway', path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ImportError(f'Missing WB26 gateway source at {path}')
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


def open_gateway(options, log):
    """Provision an LMv2 gateway. Its owner must configure and close it."""
    runtime = load_gateway()
    path = options.config or runtime.REFERENCE_HOST / 'provisioning.json'
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    config.update(radio_port=options.port, frequency_hz=options.frequency,
                  spreading_factor=options.sf, power_dbm=options.power, interval_ms=options.interval_ms)
    radio = runtime.WB26Radio(options.port, log, options.frequency, options.sf, options.power)
    try:
        return runtime.CommandGateway(config, log, radio=radio)
    except BaseException:
        radio.close()
        raise
