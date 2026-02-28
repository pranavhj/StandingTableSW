import serial
import time
from StaticFunctions import *
import threading
import socket
import traceback
import logging
import os
from logging.handlers import RotatingFileHandler

# ---- Logging setup ----
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "serialTalk.log")

logger = logging.getLogger("serialTalk")
logger.setLevel(logging.DEBUG)

_file_handler = RotatingFileHandler(LOG_FILE, maxBytes=100 * 1024 * 1024, backupCount=1)
_file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

_console_handler = logging.StreamHandler()
_console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

logger.addHandler(_file_handler)
logger.addHandler(_console_handler)


last_closed = 0
arduino = None
fullLog = ""
calibratedInCurrentSession = False

arduinoConfigFileUpdated = False

calibratedValuesDict = {}

TCP_IP = '10.0.0.239'
TCP_PORT = 34175
BUFFER_SIZE = 70

# FIX: use a lock to protect shared state between main thread and server thread
tcp_lock = threading.Lock()
conn = None
addr = None
tcp_data = None
closeServer = False
return_tcp = None

FROM_FILE = 0
FROM_TCP = 1


def FindArduino():
    for attempt in range(1, 11):
        logger.info(f"Arduino search attempt {attempt}/10")
        for i in range(0, 5):
            try:
                portNUMstr = '/dev/ttyUSB' + str(i)
                logger.info("Trying connection to " + portNUMstr)
                arduino = serial.Serial(port=portNUMstr, baudrate=57600, timeout=.1)
                time.sleep(2)
                first_str = arduino.readline().decode()
                if first_str.find("start") != -1 or first_str.find("[echo]: start") != -1:
                    logger.info("Arduino found on port " + str(i))
                    return arduino
                else:
                    arduino.close()
                    logger.info("Correct Arduino not on port " + str(i))
            except Exception as e:
                logger.error(str(i) + " not correct port: " + str(e))
        if attempt < 10:
            logger.info("Arduino not found, retrying in 5 seconds...")
            time.sleep(5)
    return None


def getCurrentEncoderVal(str1):
    strSplit = str1.split('TS')
    for line in reversed(strSplit):
        if line.find("ENC Posn:") != -1:
            str_line = line
            enc_str_idx = str_line.rfind("ENC Posn")
            last_encoder_value = str_line[enc_str_idx + 9:str_line.find("\n", enc_str_idx + 9)]
            last_encoder_value = int(last_encoder_value)
            return last_encoder_value

    # FIX: was `assert "Did not find enc in log" == ""` which is a broken assert
    raise Exception("Did not find enc in log: " + str1)


def write_read(x, delay=1.5):
    global fullLog
    arduino.write(bytes(x, 'utf-8'))
    time.sleep(delay)
    data = arduino.read_all()
    value = data.decode()
    value = value.replace("[start]", "")
    value = value.replace("\n", "")
    fullLog += time.localtime().__str__() + " " + value
    return value


def getCommand():
    global tcp_data

    textfile = open("arduinoCommands.txt", "r")
    str1 = textfile.readline()
    command = "[echo]"
    if len(str1) >= 1:
        logger.info("command found")
        command = str1
        logger.info("command is: " + command)
        textfile.close()
        textfile = open("arduinoCommands.txt", "w")
        textfile.write("")
    textfile.close()

    # FIX: acquire lock before reading/clearing tcp_data
    with tcp_lock:
        local_tcp = tcp_data
        if local_tcp is not None:
            tcp_data = None
            logger.info("Received data via tcp getCommand: " + str(local_tcp))

    if command == "[echo]" and local_tcp is not None:
        return (local_tcp.decode('utf-8'), FROM_TCP)

    return (command + '\n', FROM_FILE)


def saveConfig():
    logger.info("Saving config")
    with open("arduinoConfig.txt", "w") as arduinoConfigFile:
        config_file_str = ""
        for key, value in calibratedValuesDict.items():
            config_file_str += key + ":" + str(value) + "\n"
            logger.info(key + ":" + str(value))
        arduinoConfigFile.write(config_file_str)


def saveLog():
    logger.info("Saving logs")
    with open("arduinoLog.txt", "w") as textfile:
        textfile.write(fullLog)


def StartServer():
    global tcp_data, conn, addr, closeServer, return_tcp

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((TCP_IP, TCP_PORT))
    s.listen(1)
    s.settimeout(1)

    while True:
        if closeServer:
            break

        try:
            conn1, addr1 = s.accept()
        except socket.timeout:
            continue
        except Exception as e:
            logger.error("Server accept error: " + str(e))
            continue

        # FIX: use lock when setting shared tcp_data and conn
        with tcp_lock:
            conn = conn1
            addr = addr1

        data = conn.recv(BUFFER_SIZE)
        if not data:
            logger.info("Empty data, closing connection")
            with tcp_lock:
                conn = None
                addr = None
            continue

        logger.info("Received data via tcp: " + str(data))
        with tcp_lock:
            tcp_data = data

        # Wait for main loop to set return_tcp
        while True:
            with tcp_lock:
                ret = return_tcp
            if ret is not None:
                break
            time.sleep(0.01)
            if closeServer:
                break

        with tcp_lock:
            ret = return_tcp
            return_tcp = None

        if ret is not None:
            conn.send(ret.encode())
            logger.info("Sent back: " + ret)

        with tcp_lock:
            conn = None
            addr = None

    logger.info("Server closed in thread")
    s.close()


def checkLimits(enc_value):
    """Returns (limit1, limit2) with limit1 >= limit2, or None if limits not set."""
    limit1 = calibratedValuesDict.get("upperLimit")
    limit2 = calibratedValuesDict.get("lowerLimit")
    # FIX: guard against None before comparing limits
    if limit1 is None or limit2 is None:
        return None
    if limit1 < limit2:
        limit1, limit2 = limit2, limit1
    return limit1, limit2


# ---- Startup: find Arduino ----
arduino = FindArduino()
logger.info("Arduino is " + arduino.__str__())
# FIX: was `assert "Arduino not found" == ""` which is always False and cryptic
if arduino is None:
    raise Exception("Arduino not found on any USB port")

# ---- Startup: find last encoder value from log ----
last_encoder_value = 0
# FIX: handle missing log file gracefully instead of crashing
try:
    with open("arduinoLog.txt", "r") as arduinoLog:
        fullLogLast = arduinoLog.readlines()

    found_enc = False
    counter = len(fullLogLast) - 1
    for line in reversed(fullLogLast):
        if line.find("ENC") != -1:
            logger.info("ENC found at: " + line)
            fullLogLastEncLine = line
            found_enc = True
            break
        counter -= 1

    # FIX: was `assert "Did not find enc in log" == ""` — broken assert
    if not found_enc:
        raise Exception("Did not find ENC in log")

    # Parse encoder value, walk back on parse failure
    while counter >= 0:
        try:
            fullLogLastEncLine = fullLogLast[counter]
            logger.info("fullLogLastEncLine: " + fullLogLastEncLine)
            enc_str_idx = fullLogLastEncLine.rfind("ENC Posn")
            last_encoder_value = int(
                fullLogLastEncLine[enc_str_idx + 9:fullLogLastEncLine.find("\n", enc_str_idx + 9)]
            )
            logger.info("last_encoder_value: " + str(last_encoder_value))
            break
        except Exception:
            counter -= 1

except FileNotFoundError:
    logger.info("arduinoLog.txt not found, starting with encoder offset 0")
except Exception as e:
    logger.error("Could not recover encoder value from log: " + str(e) + " — starting with offset 0")

# ---- Startup: load calibration config ----
logger.info("Configurations are")
try:
    with open("arduinoConfig.txt", "r") as arduinoConfigFile:
        lines = arduinoConfigFile.readlines()
    for line in lines:
        collan_idx = line.find(":")
        if collan_idx == -1:
            continue
        variable_name = line[0:collan_idx]
        val = line[collan_idx + 1:]
        calibratedValuesDict[variable_name] = int(val) - last_encoder_value
        logger.info(variable_name + ":" + str(calibratedValuesDict[variable_name]))
except FileNotFoundError:
    logger.info("arduinoConfig.txt not found, starting with empty calibration")

logger.info("entering while")
start_time = time.time()

serverThread = threading.Thread(target=StartServer)
serverThread.start()

try:
    while True:
        command, from_source = getCommand()

        # FIX: add a small sleep to avoid busy-waiting when idle
        if command.strip() == "[echo]":
            time.sleep(0.1)

        needToSend = True

        if command.find("exit") != -1:
            write_read("[echo]")  # ensure something in logs
            break

        return_value = "no ret"

        if command.find("calibrate:") != -1:
            calib_ix = command.find("calibrate:")
            # FIX: assign the result of replace() back (str.replace is not in-place)
            position_name = command[calib_ix + 10:-1]
            position_name = position_name.replace('\r', "").replace('\n', "").replace(" ", "")
            if not position_name:
                return_value = "Not an acceptable position name"
            else:
                calibratedValuesDict[position_name] = getCurrentEncoderVal(fullLog)
                return_value = "Calibrated " + position_name + " with " + str(calibratedValuesDict[position_name])

        if command.find("putPosition:") != -1:
            calib_ix = command.find("putPosition:")
            calib_ix2 = command.find(":", calib_ix + 12)
            logger.info(f"command,calib_ix,calib_ix2: {command}, {calib_ix}, {calib_ix2}")
            # FIX: assign the result of replace() back
            position_name = command[calib_ix + 12:calib_ix2]
            position_name = position_name.replace("\n", "").replace("\r", "").replace(" ", "")
            val_str = command[calib_ix2 + 1:-1]
            logger.info(f"PositionName and val_str are: {position_name}, {val_str}")
            if not position_name:
                return_value = "Not an acceptable position name"
            else:
                calibratedValuesDict[position_name] = int(val_str)
                return_value = "Calibrated " + position_name + " with " + str(calibratedValuesDict[position_name])

        if command.find("removeAllCalibration") != -1:
            with open("arduinoConfig.txt", "w") as arduinoConfigFile:
                arduinoConfigFile.write("")
            calibratedValuesDict.clear()
            return_value = "removingAllCalibration"

        if command.find("moveTo:") != -1:
            move_idx = command.find("moveTo:")
            # FIX: assign the result of replace() back
            position_name = command[move_idx + 7:-1]
            position_name = position_name.replace("\n", "").replace("\r", "").replace(" ", "")
            if position_name in calibratedValuesDict:
                enc_value = calibratedValuesDict[position_name]
                # FIX: checkLimits guards against None before comparison
                limits = checkLimits(enc_value)
                if limits is None:
                    return_value = "Limits not calibrated, cannot moveTo safely"
                    needToSend = False
                else:
                    limit1, limit2 = limits
                    if limit1 >= enc_value >= limit2:
                        command = "goto:" + str(enc_value) + '\n'
                        logger.info("moveTo calibrated command: " + command)
                        return_value = "moving to calibrated position " + position_name + " with " + command
                        needToSend = True
                    else:
                        logger.info(f"Value not in limits — enc_val:{enc_value} lowerLimit:{limit2} upperLimit:{limit1}")
                        return_value = ("Value given not in limits, enc_val, lowerLimit, upperLimit:"
                                        + str(enc_value) + " " + str(limit2) + " " + str(limit1))
                        needToSend = False
            else:
                logger.info("Not calibrated for: " + position_name)
                return_value = "Not Calibrated for " + position_name
                needToSend = False

        if command.find("goto:") != -1:
            num = command[command.find(":") + 1:-1]
            enc_value = int(num)
            # FIX: checkLimits guards against None before comparison
            limits = checkLimits(enc_value)
            if limits is None:
                return_value = "Limits not calibrated, cannot goto safely"
                needToSend = False
                command = "[echo]"
            else:
                limit1, limit2 = limits
                if limit1 >= enc_value >= limit2:
                    return_value = "going to " + str(enc_value)
                    needToSend = True
                else:
                    logger.info(f"Value not in limits — enc_val:{enc_value} lowerLimit:{limit2} upperLimit:{limit1}")
                    needToSend = False
                    command = "[echo]"
                    return_value = ("Value given not in limits, enc_val, lowerLimit, upperLimit:"
                                    + str(enc_value) + " " + str(limit2) + " " + str(limit1))

        if command.find("getenc") != -1:
            return_value = str(getCurrentEncoderVal(fullLog))
            needToSend = True

        if command.find("getAllCalibration") != -1:
            ret_str = ""
            for key, value in calibratedValuesDict.items():
                ret_str += key + ":" + str(value) + "@"
            return_value = ret_str
            needToSend = True

        if command.find("getAllLogs") != -1:
            return_value = str(len(fullLog))
            needToSend = False

        if needToSend:
            value = write_read(command)

        if from_source == FROM_TCP:
            with tcp_lock:
                return_tcp = return_value + '\n'

        command = None

        if time.time() - start_time > 60 * 30:
            saveConfig()
            saveLog()
            start_time = time.time()

except KeyboardInterrupt:
    logger.info("KeyboardInterrupt received, shutting down")
except Exception:
    logger.error(traceback.format_exc())
finally:
    logger.info("in finally")
    with tcp_lock:
        return_tcp = "exiting"
    try:
        time.sleep(1)
    except KeyboardInterrupt:
        pass
    closeServer = True
    serverThread.join(timeout=5)
    logger.info("join successful")

    with tcp_lock:
        local_conn = conn

    if local_conn is not None:
        local_conn.send(b"Exiting server, server closing")
        logger.info("closing connection")
        local_conn.close()
        try:
            time.sleep(1)
        except KeyboardInterrupt:
            pass

saveConfig()
saveLog()
