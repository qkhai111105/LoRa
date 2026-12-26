"""Physical WB26 adapter backed by the existing Task 3 LMv2 gateway."""

import json


def load_gateway():
    import wb26_cli

    return wb26_cli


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
