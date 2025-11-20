from serial import Serial
import time
from enum import IntEnum
import sys
import os
import subprocess

class OBDPID(IntEnum):
    # Mode 01 – Show current data
    PID_SUPPORTED_01_20     = 0x0100
    STATUS_SINCE_DTC_CLEARED = 0x0101
    FREEZE_DTC              = 0x0102
    FUEL_SYSTEM_STATUS      = 0x0103
    ENGINE_LOAD             = 0x0104
    COOLANT_TEMP            = 0x0105
    SHORT_TERM_FUEL_TRIM_1  = 0x0106
    LONG_TERM_FUEL_TRIM_1   = 0x0107
    SHORT_TERM_FUEL_TRIM_2  = 0x0108
    LONG_TERM_FUEL_TRIM_2   = 0x0109
    FUEL_PRESSURE           = 0x010A
    INTAKE_PRESSURE         = 0x010B
    ENGINE_RPM              = 0x010C
    VEHICLE_SPEED           = 0x010D
    TIMING_ADVANCE          = 0x010E
    INTAKE_AIR_TEMP         = 0x010F
    MAF_FLOW_RATE           = 0x0110
    THROTTLE_POSITION       = 0x0111
    SECONDARY_AIR_STATUS    = 0x0112
    OXYGEN_SENSORS_PRESENT  = 0x0113
    O2_SENSOR_1_VOLTAGE     = 0x0114
    O2_SENSOR_2_VOLTAGE     = 0x0115
    O2_SENSOR_3_VOLTAGE     = 0x0116
    O2_SENSOR_4_VOLTAGE     = 0x0117
    O2_SENSOR_5_VOLTAGE     = 0x0118
    O2_SENSOR_6_VOLTAGE     = 0x0119
    O2_SENSOR_7_VOLTAGE     = 0x011A
    O2_SENSOR_8_VOLTAGE     = 0x011B
    OBD_STANDARDS           = 0x011C
    O2_SENSORS_PRESENT_ALT  = 0x011D
    AUX_INPUT_STATUS        = 0x011E
    RUNTIME_SINCE_START     = 0x011F
    PID_SUPPORTED_21_40     = 0x0120
    
    def __str__(self):
        return self.name

class OBDResponse:
    def __init__(self, pid, data):
        self.pid = pid
        self.data = data
    
    def __repr__(self):
        return f"OBDResponse(pid={self.pid}, data={self.data})"
    
    def __str__(self):
        return f"{self.pid}: {self.data}"

def parse_response(raw: bytes, port: int) -> OBDResponse:
    try:
        text = raw.decode('ascii').strip().replace('\r', ' ').replace('>', '').strip()
        
        if not text or "NO DATA" in text:
            return OBDResponse(None, f"NO DATA. RAW REPONSE: {raw}")
        if "SEARCHING..." in text:
            print("Ihr konnektor gerät ist nicht bereit. starte ecu-reader von neu!")
            exit(subprocess.call(["python", sys.argv[0], port.split('/')[-1]]))
        elif "BUS" in text:
            return OBDResponse(None, f"Antwort ist ein BUS fehler, hier ist die dekodierte antwort: {text}")
        tokens = [t for t in text.split() if t]
        
        if len(tokens) < 2:
            return OBDResponse(None, f"FEHLER: unfolständige antwort: {text}")
        
        mode_byte = int(tokens[0], 16)
        if mode_byte < 0x40:
            return OBDResponse(None, f"FEHLER: nicht supporteter modus: {text}")
        
        mode = mode_byte - 0x40
        
        pid_byte = int(tokens[1], 16)
        
        pid_value = (mode << 8) | pid_byte
        
        try:
            pid = OBDPID(pid_value)
        except ValueError:
            pid = pid_value
        
        data = tokens[2:] if len(tokens) > 2 else []
        
        return OBDResponse(pid, data)
        
    except Exception as e:
        return OBDResponse(None, f"FEHLER: konnte nicht scannen: {e} - rohe antwort: {raw}")

def read_resp_from_serial(ser):
    response = b""
    start_time = time.time()
    
    while time.time() - start_time < 2.0:
        if ser.in_waiting > 0:
            response += ser.read(ser.in_waiting)
            time.sleep(0.1)
        elif response:
            break
        else:
            time.sleep(0.05)
    
    return response

def send_obd_command(ser, command: str):
    if not command.endswith('\r'):
        command += '\r'
    
    ser.write(command.encode('ascii'))
    time.sleep(0.3)
    
    response = read_resp_from_serial(ser)
    return parse_response(response, ser.port)

def calculate_rpm(A, B) -> int:
    return ((A * 256) + B) / 4

#from raw
def calc_rpm_fraw(raw: bytes) -> int:
    i1 = int(raw[0:2], 16)
    i2 = int(raw[2:4], 16)
    return calculate_rpm(i1, i2)

def calc_runtime_since_start(data):
    return (256*int(data[-2], 16))+int(data[-1], 16)

def main():
    if len(sys.argv) > 1:
        port = "/dev/pts/" + sys.argv[1]
    else:
        port = "/dev/pts/" + input("Enter id of vnode: ")
    
    try:
        ser = Serial(port, baudrate=38400, timeout=2)
        print(f"Verbunden zu serial port: {ser.name}")
        
        time.sleep(0.5)
        
        print(f"Liste unterstützte PID's (just for info): {send_obd_command(ser, "0100")}")
        
        res = send_obd_command(ser, "0104")
        # TODO: do we need this? print(f"Response: {res}")
        if res.pid is not None and res.data != "NO DATA":
            try:
                load_value = int(res.data[0], 16)
                load_percent = (load_value * 100) / 255
                print(f"Motor beladung: {load_percent:.1f}%")
            except (ValueError, IndexError) as e:
                print(f"Konnte motor belandung nicht kalkulieren: {e}")

        # print("\nQUERY ENGINE RPM")
        res = send_obd_command(ser, "010C")
        speed = res.data[-1]
        #print("Drehmoment:", calc_rpm_fraw(speed))

        res = send_obd_command(ser, "010D")
        print("Geschwindigkeit:", int(res.data[-1], 16), "kmh")

        res = send_obd_command(ser, "0105")
        print("Kühler temperatur:", int(res.data[-1], 16) - 40, "℃")
        res = send_obd_command(ser, "010F")
        print("Ansauglufttemperatur:", int(res.data[-1], 16) - 40, "℃")
        res = send_obd_command(ser, "010B")
        print("Kraftstoffdruck:", int(res.data[-1], 16), "kPa")

        res = send_obd_command(ser, "011F")
        print("Funktioniere seit:", calc_runtime_since_start(res.data), "s")

        res = send_obd_command(ser, "0111")
        print("Drosselklappenposition:", (int(res.data[-1], 16)*100)/255, "%")

    except Exception as e:
        print(f"FEHLER: {e}")
    finally:
        if 'ser' in locals() and ser.is_open:
            ser.close()
            print("\nSCHLIESE SERIAL PORT")

if __name__ == "__main__":
    main()
