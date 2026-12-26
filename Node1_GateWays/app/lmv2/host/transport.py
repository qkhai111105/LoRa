"""Exclusive serial ownership and bounded line parsing for WB26/ST-Link."""
from collections import deque
import time

import serial

def open_serial(port, baud):
    s = serial.Serial()
    s.port, s.baudrate = port, baud
    s.timeout, s.write_timeout = 0, 2
    s.dtr, s.rts = False, False
    s.open()
    return s

class Lines:
    def __init__(self, port, baud, log):
        self.serial = open_serial(port, baud)
        self.buffer = bytearray()
        self.log, self.port = log, port
        self.last_byte = time.monotonic()
        self.dropping = False
    def read(self):
        data = self.serial.read(self.serial.in_waiting or 1)
        now = time.monotonic()
        if self.buffer and now - self.last_byte > 1:
            self.log('serial_partial_timeout', port=self.port)
            self.buffer.clear()
        if data:
            self.last_byte = now
        lines = []
        for b in data:
            if b in (10,13):
                if self.buffer and not self.dropping:
                    lines.append(self.buffer.decode('ascii', errors='replace'))
                self.buffer.clear()
                self.dropping = False
            elif not self.dropping:
                if len(self.buffer) < 1600:
                    self.buffer.append(b)
                else:
                    self.buffer.clear()
                    self.dropping = True
                    self.log('serial_overflow', port=self.port)
        return lines
    def command(self, command):
        self.serial.write((command+'\r\n').encode('ascii'))
    def close(self):
        self.serial.close()

class Radio(Lines):
    def __init__(self, port, log):
        super().__init__(port, 9600, log)
        self.packets = deque()
        self.responses = []
        self.done = self.error = False
        self.eui = None
    def poll(self):
        import re
        for line in self.read():
            if '+LORARECV:' in line:
                value = line.split('+LORARECV:',1)[1].strip()
                try:
                    if any(c not in '0123456789abcdefABCDEF \t' for c in value):
                        raise ValueError('bad hex')
                    raw = bytes.fromhex(value)
                    if not 1 <= len(raw) <= 242:
                        raise ValueError('payload size')
                    self.packets.append(raw)
                    self.log('rf_rx', raw=raw.hex(), bytes=len(raw))
                except ValueError:
                    self.log('radio_parse_error', line=line)
            else:
                self.responses.append(line)
                if 'OK' in line:
                    self.done = True
                if 'ERROR' in line:
                    self.done = self.error = True
                if '+DEVEUI:' in line:
                    value = ''.join(line.split('+DEVEUI:',1)[1].split())
                    if re.fullmatch(r'[0-9A-Fa-f]{16}',value):
                        self.eui = value.upper()
                if not line.startswith('AT+LORASEND='):
                    self.log('radio_line', line=line)
    def at(self, command, timeout=2, service=None):
        self.poll()
        self.done = self.error = False
        self.responses.clear()
        self.command(command)
        start = time.monotonic()
        while time.monotonic()-start < timeout:
            self.poll()
            if service:
                service()
            if self.done:
                if self.error:
                    raise RuntimeError('WB26 error: '+command)
                return self.responses[:]
            time.sleep(.002)
        raise TimeoutError('WB26 timeout: '+command)
    def configure(self, service=None):
        def config_command(command):
            for attempt in range(1,4):
                try:
                    return self.at(command,service=service)
                except TimeoutError:
                    self.log('at_config_retry',command=command,attempt=attempt)
                    if attempt==3:raise
                    end=time.monotonic()+.2
                    while time.monotonic()<end:
                        self.poll()
                        if service:service()
                        time.sleep(.005)
        for c in ('AT+VER?','AT+DEVEUI?','AT+MODE?','AT+LORA?'):
            config_command(c)
        before = self.responses[:]
        config_command('AT+MODE=LORA')
        config_command('AT+LORA=RX,868000000,7,2')
        self.log('radio_configured', eui=self.eui, freq=868000000, sf=7, power_dbm=2, before=before)
    def send(self, raw, service=None):
        if not 1 <= len(raw) <= 242:
            raise ValueError('WB26 data must be 1..242 bytes')
        self.log('rf_tx', raw=raw.hex(), bytes=len(raw))
        return self.at('AT+LORASEND=FFFFFFFFFFFFFFFF,RX,HEX,'+raw.hex().upper(), service=service)
