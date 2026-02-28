
import socket

client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

client.connect(('10.0.0.239', 9125))


client.send(b"Hello, server!")
response = client.recv(1024)
print("Server response:", response.decode())
client.close()
