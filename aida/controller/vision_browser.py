"""
Atlas-style vision browser agent.
Uses simple threading instead of asyncio to avoid
PyQt6 event loop conflicts.
"""

import json
import threading
import time
import uuid
import base64
import os
import socket
import struct
import hashlib
from typing import Optional, Callable
from dotenv import load_dotenv
import litellm

load_dotenv()


class BrowserServer:
    """
    Simple WebSocket server using raw sockets.
    Avoids asyncio/PyQt6 event loop conflicts.
    """
    
    def __init__(self, host='localhost', port=8765):
        self.host = host
        self.port = port
        self._socket = None
        self._client = None
        self._connected = False
        self._thread = None
        self._pending = {}
        self._lock = threading.Lock()
        self._started = False
    
    def start(self):
        if self._started:
            return
        self._started = True
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name='BrowserServer'
        )
        self._thread.start()
        time.sleep(0.5)
    
    def _run(self):
        """Main server loop."""
        try:
            self._socket = socket.socket(
                socket.AF_INET, socket.SOCK_STREAM
            )
            self._socket.setsockopt(
                socket.SOL_SOCKET, 
                socket.SO_REUSEADDR, 1
            )
            self._socket.bind((self.host, self.port))
            self._socket.listen(5)
            self._socket.settimeout(1.0)
            print(f"Extension server ready on "
                  f"ws://{self.host}:{self.port}")
            
            while self._started:
                try:
                    conn, addr = self._socket.accept()
                    # Handle each connection in new thread
                    t = threading.Thread(
                        target=self._handle_connection,
                        args=(conn,),
                        daemon=True
                    )
                    t.start()
                except socket.timeout:
                    continue
                except Exception as e:
                    if self._started:
                        time.sleep(0.1)
        except Exception as e:
            print(f"Server error: {e}")
    
    def _handle_connection(self, conn):
        """Handle WebSocket handshake and messages."""
        try:
            # Read HTTP upgrade request
            data = b''
            while b'\r\n\r\n' not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                data += chunk
            
            # Parse WebSocket key
            headers = data.decode('utf-8', 
                                  errors='ignore')
            key = None
            for line in headers.split('\r\n'):
                if 'Sec-WebSocket-Key' in line:
                    key = line.split(': ')[1].strip()
                    break
            
            if not key:
                conn.close()
                return
            
            # Send handshake response
            magic = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
            accept = base64.b64encode(
                hashlib.sha1(
                    (key + magic).encode()
                ).digest()
            ).decode()
            
            response = (
                'HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\n'
                'Connection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept}\r\n'
                '\r\n'
            )
            conn.send(response.encode())
            
            # Store as current client
            with self._lock:
                if self._client:
                    try:
                        self._client.close()
                    except:
                        pass
                self._client = conn
                self._connected = True
                print("✓ Browser extension connected!")
            
            # Message loop
            self._message_loop(conn)
            
        except Exception as e:
            pass
        finally:
            with self._lock:
                if self._client is conn:
                    self._connected = False
                    self._client = None
                    print("Browser extension disconnected")
            try:
                conn.close()
            except:
                pass
    
    def _message_loop(self, conn):
        """Read WebSocket frames."""
        while True:
            try:
                msg = self._recv_frame(conn)
                if msg is None:
                    break
                
                try:
                    data = json.loads(msg)
                    cmd_id = data.get('id')
                    if cmd_id and cmd_id in self._pending:
                        with self._lock:
                            event = self._pending.get(
                                cmd_id
                            )
                        if event:
                            event['result'] = data.get(
                                'result', {}
                            )
                            event['done'].set()
                except json.JSONDecodeError:
                    pass
                    
            except Exception:
                break
    
    def _recv_frame(self, conn) -> Optional[str]:
        """Receive a WebSocket frame."""
        try:
            # Read first 2 bytes
            header = self._recv_exactly(conn, 2)
            if not header:
                return None
            
            fin = (header[0] & 0x80) != 0
            opcode = header[0] & 0x0f
            masked = (header[1] & 0x80) != 0
            length = header[1] & 0x7f
            
            # Handle close frame
            if opcode == 8:
                return None
            
            # Extended length
            if length == 126:
                ext = self._recv_exactly(conn, 2)
                length = struct.unpack('>H', ext)[0]
            elif length == 127:
                ext = self._recv_exactly(conn, 8)
                length = struct.unpack('>Q', ext)[0]
            
            # Masking key
            mask = None
            if masked:
                mask = self._recv_exactly(conn, 4)
            
            # Payload
            payload = self._recv_exactly(conn, length)
            if payload is None:
                return None
            
            # Unmask
            if masked and mask:
                payload = bytes(
                    b ^ mask[i % 4] 
                    for i, b in enumerate(payload)
                )
            
            return payload.decode('utf-8', 
                                  errors='ignore')
        except:
            return None
    
    def _recv_exactly(self, conn, n) -> Optional[bytes]:
        """Receive exactly n bytes."""
        data = b''
        while len(data) < n:
            try:
                chunk = conn.recv(n - len(data))
                if not chunk:
                    return None
                data += chunk
            except:
                return None
        return data
    
    def _send_frame(self, conn, message: str):
        """Send a WebSocket frame."""
        try:
            payload = message.encode('utf-8')
            length = len(payload)
            
            if length <= 125:
                header = bytes([0x81, length])
            elif length <= 65535:
                header = bytes([0x81, 126]) + \
                         struct.pack('>H', length)
            else:
                header = bytes([0x81, 127]) + \
                         struct.pack('>Q', length)
            
            conn.send(header + payload)
        except:
            pass
    
    def is_connected(self) -> bool:
        return self._connected
    
    def execute(self, action: str,
                     params: dict = None,
                     timeout: int = 15) -> dict:
        """Send command to extension."""
        if not self.is_connected():
            raise Exception(
                "BROWSER_NOT_CONNECTED: "
                "Make sure AIDA Bridge extension "
                "shows ON badge in Edge."
            )
        
        cmd_id = str(uuid.uuid4())
        event = {
            'done': threading.Event(),
            'result': {}
        }
        
        with self._lock:
            self._pending[cmd_id] = event
            client = self._client
        
        command = json.dumps({
            'id': cmd_id,
            'action': action,
            'params': params or {}
        })
        
        self._send_frame(client, command)
        
        # Wait for response
        if event['done'].wait(timeout=timeout):
            with self._lock:
                self._pending.pop(cmd_id, None)
            return event['result']
        else:
            with self._lock:
                self._pending.pop(cmd_id, None)
            raise Exception(
                f"Browser command timed out "
                f"after {timeout}s"
            )
    
    def set_screenshot_callback(self, fn: Callable):
        pass  # Not needed for now


# Global instance
_server: Optional[BrowserServer] = None
_server_lock = threading.Lock()

def get_server() -> BrowserServer:
    global _server
    with _server_lock:
        if _server is None:
            _server = BrowserServer()
            _server.start()
    return _server


