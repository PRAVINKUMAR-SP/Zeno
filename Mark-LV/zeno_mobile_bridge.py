"""
ZENO Mobile Gateway Bridge
High-performance WebSocket & HTTP server allowing nearby Android / iOS devices
on the same Wi-Fi network to connect, control the PC, open apps (WhatsApp, Chrome, YouTube),
and interact with ZENO in real-time.
"""
import asyncio
import json
import logging
import os
import platform
import socket
import sys
import threading
import time
from typing import Set

import websockets

logging.basicConfig(level=logging.INFO, format="[ZENO-BRIDGE] %(message)s")
logger = logging.getLogger("zeno_bridge")

PORT = 8765
PORT_FALLBACK = 8001
connected_clients: Set = set()

def get_local_ip() -> str:
    """Determine the Wi-Fi / LAN IP address of this machine."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

LOCAL_IP = get_local_ip()

def execute_desktop_action(action_type: str, data: dict) -> dict:
    """Execute action on PC based on mobile request."""
    logger.info(f"Executing action from phone: {action_type} with data {data}")
    
    if action_type == "open_app":
        app_name = data.get("app_name") or data.get("target") or "whatsapp"
        try:
            from actions.open_app import open_app
            res = open_app({"app_name": app_name})
            return {"ok": True, "msg": f"Opened {app_name.capitalize()} on laptop", "result": res}
        except Exception as e:
            return {"ok": False, "msg": f"Failed to open {app_name}: {e}"}

    elif action_type == "play_youtube":
        query = data.get("query") or data.get("target") or "music"
        try:
            from actions.youtube_video import play_youtube_video
            res = play_youtube_video({"query": query})
            return {"ok": True, "msg": f"Playing '{query}' on laptop", "result": str(res)}
        except Exception as e:
            return {"ok": False, "msg": f"Failed to play YouTube: {e}"}

    elif action_type == "system_stats":
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=0.1)
            ram = psutil.virtual_memory().percent
            battery = psutil.sensors_battery()
            bat_pct = round(battery.percent) if battery else None
            return {
                "ok": True,
                "stats": {
                    "cpu": f"{cpu}%",
                    "ram": f"{ram}%",
                    "battery": f"{bat_pct}%" if bat_pct is not None else "Plugged In",
                    "platform": platform.platform(),
                    "host": socket.gethostname()
                }
            }
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    elif action_type == "lock_pc":
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.LockWorkStation()
                return {"ok": True, "msg": "Laptop locked securely"}
            except Exception as e:
                return {"ok": False, "msg": str(e)}
        return {"ok": False, "msg": "Lock workstation only supported on Windows"}

    elif action_type == "send_whatsapp":
        contact = data.get("contact") or data.get("recipient") or ""
        message = data.get("message") or data.get("text") or ""
        try:
            from integrations.whatsapp import get_whatsapp_manager
            mgr = get_whatsapp_manager()
            report = mgr.send_verified_message(contact, message)
            return {"ok": report.verified, "msg": report.to_user_string(), "status": report.state.value}
        except Exception as e:
            return {"ok": False, "msg": f"WhatsApp send failed: {e}"}

    elif action_type == "read_whatsapp":
        try:
            from integrations.whatsapp import get_whatsapp_manager
            mgr = get_whatsapp_manager()
            res = mgr.read_unread_messages()
            return {"ok": res.get("ok"), "msg": res.get("spoken"), "unread_count": res.get("unread_count")}
        except Exception as e:
            return {"ok": False, "msg": f"Failed reading WhatsApp: {e}"}

    elif action_type == "call_whatsapp":
        contact = data.get("contact") or ""
        call_type = data.get("call_type", "voice")
        try:
            from integrations.whatsapp import get_whatsapp_manager
            mgr = get_whatsapp_manager()
            ok, msg = mgr.initiate_call(contact, call_type)
            return {"ok": ok, "msg": msg}
        except Exception as e:
            return {"ok": False, "msg": f"Failed calling {contact}: {e}"}

    return {"ok": False, "msg": f"Unknown action: {action_type}"}

async def broadcast(message: dict):
    """Send JSON message to all connected phones."""
    if not connected_clients:
        return
    raw = json.dumps(message)
    dead = set()
    for ws in list(connected_clients):
        try:
            await ws.send(raw)
        except Exception:
            dead.add(ws)
    connected_clients.difference_update(dead)

async def handle_client(websocket):
    """Manage an individual phone client session."""
    client_ip = websocket.remote_address[0] if websocket.remote_address else "Unknown"
    logger.info(f"Phone connected from: {client_ip}")
    connected_clients.add(websocket)

    # Send handshake packet
    await websocket.send(json.dumps({
        "type": "handshake",
        "device_name": socket.gethostname(),
        "ip": LOCAL_IP,
        "platform": platform.system(),
        "status": "ONLINE",
        "assistant": "Zeno",
        "version": "MARK-LVII"
    }))

    try:
        async for raw_msg in websocket:
            try:
                packet = json.loads(raw_msg)
            except Exception:
                continue

            ptype = packet.get("type")

            if ptype == "ping":
                await websocket.send(json.dumps({"type": "pong", "time": time.time()}))

            elif ptype == "action":
                action_name = packet.get("action")
                payload = packet.get("payload") or packet
                result = execute_desktop_action(action_name, payload)
                
                # Send result back to phone
                await websocket.send(json.dumps({
                    "type": "action_result",
                    "action": action_name,
                    "result": result
                }))

                # Log to the communications panel on phone
                await broadcast({
                    "type": "log",
                    "sender": "SYS",
                    "text": result.get("msg") or f"Action {action_name} executed",
                    "timestamp": time.strftime("%H:%M:%S")
                })

            elif ptype == "chat":
                user_text = packet.get("text", "").strip()
                if user_text:
                    # Broadcast user message
                    await broadcast({
                        "type": "log",
                        "sender": "YOU",
                        "text": user_text,
                        "timestamp": time.strftime("%H:%M:%S")
                    })

                    # Handle natural language command triggers
                    lower = user_text.lower()
                    if "open whatsapp" in lower or "whatsapp" in lower and "open" in lower:
                        res = execute_desktop_action("open_app", {"app_name": "whatsapp"})
                        await broadcast({
                            "type": "log",
                            "sender": "ZENO",
                            "text": "Opening WhatsApp on your laptop, sir.",
                            "timestamp": time.strftime("%H:%M:%S")
                        })
                    elif "lock" in lower and ("laptop" in lower or "computer" in lower or "pc" in lower):
                        execute_desktop_action("lock_pc", {})
                        await broadcast({
                            "type": "log",
                            "sender": "ZENO",
                            "text": "Locking workstation now, sir.",
                            "timestamp": time.strftime("%H:%M:%S")
                        })
                    else:
                        # Echo confirmation or trigger AI response
                        await broadcast({
                            "type": "log",
                            "sender": "ZENO",
                            "text": f"Command received on laptop: {user_text}",
                            "timestamp": time.strftime("%H:%M:%S")
                        })

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected_clients.discard(websocket)
        logger.info(f"Phone disconnected: {client_ip}")

async def start_server():
    server1 = await websockets.serve(handle_client, "0.0.0.0", PORT)
    logger.info("=" * 60)
    logger.info(f"  ZENO Mobile Bridge ACTIVE on ws://{LOCAL_IP}:{PORT}")
    
    server2 = None
    try:
        server2 = await websockets.serve(handle_client, "0.0.0.0", PORT_FALLBACK)
        logger.info(f"  ZENO Mobile Bridge ALSO ACTIVE on ws://{LOCAL_IP}:{PORT_FALLBACK} (Firewall Whitelisted)")
    except Exception as e:
        logger.warning(f"Fallback port {PORT_FALLBACK} not bound: {e}")

    logger.info("  Connect your phone to the same Wi-Fi and open the Zeno App")
    logger.info("=" * 60)
    
    if server2:
        await asyncio.gather(server1.wait_closed(), server2.wait_closed())
    else:
        await server1.wait_closed()

def run_bridge_in_thread():
    """Run server on a background daemon thread."""
    def _run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(start_server())
    t = threading.Thread(target=_run, daemon=True, name="zeno-mobile-bridge")
    t.start()
    return t

if __name__ == "__main__":
    try:
        asyncio.run(start_server())
    except KeyboardInterrupt:
        logger.info("Bridge stopped by user.")
