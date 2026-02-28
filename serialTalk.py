import serial
import time
from StaticFunctions import *


last_closed = 0
arduino = None
fullLog = ""
calibratedInCurrentSession = False

arduinoConfigFileUpdated = False

calibratedValuesDict = {}


def FindArduino():
    for i in range(2, 16):
        try:
            portNUMstr = '/dev/ttyUSB0'
            arduino = serial.Serial(port=portNUMstr, baudrate=57600, timeout=.1)
            # print("obj init:", arduino)
            time.sleep(2)
            first_str = ((arduino.readline()).decode())
            # print('first str is ', first_str)
            if first_str.find("start") != -1 or first_str.find(
                    "[echo]: start") != -1:  # start found means its our arduino
                print("Arduino found on port " + str(i))
                return arduino
            else:
                arduino = None
                print("Correct Arduino not on port " + str(i))
                continue
        except:
            print(str(i) + " not correct port")


def getCurrentEncoderVal(str1):
    for i in range(1, 100):
        try:
            enc_idx = reverseFind(str1, "ENC Posn:", len(str1) - 1, i)
            enc_str = str1[enc_idx + 9:str1.find("\n", enc_idx + 8)]
            enc_count = int(enc_str)
            return enc_count
        except:
            continue


def write_read(x):
    arduino.write(bytes(x, 'utf-8'))
    time.sleep(1.5)
    data = arduino.read_all()
    return data.decode()


def getCommand():
    textfile = open("arduinoCommands.txt", "r")
    str1 = textfile.readline()
    command = "[echo]"
    if len(str1) >= 1:
        print("command found")
        command = str1
        print("command is:", command)
        textfile.close()

        textfile = open("arduinoCommands.txt", "w")
        textfile.write("")

    textfile.close()
    return command


def saveConfig():
    global arduinoConfigFile

    print("Saving config")
    arduinoConfigFile = open("arduinoConfig.txt", "w")
    config_file_str = ""
    for key, value in calibratedValuesDict.items():
        config_file_str += key + ":" + str(value) + "\n"
        print(key + ":" + str(value))

    arduinoConfigFile.write(config_file_str)


def saveLog():
    print("Saving logs")
    textfile = open("arduinoLog.txt", "w")
    a = textfile.write(fullLog)
    textfile.close()


arduino = None
arduino = FindArduino()
print("Arduino is " + arduino.__str__())
if arduino is None:
    assert "Arduino not found" == ""

################################################Find last encoder value in prev log
arduinoLog = open("arduinoLog.txt")
fullLogLast = arduinoLog.readlines()
fullLogLastEncLine = None
counter = len(fullLogLast) - 1
for line in reversed(fullLogLast):
    if line.find("ENC") != -1:
        print("ENC found at:", line)
        fullLogLastEncLine = line
        break
    counter -= 1

if counter == -1:
    assert "Did not find enc in log" == ""

while True:
    try:
        if counter < 0:
            break
        fullLogLastEncLine = fullLogLast[counter]
        print("fullLogLastEncLine:", fullLogLastEncLine)
        enc_str_idx = fullLogLastEncLine.rfind("ENC Posn")
        last_encoder_value = fullLogLastEncLine[enc_str_idx + 9:fullLogLastEncLine.find("\n", enc_str_idx + 9)]
        last_encoder_value = int(last_encoder_value)
        print("last_encoder_value:", last_encoder_value)
        break
    except:
        counter -= 1
        continue
################################################Find last encoder value in prev log


print("Configurations are")
arduinoConfigFile = open("arduinoConfig.txt")
lines = arduinoConfigFile.readlines()
calibrated_value = None
for line in lines:
    collan_idx = line.find(":")
    if collan_idx == -1:
        continue
    variable_name = line[0:collan_idx]
    val = line[collan_idx + 1:]
    calibratedValuesDict[variable_name] = int(val)
    calibratedValuesDict[variable_name] = int(val) - last_encoder_value
    print(variable_name + ":" + str(calibratedValuesDict[variable_name]))

print("entering while")
start_time = time.time()

try:
    while True:
        command = getCommand()

        if command.find("exit") != -1:
            break

        current_encoder_value = None
        while current_encoder_value is not None:
            if len(fullLog) > 1500:
                current_encoder_value = getCurrentEncoderVal(fullLog)
        # print(current_encoder_value)
        if command.find("calibrate:") != -1:
            calib_ix = command.find("calibrate:")
            position_name = command[calib_ix + 10 + 1:]
            position_name.replace("\n", "")
            position_name.replace(" ", "")

            calibratedValuesDict[position_name] = getCurrentEncoderVal(fullLog)
            continue

        if command.find("removeAllCalibration") != -1:
            arduinoConfigFile = open("arduinoConfig.txt", "w")
            config_file_str = ""
            arduinoConfigFile.write(config_file_str)
            calibratedValuesDict.clear()

        if command.find("moveTo:") != -1:
            move_idx = command.find("moveTo:")
            position_name = command[move_idx + 7 + 1:]
            position_name.replace("\n", "")
            position_name.replace(" ", "")
            if position_name in calibratedValuesDict:
                enc_value = calibratedValuesDict[position_name]
                if calibratedValuesDict.get("pperLimit") is not None and calibratedValuesDict.get(
                        "owerLimit") is not None:
                    limit1 = calibratedValuesDict.get("pperLimit")
                    limit2 = calibratedValuesDict.get("owerLimit")
                    if limit1 < limit2:
                        temp = limit1
                        limit1 = limit2
                        limit2 = temp
                    #We want limit1 to be always greater
                    if limit1 >= enc_value >= limit2:
                        command = "goto:" + str(enc_value)
                        print("move to calibrated command in cs is:", command)

                    else:
                        print("Value given not in limits, enc_val, lowerLimit, upperLimit:", enc_value, limit2, limit1)
            else:
                print("Not calibrated")

        if command.find("goto:") != -1:
            limit1 = calibratedValuesDict.get("pperLimit")
            limit2 = calibratedValuesDict.get("owerLimit")
            if limit1 < limit2:
                temp = limit1
                limit1 = limit2
                limit2 = temp
            #We want limit1 to be always greater
            if limit1 >= enc_value >= limit2:
                command = command

            else:
                print("Value given not in limits, enc_val, lowerLimit, upperLimit:", enc_value, limit2, limit1)
                continue
                
        if command.find("getenc") != -1:
            print("Current encoder value is ", getCurrentEncoderVal(fullLog))

        value = write_read(command)
        value = value.replace("[start]", "")
        value = value.replace("\n", "")
        # print(value)  # printing the value
        fullLog += time.localtime().__str__() + " " + value

        if time.time() - start_time > 60 * 30:
            saveConfig()
            saveLog()
            start_time = time.time()

except BaseException:
    print('KeyboardInterrupt exception is caught')
    # print(BaseException.__str__())
    pass

saveConfig()
saveLog()
