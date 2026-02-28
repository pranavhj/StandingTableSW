# Server
import socket

TCP_IP = '10.0.0.239'
TCP_PORT = 9125
BUFFER_SIZE = 20


s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
print("init socket done")
s.bind((TCP_IP, TCP_PORT))
print("bind socket done")
s.listen(1)
print("listen socket done")
conn, addr = s.accept()
print("accept socket done")
tcp_data = conn.recv(BUFFER_SIZE)
print("recv socket done")
if tcp_data is not None:
    print("Received data via tcp:", tcp_data)

conn.send(tcp_data)

conn.close()
