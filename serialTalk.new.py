import serial
import time
from StaticFunctions import *
import threading








last_closed = 0
arduino = None
fullLog = ""
calibratedInCurrentSession = False

arduinoConfigFileUpdated = False

calibratedValuesDict = {}

# Server
import socket
import traceback

TCP_IP = '10.0.0.239'
TCP_PORT = 34175
BUFFER_SIZE = 70


conn = None
addr = None
tcp_data = None
closeServer = False
return_tcp = None

FROM_FILE = 0
FROM_TCP =1



def FindArduino():
    for i in range(0, 5):
        try:
            pNum = str(i)
            portNUMstr = '/dev/ttyUSB' + pNum

            print("Trying connection to ", portNUMstr)

            arduino = serial.Serial(port=portNUMstr, baudrate=57600, timeout=.1)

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
    
    str_line = None
    # counter = len(str1) - 1
    strSplit = str1.split('TS')
    for line in reversed(strSplit):
        # print("line", line)
        if line.find("ENC Posn:") != -1:
            # print("ENC found at:", line)
            str_line = line
            enc_str_idx = str_line.rfind("ENC Posn")
            last_encoder_value = str_line[enc_str_idx + 9:str_line.find("\n", enc_str_idx + 9)]
            last_encoder_value = int(last_encoder_value)
            # print("last_encoder_value:", last_encoder_value)
            return last_encoder_value
            
        # counter -= 1

    
    assert "Did not find enc in log "+ str1

           



def write_read(x, delay =1.5):
    global fullLog
    arduino.write(bytes(x, 'utf-8'))
    time.sleep(delay)
    data = arduino.read_all()

    value = data.decode()
    value = value.replace("[start]", "")
    value = value.replace("\n", "")
    # print(value)  # printing the value
    fullLog += time.localtime().__str__() + " " + value
    return value
    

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

    global tcp_data

    if tcp_data is not None:
        print("Received data via tcp getCommand:", tcp_data)
    
  


    if command == "[echo]" and (tcp_data is not None):
        str_ret = tcp_data.decode('utf-8')
        tcp_data = None
        return (str_ret,FROM_TCP)

    elif tcp_data is None:
        tcp_data = None
        return (command+'\n',FROM_FILE)

    if command != "[echo]" and (tcp_data is not None):
        tcp_data = None
        return (command+'\n',FROM_FILE)

    tcp_data = None
    return (command+'\n',FROM_FILE)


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



def StartServer():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    s.bind((TCP_IP, TCP_PORT))
    s.listen(1)
    s.settimeout(1) # timeout for listening


    while(True):
        global tcp_data
        global conn
        global addr
        global closeServer
        global return_tcp

        if closeServer:
            break

        #the reply part will happen later, we will wait forit to happen
        if conn != None:
            time.sleep(1)

        
        try:
            conn1, addr = s.accept()
        except:
            continue
      
        conn = conn1

        tcp_data = conn.recv(BUFFER_SIZE)
        if  tcp_data  is not None:
            print("Received data via tcp:", tcp_data)
        else:
            print("making conn none")
            conn = None 
            addr = None
            continue

        while return_tcp ==None:
            time.sleep(0.01)

        conn.send(return_tcp.encode())
        print("sent back ", return_tcp)
        return_tcp = None


    print("Server closed in thread")


        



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


serverThread = threading.Thread(target=StartServer)#, args=(10,))
serverThread.start()



try:
    while True:
        command, from_source = getCommand()
        needToSend = True

        if command.find("exit") != -1:   
            write_read("[echo]") #just to ensure we have something in logs
            break

     
        current_encoder_value = None
        return_value= "no ret"
        # while current_encoder_value is not None:
        #     if len(fullLog) > 1500:
        #         current_encoder_value = getCurrentEncoderVal(fullLog)
        # print(current_encoder_value)
        if command.find("calibrate:") != -1:
            calib_ix = command.find("calibrate:")
            position_name = command[calib_ix + 10 :-1]
            position_name.replace('\r', "")
            position_name.replace('\n', "")
            position_name.replace("\r\n", "")
            position_name.replace(" ", "")
            if position_name is None or len(position_name)==0  :
                return_value = "Not an acceptable position name "+ position_name
            calibratedValuesDict[position_name] = getCurrentEncoderVal(fullLog)
            return_value = "Calibrated " + position_name + " with " + str(calibratedValuesDict[position_name])

        if command.find("putPosition:") != -1:
            calib_ix = command.find("putPosition:")
            calib_ix2 = command.find(":",calib_ix+12)
            print("command,calib_ix,calib_ix2",command,calib_ix,calib_ix2)
            position_name = command[calib_ix + 12 :calib_ix2 ]
            val_str = command[calib_ix2+1:-1]
            position_name.replace("\n", "")
            position_name.replace("\r", "")
            position_name.replace(" ", "")
            print("PositionName and val_str are",position_name,val_str)
            if position_name is None or len(position_name)==0  :
                return_value = "Not an acceptable position name "+ position_name
            calibratedValuesDict[position_name] = int(val_str)
            return_value = "Calibrated " + position_name + " with " + str(calibratedValuesDict[position_name])

        if command.find("removeAllCalibration") != -1:
            arduinoConfigFile = open("arduinoConfig.txt", "w")
            config_file_str = ""
            arduinoConfigFile.write(config_file_str)
            calibratedValuesDict.clear()
            return_value = "removingAllCalibration"

        if command.find("moveTo:") != -1:
            move_idx = command.find("moveTo:")
            position_name = command[move_idx + 7 :-1]
            position_name.replace("\n", "")
            position_name.replace("\r", "")
            position_name.replace(" ", "")
            if position_name in calibratedValuesDict:
                enc_value = calibratedValuesDict[position_name]
                if calibratedValuesDict.get("upperLimit") is not None and calibratedValuesDict.get(
                        "lowerLimit") is not None:
                    limit1 = calibratedValuesDict.get("upperLimit")
                    limit2 = calibratedValuesDict.get("lowerLimit")
                    if limit1 < limit2:
                        temp = limit1
                        limit1 = limit2
                        limit2 = temp
                    # We want limit1 to be always greater
                    if limit1 >= enc_value >= limit2:
                        command = "goto:" + str(enc_value) + '\n'
                        print("move to calibrated command in cs is:", command)
                        return_value = "moving to calibrated position " + position_name + " with " + command
                        needToSend = True

                    else:
                        print("Value given not in limits, enc_val, lowerLimit, upperLimit:", enc_value, limit2, limit1)
                        return_value = "Value given not in limits, enc_val, lowerLimit, upperLimit:"+ str(enc_value) +  " " + str(limit2) + " " +  str(limit1)
            else:
                print("Not calibrated")
                return_value = "Not Calibrated for" + position_name

        if command.find("goto:") != -1:
            limit1 = calibratedValuesDict.get("upperLimit")
            limit2 = calibratedValuesDict.get("lowerLimit")
            if limit1 < limit2:
                temp = limit1
                limit1 = limit2
                limit2 = temp
            #We want limit1 to be always greater
            num = command[command.find(":")+1:-1]
            enc_value = int(num)
            if limit1 >= enc_value >= limit2:
                command = command
                return_value = "going to "+ str(enc_value)
                needToSend = True

            else:
                print("Value given not in limits, enc_val, lowerLimit, upperLimit:", enc_value, limit2, limit1)
                needToSend = False
                command = "[echo]"
                return_value = "Value given not in limits, enc_val, lowerLimit, upperLimit:"+ str(enc_value) +" "+ str(limit2)+" " + str(limit1)
                
                
        if command.find("getenc") != -1:
            return_value = str(getCurrentEncoderVal(fullLog))
            needToSend = True

        if command.find("getAllCalibration") != -1:
            ret_str = ""
            for key,value in calibratedValuesDict.items():
                ret_str += key + ":" + str(value) + "@"
            return_value = ret_str
            needToSend = True

        if command.find("getAllLogs") != -1:
            
            return_value = str(len(fullLog))
            needToSend = False


        if needToSend:
            value = write_read(command)

        if  from_source ==FROM_TCP:
            return_tcp = return_value + '\n'
            # print("return tcp assigned")

        command = None

        

        if time.time() - start_time > 60 * 30:
            saveConfig()
            saveLog()
            start_time = time.time()

# except BaseException:
#     print('KeyboardInterrupt exception is caught')
#     # print(BaseException.__str__())
#     pass
except:
    print(traceback.format_exc())
finally:
    # global conn
    print("in finally")
    return_tcp = "exiting"
    time.sleep(1)
    closeServer = True
    serverThread.join()
    print("join successful")

    if conn is not None:
        conn.send(b"Exiting server, server closing ")
        print("closing connection")

        conn.close()
        # s.close()
        
        time.sleep(1)

saveConfig()
saveLog()
            
            
            

    

