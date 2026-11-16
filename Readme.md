toon ip adres:



**python -c "import socket; s=socket.socket(socket.AF\_INET,socket.SOCK\_DGRAM); s.connect(('8.8.8.8',80)); print('Server IP: http://'+s.getsockname()\[0]+':8000'); s.close()"**



start server (lokaal op pc):



**python -m http.server 8000 --bind 0.0.0.0**



open dan in webbrowser:



**http://localhost:8000**

